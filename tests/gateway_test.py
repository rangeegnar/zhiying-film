import sys
import tempfile
import unittest
import http.client
import io
import json
import socket
from unittest.mock import patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "host"))
import gateway


class TransportTest(unittest.TestCase):
    def test_rejections_preserve_only_known_categories(self):
        fallback = 'Cloud service rejected request'
        def reason(body, status=400):
            with gateway.urllib.error.HTTPError('https://chat.ecnu.edu.cn', status,
                    'private', {}, io.BytesIO(body)) as error:
                return gateway.rejection_reason(error)
        data = b'{"error":{"code":"context_length_exceeded","message":"private"}}'
        self.assertEqual(reason(data), fallback+' (context_length_exceeded)')
        self.assertEqual(reason(data,429),fallback)
        for body in (b'{"error":{"code":"private"}}',b'<html>private',b'null',
                     data.replace(b'private',b'x'*9000), b'{"error":{"code":[]}}'):
            self.assertEqual(reason(body),fallback)

    def request(self, origin='https://chat.ecnu.edu.cn'):
        return gateway.urllib.request.Request(origin+'/open/api/v1/models')

    def test_direct_default_ignores_environment_proxy(self):
        with patch.dict(gateway.os.environ, {'HTTPS_PROXY':'http://other.invalid'}, clear=True), patch.object(gateway.urllib.request.OpenerDirector,'open'):
            request=self.request()
            gateway.open_ecnu(request,8)
            self.assertEqual(request.host,'chat.ecnu.edu.cn')
            self.assertIsNone(request._tunnel_host)

    def test_cloud_connect_preserves_origin_and_denies_redirects(self):
        env={'FILM_ECNU_TRANSPORT':'codex-cloud','HTTPS_PROXY':'http://proxy:8080','NO_PROXY':'*'}
        with patch.dict(gateway.os.environ,env,clear=True), patch.object(gateway.urllib.request.OpenerDirector,'open'):
            request=self.request()
            gateway.open_ecnu(request,8)
            self.assertEqual(request.type,'https')
            self.assertEqual(request.host,'proxy:8080')
            self.assertEqual(request._tunnel_host,'chat.ecnu.edu.cn')
            self.assertEqual(request.get_header('Host'),'chat.ecnu.edu.cn')
            self.assertIsNone(gateway.NoForward().redirect_request(request,None,302,'',{},'https://other.invalid/'))

    def test_fail_closed(self):
        with patch.dict(gateway.os.environ,{'FILM_ECNU_TRANSPORT':'codex-cloud'},clear=True), patch.object(gateway.urllib.request.OpenerDirector,'open') as send:
            for proxy in ('','http://proxy:8080.invalid','http://other.invalid'):
                gateway.os.environ['HTTPS_PROXY']=proxy
                with self.assertRaises(ValueError): gateway.open_ecnu(self.request(),8)
            gateway.os.environ['HTTPS_PROXY']='http://proxy:8080'
            for origin in ('http://chat.ecnu.edu.cn','https://chat.ecnu.edu.cn.invalid','https://other.invalid'):
                with self.assertRaises(ValueError): gateway.open_ecnu(self.request(origin),8)
            send.assert_not_called()


class SettingsTest(unittest.TestCase):
    def test_same_running_gateway_picks_up_additions_and_deletions(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "home/.dsh/profiles/web/cordis.patch.yml"
            path.parent.mkdir(parents=True)
            (root / "gate").mkdir()
            sock = root / "gate/ecnu.sock"
            server = gateway.serve(sock, True)
            def post(route, model):
                client = http.client.HTTPConnection("localhost", timeout=2)
                try:
                    client.sock = socket.socket(socket.AF_UNIX)
                    client.sock.connect(str(sock))
                    client.request("POST", "/v1/" + route, json.dumps({"model":model}))
                    response = client.getresponse()
                    response.read()
                    return response.status
                finally:
                    client.close()
            try:
                with patch.object(gateway, "loadkey", side_effect=AssertionError("No credentials in tests")):
                    self.assertEqual(post("chat/completions","test-llm"), 403)
                    path.write_text("""- id: llm-pi-ai
  config:
    providers:
      chatecnu:
        baseURL: http://127.0.0.1:18783/v1
        models: [{id: test-llm}, {id: test-tts}]
""")
                    # Test mode stops admitted requests before any network I/O.
                    self.assertEqual(post("chat/completions","test-llm"), 503)
                    self.assertEqual(post("audio/speech","test-tts"), 503)
                    self.assertEqual(post("chat/completions","test-tts"), 403)
                    path.write_text("[]")
                    self.assertEqual(post("audio/speech","test-tts"), 403)
                    self.assertEqual(post("chat/completions","test-llm"), 403)
            finally:
                server.shutdown()
                server.server_close()

    def test_saved_id_required_for_this_gateway_and_route(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "cordis.patch.yml"
            path.write_text("""- id: llm-pi-ai
  config:
    providers:
      chatecnu:
        baseURL: http://127.0.0.1:18783/v1
        models: [{id: example-text}, {id: example-tts}]
      other:
        models: [{id: private-model}]
- id: film-command-v13
  config:
    speechModels:
      - {provider: chatecnu, model: narrator}
      - {provider: other, model: external-tts}
""")
            def can(route, model):
                return gateway.allowed(path, "/v1/" + route, model)
            self.assertTrue(can("chat/completions", "example-text"))
            self.assertFalse(can("chat/completions", "private-model"))
            self.assertFalse(can("chat/completions", "ecnu-plus"))
            self.assertTrue(can("audio/speech", "example-tts"))
            self.assertFalse(can("audio/speech", "example-text"))
            self.assertTrue(can("audio/speech", "narrator"))
            self.assertFalse(can("audio/speech", "external-tts"))
            self.assertFalse(can("chat/completions", "example-tts"))
            path.write_text("[]")
            self.assertFalse(can("chat/completions", "example-text"))
            self.assertFalse(can("audio/speech", "narrator"))
            path.write_text("[broken")
            self.assertFalse(can("chat/completions", "ecnu-plus"))


if __name__ == "__main__":
    unittest.main()
