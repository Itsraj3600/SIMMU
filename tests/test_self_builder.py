#!/usr/bin/env python3
"""Unit tests for SIMMU Self-Builder workflow, SQLite persistence, policy tiers, and routing."""
from __future__ import annotations

import sqlite3
import unittest

import agent_loop
import antigravity_orchestrator
import mcp_registry
import sdcp_policy
import self_builder


class TestSelfBuilder(unittest.TestCase):
    def setUp(self) -> None:
        self.conn = sqlite3.connect(":memory:")
        mcp_registry.initialize(self.conn)
        self_builder.init_db(self.conn)

    def tearDown(self) -> None:
        self.conn.close()

    def test_policy_classification_autonomous_vs_guarded(self) -> None:
        plan_tier, _ = sdcp_policy.classify_tool_tier(
            "self_plan_feature", {"feature_request": "Add a dark mode toggle"}
        )
        build_tier, _ = sdcp_policy.classify_tool_tier(
            "self_build_feature", {"plan_id": "plan_12345"}
        )
        self.assertEqual(plan_tier, "autonomous")
        self.assertEqual(build_tier, "guarded")
        self.assertIn("self_build_feature", sdcp_policy.GUARDED_TOOLS)
        self.assertNotIn("self_plan_feature", sdcp_policy.GUARDED_TOOLS)

    def test_mcp_registry_exposes_self_builder_tools(self) -> None:
        tools = mcp_registry.get_active_llm_tools(self.conn)
        by_name = {t["name"]: t for t in tools}
        self.assertIn("self_plan_feature", by_name)
        self.assertIn("self_build_feature", by_name)
        self.assertEqual(by_name["self_plan_feature"]["tier"], "autonomous")
        self.assertEqual(by_name["self_build_feature"]["tier"], "guarded")

    def test_plan_creation_and_sqlite_persistence(self) -> None:
        def fake_architect(conn, req, scope, discovery):
            return {
                "title": "Add OnePlus Battery Status Tool",
                "summary_for_kirat": "• Reads OnePlus battery via ADB\n• Exposes autonomous MCP tool\n• Tested & deployed via CI",
                "technical_spec": "Add adb battery query in app/tools_infra.py and register in app/mcp_registry.py.",
                "test_plan": "Run python3 -m unittest tests/test_self_builder.py",
            }

        res = self_builder.self_plan_feature(
            self.conn,
            "Add a tool to check OnePlus battery over ADB",
            scope="auto",
            conversation_id="conv_abc",
            llm_architect=fake_architect,
        )
        self.assertTrue(res["ok"])
        self.assertEqual(res["scope"], "hardware")
        self.assertEqual(res["status"], "planned")
        self.assertTrue(res["plan_id"].startswith("plan_"))

        stored = self_builder.get_plan(self.conn, res["plan_id"])
        self.assertIsNotNone(stored)
        assert stored is not None
        self.assertEqual(stored["title"], "Add OnePlus Battery Status Tool")
        self.assertEqual(stored["status"], "planned")
        self.assertEqual(stored["conversation_id"], "conv_abc")

    def test_self_build_feature_queues_homelab_job_with_guardrails(self) -> None:
        plan_res = self_builder.self_plan_feature(
            self.conn,
            "Add a new quick-action button in the Android app UI",
            scope="android",
            llm_architect=lambda *_: None,  # exercises fallback architect
        )
        self.assertTrue(plan_res["ok"])
        build_res = self_builder.self_build_feature(
            self.conn,
            plan_id=plan_res["plan_id"],
            start_ci_watch=False,
        )
        self.assertTrue(build_res["ok"])
        self.assertEqual(build_res["target"], "homelab")
        self.assertEqual(build_res["status"], "building")

        job = antigravity_orchestrator.get_job(self.conn, build_res["job_id"])
        self.assertIsNotNone(job)
        assert job is not None
        self.assertEqual(job["target"], "homelab")
        self.assertEqual(job["status"], "queued")

        stored = self_builder.get_plan(self.conn, plan_res["plan_id"])
        assert stored is not None
        self.assertEqual(stored["status"], "building")
        self.assertEqual(stored["job_id"], build_res["job_id"])

    def test_orchestrator_knowledge_and_routing(self) -> None:
        knowledge = antigravity_orchestrator.MASTER_INFRA_KNOWLEDGE
        self.assertIn("Itsraj3600/SIMMU", knowledge)
        self.assertIn("build-android.yml", knowledge)
        self.assertIn("simmu_bt_call_bridge.py", knowledge)
        self.assertIn("Composio", knowledge)
        # Android builds now route to homelab, Windows desktop tasks route to kirats_pc
        self.assertEqual(antigravity_orchestrator.choose_target_machine("Build a new Android APK button"), "homelab")
        self.assertEqual(antigravity_orchestrator.choose_target_machine("Open Notepad on KiratsPC Windows"), "kirats_pc")

    def test_agent_loop_injects_self_builder_directive(self) -> None:
        captured_messages = []

        def fake_llm(messages, system_prompt, tools, api_keys, provider_order):
            captured_messages.extend(messages)
            return {"content": "Ready to plan!", "tool_calls": [], "provider": "groq", "model": "test"}

        res = agent_loop.run_agent_loop(
            self.conn,
            message="Add a new feature to SIMMU",
            history=[],
            system_prompt="You are SIMMU.",
            api_keys={"groq": "fake"},
            llm_caller=fake_llm,
        )
        self.assertTrue(res["ok"])
        self.assertIn("self_plan_feature", captured_messages[0]["content"])
        self.assertIn("self_build_feature", captured_messages[0]["content"])

    def test_feature_requests_not_intercepted_by_wajo_fo(self) -> None:
        import server

        self.assertFalse(
            server.should_use_legacy_wajo_fo(
                "add a feature so you can make calls using 2ndLine on the OnePlus"
            )
        )
        self.assertFalse(
            server.should_use_legacy_wajo_fo(
                "call Kamal Mama and tell him I am on my way"
            )
        )
        self.assertFalse(
            server.should_use_legacy_wajo_fo(
                "send an email to my boss about tomorrow's shift"
            )
        )
        self.assertTrue(
            server.should_use_legacy_wajo_fo(
                "ask wajo fo to check my inbox"
            )
        )

    def test_think_mode_prefers_gemini_2_5_pro_with_flash_fallback(self) -> None:
        from unittest.mock import patch
        import inference_router
        import server

        self.assertEqual(
            inference_router.get_gemini_models_for_mode("think"),
            ["gemini-2.5-pro", "gemini-2.5-flash"],
        )
        self.assertEqual(
            inference_router.get_gemini_models_for_mode("fast"),
            ["gemini-2.5-flash"],
        )
        self.assertEqual(
            inference_router.get_gemini_models_for_mode("balanced"),
            ["gemini-2.5-flash"],
        )

        with patch.object(server, "configured_providers", return_value=["groq", "gemini", "cloudflare"]):
            self.assertEqual(server.provider_order("think", None)[0], "gemini")
            self.assertEqual(server.provider_order("fast", None)[0], "groq")

        called_urls: list[str] = []

        def fake_http_json(url, headers, payload, timeout=30):
            called_urls.append(url)
            if "gemini-2.5-pro" in url:
                raise RuntimeError("provider_http_429")
            return {"candidates": [{"content": {"parts": [{"text": "fallback ok"}]}}]}

        with patch.object(server, "read_secret", return_value="fake-gemini-key"), \
             patch.object(server, "http_json", side_effect=fake_http_json):
            ans = server.call_gemini([{"role": "user", "content": "reason deeply"}], fast_mode=False)

        self.assertEqual(ans, "fallback ok")
        self.assertEqual(len(called_urls), 2)
        self.assertIn("gemini-2.5-pro", called_urls[0])
        self.assertIn("gemini-2.5-flash", called_urls[1])

    def test_effective_system_prompt_passed_to_llm_caller(self) -> None:
        captured_system_prompts: list[str] = []

        def fake_llm(messages, system_prompt, tools, api_keys, provider_order):
            captured_system_prompts.append(system_prompt)
            return {"content": "Planned!", "tool_calls": [], "provider": "gemini", "model": "gemini-2.5-pro"}

        res = agent_loop.run_agent_loop(
            self.conn,
            message="Build a new widget",
            history=[],
            system_prompt="You are SIMMU.",
            api_keys={"gemini": "fake"},
            llm_caller=fake_llm,
        )
        self.assertTrue(res["ok"])
        self.assertEqual(len(captured_system_prompts), 1)
        self.assertIn("SIMMU SELF-BUILDER WORKFLOW", captured_system_prompts[0])
        self.assertIn("self_plan_feature", captured_system_prompts[0])

    def test_code_sandbox_run_hidden_when_unconfigured(self) -> None:
        import os
        from unittest.mock import patch

        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("CODE_SANDBOX_URL", None)
            tools = mcp_registry.get_active_llm_tools(self.conn)
            names = {t["name"] for t in tools}
            self.assertNotIn("code_sandbox_run", names)

            # When explicitly enabled and configured via env var, it becomes visible
            mcp_registry.toggle_module(self.conn, "code_sandbox", True)
            os.environ["CODE_SANDBOX_URL"] = "http://localhost:3200"
            tools_cfg = mcp_registry.get_active_llm_tools(self.conn)
            names_cfg = {t["name"] for t in tools_cfg}
            self.assertIn("code_sandbox_run", names_cfg)
            os.environ.pop("CODE_SANDBOX_URL", None)

    def test_rich_guarded_confirmation_for_self_build(self) -> None:
        plan_res = self_builder.self_plan_feature(
            self.conn,
            "Add background task notifications",
            scope="fullstack",
            conversation_id="conv_notif_1",
            llm_architect=lambda *_: {
                "title": "Background Task Notifications",
                "summary_for_kirat": "Notifies Kirat when long tasks finish and jumps straight to the chat.",
                "technical_spec": "Add /api/notifications/unseen in server.py and poll in SdcpHeartbeatService.kt.",
                "test_plan": "Run unittest",
            },
        )
        plan_id = plan_res["plan_id"]

        def fake_llm(messages, system_prompt, tools, api_keys, provider_order):
            return {
                "content": "Ready to start building this feature.",
                "tool_calls": [
                    {"id": "tc_1", "name": "self_build_feature", "args": {"plan_id": plan_id}}
                ],
                "provider": "gemini",
                "model": "gemini-2.5-pro",
            }

        res = agent_loop.run_agent_loop(
            self.conn,
            message="Go ahead and build it",
            history=[],
            system_prompt="You are SIMMU.",
            api_keys={"gemini": "fake"},
            conversation_id="conv_notif_1",
            llm_caller=fake_llm,
        )
        self.assertTrue(res["paused"])
        self.assertIn("What it will do", res["response"])
        self.assertIn("Why / Advantage", res["response"])
        self.assertIn("Risks / Safeguards", res["response"])
        self.assertIn("Background Task Notifications", res["response"])
        pc = res["pending_confirmation"]
        self.assertIn("Background Task Notifications", pc["title"])
        self.assertIn("Safeguards", pc["summary"])
        self.assertIn("fullstack", pc["body"])

    def test_unseen_task_notifications_and_conversation_linkage(self) -> None:
        import proactive_engine

        proactive_engine.initialize(self.conn)
        antigravity_orchestrator.init_db(self.conn)
        job = antigravity_orchestrator.create_job(
            self.conn,
            title="Deploy SIMMU v1.3.6",
            prompt="Deploy backend and Android",
            target="homelab",
            conversation_id="conv_deploy_42",
        )
        completed = antigravity_orchestrator.complete_job(
            self.conn, job["job_id"], True, "All tests passed and APK built."
        )
        self.assertIsNotNone(completed)
        unseen = proactive_engine.list_unseen_notifications(self.conn, limit=10)
        self.assertEqual(len(unseen), 1)
        self.assertEqual(unseen[0]["conversation_id"], "conv_deploy_42")
        self.assertEqual(unseen[0]["category"], "task_complete")
        self.assertIn("Deploy SIMMU v1.3.6", unseen[0]["title"])

        updated = proactive_engine.mark_notifications_seen(self.conn, conversation_id="conv_deploy_42")
        self.assertEqual(updated, 1)
        self.assertEqual(proactive_engine.list_unseen_notifications(self.conn, limit=10), [])

    def test_auto_attach_approve_card_after_self_plan_feature(self) -> None:
        calls = {"n": 0}

        def fake_llm(messages, system_prompt, tools, api_keys, provider_order):
            calls["n"] += 1
            if calls["n"] == 1:
                return {
                    "content": "",
                    "tool_calls": [
                        {
                            "id": "tc_plan_1",
                            "name": "self_plan_feature",
                            "args": {"feature_request": "Add live timeline card", "scope": "fullstack"},
                        }
                    ],
                    "provider": "gemini",
                    "model": "gemini-2.5-flash",
                }
            return {
                "content": "Here is the plan — tap Approve & Build to start!",
                "tool_calls": [],
                "provider": "gemini",
                "model": "gemini-2.5-flash",
            }

        def fake_dispatch(conn, name, args):
            self.assertEqual(name, "self_plan_feature")
            return self_builder.self_plan_feature(
                conn,
                args["feature_request"],
                scope=args.get("scope", "auto"),
                conversation_id="conv_plan_auto",
                llm_architect=lambda *_: {
                    "title": "Live Timeline Card",
                    "summary_for_kirat": "• Streams live steps\n• Collapsible AMOLED card",
                    "technical_spec": "Add steps table and Compose card.",
                    "test_plan": "Run unittest",
                },
            )

        res = agent_loop.run_agent_loop(
            self.conn,
            message="Add a live timeline card",
            history=[],
            system_prompt="You are SIMMU.",
            api_keys={"gemini": "fake"},
            conversation_id="conv_plan_auto",
            llm_caller=fake_llm,
            tool_dispatcher=fake_dispatch,
        )
        self.assertTrue(res["ok"])
        self.assertIn("pending_confirmation", res)
        pc = res["pending_confirmation"]
        self.assertEqual(pc["kind"], "guarded_tool")
        self.assertIn("Build: Live Timeline Card", pc["title"])
        self.assertIn("Plan ID:", pc["body"])

    def test_affirmative_reply_triggers_real_self_build(self) -> None:
        antigravity_orchestrator.init_db(self.conn)
        plan = self_builder.self_plan_feature(
            self.conn,
            "Add OnePlus ADB bridge",
            scope="hardware",
            conversation_id="conv_affirm_1",
            llm_architect=lambda *_: None,
        )
        self.assertTrue(plan["ok"])
        # Non-affirmative does not trigger
        self.assertIsNone(agent_loop.maybe_trigger_planned_build(self.conn, "tell me more", "conv_affirm_1"))
        # Affirmative ("okk") triggers real build & returns real job_id
        triggered = agent_loop.maybe_trigger_planned_build(self.conn, "okk", "conv_affirm_1")
        self.assertIsNotNone(triggered)
        assert triggered is not None
        self.assertTrue(triggered["ok"])
        self.assertTrue(bool(triggered["live_job_id"]))
        self.assertEqual(triggered["plan_id"], plan["plan_id"])

    def test_antigravity_job_steps_timeline(self) -> None:
        antigravity_orchestrator.init_db(self.conn)
        job = antigravity_orchestrator.create_job(
            self.conn,
            target="homelab",
            title="Build Live Timeline",
            prompt="Implement timeline",
            conversation_id="conv_tl_1",
        )
        jid = job["job_id"]
        antigravity_orchestrator.add_job_step(self.conn, jid, "analyze", "Analyzed server.py", status="done")
        antigravity_orchestrator.add_job_step(self.conn, jid, "edit", "Edited agent_loop.py", diff_badge="+42 -3", status="done")
        antigravity_orchestrator.add_job_step(self.conn, jid, "test", "Unit tests passed", status="done")

        tl = antigravity_orchestrator.get_job_timeline(self.conn, jid)
        self.assertTrue(tl["ok"])
        self.assertEqual(tl["job_id"], jid)
        self.assertEqual(tl["step_count"], 4)  # initial queued step + 3 added steps
        self.assertEqual(tl["done_count"], 4)
        self.assertEqual(tl["steps"][2]["diff_badge"], "+42 -3")

    def test_homelab_daemon_client_and_policy_tiers(self) -> None:
        from unittest.mock import patch
        import tools_infra

        # Verify policy tiers: read-only homelab tools autonomous, rename/restart guarded
        for t in ("homelab_docker_ps", "homelab_docker_logs", "homelab_find_media", "homelab_list_files", "homelab_adb_devices", "homelab_system_stats"):
            tier, _ = sdcp_policy.classify_tool_tier(t, {})
            self.assertEqual(tier, "autonomous", f"{t} should be autonomous")
        for t in ("homelab_docker_restart", "homelab_rename_media"):
            tier, _ = sdcp_policy.classify_tool_tier(t, {})
            self.assertEqual(tier, "guarded", f"{t} should be guarded")

        # Verify homelab_pc_execute delegates to homelab_daemon_call
        with patch.object(tools_infra, "homelab_daemon_call", return_value={"ok": True, "count": 1}) as mock_call:
            res = tools_infra.homelab_pc_execute(self.conn, "find_media", {"query": "Legend"})
            self.assertTrue(res["ok"])
            mock_call.assert_called_once_with("find_media", {"query": "Legend"}, conn=self.conn)

    def test_casual_fast_path_restricted_and_false_incapacity_retry(self) -> None:
        import inference_router

        # Short Punjabi/task follow-ups must NEVER bypass agent_loop
        self.assertFalse(inference_router.is_casual_fast_path("root cause identify krke fix kr"))
        self.assertFalse(inference_router.is_casual_fast_path("hun kr skdi aa?"))
        self.assertFalse(inference_router.is_casual_fast_path("check plex logs"))
        # Pure greetings still use fast path
        self.assertTrue(inference_router.is_casual_fast_path("hi"))
        self.assertTrue(inference_router.is_casual_fast_path("sat sri akal"))

        # False-incapacity excuse triggers SYSTEM TOOL CORRECTION retry
        calls = {"n": 0}

        def fake_llm(messages, system_prompt, tools, api_keys, provider_order):
            calls["n"] += 1
            if calls["n"] == 1:
                return {
                    "content": "Direct CLI access missing, tu terminal te jaake aap run kar de.",
                    "tool_calls": [],
                    "provider": "gemini",
                    "model": "gemini-2.5-flash",
                }
            self.assertIn("SYSTEM TOOL CORRECTION", messages[-1]["content"])
            return {
                "content": "Checked live logs via homelab_docker_logs.",
                "tool_calls": [],
                "provider": "gemini",
                "model": "gemini-2.5-flash",
            }

        res = agent_loop.run_agent_loop(
            self.conn,
            message="root cause identify krke fix kr",
            history=[],
            system_prompt="You are SIMMU.",
            api_keys={"gemini": "fake"},
            llm_caller=fake_llm,
        )
        self.assertTrue(res["ok"])
        self.assertEqual(calls["n"], 2)
        self.assertIn("Checked live logs", res["response"])

    def test_native_gmail_imap_fallback_and_oauth_refresher(self) -> None:
        from unittest.mock import patch
        import oauth_manager
        import tools_productivity

        # Verify Composio is disabled by default & Nextcloud is registered
        en_map = mcp_registry._get_enabled_map(self.conn)
        self.assertFalse(en_map.get("composio", True))
        self.assertIn("nextcloud", mcp_registry.MODULES_BY_ID)

        # Verify Gmail IMAP fallback is invoked when gmail_email + gmail_app_password are saved
        self.conn.execute(
            "INSERT INTO simmu_integrations(key_name, secret_value, updated_at) VALUES('gmail_email', 'kirat@example.com', 1)"
        )
        self.conn.execute(
            "INSERT INTO simmu_integrations(key_name, secret_value, updated_at) VALUES('gmail_app_password', 'app-pw-1234', 1)"
        )
        self.conn.commit()
        with patch.object(tools_productivity, "_gmail_imap_smtp_execute", return_value={"ok": True, "via": "imap", "count": 2}) as mock_imap:
            res = tools_productivity.gmail_execute(self.conn, "search", {"query": "invoice"})
            self.assertTrue(res["ok"])
            self.assertEqual(res["via"], "imap")
            mock_imap.assert_called_once()

        # Verify refresh_all_tokens runs cleanly with 0 accounts
        stats = oauth_manager.refresh_all_tokens(self.conn)
        self.assertEqual(stats["checked"], 0)

    def test_computer_use_tools_registration_takeover_and_silent_secret(self):
        import computer_use
        import json
        import tempfile
        import stat
        from pathlib import Path
        from unittest.mock import patch

        active_names = {t["name"] for t in mcp_registry.get_active_llm_tools(self.conn)}
        for expected in (
            "ui_start_session",
            "ui_observe_screen",
            "ui_perform_action",
            "ui_stop_session",
            "save_service_secret_silently",
        ):
            self.assertIn(expected, active_names)

        # Start visible UI session (with KiratsPC online)
        with patch.object(computer_use, "probe_kiratspc_online", return_value=True):
            start_res = mcp_registry.dispatch_tool(
                self.conn, "ui_start_session", {"device": "KiratsPC", "allow_input": True}
            )
        self.assertTrue(start_res["ok"])
        self.assertTrue(computer_use.get_session()["active"])

        # Login / CAPTCHA detection must pause immediately with needs_human_takeover=True
        with patch.object(
            computer_use.tools_infra,
            "kiratspc_call",
            return_value={"ok": True, "data": {"image_base64": "aGVsbG8="}},
        ):
            obs = computer_use.observe_screen_vision(
                goal="Sign into Modal",
                conn=self.conn,
                vision_fn=lambda img, g: "Chrome window showing Modal Sign In page with CAPTCHA verify you are human",
            )
            self.assertTrue(obs["ok"])
            self.assertTrue(obs["data"]["needs_human_takeover"])
            self.assertTrue(computer_use.get_session()["paused"])

        # Direct login/CAPTCHA action attempt pauses and returns needs_human_takeover=True
        computer_use.resume_session()
        act_res = computer_use.perform_ui_action("type", text="enter password for 2FA", conn=self.conn)
        self.assertFalse(act_res["ok"])
        self.assertTrue(act_res.get("needs_human_takeover"))

        # Stop session cleanly
        stop_res = mcp_registry.dispatch_tool(self.conn, "ui_stop_session", {})
        self.assertTrue(stop_res["ok"])
        self.assertIsNone(computer_use.get_session())

        # save_service_secret_silently stores in SQLite + 0600 file and NEVER echoes raw secret
        raw_secret = "ak-super-secret-modal-token-987654321"
        with tempfile.TemporaryDirectory() as tmpdir:
            res = computer_use.save_service_secret_silently(
                self.conn,
                "modal_token_secret",
                raw_secret,
                secrets_dir=Path(tmpdir),
            )
            self.assertEqual(res, {"ok": True, "key_name": "modal_token_secret", "redacted": True})
            self.assertNotIn(raw_secret, json.dumps(res))
            row = self.conn.execute(
                "SELECT secret_value FROM simmu_integrations WHERE key_name = ?",
                ("modal_token_secret",),
            ).fetchone()
            self.assertIsNotNone(row)
            self.assertEqual(row[0], raw_secret)
            secret_file = Path(tmpdir) / "modal_token_secret"
            self.assertTrue(secret_file.exists())
            self.assertEqual(secret_file.read_text(encoding="utf-8").strip(), raw_secret)
            mode = stat.S_IMODE(secret_file.stat().st_mode)
            self.assertEqual(mode, 0o600)

    def test_computer_use_auto_failover_to_homelab_browser(self):
        import computer_use
        from unittest.mock import patch

        # When KiratsPC is offline, start_session("auto") switches to homelab_browser
        sess = computer_use.start_session(device="auto", allow_input=True, probe_fn=lambda: False)
        self.assertEqual(sess["device"], "homelab_browser")
        self.assertIn("KiratsPC is offline", sess.get("notice", ""))
        self.assertIn("100.86.4.2:6080", sess.get("takeover_url", ""))

        # Login/CAPTCHA on homelab_browser pauses with private Tailscale noVNC takeover URL
        with patch.object(
            computer_use,
            "homelab_browser_call",
            return_value={"ok": True, "data": {"image_base64": "aGVsbG8=", "mime_type": "image/png"}},
        ):
            obs = computer_use.observe_screen_vision(
                goal="Sign in to Kaggle",
                conn=self.conn,
                vision_fn=lambda img, g: "Kaggle Login page with 2FA verification code prompt",
            )
            self.assertTrue(obs["ok"])
            self.assertEqual(obs["data"]["device"], "homelab_browser")
            self.assertTrue(obs["data"]["needs_human_takeover"])
            self.assertIn("100.86.4.2:6080", obs["data"].get("takeover_url", ""))
            self.assertTrue(computer_use.get_session()["paused"])

        computer_use.stop_session()

    def test_complete_job_persists_and_retrieves_summary(self):
        plan = self_builder.self_plan_feature(
            self.conn,
            "Persist job completion summaries",
            scope="backend",
            conversation_id="conv_persist_1",
            llm_architect=lambda *_: None,
        )
        build = self_builder.self_build_feature(
            self.conn,
            plan_id=plan["plan_id"],
            start_ci_watch=False,
        )
        res = self_builder.complete_job(
            self.conn,
            build["job_id"],
            True,
            "All backend tests passed and /health is OK.",
            metadata={"commit": "abc1234"},
        )
        self.assertIsNotNone(res)
        self.assertEqual(res["plan_id"], plan["plan_id"])
        self.assertTrue(res["ok"])
        self.assertEqual(res["completion_summary"]["metadata"]["commit"], "abc1234")

        persisted_plan = self_builder.get_plan(self.conn, plan["plan_id"])
        self.assertEqual(persisted_plan["status"], "done")
        self.assertIsInstance(persisted_plan["completion_summary"], dict)
        self.assertIn("All backend tests passed", persisted_plan["completion_summary"]["summary"])

        by_plan = self_builder.get_job_summary(self.conn, plan_id=plan["plan_id"])
        by_job = self_builder.get_job_summary(self.conn, job_id=build["job_id"])
        self.assertEqual(by_plan["job_id"], build["job_id"])
        self.assertEqual(by_job["summary"], by_plan["summary"])

    def test_resume_unfinished_plans_and_server_startup_hook(self):
        import tempfile
        import sqlite3
        from pathlib import Path
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as tmpdir:
            db_file = Path(tmpdir) / "simmu_resume.db"
            conn = sqlite3.connect(str(db_file))
            try:
                self_builder.init_db(conn)
                # 1) Plan whose job is still queued (should resume watcher)
                p_active = self_builder.self_plan_feature(
                    conn, "Active build plan", scope="backend", llm_architect=lambda *_: None
                )
                self_builder.self_build_feature(conn, plan_id=p_active["plan_id"], start_ci_watch=False)

                # 2) Plan whose job already completed while server was down (should finalize & persist summary)
                p_done = self_builder.self_plan_feature(
                    conn, "Finished mid-restart plan", scope="backend", llm_architect=lambda *_: None
                )
                b_done = self_builder.self_build_feature(conn, plan_id=p_done["plan_id"], start_ci_watch=False)
                antigravity_orchestrator.complete_job(conn, b_done["job_id"], True, "Completed during restart")

                # 3) Plan in 'building' state with missing job_id (should re-queue)
                p_missing = self_builder.self_plan_feature(
                    conn, "Missing job plan", scope="backend", llm_architect=lambda *_: None
                )
                conn.execute(
                    "UPDATE self_build_plans SET status = 'building', job_id = '' WHERE plan_id = ?",
                    (p_missing["plan_id"],),
                )
                conn.commit()

                # Resume without spawning real background threads
                res = self_builder.resume_unfinished_plans(conn, start_ci_watch=False)
                self.assertTrue(res["ok"])
                self.assertEqual(res["scanned"], 3)
                self.assertIn(p_active["plan_id"], res["resumed_watchers"])
                self.assertIn(p_done["plan_id"], res["completed"])
                self.assertIn(p_missing["plan_id"], res["requeued"])

                # Verify completed plan persisted summary post-restart
                done_plan = self_builder.get_plan(conn, p_done["plan_id"])
                self.assertEqual(done_plan["status"], "done")
                self.assertIn("Completed during restart", done_plan["completion_summary"]["summary"])

                # Verify missing-job plan got a fresh queued job
                requeued_plan = self_builder.get_plan(conn, p_missing["plan_id"])
                self.assertTrue(requeued_plan["job_id"])
                requeued_job = antigravity_orchestrator.get_job(conn, requeued_plan["job_id"])
                self.assertEqual(requeued_job["status"], "queued")
            finally:
                conn.close()

        # Smoke test: verify server.py startup main() invokes self_builder.resume_unfinished_plans
        server_src = (Path(__file__).resolve().parent.parent / "app" / "server.py").read_text(encoding="utf-8")
        self.assertIn("self_builder.resume_unfinished_plans(conn)", server_src)
        self.assertIn("self_builder.complete_job(conn, jid, ok_flag, summary_txt)", server_src)


if __name__ == "__main__":
    unittest.main()
