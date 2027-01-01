"""Offline tests for the host/renderer boundary. No network or model calls."""
from pathlib import Path
import hashlib
import io
import importlib.util
import json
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

    def test_refined_cut_hints_cover_gaps_between_sheet_frames_without_failing_fades(self):
        worker = self.workflow()
        project = worker.BASE/'one'
        (project/'artifacts').mkdir(parents=True)
        meta = dict(streams=[dict(codec_type='video', width=1920, height=1080, avg_frame_rate='30/1')],
                    format=dict(duration='60'))
        log = ('comment: black_start:3 black_end:7 black_duration:4\n'
               '[blackdetect @ 0x1] black_start:0 black_end:1 black_duration:1\n'
               '[blackdetect @ 0x1] black_start:29 black_end:31 black_duration:2\n'
               '[blackdetect @ 0x1] black_start:59 black_end:59.966667 black_duration:0.966667')
        def decode(cmd, seconds):
            self.assertIn('-xerror',cmd)
            if '-frames:v' in cmd:
                Path(cmd[-1]).write_bytes(b'sheet')
            return '',log
        for kind in ('cut','rough'):
            movie = self.store.root/'one'/self.push(packet(kind.encode()),kind=kind)['name']
            with patch.object(worker,'probe',return_value=meta), patch.object(worker,'run',side_effect=decode) as run:
                for call in (1,2):
                    report = worker.inspect_video(dict(needsAudio=False),project,movie)
                    self.assertEqual(run.call_count,call)
                    cmd = run.call_args.args[0]
                    filters = str(cmd[:cmd.index('null')])
                    self.assertEqual('-frames:v' in cmd,call==1)
                    self.assertTrue(report['technical_pass'])
                    self.assertFalse(report['issues'])
                    if kind=='cut':
                        self.assertIn('blackdetect',filters)
                        self.assertEqual(report['near_black'],[[0,1],[29,31],[59,59.967]])
                        self.assertIn('抽帧',report['next'])
                    else:
                        self.assertNotIn('blackdetect',filters)
                        self.assertNotIn('near_black',report)

    def test_near_black_hints_are_bounded_by_clip_and_focus_budget(self):
        worker = self.workflow()
        def span(a,b):
            return f'[blackdetect @ 0x5] black_start:{a} black_end:{b} black_duration:{b-a}\n'
        log = span(1,1.2)+span(62,70)+span(9,8)
        self.assertEqual(worker.near_black_spans(log,60),[])
        spans = [[i,i+1] for i in range(2,26,2)]
        log += ''.join(span(a,b) for a,b in spans)+span(39,43)
        self.assertEqual(worker.near_black_spans(log,60),spans[:11]+[[39,43]])

    def test_missing_optional_filter_preserves_full_decode_and_real_errors(self):
        worker = self.workflow()
        movie = self.store.root/'one'/self.push(packet(b'q'))['name']
        project = worker.BASE/'one'
        folder = project/'artifacts/om-review'
        folder.mkdir(parents=True)
        (folder/(worker.digest(movie)[:20]+'.jpg')).write_bytes(b'sheet')
        meta = dict(streams=[dict(codec_type='video', width=1920, height=1080, avg_frame_rate='30/1')],
                    format=dict(duration='60'))
        missing = ValueError("ffmpeg failed: [AVFilterGraph @ 0x123] No such filter: 'blackdetect'\n")
        with patch.object(worker,'probe',return_value=meta), \
                patch.object(worker,'run',side_effect=[missing,('', ''),ValueError('late decode')]) as run:
            report = worker.inspect_video({},project,movie)
            self.assertNotIn('near_black',report)
            self.assertFalse(report['technical_pass'])  # required audio still missing
            fallback = run.call_args.args[0]
            self.assertIn('-xerror',fallback)
            self.assertIn('null',fallback)
            self.assertNotIn('blackdetect',str(fallback))
            with self.assertRaisesRegex(ValueError,'late decode'):
                worker.inspect_video({},project,movie)
            self.assertEqual(run.call_count,3)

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

    def test_interrupted_review_names_verified_cut_without_returning_success(self):
        worker = self.workflow()
        data = packet(b'c')
        self.push(packet(b'r'), kind='rough')
        item = dict(self.push(data), sha256=hashlib.sha256(data).hexdigest(), rough=False)
        self.push(packet(b'z'))  # Neither newest nor first is the intended version.
        with patch.object(archive, 'submit', return_value=item), \
             patch.object(worker, 'inspect_video', side_effect=TimeoutError('probe timed out')):
            with self.assertRaisesRegex(ValueError, 'openmontage_review.*cut-v2.mp4.*probe timed out'):
                worker.preserve({}, worker.BASE/'one', self.root/'unused')

    def test_rough_recheck_recovers_editable_motion_only_for_verified_bytes_and_board(self):
        worker = self.workflow()
        sys_path = str(Path(worker.__file__).parent)
        with patch.object(sys, 'path', [sys_path, *sys.path]):
            import film_draft
            from film_refine import fingerprint
        p = worker.BASE/'one'
        (p/'renders').mkdir(parents=True)
        (p/'.dsh-openmontage').touch()
        data = packet(b'r')
        sha = hashlib.sha256(data).hexdigest()
        item = dict(self.push(data, kind='rough'), sha256=sha, rough=True)
        source = p/'artifacts/rough'/(item['name']+'.json')
        args = dict(project='one', needsAudio=False, shots=[dict(id='a')])
        review = dict(project='one', mp4=item['name'], sha256=sha)
        sections, scenes = [dict(id='s')], [dict(id='a')]
        with patch.object(sys, 'path', [sys_path, *sys.path]), \
             patch.object(archive, 'submit', return_value=item) as submit, \
             patch.object(film_draft, 'approved', return_value=(sections,scenes)), \
             patch.object(film_draft, 'produce', return_value={}) as produce, \
             patch.object(worker, 'inspect_video', side_effect=ValueError('late decode')) as inspect:
            with self.assertRaisesRegex(ValueError, 'openmontage_review.*rough-v1.mp4.*late decode'):
                worker.main('draft', args)
            self.assertFalse(source.exists())
            # Same approvals, different motion and archive. Simulate a partial restore.
            other = packet(b'v')
            submit.return_value = dict(self.push(other, kind='rough'), rough=True,
                                       sha256=hashlib.sha256(other).hexdigest())
            with self.assertRaisesRegex(ValueError, 'rough-v2.mp4.*late decode'):
                worker.main('draft', dict(args, shots=[dict(id='a', layers=[])]))
            inspect.side_effect = None
            for ok, hash_, changed in [(False,sha,False),(True,'0'*64,False),(True,sha,True)]:
                scenes[0]['id'] = 'changed' if changed else 'a'
                inspect.return_value = dict(technical_pass=ok, sha256=hash_)
                self.assertNotIn('fromRough', worker.main('review', review))
                self.assertFalse(source.exists())
            scenes[0]['id'] = 'a'
            held = source.parent/(worker.pending_motion(item)+'.json')
            second = source.parent/(worker.pending_motion(submit.return_value)+'.json')
            original = held.read_bytes()
            altered = json.dumps(dict(json.loads(original), shots=[])).encode()
            for data in (second.read_bytes(), altered, b'{', b''):
                held.write_bytes(data)
                result = worker.main('review', review)
                self.assertNotIn('source', result)
                self.assertNotIn('fromRough', result)
                self.assertIn('暂存', result['source_issue'])
                self.assertFalse(source.exists())
                self.assertEqual(held.read_bytes(), data)
            held.write_bytes(original)
            result = worker.main('review', review)
            self.assertTrue(result['rough'])
            self.assertEqual(result['fromRough'], item['name'])
            self.assertEqual(worker.ROOT/result['source'], source)
            saved = json.loads(source.read_bytes())
            self.assertNotIn('archiveBinding', saved)
            self.assertEqual(saved['shots'], args['shots'])
            self.assertEqual(saved['approvalKey'], fingerprint(sections,scenes))
            existing = source.read_bytes()
            held.write_bytes(second.read_bytes())
            self.assertNotIn('fromRough', worker.main('review', review))
            self.assertEqual(source.read_bytes(), existing)
            self.assertEqual(submit.call_count, 2)
            self.assertEqual(produce.call_count, 2)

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
