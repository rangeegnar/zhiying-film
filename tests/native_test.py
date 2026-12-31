"""No paid services, user projects, system privileges or preinstalled runtimes."""
import http.client
import http.server
import json
import os
from pathlib import Path
import secrets
import socket
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'host'))
import film_archive
import gateway
import native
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
