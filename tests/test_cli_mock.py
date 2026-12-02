"""Elica client tests against a fake cloud (standard library only).

    python3 -m unittest discover -s tests -v
"""

import io
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

DEVICE = {
    "id": "42",
    "cuid": "0210000000042",
    "type": "Hood",
    "name": "Cucina",
    "prf": "PRF0172646A",
    "dataModelIdx": 7,
    "isWifiDirect": True,
    "connected": True,
    "dataModel": {"64": 1, "96": 0, "110": 0, "128": 100},
    "filters": [{"id": 1, "type": "grease", "efficiency": 87}],
}


class FakeElica(BaseHTTPRequestHandler):
    commands = []
    empty_account = False

    def log_message(self, *args):  # silenzio
        pass

    def _json(self, code, payload):
        raw = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length)
        if self.path.endswith("/oauth/token"):
            # the "eiot-app" client must authenticate with Basic, like the app
            if self.headers.get("Authorization") != "Basic ZWlvdC1hcHA6VnF3RzFLVEI3N1VlUk91":
                self._json(401, {"errorBody": {"status": 401, "code": "invalid_client"}})
                return
            form = urllib.parse.parse_qs(body.decode())
            valid = {
                "demo@example.com": "segreta",
                "utf8@example.com": "pàss wörd&!£$%",
            }
            user = (form.get("username") or [""])[0]
            if valid.get(user) != (form.get("password") or [""])[0]:
                self._json(401, {"errorBody": {"status": 401, "code": "unauthorized"}})
                return
            self._json(
                200,
                {
                    "body": {
                        "access_token": "tok123",
                        "token_type": "bearer",
                        "refresh_token": "ref123",
                        "expires_in": 3600,
                        "mqtt_usr": "mqtt-user",
                        "mqtt_psw": "mqtt-pass",
                    }
                },
            )
            return
        if self.path.endswith("/commands"):
            assert self.headers.get("Authorization") == "Bearer tok123"
            FakeElica.commands.append(json.loads(body))
            self._json(200, {"body": {"acknowledged": True, "running": True, "status": "ok"}})
            return
        self._json(404, {"errorBody": {"status": 404}})

    def do_GET(self):  # noqa: N802
        if self.headers.get("Authorization") != "Bearer tok123":
            self._json(401, {"errorBody": {"status": 401}})
            return
        if self.path == "/eiot-api/v1/devices":
            if FakeElica.empty_account:
                self._json(200, {"body": []})
            else:
                self._json(200, {"body": [DEVICE]})
            return
        if self.path == "/eiot-api/v1/devices/42":
            self._json(200, {"body": DEVICE})
            return
        if self.path == "/eiot-api/v1/me":
            self._json(200, {"body": {"email": "demo@example.com"}})
            return
        if self.path == "/eiot-api/v1/devices/42/filters":
            self._json(200, {"body": {"filters": DEVICE["filters"]}})
            return
        if self.path == "/eiot-api/v1/devices/42/installedFilters":
            self._json(200, {"body": []})
            return
        if self.path == "/eiot-api/v1/devices/bycuid/0210000000042":
            self._json(200, {"body": DEVICE})
            return
        if self.path in ("/eiot-api/v1/presets", "/eiot-api/v1/groups", "/eiot-api/v1/localizedContent"):
            self._json(200, {"body": []})
            return
        self._json(404, {"errorBody": {"status": 404}})


class CliTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeElica)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.tmp = tempfile.mkdtemp(prefix="elica-test-")
        os.environ["ELICA_CONFIG_DIR"] = cls.tmp

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def setUp(self):
        import elica_cli

        self.cli = elica_cli
        self.cli.API_BASE = f"http://127.0.0.1:{self.port}/"
        self.cli.CONFIG_DIR = Path(self.tmp)
        self.cli.CONFIG_FILE = Path(self.tmp) / "session.json"
        if self.cli.CONFIG_FILE.exists():
            self.cli.CONFIG_FILE.unlink()

    def _run(self, argv):
        out = io.StringIO()
        old = sys.stdout
        sys.stdout = out
        try:
            code = self.cli.main(argv)
        finally:
            sys.stdout = old
        return code, out.getvalue()

    def test_login_salva_sessione(self):
        code, out = self._run(["login", "--email", "demo@example.com", "--password", "segreta"])
        self.assertEqual(code, 0, out)
        session = json.loads((Path(self.tmp) / "session.json").read_text())
        self.assertEqual(session["access_token"], "tok123")
        self.assertEqual(session["mqtt_usr"], "mqtt-user")
        self.assertEqual(len(session["app_uuid"]), 16)

    def test_password_con_caratteri_speciali(self):
        code, out = self._run(["login", "--email", "utf8@example.com", "--password", "pàss wörd&!£$%"])
        self.assertEqual(code, 0, out)
        session = json.loads((Path(self.tmp) / "session.json").read_text())
        self.assertEqual(session["access_token"], "tok123")

    def test_login_errato(self):
        err = io.StringIO()
        old_err, sys.stderr = sys.stderr, err
        try:
            code, _ = self._run(["login", "--email", "demo@example.com", "--password", "sbagliata"])
        finally:
            sys.stderr = old_err
        self.assertEqual(code, 2)

    def test_devices_e_status(self):
        self._run(["login", "--email", "demo@example.com", "--password", "segreta"])
        code, out = self._run(["devices"])
        self.assertEqual(code, 0)
        self.assertIn("Cucina", out)
        self.assertIn("PRF0172646A", out)
        code, out = self._run(["status", "Cucina"])
        self.assertEqual(code, 0)
        self.assertIn('"dataModelIdx": 7', out)

    def test_set_capability(self):
        self._run(["login", "--email", "demo@example.com", "--password", "segreta"])
        FakeElica.commands.clear()
        code, out = self._run(["set", "Cucina", "110=2", "96=80"])
        self.assertEqual(code, 0, out)
        sent = FakeElica.commands[-1]
        self.assertEqual(sent["capabilities"], {"110": 2, "96": 80})
        self.assertEqual(sent["type"], "Hood")
        self.assertEqual(sent["name"], "capabilities")
        self.assertTrue(sent["async"])

    def test_nome_attributo_in_chiaro(self):
        self._run(["login", "--email", "demo@example.com", "--password", "segreta"])
        FakeElica.commands.clear()
        code, out = self._run(["set", "Cucina", "fan_speed=3"])
        self.assertEqual(code, 0, out)
        self.assertEqual(FakeElica.commands[-1]["capabilities"], {"110": 3})

    def test_probe_account_senza_device(self):
        self._run(["login", "--email", "demo@example.com", "--password", "segreta"])
        FakeElica.empty_account = True
        try:
            code, out = self._run(["probe"])
        finally:
            FakeElica.empty_account = False
        self.assertEqual(code, 0)
        self.assertIn("no device in the cloud", out)
        self.assertNotIn("devices//filters", out)

    def test_devices_vuoto(self):
        self._run(["login", "--email", "demo@example.com", "--password", "segreta"])
        FakeElica.empty_account = True
        try:
            code, out = self._run(["devices"])
        finally:
            FakeElica.empty_account = False
        self.assertEqual(code, 0)
        self.assertIn("no device registered in the cloud", out)

    def test_probe(self):
        self._run(["login", "--email", "demo@example.com", "--password", "segreta"])
        code, out = self._run(["probe", "--device", "Cucina"])
        self.assertEqual(code, 0)
        self.assertIn("eiot-api/v1/devices/42", out)
        self.assertIn("ok GET", out)

    def test_mqtt_string_encoding(self):
        self.assertEqual(self.cli._mqtt_string("ab"), b"\x00\x02ab")
        self.assertEqual(self.cli._mqtt_remaining_length(127), b"\x7f")
        self.assertEqual(self.cli._mqtt_remaining_length(128), b"\x80\x01")
        self.assertEqual(self.cli._mqtt_remaining_length(321), b"\xc1\x02")


if __name__ == "__main__":
    unittest.main()
