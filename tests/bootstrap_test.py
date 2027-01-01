"""Clone-to-run contract: offline only; no desktop, network or user profiles."""
from pathlib import Path
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / 'tools/bootstrap'
sys.path.insert(0, str(HERE))
import bootstrap as boot
import download


class Installer(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / 'project with spaces'
        self.root.mkdir()
        self.build = self.root / 'build'
        paths = dict(BUILD=self.build, STATE=self.build / '.clone.json',
                     INDEX=self.root / 'archives.json', DESKTOP=self.root / 'desktop',
                     CACHE=self.root / 'cache')
        for d in (paths['CACHE'], paths['DESKTOP']):
            d.mkdir()
        changes = patch.multiple(boot, **paths)
        changes.start()
        self.addCleanup(changes.stop)

    def test_release_pins_and_registry_integrity(self):
        self.assertEqual(set(boot.MANIFEST['desktop']),
                         {'win32-x64', 'linux-x64', 'darwin-x64', 'darwin-arm64'})
        tools = ''.join((ROOT / t).read_text(encoding='utf8')
                        for t in ('tools/electron.ps1', 'tools/build-unix.py'))
        for sha in boot.MANIFEST['desktop'].values():
            self.assertIn(sha, tools)
        for url, sha in boot.MANIFEST['downloads'].values():
            self.assertTrue(url.startswith('https://'))
            self.assertRegex(sha, '^[0-9a-f]{64}$')
        for folder in ('deps', 'hyper'):
            packages = json.loads((HERE / folder / 'package-lock.json').read_text())['packages']
            self.assertEqual(packages['']['dependencies'],
                             json.loads((HERE / folder / 'package.json').read_text())['dependencies'])
            for key, package in packages.items():
                if key:
                    self.assertTrue(package['resolved'].startswith('https://registry.npmjs.org/'))
                    self.assertTrue(package['integrity'].startswith('sha512-'))
        for line in (HERE / 'requirements.txt').read_text().splitlines():
            if not line.startswith('#'):
                self.assertRegex(line, r'^\S+==\S+ --hash=sha256:[a-f0-9]{64}$')

    def test_reuse_resume_and_reject_wrong_content(self):
        dest = self.root / 'file'
        partial = self.root / 'file.part'
        digest = hashlib.sha256(b'good').hexdigest()
        url = 'https://example.invalid/file'
        with patch.object(subprocess, 'run', side_effect=lambda *a, **kw: partial.write_bytes(b'bad')):
            with self.assertRaisesRegex(ValueError, 'SHA-256'):
                download.fetch(dest, url, digest)
        self.assertFalse(dest.exists())
        partial.write_bytes(b'go')

        def finish(args, **kwargs):
            self.assertIn('-C', args)
            partial.write_bytes(b'good')
            return subprocess.CompletedProcess(args, 0, b'206')

        with patch.object(subprocess, 'run', side_effect=finish) as run:
            self.assertEqual(download.fetch(dest, url, digest).read_bytes(), b'good')
            self.assertEqual(download.fetch(dest, url, digest), dest)
            run.assert_called_once()

    def test_interrupted_resume_preserves_progress_and_previous_file(self):
        dest, part = self.root / 'payload', self.root / 'payload.part'
        url = 'https://example.invalid/payload'
        expected = hashlib.sha256(b'complete').hexdigest()
        dest.write_bytes(b'old')
        for status, http in [(56, b'206'), (28, b'000'), (22, b'503')]:
            with self.subTest(status=status):
                part.write_bytes(b'com')

                def interrupt(args, **kwargs):
                    self.assertIn('-C', args)
                    if status == 56:
                        part.write_bytes(b'comple')
                    return subprocess.CompletedProcess(args, status, http)

                with patch.object(subprocess, 'run', side_effect=interrupt) as run:
                    with self.assertRaises(subprocess.CalledProcessError) as raised:
                        download.fetch(dest, url, expected)
                    self.assertEqual(raised.exception.returncode, status)
                    run.assert_called_once()
                self.assertEqual(part.read_bytes(), b'comple' if status == 56 else b'com')
                self.assertEqual(dest.read_bytes(), b'old')

    def test_rejected_range_or_wrong_hash_retries_once_from_zero(self):
        dest, part = self.root / 'file', self.root / 'file.part'
        url = 'https://example.invalid/file'
        expected = hashlib.sha256(b'good').hexdigest()
        for status, http in [(33, b'200'), (36, b'000'), (22, b'416'), (0, b'206')]:
            with self.subTest(status=status):
                dest.write_bytes(b'old')
                part.write_bytes(b'bad')

                def retry(args, **kwargs):
                    if '-C' in args:
                        return subprocess.CompletedProcess(args, status, http)
                    self.assertFalse(part.exists())
                    self.assertEqual(dest.read_bytes(), b'old')
                    part.write_bytes(b'good')
                    return subprocess.CompletedProcess(args, 0)

                with patch.object(subprocess, 'run', side_effect=retry) as run:
                    self.assertEqual(download.fetch(dest, url, expected).read_bytes(), b'good')
                    self.assertEqual(run.call_count, 2)
                self.assertFalse(part.exists())

    def test_complete_partial_publishes_without_network_or_second_hash(self):
        dest, part = self.root / 'file', self.root / 'file.part'
        part.write_bytes(b'good')
        expected = hashlib.sha256(b'good').hexdigest()
        with patch.object(subprocess, 'run') as run, patch.object(download, 'digest', wraps=download.digest) as digest:
            download.fetch(dest, 'https://example.invalid/file', expected)
            run.assert_not_called()
            digest.assert_called_once_with(part)
        self.assertEqual(dest.read_bytes(), b'good')

    def test_python_aliases_follow_the_relocated_interpreter(self):
        if sys.platform == 'win32':
            # Symlinks are created inside WSL, not on the Windows checkout.
            self.assertIn('--symlinks', (HERE / 'runtime.py').read_text(encoding='utf8'))
            return
        executable = self.root / 'cpython'
        executable.touch()
        python = self.root / 'python'
        (self.root / 'python3.11').symlink_to(executable)
        (self.root / 'python3').symlink_to('python3.11')
        python.symlink_to('python3.11')
        boot.runtime.link_python(python)
        self.assertEqual(python.resolve(strict=True), executable)
        moved = self.root / 'relocated'
        executable.rename(moved)
        python.unlink()
        python.symlink_to(moved)
        for name in ('python3', 'python3.11'):
            self.assertEqual((self.root / name).resolve(strict=True), moved)

    def test_does_not_claim_existing_build_or_settings(self):
        self.build.mkdir()
        keep = self.build / 'private'
        keep.write_bytes(b'keep')
        with self.assertRaises(ValueError):
            boot.existing()
        self.assertEqual(keep.read_bytes(), b'keep')
        with self.assertRaises(ValueError):
            boot.provision({}, 'runtime', 'plugins', True)
        self.assertFalse(boot.INDEX.exists())

    @patch.object(boot.shutil, 'disk_usage')
    def test_does_not_download_runtime_with_insufficient_space(self, usage):
        usage.return_value.free = 1024
        with patch.object(boot.runtime, 'build') as build, self.assertRaisesRegex(ValueError, '空间不足'):
            boot.provision({}, 'runtime', 'plugins', False)
        build.assert_not_called()

    @patch.object(boot.shutil, 'disk_usage')
    def test_restart_and_plugin_edit_skip_runtime_install(self, usage):
        # Tests use tiny fake payloads, including on small CI tmpfs mounts.
        usage.return_value.free = 20 * 2**30
        def assemble(work, cache, manifest):
            (work / 'frontend').mkdir()
            (work / 'frontend/index.html').write_bytes(b'ui')
            for name in boot.BUNDLES[:-1]:
                (work / (name + '.tgz')).write_bytes(b'archive')
            return work

        def prepare(*args, **kwargs):
            (self.build / 'plugins.tgz').write_bytes(b'fresh')
            hashes = {n: download.digest(self.build / (n + '.tgz')) for n in boot.BUNDLES}
            boot.INDEX.write_text(json.dumps(hashes))

        with patch.object(boot.runtime, 'build', side_effect=assemble) as build, \
                patch.object(boot.runtime, 'run', side_effect=prepare) as repack:
            for plugin in ('p1', 'p1', 'p2'):
                boot.provision(boot.existing(), 'r1', plugin, False)
            boot.provision(boot.existing(), 'r1', 'p2', True)
            self.assertEqual(build.call_count, 1)
            self.assertEqual(repack.call_count, 2)
            (self.build / 'engine.tgz').write_bytes(b'tampered')
            with self.assertRaises(ValueError):
                boot.provision(boot.existing(), 'r1', 'p2', True)
            with self.assertRaises(ValueError):
                boot.provision(boot.existing(), 'r1', 'p3', False)
            self.assertEqual(repack.call_count, 2)

    def test_launchers_syntax_and_help(self):
        if sys.platform == 'win32':
            subprocess.run(['cmd', '/d', '/c', 'start.cmd', '--help'], cwd=ROOT, check=True)
            return
        for name in ('start.sh', 'tools/bootstrap/linux.sh', 'tools/bootstrap/macos.sh', 'tools/runtime.sh'):
            subprocess.run(['bash', '-n', ROOT / name], check=True)
        subprocess.run(['bash', ROOT / 'start.sh', '--help'], check=True)
        self.assertEqual(subprocess.call(['bash', ROOT / 'start.sh', '--invalid']), 2)


if __name__ == '__main__':
    unittest.main()
