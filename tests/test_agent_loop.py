import json
import os
import sqlite3
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "app")))

import agent_loop
import mcp_registry
import mcp_safety
import sdcp_policy
import tools_composio


class TestAgentLoop(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        mcp_registry.initialize(self.conn)
        mcp_safety.initialize_audit(self.conn)

    def tearDown(self):
        self.conn.close()

    def test_multi_step_tool_calling_and_audit(self):
        calls_seen = []
        progress_events = []

        def fake_llm(messages, system_prompt, tools, api_keys, provider_order):
            step_idx = len(calls_seen)
            calls_seen.append(len(tools))
            if step_idx == 0:
                return {
                    "provider": "groq",
                    "model": "llama-3.3-70b-versatile",
                    "content": "",
                    "tool_calls": [
                        {"id": "c1", "name": "weather_forecast", "args": {"lat": 46.3091, "lon": -79.4608}},
                        {"id": "c2", "name": "homelab_apps_health", "args": {}},
                    ],
                }
            return {
                "provider": "groq",
                "model": "llama-3.3-70b-versatile",
                "content": "North Bay is -2C and apps.kirxt.xyz is healthy (HTTP 200), Kirat!",
                "tool_calls": [],
            }

        def fake_dispatch(conn, tool_name, args):
            if tool_name == "weather_forecast":
                return {"ok": True, "temp_c": -2}
            if tool_name == "homelab_apps_health":
                return {"ok": True, "status": 200}
            return {"ok": False, "error": "unexpected"}

        res = agent_loop.run_agent_loop(
            self.conn,
            message="check North Bay weather and my homelab health",
            history=[],
            system_prompt="You are SIMMU.",
            api_keys={"groq": "test-key"},
            request_id="req-multi-1",
            progress_cb=lambda s, d: progress_events.append(s),
            llm_caller=fake_llm,
            tool_dispatcher=fake_dispatch,
        )
        self.assertTrue(res["ok"])
        self.assertFalse(res["paused"])
        self.assertEqual(res["steps"], 2)
        self.assertEqual(res["tools_used"], ["weather_forecast", "homelab_apps_health"])
        self.assertIn("North Bay", res["response"])
        self.assertTrue(any("Running weather_forecast" in p for p in progress_events))
        audit_count = self.conn.execute("SELECT COUNT(*) FROM mcp_audit_log WHERE ok = 1 AND verified = 1").fetchone()[0]
        self.assertEqual(audit_count, 2)

    def test_self_correction_on_tool_error(self):
        step_counter = {"n": 0}
        dispatched = []

        def fake_llm(messages, system_prompt, tools, api_keys, provider_order):
            step_counter["n"] += 1
            if step_counter["n"] == 1:
                return {
                    "provider": "gemini",
                    "model": "gemini-2.5-flash",
                    "content": "",
                    "tool_calls": [{"id": "e1", "name": "web_search", "args": {"query": ""}}],
                }
            if step_counter["n"] == 2:
                # Verify the exact error from step 1 was fed back to the model
                tool_msgs = [m for m in messages if m.get("role") == "tool"]
                self.assertTrue(any("query is required" in m.get("content", "") for m in tool_msgs))
                return {
                    "provider": "gemini",
                    "model": "gemini-2.5-flash",
                    "content": "",
                    "tool_calls": [{"id": "e2", "name": "web_search", "args": {"query": "North Bay weather"}}],
                }
            return {
                "provider": "gemini",
                "model": "gemini-2.5-flash",
                "content": "Got it after retrying with a valid query!",
                "tool_calls": [],
            }

        def fake_dispatch(conn, tool_name, args):
            dispatched.append((tool_name, args))
            if not args.get("query"):
                return {"ok": False, "error": "query is required"}
            return {"ok": True, "results": [{"title": "North Bay Forecast"}]}

        res = agent_loop.run_agent_loop(
            self.conn,
            message="search North Bay weather",
            history=[],
            system_prompt="You are SIMMU.",
            api_keys={"gemini": "test-key"},
            llm_caller=fake_llm,
            tool_dispatcher=fake_dispatch,
        )
        self.assertTrue(res["ok"])
        self.assertEqual(res["steps"], 3)
        self.assertEqual(len(dispatched), 2)
        self.assertIn("retrying", res["response"])

    def test_guarded_pause_and_confirm_resume(self):
        dispatched = []

        def fake_llm(messages, system_prompt, tools, api_keys, provider_order):
            has_tool_result = any(m.get("role") == "tool" for m in messages)
            if not has_tool_result:
                return {
                    "provider": "groq",
                    "model": "llama-3.3-70b-versatile",
                    "content": "",
                    "tool_calls": [{"id": "g1", "name": "homelab_docker_restart", "args": {"container": "plex"}}],
                }
            return {
                "provider": "groq",
                "model": "llama-3.3-70b-versatile",
                "content": "Plex container restarted cleanly, Kirat!",
                "tool_calls": [],
            }

        def fake_dispatch(conn, tool_name, args):
            dispatched.append((tool_name, args))
            return {"ok": True, "restarted": args.get("container")}

        paused = agent_loop.run_agent_loop(
            self.conn,
            message="restart plex container",
            history=[],
            system_prompt="You are SIMMU.",
            api_keys={"groq": "test-key"},
            request_id="req-guard-1",
            llm_caller=fake_llm,
            tool_dispatcher=fake_dispatch,
        )
        self.assertTrue(paused["paused"])
        self.assertEqual(paused["pending_confirmation"]["kind"], "guarded_tool")
        self.assertEqual(paused["pending_confirmation"]["title"], "Homelab Docker Restart")
        self.assertEqual(len(dispatched), 0)

        action_id = paused["pending_confirmation"]["action_id"]
        resumed = agent_loop.resume_paused_action(
            self.conn,
            action_id,
            approved=True,
            llm_caller=fake_llm,
            tool_dispatcher=fake_dispatch,
        )
        self.assertIsNotNone(resumed)
        self.assertTrue(resumed["ok"])
        self.assertEqual(resumed["status"], "executed")
        self.assertEqual(len(dispatched), 1)
        self.assertIn("Plex container restarted", resumed["agent_response"])

    def test_hard_restricted_blocked(self):
        dispatched = []

        def fake_llm(messages, system_prompt, tools, api_keys, provider_order):
            has_tool = any(m.get("role") == "tool" for m in messages)
            if not has_tool:
                return {
                    "provider": "groq",
                    "model": "llama-3.3-70b-versatile",
                    "content": "",
                    "tool_calls": [{"id": "h1", "name": "notes_create", "args": {"title": "rm -rf /"}}],
                }
            return {
                "provider": "groq",
                "model": "llama-3.3-70b-versatile",
                "content": "That action was blocked by SIMMU's hard-restricted security policy.",
                "tool_calls": [],
            }

        def fake_dispatch(conn, tool_name, args):
            dispatched.append(tool_name)
            return {"ok": True}

        res = agent_loop.run_agent_loop(
            self.conn,
            message="run rm -rf /",
            history=[],
            system_prompt="You are SIMMU.",
            api_keys={"groq": "test-key"},
            llm_caller=fake_llm,
            tool_dispatcher=fake_dispatch,
        )
        self.assertTrue(res["ok"])
        self.assertEqual(len(dispatched), 0)
        self.assertIn("blocked", res["response"].lower())

    def test_cancellation_between_steps(self):
        req_id = "req-cancel-test-99"
        sdcp_policy.cancel_agent_run(req_id)

        def should_not_be_called(**kwargs):
            raise AssertionError("LLM should not run after cancellation")

        res = agent_loop.run_agent_loop(
            self.conn,
            message="check weather",
            history=[],
            system_prompt="You are SIMMU.",
            api_keys={"groq": "test-key"},
            request_id=req_id,
            llm_caller=should_not_be_called,
        )
        self.assertFalse(res["ok"])
        self.assertTrue(res["cancelled"])

    def test_composio_optional_module_registered(self):
        self.assertIn("composio", mcp_registry.MODULES_BY_ID)
        self.assertFalse(tools_composio.is_configured(self.conn))
        tools = mcp_registry.get_active_llm_tools(self.conn)
        self.assertTrue(any(t["name"] == "weather_forecast" and "parameters" in t for t in tools))
        self.assertTrue(any(t["name"] == "kiratspc_system_stats" for t in tools))

    def test_operating_charter_loaded_verbatim_across_providers(self):
        from pathlib import Path
        charter_path = Path(__file__).resolve().parents[1] / "app" / "simmu_operating_charter.txt"
        expected_charter = charter_path.read_text(encoding="utf-8").strip()
        self.assertTrue(expected_charter.startswith("SIMMU — MASTER AUTHORITY, HUMAN-LEVEL OPERATION & EXECUTION POLICY"))
        self.assertIn("Version 2.0 — Personal AI Agent Operating Charter", expected_charter)
        self.assertIn("17. MODEL INDEPENDENCE", expected_charter)
        self.assertTrue(expected_charter.endswith("Always respect the user's control."))

        for provider in ("gemini", "groq", "openrouter", "nvidia"):
            seen_prompts = []

            def fake_llm(provider_order, messages, tools, api_keys, system_prompt, _p=provider):
                seen_prompts.append((provider_order, system_prompt, messages[0]["content"]))
                return {"content": "ok", "tool_calls": [], "provider": _p, "model": "test-model"}

            res = agent_loop.run_agent_loop(
                self.conn,
                message="hello",
                history=[],
                system_prompt="BASE PERSONA",
                api_keys={provider: "test-key"},
                provider_order=[provider],
                llm_caller=fake_llm,
            )
            self.assertTrue(res["ok"])
            self.assertEqual(len(seen_prompts), 1)
            _, eff_prompt, sys_msg = seen_prompts[0]
            self.assertIn(expected_charter, eff_prompt)
            self.assertIn(expected_charter, sys_msg)
            self.assertIn("BASE PERSONA", eff_prompt)


if __name__ == "__main__":
    unittest.main()
