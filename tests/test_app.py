import importlib
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


class LuciusSecurityAndApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._orig_cwd = os.getcwd()
        cls._tmpdir = tempfile.TemporaryDirectory()
        cls._tmp_path = Path(cls._tmpdir.name)
        os.symlink(REPO_ROOT / "static", cls._tmp_path / "static")
        os.symlink(REPO_ROOT / "templates", cls._tmp_path / "templates")
        os.chdir(cls._tmp_path)

        os.environ["LUCIUS_PIN"] = "test-web-pin-42"
        os.environ["LUCIUS_API_TOKEN"] = "test-api-token-99"
        os.environ.pop("LUCIUS_ENABLE_DOCS", None)

        if "main" in sys.modules:
            cls.main = importlib.reload(sys.modules["main"])
        else:
            import main as lucius_main

            cls.main = lucius_main

    @classmethod
    def tearDownClass(cls):
        os.chdir(cls._orig_cwd)
        cls._tmpdir.cleanup()

    def setUp(self):
        # Reset state between tests
        self.main.reset_auth_failures()
        with self.main.AUTH_LOCK:
            self.main.ACTIVE_SESSIONS.clear()
        for fname in ("commands.json", "settings.json", "history.json"):
            fpath = self._tmp_path / fname
            if fpath.exists():
                fpath.unlink()

    def _login_client(self, base_url="http://testserver", headers=None):
        client = TestClient(self.main.app, base_url=base_url)
        req_headers = {"Origin": base_url}
        if headers:
            req_headers.update(headers)
        res = client.post(
            "/login",
            data={"pin": "test-web-pin-42"},
            headers=req_headers,
            follow_redirects=False,
        )
        self.assertEqual(res.status_code, 303)
        return client, res

    def test_openapi_docs_disabled_by_default(self):
        client = TestClient(self.main.app)
        for path in ("/docs", "/redoc", "/openapi.json"):
            res = client.get(path)
            self.assertEqual(res.status_code, 404, f"{path} should be disabled")

    def test_security_headers_present(self):
        client = TestClient(self.main.app)
        res = client.get("/login")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.headers.get("x-content-type-options"), "nosniff")
        self.assertEqual(res.headers.get("x-frame-options"), "DENY")
        self.assertEqual(res.headers.get("referrer-policy"), "same-origin")

    def test_unauthenticated_access_blocked(self):
        client = TestClient(self.main.app)
        for path in ("/", "/manage", "/logs"):
            res = client.get(path, follow_redirects=False)
            self.assertEqual(res.status_code, 303)
            self.assertEqual(res.headers["location"], "/login")
        res = client.get("/api/commands")
        self.assertEqual(res.status_code, 401)

    def test_referrer_policy_keeps_origin_on_form_posts(self):
        # "no-referrer" makes browsers send "Origin: null" on form POSTs,
        # which the same-origin check rejects, blocking every login.
        res = TestClient(self.main.app).get("/login")
        self.assertEqual(res.headers["referrer-policy"], "same-origin")

    def test_per_ip_lockout_and_spoof_resistance(self):
        # Direct client (peer != 127.0.0.1): spoofing X-Forwarded-For must NOT bypass lockout
        client = TestClient(self.main.app, base_url="http://testserver")
        for i in range(5):
            res = client.post(
                "/login",
                data={"pin": "wrong"},
                headers={
                    "Origin": "http://testserver",
                    "X-Forwarded-For": f"10.0.0.{i + 1}",
                },
            )
            self.assertEqual(res.status_code, 401)
        res = client.post(
            "/login",
            data={"pin": "test-web-pin-42"},
            headers={"Origin": "http://testserver", "X-Forwarded-For": "10.0.0.99"},
        )
        self.assertEqual(res.status_code, 429)

        # Behind local reverse proxy (127.0.0.1): IPs are isolated from each other
        self.main.reset_auth_failures()
        proxy_client = TestClient(
            self.main.app, base_url="http://testserver", client=("127.0.0.1", 50000)
        )
        for _ in range(5):
            res = proxy_client.post(
                "/login",
                data={"pin": "wrong"},
                headers={"Origin": "http://testserver", "X-Forwarded-For": "192.168.1.50"},
            )
            self.assertEqual(res.status_code, 401)
        # 192.168.1.50 is locked out
        res_a = proxy_client.post(
            "/login",
            data={"pin": "test-web-pin-42"},
            headers={"Origin": "http://testserver", "X-Forwarded-For": "192.168.1.50"},
        )
        self.assertEqual(res_a.status_code, 429)
        # 192.168.1.51 is unaffected and can log in
        res_b = proxy_client.post(
            "/login",
            data={"pin": "test-web-pin-42"},
            headers={"Origin": "http://testserver", "X-Forwarded-For": "192.168.1.51"},
            follow_redirects=False,
        )
        self.assertEqual(res_b.status_code, 303)

    def test_cookie_flags_http_vs_https(self):
        _, res_http = self._login_client(base_url="http://testserver")
        cookie_http = res_http.headers.get("set-cookie", "").lower()
        self.assertIn("httponly", cookie_http)
        self.assertIn("samesite=lax", cookie_http)
        self.assertNotIn("; secure", cookie_http)

        _, res_https = self._login_client(
            base_url="https://testserver",
            headers={"X-Forwarded-Proto": "https"},
        )
        cookie_https = res_https.headers.get("set-cookie", "").lower()
        self.assertIn("httponly", cookie_https)
        self.assertIn("samesite=lax", cookie_https)
        self.assertIn("secure", cookie_https)

    def test_csrf_origin_protection(self):
        client, _ = self._login_client()
        for bad_headers in (
            {"Origin": "https://evil.example"},
            {"Origin": "null"},
            {"Sec-Fetch-Site": "cross-site"},
            {"Referer": "https://evil.example/page"},
        ):
            res = client.post(
                "/add", data={"name": "pwn", "cmd": "id"}, headers=bad_headers
            )
            self.assertEqual(res.status_code, 403)
            res_logout = client.post("/logout", headers=bad_headers)
            self.assertEqual(res_logout.status_code, 403)

    def test_command_validation_crud_and_xss_safety(self):
        client, _ = self._login_client()
        hdrs = {"Origin": "http://testserver"}

        # Invalid names and invalid shlex syntax rejected
        self.assertEqual(
            client.post("/add", data={"name": "bad name", "cmd": "echo ok"}, headers=hdrs).status_code,
            400,
        )
        self.assertEqual(
            client.post("/add", data={"name": "unclosed", "cmd": 'echo "oops'}, headers=hdrs).status_code,
            400,
        )
        self.assertEqual(
            client.post("/add", data={"name": "empty", "cmd": "   "}, headers=hdrs).status_code,
            400,
        )

        # Valid command + command with quotes/backslashes for XSS regression test
        self.assertEqual(
            client.post(
                "/add",
                data={"name": "first_cmd", "cmd": "echo one"},
                headers=hdrs,
                follow_redirects=False,
            ).status_code,
            303,
        )
        tricky_cmd = r"""echo \'hello\' "alert(1)" """.strip()
        self.assertEqual(
            client.post(
                "/add",
                data={"name": "tricky_cmd", "cmd": tricky_cmd, "confirm": "on"},
                headers=hdrs,
                follow_redirects=False,
            ).status_code,
            303,
        )

        manage = client.get("/manage")
        self.assertEqual(manage.status_code, 200)
        self.assertIn(
            'onclick="editCommand(this.dataset.name, this.dataset.cmd, this.dataset.confirm === \'true\')"',
            manage.text,
        )
        self.assertNotIn("editCommand('tricky_cmd'", manage.text)
        self.assertIn("&#34;alert(1)&#34;", manage.text)

        # Reorder via JSON
        reordered = client.post(
            "/reorder",
            json={"order": ["tricky_cmd", "first_cmd"]},
            headers=hdrs,
        )
        self.assertEqual(reordered.status_code, 200)
        self.assertEqual(list(self.main.load_commands().keys()), ["tricky_cmd", "first_cmd"])

        # Edit and delete
        self.assertEqual(
            client.post(
                "/edit",
                data={"old_name": "first_cmd", "name": "renamed_cmd", "cmd": "echo two"},
                headers=hdrs,
                follow_redirects=False,
            ).status_code,
            303,
        )
        self.assertIn("renamed_cmd", self.main.load_commands())
        self.assertEqual(
            client.post(
                "/delete",
                data={"name": "tricky_cmd"},
                headers=hdrs,
                follow_redirects=False,
            ).status_code,
            303,
        )
        self.assertNotIn("tricky_cmd", self.main.load_commands())

    def test_run_websocket_cswsh_and_disabled_commands(self):
        client, _ = self._login_client()
        hdrs = {"Origin": "http://testserver"}
        client.post(
            "/add",
            data={"name": "hello", "cmd": "echo hi_lucius"},
            headers=hdrs,
            follow_redirects=False,
        )

        # POST /run works and creates history.json with 0600 permissions
        res = client.post("/run", data={"command": "hello"}, headers=hdrs)
        self.assertEqual(res.status_code, 200)
        self.assertIn("hi_lucius", res.text)
        mode = stat.S_IMODE(os.stat(self._tmp_path / "history.json").st_mode)
        self.assertEqual(mode, 0o600)

        # WebSocket rejects missing or foreign Origin (CSWSH protection)
        with self.assertRaises(Exception):
            with client.websocket_connect("/ws/run/hello"):
                pass
        with self.assertRaises(Exception):
            with client.websocket_connect(
                "/ws/run/hello", headers={"Origin": "https://evil.example"}
            ):
                pass

        # WebSocket with valid Origin streams output cleanly
        with client.websocket_connect("/ws/run/hello", headers=hdrs) as ws:
            chunks = []
            while True:
                try:
                    chunks.append(ws.receive_text())
                except WebSocketDisconnect:
                    break
            joined = "".join(chunks)
            self.assertIn("hi_lucius", joined)
            self.assertIn("code 0", joined)

        # Disable command -> blocked on /run, /ws/run, and /api/run
        client.post("/toggle", data={"name": "hello"}, headers=hdrs, follow_redirects=False)
        res_disabled = client.post("/run", data={"command": "hello"}, headers=hdrs)
        self.assertEqual(res_disabled.status_code, 403)
        self.assertIn("disabled", res_disabled.text.lower())

        with client.websocket_connect("/ws/run/hello", headers=hdrs) as ws:
            self.assertIn("disabled", ws.receive_text().lower())

        api_client = TestClient(self.main.app)
        res_api_disabled = api_client.post(
            "/api/run/hello", headers={"Authorization": "Bearer test-api-token-99"}
        )
        self.assertEqual(res_api_disabled.status_code, 403)

    def test_rest_api_dedicated_token_and_output(self):
        client, _ = self._login_client()
        hdrs = {"Origin": "http://testserver"}
        client.post(
            "/add",
            data={"name": "ping_test", "cmd": "echo pong", "confirm": "on"},
            headers=hdrs,
            follow_redirects=False,
        )
        client.post(
            "/settings",
            data={"server_name": "LabPi"},
            headers=hdrs,
            follow_redirects=False,
        )

        api_client = TestClient(self.main.app)
        # When LUCIUS_API_TOKEN is set, LUCIUS_PIN must NOT be accepted on REST API
        self.assertEqual(
            api_client.get(
                "/api/commands", headers={"Authorization": "Bearer test-web-pin-42"}
            ).status_code,
            401,
        )

        # Bearer and X-Lucius-Token both work; raw shell cmd is never leaked
        res_list = api_client.get(
            "/api/commands", headers={"Authorization": "Bearer test-api-token-99"}
        )
        self.assertEqual(res_list.status_code, 200)
        payload = res_list.json()
        self.assertEqual(payload["server_name"], "LabPi")
        self.assertEqual(payload["commands"], [{"name": "ping_test", "confirm": True}])

        res_run = api_client.post(
            "/api/run/ping_test", headers={"X-Lucius-Token": "test-api-token-99"}
        )
        self.assertEqual(res_run.status_code, 200)
        self.assertEqual(
            res_run.json(),
            {"ok": True, "command": "ping_test", "exit_code": 0, "output": "pong"},
        )

        # Unknown command returns 404
        self.assertEqual(
            api_client.post(
                "/api/run/does_not_exist",
                headers={"Authorization": "Bearer test-api-token-99"},
            ).status_code,
            404,
        )

    def test_logout_post_only_and_per_device_revocation(self):
        client_a, _ = self._login_client(base_url="http://testserver")
        session_a = client_a.cookies.get("lucius_auth")
        client_b, _ = self._login_client(base_url="http://testserver")

        self.assertEqual(client_a.get("/logout").status_code, 405)
        res = client_a.post(
            "/logout", headers={"Origin": "http://testserver"}, follow_redirects=False
        )
        self.assertEqual(res.status_code, 303)

        # Replaying revoked session A fails
        replay_client = TestClient(
            self.main.app,
            base_url="http://testserver",
            cookies={"lucius_auth": session_a},
        )
        replay = replay_client.get("/", follow_redirects=False)
        self.assertEqual(replay.status_code, 303)
        self.assertEqual(replay.headers["location"], "/login")

        # Device B stays logged in
        self.assertEqual(client_b.get("/", follow_redirects=False).status_code, 200)

    def test_service_worker_and_logs_page(self):
        client, _ = self._login_client()
        sw = client.get("/sw.js")
        self.assertEqual(sw.status_code, 200)
        self.assertIn("lucius-cache-v3", sw.text)
        self.assertIn("isCacheableStaticRequest", sw.text)

        logs = client.get("/logs")
        self.assertEqual(logs.status_code, 200)
        self.assertIn("Execution History", logs.text)


if __name__ == "__main__":
    unittest.main()
