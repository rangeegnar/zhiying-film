"""Offline tests for the host/renderer boundary. No network or model calls."""
from pathlib import Path
import hashlib
import io
import importlib.util
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'host'))
import film_archive as archive


def packet(fill):
    def box(kind, payload):
        return (8 + len(payload)).to_bytes(4, 'big') + kind + payload
    return box(b'ftyp', b'isom') + box(b'moov', b'0') + box(b'mdat', fill*128)


class Archive(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        (self.root / 'gate').mkdir()
        self.store = archive.Library(self.root)

    def push(self, data, project='one', kind='cut', length=None):
        header = f'{project} {kind} {length or len(data)} {hashlib.sha256(data).hexdigest()}\n'
        return self.store.receive(io.BytesIO(header.encode()+data))

    def test_partial_invalid_and_outside_never_publish(self):
        for data in (b'', b'a'*256, packet(b'1')[:-1]):
            with self.assertRaises(ValueError):
                self.push(data)
        with self.assertRaises(ValueError):
            self.push(packet(b'1'), length=500)
        for project in ('../elsewhere', '.', 'old/dir', 'id name'):
            with self.assertRaises(ValueError):
                self.push(packet(b'1'), project=project)
        with self.assertRaises(ValueError):
            self.push(packet(b'1'), kind='remove')
        (self.store.root / 'bad').symlink_to(self.root)
        with self.assertRaises(ValueError):
            self.push(packet(b'1'), project='bad')
        self.assertFalse(list(self.store.root.rglob('*.mp4')))
        self.assertFalse(list(self.store.private.iterdir()))

    def test_project_sequence_and_retry(self):
        a, b = packet(b'a'), packet(b'b')
        self.assertEqual(self.push(a, kind='rough')['name'], 'rough-v1.mp4')
        self.assertEqual(self.push(b)['name'], 'cut-v2.mp4')
        self.assertTrue(self.push(a, kind='rough')['reused'])
        self.assertEqual(self.push(b, project='two')['name'], 'cut-v1.mp4')
        self.assertEqual((self.store.root/'one/rough-v1.mp4').read_bytes(), a)

    def test_legacy_import_is_additive_scoped_and_repeatable(self):
        server = archive.serve(self.root)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        folder = self.root/'projects/old/renders'
        folder.mkdir(parents=True)
        original = folder/'legacy.mp4'
        original.write_bytes(packet(b'z'))
        (folder/'draft-still-writing.mp4').write_bytes(packet(b'q'))
        (folder/'link.mp4').symlink_to(original)
        run = lambda: archive.import_previous(self.root, address=server.server_address)
        self.assertEqual(run(), (0, 0))
        (folder.parent/'.dsh-openmontage').touch()
        self.assertEqual(run(), (1, 0))
        self.assertEqual(run(), (0, 0))
        self.assertEqual(original.read_bytes(), (self.store.root/'old/cut-v1.mp4').read_bytes())

    def test_separate_archive_volume_is_read_only_to_other_uids(self):
        server = archive.serve(self.root, volume=True)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        data = packet(b'v')
        src = self.root / 'input.mp4'
        src.write_bytes(data)
        result = archive.submit(src, 'one', 'rough', address=server.server_address)
        lib = server.library
        dst = lib.root/'one'/result['name']
        self.assertEqual(dst.read_bytes(), data)
        self.assertEqual(dst.stat().st_mode & 0o777, 0o444)
        self.assertEqual(lib.private.parent, lib.root)
        self.assertEqual(lib.private.stat().st_mode & 0o777, 0o700)
        for folder in [lib.root, dst.parent]:
            self.assertEqual(folder.stat().st_mode & 0o777, 0o755)

    def workflow(self):
        src = Path(__file__).resolve().parents[1]/'plugins/dsh-openmontage/workflow.py'
        spec = importlib.util.spec_from_file_location('archive_workflow', src)
        worker = importlib.util.module_from_spec(spec)
        with patch.dict(os.environ, FILM_ENGINE_ROOT=str(self.root)), patch.object(sys, 'path', sys.path.copy()):
            spec.loader.exec_module(worker)
        return worker

    def test_uncached_review_decodes_to_end_and_only_then_publishes_the_sheet(self):
        worker = self.workflow()
        item = self.push(packet(b'q'))
        movie = self.store.root/'one'/item['name']
        project = worker.BASE/'one'
        (project/'artifacts').mkdir(parents=True)
        meta = dict(streams=[dict(codec_type='video', width=1920, height=1080, avg_frame_rate='30/1'),
                             dict(codec_type='audio', duration='60')], format=dict(duration='60'))
        sheet = project/'artifacts/om-review'/(worker.digest(movie)[:20]+'.jpg')
        def emit(cmd, seconds):
            if '-frames:v' in cmd:
                Path(cmd[-1]).write_bytes(b'sample')
            return '', 'max_volume: -10.4 dB'

        with patch.object(worker, 'probe', return_value=meta), patch.object(worker, 'run', side_effect=emit) as run:
            result = worker.inspect_video({}, project, movie)
            run.assert_called_once()
            cmd = run.call_args.args[0]
            self.assertEqual(cmd[cmd.index('-i')+1], movie)
            self.assertIn('-xerror', cmd)
            # The one-frame limit belongs only to the *second* output.
            self.assertLess(cmd.index('volumedetect'), cmd.index('null'))
            self.assertLess(cmd.index('null'), cmd.index('-frames:v'))
            self.assertNotIn('-shortest', cmd)
            self.assertTrue(result['technical_pass'])
            self.assertEqual(result['peak_db'], '-10.4')
            self.assertEqual(sheet.read_bytes(), b'sample')

        def fail_late(cmd, seconds):
            emit(cmd, seconds)
            raise ValueError('late decode error')
        retry = self.store.root/'one'/self.push(packet(b'r'))['name']
        with patch.object(worker, 'probe', return_value=meta), patch.object(worker, 'run', side_effect=fail_late):
            with self.assertRaisesRegex(ValueError, 'late decode error'):
                worker.inspect_video({}, project, retry)
        self.assertEqual(list(project.rglob('*.jpg')), [sheet])

    def test_review_reuses_only_the_verified_archive_digest(self):
        worker = self.workflow()
        data = packet(b'q')
        item = self.push(data)
        sha = hashlib.sha256(data).hexdigest()
        movie = self.store.root/'one'/item['name']
        project = worker.BASE/'one'
        folder = project/'artifacts/om-review'
        folder.mkdir(parents=True)
        (folder/(sha[:20]+'.jpg')).write_bytes(b'fixture')
        work = project/'working.bin'
        work.write_bytes(data)
        meta = dict(streams=[dict(codec_type='video', width=1920, height=1080, avg_frame_rate='30/1')],
                    format=dict(duration='60'))
        args = dict(needsAudio=True, sha256='untrusted', verified_sha256='untrusted')
        with patch.object(archive, 'submit', return_value=dict(item, sha256=sha)), \
             patch.object(worker, 'digest', wraps=worker.digest) as hashes, \
             patch.object(worker, 'probe', return_value=meta), \
             patch.object(worker, 'run', return_value=('', '')) as decode:
            report = worker.preserve(args, project, work)
            hashes.assert_called_once_with(movie)
            self.assertEqual(report['sha256'], sha)
            self.assertFalse(report['technical_pass'])  # missing required audio
            self.assertTrue(report['review_sheet'].endswith(sha[:20]+'.jpg'))
            hashes.reset_mock()
            self.assertEqual(worker.inspect_video(args, project, movie)['sha256'], sha)
            hashes.assert_called_once_with(movie)
            self.assertEqual(decode.call_count, 2)
        with patch.object(archive, 'submit', return_value=dict(item, sha256='0'*64)):
            with self.assertRaisesRegex(ValueError, '归档内容不一致'):
                worker.preserve(args, project, work, temporary=True)
        self.assertEqual(work.read_bytes(), data)

    def test_socket_commit_is_independent_of_editable_source(self):
        server = archive.serve(self.root)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        data = packet(b'2')
        src = self.root/'temp.mp4'
        src.write_bytes(data)
        x = archive.submit(src, 'demo', 'cut', address=server.server_address)
        dst = self.store.root/'demo'/x['name']
        self.assertNotEqual(src.stat().st_ino, dst.stat().st_ino)
        src.write_bytes(b'changed')
        src.unlink()
        self.assertEqual(dst.read_bytes(), data)


if __name__ == '__main__':
    unittest.main()
