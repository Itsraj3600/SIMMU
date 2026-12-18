"""Unit tests for SIMMU's 26-module MCP registry, FTS5 memory, 3-tier policy & router."""
from __future__ import annotations

import sqlite3
import sys
import unittest
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent / "app"
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

import mcp_registry
import memory_manager
import sdcp_policy
import inference_router


class TestMcpRegistryAndPolicy(unittest.TestCase):
    def setUp(self) -> None:
        self.conn = sqlite3.connect(":memory:")
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS simmu_audit(actor TEXT, action TEXT, details TEXT, created_at TEXT)"
        )
        mcp_registry.initialize(self.conn)
        memory_manager.initialize(self.conn)

    def tearDown(self) -> None:
        self.conn.close()

    def test_all_26_modules_present(self) -> None:
        modules = mcp_registry.list_modules(self.conn)
        self.assertEqual(len(modules), 26)
        ids = {m["id"] for m in modules}
        self.assertIn("gmail", ids)
        self.assertIn("paperless_ngx", ids)
        self.assertIn("web_search", ids)
        self.assertIn("weather", ids)
        self.assertIn("model_router", ids)
        self.assertIn("chromecast_tv", ids)

    def test_toggle_updates_active_llm_tools(self) -> None:
        before = len(mcp_registry.get_active_llm_tools(self.conn))
        res = mcp_registry.toggle_module(self.conn, "gmail", enabled=False)
        self.assertFalse(res["enabled"])
        self.assertEqual(res["status"], "disabled")
        after = len(mcp_registry.get_active_llm_tools(self.conn))
        self.assertLess(after, before)

    def test_save_config_and_health_check(self) -> None:
        cfg = mcp_registry.save_module_config(self.conn, "github", {"github_token": "ghp_test123"})
        self.assertTrue(cfg["ok"])
        self.assertEqual(cfg["status"], "connected")
        hc = mcp_registry.health_check(self.conn, "time_scheduling")
        self.assertTrue(hc["ok"])
        self.assertGreaterEqual(hc["latency_ms"], 0)

    def test_local_notes_crud(self) -> None:
        created = mcp_registry.dispatch_tool(self.conn, "notes_create", {"title": "Buy milk", "body": "2L"})
        self.assertTrue(created["ok"])
        listed = mcp_registry.dispatch_tool(self.conn, "notes_list", {})
        self.assertTrue(listed["ok"])
        self.assertEqual(len(listed["notes"]), 1)

    def test_fts5_memory_save_search_delete(self) -> None:
        saved = memory_manager.save_memory(self.conn, "Kirat prefers dark AMOLED UI on Galaxy S24")
        hits = memory_manager.search_memories(self.conn, "AMOLED Galaxy")
        self.assertTrue(any("AMOLED" in h["content"] for h in hits))
        self.assertTrue(memory_manager.delete_memory_by_id(self.conn, saved["id"]))

    def test_3_tier_policy_and_8_step_cap(self) -> None:
        self.assertEqual(sdcp_policy.MAX_AGENT_STEPS, 8)
        tier, _ = sdcp_policy.classify_tool_tier("weather_forecast", {})
        self.assertEqual(tier, "autonomous")
        tier, _ = sdcp_policy.classify_tool_tier("gmail_send", {"to": "a@b.com"})
        self.assertEqual(tier, "guarded")
        tier, _ = sdcp_policy.classify_tool_tier("pc.shell", {"command": "rm -rf /"})
        self.assertEqual(tier, "hard_restricted")

        pending = sdcp_policy.create_pending_action("gmail_send", {"to": "a@b.com"}, "External send")
        resolved = sdcp_policy.resolve_pending_action(pending["action_id"], True)
        self.assertEqual(resolved["status"], "approved")

        cancel = sdcp_policy.cancel_agent_run("req-123")
        self.assertTrue(cancel["cancelled"])
        self.assertTrue(sdcp_policy.is_agent_run_cancelled("req-123"))

    def test_zero_cost_router_override(self) -> None:
        order = inference_router.resolve_provider_order("openrouter")
        self.assertEqual(order[0], "openrouter")
        self.assertIn("gemini", order)
        self.assertIn("groq", order)


if __name__ == "__main__":
    unittest.main()
