import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
spec = importlib.util.spec_from_file_location('storage',Path(__file__).resolve().parents[1]/'host/storage.py')
storage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(storage)

class TestLibrary(unittest.TestCase):
    def setUp(self):
        scratch=tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.state=Path(scratch.name).resolve()/'state'
        self.old=self.state/'projects'/'film-0123456789ab'
        (self.old/'renders').mkdir(parents=True)
        (self.old/'renders/旧项目.mp4').write_bytes(b'original')
        self.new=self.state.parent/'new library'
        self.new.mkdir()
        (self.new/storage.MARKER).write_text(storage.SIGNATURE)

    def test_preserves_source_and_never_overwrites(self):
        self.assertEqual(storage.activate(self.state,str(self.new)), self.new)
        dst=self.new/self.old.name/'renders/旧项目.mp4'
        self.assertEqual(dst.read_bytes(),b'original')
        dst.write_bytes(b'new')
        storage.activate(self.state,str(self.new))
        self.assertEqual(dst.read_bytes(),b'new')
        self.assertEqual((self.old/'renders/旧项目.mp4').read_bytes(),b'original')
        nextlib=self.state.parent/'next'
        nextlib.mkdir()
        (nextlib/storage.MARKER).write_text(storage.SIGNATURE)
        storage.activate(self.state,str(nextlib))
        self.assertEqual((nextlib/self.old.name/'renders/旧项目.mp4').read_bytes(),b'new')
        self.assertEqual(dst.read_bytes(),b'new')
    def test_conflicting_existing_project_wins(self):
        target=self.new/self.old.name
        target.mkdir()
        (target/'note').write_text('keep')
        storage.activate(self.state,str(self.new))
        self.assertEqual([p.name for p in target.iterdir()],['note'])
        self.assertTrue((self.old/'renders/旧项目.mp4').is_file())
    def test_refuses_linked_source_and_unmarked_or_missing_destination(self):
        other=self.state.parent/'unrelated'
        other.mkdir()
        with self.assertRaises(ValueError):storage.activate(self.state,str(other))
        with self.assertRaises(OSError):storage.activate(self.state,str(other/'missing'))
        (self.old/'link').symlink_to(other)
        with self.assertRaises(ValueError):storage.activate(self.state,str(self.new))
        self.assertFalse((self.new/self.old.name).exists())
        self.assertFalse((self.state/'film-library.json').exists())
    def test_unconfigured_uses_old_location(self):
        self.assertEqual(storage.activate(self.state,None),self.old.parent)
if __name__=='__main__':unittest.main()
