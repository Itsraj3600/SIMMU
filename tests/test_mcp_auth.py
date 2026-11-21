import asyncio
import unittest
from simmu_mcp.auth import BearerAuth

class BearerAuthTests(unittest.TestCase):
    def test_rejects_missing_token(self):
        async def app(scope, receive, send):
            raise AssertionError("downstream must not run")
        middleware = BearerAuth(app, "secret-token")
        sent = []
        async def send(message): sent.append(message)
        scope = {"type":"http","path":"/mcp","headers":[]}
        asyncio.run(middleware(scope, None, send))
        self.assertEqual(sent[0]["status"], 401)

    def test_accepts_valid_token(self):
        seen = []
        async def app(scope, receive, send): seen.append(True)
        middleware = BearerAuth(app, "secret-token")
        async def send(message): pass
        scope = {"type":"http","path":"/mcp",
                 "headers":[(b"authorization",b"Bearer secret-token")]}
        asyncio.run(middleware(scope, None, send))
        self.assertEqual(seen, [True])

    def test_health_is_exempt(self):
        seen = []
        async def app(scope, receive, send): seen.append(True)
        middleware = BearerAuth(app, "secret-token")
        async def send(message): pass
        scope = {"type":"http","path":"/healthz","headers":[]}
        asyncio.run(middleware(scope, None, send))
        self.assertEqual(seen, [True])

if __name__ == "__main__":
    unittest.main()
