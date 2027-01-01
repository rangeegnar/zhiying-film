"""Clone-to-run contract: offline only; no desktop, network or user profiles."""
from pathlib import Path
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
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
        def finish(args):
            self.assertIn('-C', args)
            partial.write_bytes(b'good')
            return 0
        with patch.object(subprocess, 'call', side_effect=finish), patch.object(subprocess, 'run') as run:
            self.assertEqual(download.fetch(dest, url, digest).read_bytes(), b'good')
            self.assertEqual(download.fetch(dest, url, digest), dest)
            run.assert_not_called()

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
        for name in ('start.sh', 'tools/bootstrap/linux.sh', 'tools/bootstrap/macos.sh', 'tools/runtime.sh',
                     'tools/native/posix.sh', 'tools/native/Install.command'):
            subprocess.run(['bash', '-n', ROOT / name], check=True)
        subprocess.run(['bash', ROOT / 'start.sh', '--help'], check=True)
        self.assertEqual(subprocess.call(['bash', ROOT / 'start.sh', '--invalid']), 2)

    def linux_installer(self):
        script = self.root/'install.sh'
        template = (ROOT/'tools/native/Install.command').read_text()
        script.write_text(template.replace('BUILD_ID', 'test'))
        with zipfile.ZipFile(self.root/'film.zip','w') as payload:
            payload.writestr('start.sh', '''echo "$*" >> "$HOME/launches"
if [[ -f "$HOME/offline" ]]; then exit 63; fi
if [[ $2 == --doctor && -f "$HOME/broken" ]]; then exit 64; fi
''')
        # No system unzip on PATH, even if installed on the CI machine.
        commands = self.root/'commands'
        commands.mkdir()
        for tool in ('dirname','uname','mkdir','chmod','cat','mktemp','mv','rm','rmdir','cmp','dd','ln'):
            (commands/tool).symlink_to(shutil.which(tool))
        env = dict(HOME=str(self.root), PATH=str(commands))
        def install(entry=script, *, launch=False):
            args = [] if launch else ['--setup']
            return subprocess.run(['/bin/bash', entry, *args], env=env, capture_output=True, text=True, timeout=10)

        self.target = self.root/'.local/share/zhiying-film/native-test'
        self.menu = self.root/'.local/share/applications/zhiying-film-test.desktop'
        return install

    @unittest.skipUnless(sys.platform == 'linux', 'Linux online installer')
    def test_linux_installer_retries_without_unzip_or_real_setup(self):
        install = self.linux_installer()
        first = install()
        self.assertEqual(first.returncode, 1)
        self.assertIn('Install unzip', first.stderr)
        self.assertFalse((self.root/'.local').exists())
        (self.root/'commands/python3').symlink_to(sys.executable)
        retry = install()
        self.assertEqual(retry.returncode, 0, retry.stderr)
        self.assertEqual((self.root/'launches').read_text().splitlines(), ['--native --setup','--native --doctor'])
        self.assertIn('/native-test/start"', self.menu.read_text())

    @unittest.skipUnless(sys.platform == 'linux', 'Linux online installer')
    def test_truncated_or_incomplete_zip_does_not_reserve_final_destination(self):
        install = self.linux_installer()
        (self.root/'commands/python3').symlink_to(sys.executable)
        archive = self.root/'film.zip'
        payload = archive.read_bytes()
        archive.write_bytes(payload[:30])
        for failure in ('truncated','missing launcher'):
            if failure == 'missing launcher':
                with zipfile.ZipFile(archive, 'w') as z:
                    z.writestr('notes.txt', 'not a release')
            self.assertNotEqual(install().returncode, 0)
            self.assertFalse(self.target.exists())
            self.assertFalse(self.menu.exists())
            self.assertEqual(list(self.target.parent.iterdir()), [])
        archive.write_bytes(payload)
        self.assertEqual(install().returncode, 0)
        self.assertTrue(self.menu.is_file())

    @unittest.skipUnless(sys.platform == 'linux', 'Linux online installer')
    def test_recovery_finishes_diagnostics_and_menu_in_place(self):
        install = self.linux_installer()
        (self.root/'commands/python3').symlink_to(sys.executable)
        offline, broken = self.root/'offline', self.root/'broken'
        offline.touch()
        self.assertEqual(install().returncode, 63)
        self.assertFalse(self.menu.exists())
        self.assertIn('--setup', install().stderr)
        launch = self.target/'start'
        cache = self.target/'film/cache'
        cache.mkdir()
        identity = cache.stat().st_ino
        offline.unlink()
        broken.touch()
        self.assertEqual(install(launch).returncode, 64)
        self.assertFalse(self.menu.exists())
        broken.unlink()
        self.assertEqual(install(launch).returncode, 0)
        self.assertEqual(cache.stat().st_ino, identity)
        self.assertIn('/native-test/start"', self.menu.read_text())
        self.assertEqual((self.root/'launches').read_text().splitlines(), [
            '--native --setup','--native --setup','--native --doctor','--native --setup','--native --doctor'])
        self.assertFalse((self.target/'film/.install-pending').exists())
        self.assertNotEqual(install().returncode, 0)
        self.assertTrue(self.menu.is_file())

    @unittest.skipUnless(sys.platform == 'linux', 'Linux online installer')
    def test_matching_menu_reused_after_reinstall_and_interrupted_finalization(self):
        install = self.linux_installer()
        (self.root/'commands/python3').symlink_to(sys.executable)
        launcher = self.target/'start'
        self.menu.parent.mkdir(parents=True)
        self.menu.write_text('[Desktop Entry]\nType=Application\nName=DeepSeek Harness (Film)\n'
                             f'Exec="{launcher}"\nTerminal=false\n')
        before = self.menu.stat()
        pending = self.target/'film/.install-pending'
        first = install()
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(first.stderr, '')
        self.assertFalse(pending.exists())
        pending.mkdir()  # stopped between publishing the menu and clearing the marker
        resumed = install(launcher, launch=True)
        self.assertEqual(resumed.returncode, 0, resumed.stderr)
        self.assertEqual(resumed.stderr, '')
        self.assertFalse(pending.exists())
        self.assertEqual(self.menu.stat().st_ino, before.st_ino)
        self.assertEqual(self.menu.stat().st_mtime_ns, before.st_mtime_ns)
        self.assertEqual((self.root/'launches').read_text().splitlines()[-1], '--native')

    @unittest.skipUnless(sys.platform == 'linux', 'Linux online installer')
    def test_custom_and_linked_menu_cannot_block_or_redirect_direct_launch(self):
        install = self.linux_installer()
        (self.root/'commands/python3').symlink_to(sys.executable)
        self.menu.parent.mkdir(parents=True)
        self.menu.write_text('[Desktop Entry]\nExec=not-the-launcher\n')
        original = self.menu.read_bytes()
        first = install()
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertIn('Start directly', first.stderr)
        self.assertEqual(self.menu.read_bytes(), original)
        launcher = self.target/'start'
        self.assertEqual(install(launcher, launch=True).returncode, 0)

        # The link target is an exact match: following it would wrongly treat it as ours.
        self.menu.unlink()
        other = self.root/'other.desktop'
        other.write_text('[Desktop Entry]\nType=Application\nName=DeepSeek Harness (Film)\n'
                         f'Exec="{launcher}"\nTerminal=false\n')
        before = other.read_bytes()
        self.menu.symlink_to(other)
        pending = self.target/'film/.install-pending'
        pending.mkdir()
        resumed = install(launcher, launch=True)
        self.assertEqual(resumed.returncode, 0, resumed.stderr)
        self.assertIn('Start directly', resumed.stderr)
        self.assertFalse(pending.exists())
        self.assertTrue(self.menu.is_symlink())
        self.assertEqual(other.read_bytes(), before)
        self.assertEqual(install(launcher, launch=True).returncode, 0)
        self.assertEqual((self.root/'launches').read_text().splitlines()[-2:], ['--native','--native'])

    @unittest.skipUnless(sys.platform == 'linux', 'Linux online installer')
    def test_existing_install_and_link_are_never_run_or_replaced(self):
        install = self.linux_installer()
        (self.root/'commands/python3').symlink_to(sys.executable)
        self.target.mkdir(parents=True)
        launch = self.target/'start'
        launch.write_text('#!/bin/bash\necho unsafe > "$HOME/launches"\n')
        launch.chmod(0o755)
        original = launch.read_bytes()
        self.assertNotEqual(install().returncode, 0)
        other = self.target.with_name('old')
        self.target.rename(other)
        self.target.symlink_to(other)
        self.assertNotEqual(install().returncode, 0)
        self.assertTrue(self.target.is_symlink())
        self.assertEqual(launch.read_bytes(), original)
        self.assertEqual(list(other.iterdir()), [other/'start'])
        self.assertFalse((self.root/'launches').exists())

    @unittest.skipIf(sys.platform == 'win32', 'POSIX launcher contract')
    def test_posix_mode_selection_before_any_install(self):
        # Fake only uname and the final launchers. The actual dispatcher runs
        # in a path with spaces, with neither a display nor the real HOME.
        script = self.root/'start.sh'
        script.write_bytes((ROOT/'start.sh').read_bytes())
        uname = self.root/'uname'
        uname.write_text('#!/bin/bash\nif [[ $1 == -s ]]; then echo "$OS"; else echo "$CPU"; fi\n')
        uname.chmod(0o755)
        for name in ('native/posix', 'bootstrap/linux', 'bootstrap/macos'):
            end = self.root/'tools'/(name+'.sh')
            end.parent.mkdir(parents=True, exist_ok=True)
            end.write_text('echo "$0 $*"\n')

        def run(*args, osname='Linux', cpu='x86_64', status=0):
            env = dict(HOME=str(self.root), PATH=str(self.root)+os.pathsep+os.environ['PATH'], OS=osname, CPU=cpu)
            result = subprocess.run(['bash', script, *args], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, status, result.stderr)
            return result.stdout.strip()

        native = 'tools/native/posix.sh linux-x64 --setup'
        old = 'tools/bootstrap/linux.sh linux-x64 --setup'
        self.assertEqual(run('--setup'), native)
        self.assertEqual(run('--bubblewrap','--setup'), old)
        run(status=1)  # No graphical session: fail before large downloads.
        run('--docker','--setup', status=2)
        run('--native','--unexpected', status=2)
        self.assertEqual(run('--setup',osname='Darwin',cpu='arm64'), 'tools/native/posix.sh darwin-arm64 --setup')
        self.assertEqual(run('--docker','--doctor',osname='Darwin'), 'tools/bootstrap/macos.sh darwin-x64 --doctor')
        for marker in ('film-library.txt','build/.clone.json','host/archives.json','.local/share/zhiying-film/user'):
            with self.subTest(marker=marker):
                path = self.root/marker
                path.parent.mkdir(parents=True, exist_ok=True)
                if marker.endswith('user'):
                    path.mkdir()
                else:
                    path.touch()
                try:
                    self.assertEqual(run('--setup'), old)
                    self.assertEqual(run('--native','--setup'), native)
                finally:
                    if path.is_dir():
                        path.rmdir()
                    else:
                        path.unlink()


if __name__ == '__main__':
    unittest.main()
