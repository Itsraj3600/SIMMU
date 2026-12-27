#!/usr/bin/env python3
"""Unit tests for staged zero-downtime homelab rolling updates and AMOLED Homepage generation."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1] / "app"
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from self_management import (  # noqa: E402
    AMOLED_HOMEPAGE_THEME,
    generate_amoled_homepage_assets,
)
from tools_infra import (  # noqa: E402
    orchestrate_staged_rolling_update,
    verify_homelab_health,
)


class TestInfraUpdates(unittest.TestCase):
    def test_verify_homelab_health_baseline(self) -> None:
        self.assertTrue(verify_homelab_health())

    def test_protected_fragile_targets_blocked(self) -> None:
        res = orchestrate_staged_rolling_update(["plex", "openvpn-client@portmap.service", "immich_server"])
        self.assertFalse(res["ok"])
        self.assertEqual(set(res["blocked_targets"]), {"plex", "openvpn-client@portmap.service", "immich_server"})

    def test_zero_downtime_upgrade_rollback(self) -> None:
        executed: list[list[str]] = []

        def fake_executor(cmd: list[str]) -> dict[str, object]:
            executed.append(cmd)
            if cmd[:2] == ["docker", "inspect"]:
                return {"ok": True, "stdout": "ghcr.io/gethomepage/homepage:v0.9.0\n", "stderr": ""}
            return {"ok": True, "stdout": "ok", "stderr": ""}

        def fake_health(stage: str) -> bool:
            # Fail health check on the second container to trigger automatic rollback.
            return stage != "container:homepage"

        res = orchestrate_staged_rolling_update(
            ["uptime-kuma", "homepage"],
            upgrade_system_packages=True,
            upgrade_cloudflared=True,
            health_check=fake_health,
            executor=fake_executor,
        )
        self.assertFalse(res["ok"])
        self.assertTrue(res["rolled_back"])
        self.assertEqual(res["failed_target"], "homepage")
        self.assertTrue(any("homepage-rollback" in " ".join(c) for c in executed))

    def test_amoled_homepage_assets_and_constraints(self) -> None:
        assets = generate_amoled_homepage_assets()
        self.assertIn("settings.yaml", assets)
        self.assertIn("custom.css", assets)
        self.assertIn("services.yaml", assets)
        self.assertIn("widgets.yaml", assets)
        self.assertEqual(AMOLED_HOMEPAGE_THEME["background"], "#000000")
        self.assertIn("#000000", assets["custom.css"])

        # Plex proxied via Cloudflare Tunnel must be rejected
        with self.assertRaises(ValueError):
            generate_amoled_homepage_assets([
                {"group": "Media", "name": "Plex", "href": "https://plex.trycloudflare.com"},
            ])


if __name__ == "__main__":
    unittest.main()
