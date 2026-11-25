"""Import and health checks for the MCP gateway application."""
from __future__ import annotations

import asyncio
import os
import unittest

# The gateway validates its dedicated client token when the ASGI app is built.
os.environ["SIMMU_MCP_CLIENT_TOKEN"] = "ci-only-test-token"

from simmu_mcp import server  # noqa: E402


class GatewayStartupTests(unittest.TestCase):
    def test_asgi_application_is_constructed(self):
        self.assertIsNotNone(server.app)

    def test_health_endpoint_returns_ok(self):
        response = asyncio.run(server.healthz(None))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.body, b"ok")


if __name__ == "__main__":
    unittest.main()
