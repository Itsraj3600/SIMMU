#!/usr/bin/env python3
"""Unit tests for Uptime Kuma HTTP/TCP monitor provisioning in tools_utilities.py."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from typing import Any

APP_DIR = Path(__file__).resolve().parents[1] / "app"
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from tools_utilities import (  # noqa: E402
    REGISTERED_HOMELAB_SERVICES,
    build_uptime_kuma_monitor_payload,
    provision_uptime_kuma_monitors,
)


class TestUtilities(unittest.TestCase):
    def test_uptime_kuma_monitor_expansion(self) -> None:
        posted: list[tuple[str, dict[str, Any], dict[str, str]]] = []

        def fake_post(url: str, payload: dict[str, Any], headers: dict[str, str]) -> dict[str, Any]:
            posted.append((url, payload, headers))
            return {"ok": True, "status": 201, "data": {"id": len(posted), "name": payload["name"]}}

        res = provision_uptime_kuma_monitors(
            base_url="http://127.0.0.1:3001",
            api_key="test-token",
            http_post=fake_post,
        )
        self.assertTrue(res["ok"])
        self.assertEqual(res["provisioned_count"], len(REGISTERED_HOMELAB_SERVICES))
        self.assertEqual(res["failed_count"], 0)
        self.assertEqual(len(posted), len(REGISTERED_HOMELAB_SERVICES))

        types = {p[1]["type"] for p in posted}
        self.assertIn("http", types)
        self.assertIn("port", types)
        self.assertEqual(posted[0][2].get("Authorization"), "Bearer test-token")

        tcp_payload = build_uptime_kuma_monitor_payload({
            "name": "Plex LAN",
            "type": "tcp",
            "hostname": "127.0.0.1",
            "port": 32400,
        })
        self.assertEqual(tcp_payload["type"], "port")
        self.assertEqual(tcp_payload["port"], 32400)


if __name__ == "__main__":
    unittest.main()
