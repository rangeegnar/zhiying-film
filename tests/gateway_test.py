import sys
import tempfile
import unittest
import http.client
import json
import socket
from unittest.mock import patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "host"))
import gateway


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
