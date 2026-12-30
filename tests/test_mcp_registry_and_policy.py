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
import oauth_manager
import proactive_engine
import mcp_safety
import computer_use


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

    def test_all_27_modules_present(self) -> None:
        modules = mcp_registry.list_modules(self.conn)
        self.assertEqual(len(modules), 30)
        ids = {m["id"] for m in modules}
        self.assertIn("gmail", ids)
        self.assertIn("composio", ids)
        self.assertIn("paperless_ngx", ids)
        self.assertIn("nextcloud", ids)
        self.assertIn("google_colab", ids)
        self.assertIn("web_search", ids)
        self.assertIn("weather", ids)
        self.assertIn("model_router", ids)
        self.assertIn("chromecast_tv", ids)

    def test_google_tools_pick_up_oauth_manager_token(self) -> None:
        from unittest.mock import patch
        import oauth_manager
        import tools_productivity
        import tools_storage

        oauth_manager.upsert_account(
            self.conn, "google", "kirat@example.com", "Kirat", "tok_live_123", "ref_123", "openid", 9999999999.0
        )
        with patch.object(tools_productivity, "_http_json", return_value={"ok": True, "data": {}}) as mp_prod, \
             patch.object(tools_storage, "_http_json", return_value={"ok": True, "data": {}}) as mp_stor:
            self.assertTrue(tools_productivity.calendar_execute(self.conn, "list_events", {})["ok"])
            self.assertTrue(tools_productivity.contacts_execute(self.conn, "search", {"query": "Kirat"})["ok"])
            self.assertTrue(tools_productivity.tasks_notes_execute(self.conn, "google_tasks_list", {})["ok"])
            self.assertTrue(tools_storage.gdrive_execute(self.conn, "list", {})["ok"])
            self.assertEqual(mp_prod.call_count, 3)
            self.assertEqual(mp_stor.call_count, 1)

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

    def test_casual_fast_path_detection(self) -> None:
        self.assertTrue(inference_router.is_casual_fast_path("hello"))
        self.assertTrue(inference_router.is_casual_fast_path("kive o"))
        self.assertTrue(inference_router.is_casual_fast_path("how r you"))
        self.assertFalse(inference_router.is_casual_fast_path("check my gmail inbox for invoices"))
        self.assertFalse(inference_router.is_casual_fast_path("restart docker container on homelab"))

    def test_multi_account_oauth_reflected_in_integrations(self) -> None:
        oauth_manager.upsert_account(self.conn, "google", "itsraj3600@gmail.com", "Kirat 1", "tok1", "ref1", "gmail", 9999999999.0)
        oauth_manager.upsert_account(self.conn, "google", "rajkiratsingh555@gmail.com", "Kirat 2", "tok2", "ref2", "gmail", 9999999999.0)
        oauth_manager.upsert_account(self.conn, "microsoft", "kirat@outlook.com", "Kirat MS", "tok3", "ref3", "Files.ReadWrite", 9999999999.0)
        oauth_manager.upsert_account(self.conn, "github", "Itsraj3600", "Kirat GH", "tok4", "", "repo", 0.0)
        mods = {m["id"]: m for m in mcp_registry.list_modules(self.conn)}
        self.assertEqual(mods["gmail"]["status"], "Connected (2 accounts)")
        self.assertEqual(mods["google_drive"]["status"], "Connected (2 accounts)")
        self.assertEqual(mods["microsoft_onedrive"]["status"], "Connected (1 account)")
        self.assertEqual(mods["github"]["status"], "Connected (1 account)")
        accounts = oauth_manager.list_accounts(self.conn)
        self.assertEqual(len(accounts), 4)
        self.assertTrue(oauth_manager.delete_account(self.conn, accounts[0]["account_id"]))

    def test_cross_device_memory_sync_and_patch(self) -> None:
        synced = memory_manager.sync_memories(self.conn, [
            {"content": "Kirat loves late-night chai during homelab debugging", "category": "preference"},
            {"content": "Inside joke: Plex is always innocent", "category": "inside_joke"},
        ])
        self.assertTrue(synced["ok"])
        self.assertEqual(synced["applied"], 2)
        first_id = synced["facts"][0]["id"]
        patched = memory_manager.update_memory_by_id(self.conn, first_id, "Kirat loves ginger chai during homelab debugging")
        self.assertIn("ginger chai", patched["content"])

    def test_proactive_quiet_hours_and_settings(self) -> None:
        proactive_engine.initialize(self.conn)
        s = proactive_engine.update_settings(self.conn, {"enabled": True, "quiet_start_hour": 23, "quiet_end_hour": 7})
        self.assertTrue(proactive_engine.is_quiet_hours(s, hour=2))
        self.assertFalse(proactive_engine.is_quiet_hours(s, hour=14))

    def test_mcp_safety_redaction_and_audit(self) -> None:
        redacted = mcp_safety.redact_secrets({"Authorization": "Bearer supersecrettoken12345", "api_key": "sk-1234567890abcdef", "note": "ok"})
        self.assertEqual(redacted["api_key"], "[REDACTED]")
        self.assertIn("[REDACTED]", redacted["Authorization"])
        mcp_safety.log_tool_execution(self.conn, device="KiratsPC", tool="system_stats", args={"token": "secret123"}, tier="autonomous", ok=True, verified=True, duration_ms=42)
        row = self.conn.execute("SELECT tool, redacted_args, verified FROM mcp_audit_log").fetchone()
        self.assertEqual(row[0], "system_stats")
        self.assertIn("[REDACTED]", row[1])
        self.assertEqual(row[2], 1)

    def test_computer_use_session_gating_and_takeover(self) -> None:
        computer_use.stop_session()
        blocked = computer_use.execute_ui_tool("ui_click", {"x": 10, "y": 20})
        self.assertFalse(blocked["ok"])
        computer_use.start_session(monitor_id=0, allow_input=False)
        obs_only = computer_use.execute_ui_tool("ui_click", {"x": 10, "y": 20})
        self.assertFalse(obs_only["ok"])
        computer_use.start_session(monitor_id=0, allow_input=True)
        uac_blocked = computer_use.execute_ui_tool("ui_type_text", {"text": "enter password for UAC prompt"})
        self.assertFalse(uac_blocked["ok"])
        stopped = computer_use.emergency_stop_takeover()
        self.assertTrue(stopped["stopped"])
        self.assertIsNone(computer_use.get_session())

    def test_sanitize_result_summary_strips_apparmor_warning(self) -> None:
        import antigravity_orchestrator
        raw = (
            "warning: --mode auto is not available: AppArmor restricts unprivileged user namespaces "
            "(kernel.apparmor_restrict_unprivileged_userns = 1; fix: sudo sysctl -w "
            "kernel.apparmor_restrict_unprivileged_userns=0 or add an AppArmor profile granting userns); "
            "continuing in the default mode.\n"
            "All tests passed and simmu-api rebuilt."
        )
        cleaned = antigravity_orchestrator.sanitize_result_summary(raw)
        self.assertEqual(cleaned, "All tests passed and simmu-api rebuilt.")
        only_warn = (
            "warning: --mode auto is not available: AppArmor restricts unprivileged user namespaces; "
            "continuing in the default mode."
        )
        self.assertEqual(antigravity_orchestrator.sanitize_result_summary(only_warn), "")


if __name__ == "__main__":
    unittest.main()
