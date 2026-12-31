"""Offline tests for the host/renderer boundary. No network or model calls."""
from pathlib import Path
import hashlib
import io
import sys
import tempfile
import unittest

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
