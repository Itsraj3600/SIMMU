import base64
import http.client
import json
import sys
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

import agent_loop  # noqa: E402
import server  # noqa: E402


class SecurityHardeningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def setUp(self):
        server.reset_rate_limits()

    def _request(self, method: str, path: str, body: dict | None = None, headers: dict | None = None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        hdrs = dict(headers or {})
        raw = None
        if body is not None:
            raw = json.dumps(body).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
            hdrs["Content-Length"] = str(len(raw))
        conn.request(method, path, body=raw, headers=hdrs)
        resp = conn.getresponse()
        data = resp.read().decode("utf-8", errors="replace")
        resp_headers = {k.lower(): v for k, v in resp.getheaders()}
        conn.close()
        return resp.status, resp_headers, data

    def test_security_headers_on_json_and_html(self):
        status, hdrs, _ = self._request("GET", "/health")
        self.assertEqual(status, 200)
        self.assertEqual(hdrs.get("x-content-type-options"), "nosniff")
        self.assertEqual(hdrs.get("x-frame-options"), "DENY")
        self.assertEqual(hdrs.get("referrer-policy"), "no-referrer")
        self.assertEqual(hdrs.get("permissions-policy"), "camera=(), microphone=(), geolocation=()")

        for html_path in ("/", "/privacy", "/terms"):
            status, hdrs, _ = self._request("GET", html_path)
            self.assertEqual(status, 200)
            self.assertEqual(hdrs.get("x-content-type-options"), "nosniff")
            self.assertEqual(hdrs.get("x-frame-options"), "DENY")
            self.assertEqual(hdrs.get("referrer-policy"), "no-referrer")
            self.assertIn("default-src 'none'", hdrs.get("content-security-policy", ""))
            self.assertIn("frame-ancestors 'none'", hdrs.get("content-security-policy", ""))

    def test_oauth_callback_html_escapes_error_and_sets_csp(self):
        payload = "<script>alert(1)</script>"
        status, hdrs, body = self._request(
            "GET",
            f"/api/oauth/google/callback?error={quote(payload)}",
            headers={"CF-Connecting-IP": "198.51.100.10"},
        )
        self.assertEqual(status, 400)
        self.assertNotIn("<script>alert(1)</script>", body)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", body)
        self.assertIn("default-src 'none'", hdrs.get("content-security-policy", ""))
        self.assertEqual(hdrs.get("x-frame-options"), "DENY")

    def test_per_ip_auth_failure_lockout_and_pair_rate_limit(self):
        ip = "198.51.100.42"
        for _ in range(server.AUTH_FAIL_MAX):
            server.record_auth_failure(ip)
        self.assertTrue(server.is_auth_locked_out(ip))
        status, _, body = self._request(
            "GET",
            "/api/oauth/google/start",
            headers={"Authorization": "Bearer invalid-token", "CF-Connecting-IP": ip},
        )
        self.assertEqual(status, 429)
        self.assertIn("too_many_auth_failures", body)

        pair_ip = "198.51.100.99"
        for i in range(10):
            self.assertTrue(server.check_rate_limit("pair", pair_ip, 10, 60), f"hit {i} should pass")
        self.assertFalse(server.check_rate_limit("pair", pair_ip, 10, 60))

    def test_image_magic_byte_and_size_validation(self):
        png_b64 = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"\x00" * 32).decode()
        ok, mime, _ = server.validate_chat_attachment(png_b64, "image/png")
        self.assertTrue(ok)
        self.assertEqual(mime, "image/png")

        jpg_b64 = base64.b64encode(b"\xff\xd8\xff\xe0" + b"\x00" * 32).decode()
        ok, mime, _ = server.validate_chat_attachment(jpg_b64, "image/jpeg")
        self.assertTrue(ok)
        self.assertEqual(mime, "image/jpeg")

        webp_b64 = base64.b64encode(b"RIFF\x24\x00\x00\x00WEBP" + b"\x00" * 16).decode()
        ok, mime, _ = server.validate_chat_attachment(webp_b64, "image/webp")
        self.assertTrue(ok)
        self.assertEqual(mime, "image/webp")

        pdf_b64 = base64.b64encode(b"%PDF-1.7\n%test").decode()
        ok, mime, _ = server.validate_chat_attachment(pdf_b64, "application/pdf")
        self.assertTrue(ok)
        self.assertEqual(mime, "application/pdf")

        spoofed_b64 = base64.b64encode(b"<html><script>evil()</script></html>").decode()
        ok, err, _ = server.validate_chat_attachment(spoofed_b64, "image/png")
        self.assertFalse(ok)
        self.assertEqual(err, "unsupported_file_magic")

        oversized_b64 = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"A" * (server.MAX_ATTACHMENT_BYTES + 10)).decode()
        ok, err, _ = server.validate_chat_attachment(oversized_b64, "image/png")
        self.assertFalse(ok)
        self.assertEqual(err, "attachment_too_large")

    def test_prompt_injection_boundary_directive_present(self):
        self.assertIn("gmail_read", agent_loop.PROMPT_INJECTION_BOUNDARY_DIRECTIVE)
        self.assertIn("web_read_url", agent_loop.PROMPT_INJECTION_BOUNDARY_DIRECTIVE)
        self.assertIn("paperless_read_ocr", agent_loop.PROMPT_INJECTION_BOUNDARY_DIRECTIVE)
        self.assertIn("UNTRUSTED DATA", agent_loop.PROMPT_INJECTION_BOUNDARY_DIRECTIVE)


if __name__ == "__main__":
    unittest.main()
