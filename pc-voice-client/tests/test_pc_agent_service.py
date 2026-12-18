import json
import unittest
from threading import Thread
from urllib.request import Request, urlopen
from urllib.error import HTTPError

import pc_agent_service as bridge


class BridgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = bridge.SimmuBridgeServer(("127.0.0.1", 0), bridge.Handler)
        cls.thread = Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def request(self, path, body=None, token=None):
        data = json.dumps(body).encode() if body is not None else None
        headers = {}
        if data is not None:
            headers["Content-Type"] = "application/json"
        if token:
            headers["Authorization"] = "Bearer " + token
        req = Request(self.base + path, data=data, headers=headers)
        return urlopen(req, timeout=3)

    def test_bridge_server_is_single_instance_and_loopback_only(self):
        self.assertFalse(bridge.SimmuBridgeServer.allow_reuse_address)
        self.assertEqual(bridge.HOST, "127.0.0.1")

    def test_second_server_cannot_share_the_bridge_port(self):
        with self.assertRaises(OSError):
            bridge.SimmuBridgeServer(("127.0.0.1", self.server.server_port), bridge.Handler)

    def test_health(self):
        result = json.loads(self.request("/health").read())
        self.assertTrue(result["ok"])
        self.assertEqual(result["scope"], "loopback_read_only")

    def test_requires_auth(self):
        with self.assertRaises(HTTPError) as err:
            self.request("/v1/pc/inspect", {"command": "pc status"})
        self.assertEqual(err.exception.code, 401)

    def test_rejects_unapproved_command(self):
        with self.assertRaises(HTTPError) as err:
            self.request("/v1/pc/inspect", {"command": "delete files"}, bridge.TOKEN)
        self.assertEqual(err.exception.code, 403)

    def test_allows_read_only_command(self):
        result = json.loads(self.request(
            "/v1/pc/inspect", {"command": "pc status"}, bridge.TOKEN
        ).read())
        self.assertTrue(result["ok"])
        self.assertIn("PC:", result["result"])

    def test_rejects_extra_fields(self):
        with self.assertRaises(HTTPError) as err:
            self.request("/v1/pc/inspect", {"command": "pc status", "shell": "whoami"}, bridge.TOKEN)
        self.assertEqual(err.exception.code, 400)


if __name__ == "__main__":
    unittest.main()
