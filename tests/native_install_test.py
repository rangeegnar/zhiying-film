"""Exercise the native installer with temporary caches, never a real download."""
import importlib.util
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('native_install', ROOT/'tools/native/bootstrap.py')
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)


class NativeInstall(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name).resolve() / 'Film test'
        self.root.mkdir()
        changes = patch.multiple(installer, CACHE=self.root, DESKTOP=self.root/'desktop')
        changes.start()
        self.addCleanup(changes.stop)

    def test_desktop_and_payload_overlap_before_build(self):
        fetching, desktop = threading.Event(), threading.Event()

        def shell(target, doctor):
            self.assertFalse(doctor)
            desktop.set()
            self.assertTrue(fetching.wait(5))
            return self.root/'electron'

        def download(path, url, sha):
            fetching.set()
            self.assertTrue(desktop.wait(5))
            return path

        with patch.object(installer, 'desktop_executable', shell), patch.object(installer, 'fetch', download):
            exe, files = installer.installation_files('linux-x64')
        self.assertEqual(exe, self.root/'electron')
        self.assertEqual(set(files), {'source.tar.gz','npm.tgz','node.tgz','chrome.zip','ffmpeg.whl','ffprobe.tgz'})

    def test_failed_install_does_not_activate_and_warm_start_is_read_only(self):
        target = 'win32-x64'
        stamp = self.root / (target+'.json')
        stamp.write_bytes(b'previous')
        exe = self.root/'electron.exe'

        def build(_, base, files):
            (base/'node.exe').write_bytes(b'node')
            return {'node':'node.exe'}

        with patch.object(installer, 'installation_files', return_value=(exe, {})) as acquire, \
                patch.object(installer, 'build', side_effect=RuntimeError('package failure')) as install, \
                patch.object(installer, 'desktop_executable', return_value=exe):
            with self.assertRaisesRegex(RuntimeError, 'package failure'):
                installer.provision(target, False)
            self.assertEqual(stamp.read_bytes(), b'previous')
            install.side_effect = build
            self.assertEqual(installer.provision(target, False), exe)
            acquire.reset_mock()
            with patch.object(Path, 'replace', side_effect=AssertionError('unexpected write')):
                self.assertEqual(installer.provision(target, False), exe)
                self.assertEqual(installer.provision(target, True), exe)
            acquire.assert_not_called()
            next(self.root.glob('win32-x64-*/node.exe')).write_bytes(b'changed')
            with self.assertRaisesRegex(RuntimeError, 'modified native component'):
                installer.provision(target, True)

    def test_mac_warm_start_uses_verified_install_marker_not_network(self):
        target = 'darwin-arm64'
        folder = installer.DESKTOP/target
        installer.DESKTOP.mkdir()

        def ditto(*args):
            exe = args[-1]/'Electron.app/Contents/MacOS/Electron'
            exe.parent.mkdir(parents=True)
            exe.touch()

        with patch.object(installer, 'MAC', True), patch.object(installer, 'desktop') as fetch, \
                patch.object(installer, 'run', side_effect=ditto) as unpack:
            exe = installer.desktop_executable(target, False)
            self.assertTrue(exe.is_file())
            self.assertEqual(installer.desktop_executable(target, False), exe)
            self.assertEqual(fetch.call_count, 1)
            unpack.assert_called_once()
            installer.desktop_executable(target, True)
            self.assertEqual(fetch.call_count, 2)
            self.assertTrue(fetch.call_args.args[-1])
            (folder/'.sha256').write_text('wrong')
            with self.assertRaisesRegex(ValueError, 'version mismatch'):
                installer.desktop_executable(target, False)
