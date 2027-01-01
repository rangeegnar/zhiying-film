"""No paid services, user projects, system privileges or preinstalled runtimes."""
import http.client
import http.server
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import call, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'host'))
import film_archive
import gateway
import native
import native_render
from native_lock import exclusive


class NativeDesktop(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state = Path(tmp.name).resolve()
        self.token = secrets.token_urlsafe(32)

    def track(self, server):
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.assertEqual(server.server_address[0], '127.0.0.1')
        return server.server_address[1]

    def test_worker_exit_preserves_startup_error_with_desktop_pipe_open(self):
        # The crash occurs at interpreter shutdown, not inside supervise().
        probe = """
import sys, time
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, sys.argv[1])
import native

def failed_worker():
    time.sleep(0.15)  # let the desktop watcher block on stdin
    yield from ()

child = SimpleNamespace(stdout=failed_worker(), poll=lambda: 1)
native.supervise(child, Path('.'), SimpleNamespace(smoke=False), 12345)
"""
        with subprocess.Popen([sys.executable, '-IB', '-u', '-c', probe, str(ROOT/'host')],
                              stdin=subprocess.PIPE, stderr=subprocess.PIPE) as broker:
            # communicate() would close stdin, concealing the race.
            try:
                status = broker.wait(timeout=10)
            except subprocess.TimeoutExpired:
                broker.kill()
                raise
            error = broker.stderr.read().decode('utf8', 'replace')
        self.assertIn('Native Host closed before handshake', error)
        self.assertEqual(status, 1, error)
        self.assertNotIn('Fatal Python error', error)

    def test_only_authenticated_append_and_reuse(self):
        with self.assertRaises(ValueError):
            film_archive.serve_native(self.state, '')
        port = self.track(film_archive.serve_native(self.state, self.token))
        with socket.create_connection(('127.0.0.1', port), 5) as sock, sock.makefile('rb') as f:
            sock.sendall(b'wrong\n')
            self.assertIn('error', json.loads(f.readline()))
        self.assertFalse(list((self.state/'film-library').iterdir()))
        src = self.state/'probe.bin'
        data = b''.join((48).to_bytes(4,'big')+kind+b'x'*40 for kind in (b'ftyp', b'moov', b'mdat'))
        src.write_bytes(data)
        with patch.dict(os.environ, FILM_ARCHIVE_PORT=str(port), FILM_ARCHIVE_SECRET=self.token):
            for reused in [False, True]:
                result = film_archive.submit(src, 'film-check', 'cut')
                self.assertEqual((result['name'], result['reused']), ('cut-v1.mp4', reused))
        src.write_bytes(b'changed')
        self.assertEqual((self.state/'film-library/film-check/cut-v1.mp4').read_bytes(), data)

    def test_loopback_gateway_never_forwards_test_requests(self):
        with self.assertRaises(ValueError):
            gateway.serve_native(self.state, '', True)
        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), gateway.API)
        server.token = self.token
        port = self.track(gateway.start(server, True))
        with patch.object(gateway, 'loadkey', side_effect=AssertionError('Read user key')) as read:
            for header, status in [('',403), ('Bearer other',403), ('Bearer '+self.token,503)]:
                c = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
                try:
                    c.request('GET', '/v1/models', headers={'Authorization':header})
                    self.assertEqual(c.getresponse().status, status)
                finally:
                    c.close()
            read.assert_not_called()

    def test_one_writer_even_after_failure(self):
        lock = self.state/'host.lock'
        with exclusive(lock):
            with self.assertRaises(OSError), exclusive(lock):
                self.fail('Second writer')
        with exclusive(lock):
            pass

    def test_render_bridge_filters_paths_and_never_forwards_commands(self):
        for name in ('../a.jpg','C:\\p.png','/index.html','node_modules/a.svg','dir//a.mp3',
                     'NUL.html','CON.txt.jpg','a.exe','x.js','package.json','.env','c:stream.png'):
            self.assertFalse(native_render.safe_name(name), name)
        for name in ('index.html','gsap.min.js','音轨/a-b.mp3','media/1 slide.png'):
            self.assertTrue(native_render.safe_name(name), name)
        for action, value in [('exec',''),('snapshot','1,-1'),('snapshot','0 --other'),('snapshot',','.join(['0']*25))]:
            with self.assertRaises(ValueError):
                native_render.options(action, value)
        self.assertEqual(native_render.options('render','ignored')[-1], '../output/movie.mp4')

    def test_render_roundtrip_uses_staged_input_without_credentials(self):
        folder=self.state/'composition'
        folder.mkdir()
        (folder/'index.html').write_bytes(b'<html></html>')
        server=film_archive.serve_native(self.state,self.token)
        port=self.track(server)
        files={k:self.state/k for k in ['node','hyperframes','ffmpeg','ffprobe','chrome']}
        server.renderer=native_render.Renderer(files)
        def snapshot(command, **kw):
            self.assertEqual(command[:4],[files['node'],files['hyperframes'],'snapshot','.'])
            self.assertNotEqual(kw['cwd'],folder)
            self.assertEqual((kw['cwd']/'index.html').read_bytes(),b'<html></html>')
            self.assertFalse({'CHATECNU_API_KEY','FILM_ARCHIVE_SECRET','OPENAI_API_KEY','NODE_OPTIONS'} & kw['env'].keys())
            self.assertEqual(kw['env']['HYPERFRAMES_CHROME_SANDBOX'],'1')
            (kw['cwd'].parent/'output/frame-00-at-0s.png').write_bytes(b'fixture')
            return SimpleNamespace(returncode=0,stdout=b'OK',stderr=b'')
        cmd=['hyperframes','snapshot','.','--at','0','--no-end','-o',self.state]
        with patch.dict(os.environ,FILM_ARCHIVE_PORT=str(port),FILM_ARCHIVE_SECRET=self.token,
                        CHATECNU_API_KEY='not-a-key'), patch.object(native_render.subprocess,'run',side_effect=snapshot) as run:
            self.assertEqual(native_render.request(cmd,folder,8),('OK',''))
            self.assertEqual((self.state/'frame-00-at-0s.png').read_bytes(),b'fixture')
            (folder/'gsap.min.js').write_bytes(b'not a vendor build')
            with self.assertRaises((ValueError,OSError)):
                native_render.request(cmd,folder,8)
            run.assert_called_once()

    def test_validation_bridge_keeps_both_streams_without_leaking_stage(self):
        folder=self.state/'composition'
        folder.mkdir()
        (folder/'index.html').write_bytes(b'<html></html>')
        server=film_archive.serve_native(self.state,self.token)
        port=self.track(server)
        server.renderer=native_render.Renderer({k:self.state/k for k in
            ['node','hyperframes','ffmpeg','ffprobe','chrome']})
        def fail(command, **kw):
            self.assertEqual(command[2:],['validate','.'])
            out=f"first finding {kw['cwd']}\n"+'🔎'*2300+'\nlast finding'
            return SimpleNamespace(returncode=1, stdout=out.encode(),stderr=b'x'*2000+b'runtime failure')
        with patch.dict(os.environ,FILM_ARCHIVE_PORT=str(port),FILM_ARCHIVE_SECRET=self.token), \
                patch.object(native_render.subprocess,'run',side_effect=fail), \
                self.assertRaises(ValueError) as exc:
            native_render.request(['hyperframes','validate','.'],folder,8)
        message=str(exc.exception)
        self.assertLessEqual(len(message),1000)
        self.assertNotIn('film-browser-',message)
        for part in ('validate','first finding','[stage]','last finding','runtime failure'):
            self.assertIn(part,message)

    def test_posix_render_timeout_never_accepts_late_success(self):
        cmd = ['fixture', 'render']
        expired = subprocess.TimeoutExpired(cmd, 600)
        for second in [(b'done', b''), subprocess.TimeoutExpired(cmd, 1.5)]:
            with self.subTest(cooperative=isinstance(second,tuple)), \
                    patch.object(subprocess, 'Popen') as start:
                child = start.return_value.__enter__.return_value
                child.communicate.side_effect = [expired,second]
                child.returncode = 0
                with self.assertRaises(subprocess.TimeoutExpired) as failure:
                    native_render.run_posix_render(cmd, timeout=600)
                self.assertIs(failure.exception, expired)
                self.assertEqual(child.mock_calls, [
                    call.communicate(timeout=600), call.terminate(), call.communicate(timeout=1.5),
                    *([] if isinstance(second,tuple) else [call.kill()])])
                start.assert_called_once_with(cmd)

    def test_native_render_timeout_sends_only_failure(self):
        from io import BytesIO
        files={k:self.state/k for k in ['node','hyperframes','ffmpeg','ffprobe','chrome']}
        line=native_render.line
        reader=BytesIO(line({'action':'render'})+line(['index.html',1])+b'x'+line(None))
        writer=BytesIO()
        expired=subprocess.TimeoutExpired('fixture',600)
        with patch.object(native_render,'run_posix_render',side_effect=expired) as graceful, \
                patch.object(subprocess,'run',side_effect=expired) as regular:
            native_render.Renderer(files)(reader,writer)
        used,other=(graceful,regular) if os.name=='posix' else (regular,graceful)
        self.assertEqual(used.call_args.kwargs['timeout'],600)
        other.assert_not_called()
        self.assertEqual(writer.getvalue(),line({'error':'HyperFrames timed out'}))

    def test_native_profile_survives_plugin_restage(self):
        base = self.state/'runtime with spaces'
        opts = SimpleNamespace(without_theme=False, without_intro=False)
        profile = native.prepare(self.state, base, opts)
        raw = profile.read_text(encoding='utf8')
        self.assertIn((self.state/'local-plugins/film').as_posix(), raw)
        self.assertNotIn('/home/film/.dsh/local-plugins', raw)
        js = (self.state/'local-plugins/dsh-openmontage/index.js').read_text(encoding='utf8')
        self.assertIn((base/'dsh/node_modules').as_uri(), js)
        self.assertNotIn('/opt/run/node_modules/', js)
        desktop = self.state/'desktop.yml'
        self.assertIn('ecnu-intro', desktop.read_text())
        workspace = self.state/'home/.dsh/storages/workspace.json'
        initial = workspace.read_bytes()
        profile.write_text('custom: preserved\n', encoding='utf8')
        opts.without_theme = opts.without_intro = True
        native.prepare(self.state, base, opts)
        self.assertEqual(profile.read_text(encoding='utf8'), 'custom: preserved\n')
        self.assertEqual(workspace.read_bytes(), initial)
        self.assertNotIn('ecnu-', desktop.read_text())

    def test_portable_python_checksums_match_the_shell(self):
        directory = ROOT/'tools/native'
        pins = json.loads((directory/'manifest.json').read_bytes())
        shell = (directory/'posix.sh').read_text(encoding='utf8')
        pins['linux-x64'] = {k:v for k,v in json.loads((ROOT/'tools/bootstrap/manifest.json').read_bytes())['downloads'].items()
                             if k in pins['win32-x64']}
        self.assertEqual(set(pins), {'win32-x64','darwin-arm64','darwin-x64','linux-x64'})
        for target, files in pins.items():
            self.assertEqual(set(files), {'python.tgz','node.tgz','chrome.zip','ffprobe.tgz','ffmpeg.whl'})
            for url, digest in files.values():
                self.assertTrue(url.startswith('https://'))
                self.assertRegex(digest, r'^[a-f0-9]{64}$')
            if target != 'win32-x64':
                self.assertRegex(shell, target + r'\)[^;\n]+; sha=' + files['python.tgz'][1])


if __name__ == '__main__':
    unittest.main()
