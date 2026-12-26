import hashlib
import json
import sqlite3
import sys
import tempfile
import threading
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))

import permission_sync
import server


class CrossDeviceSyncApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.old = (
            server.DB_PATH,
            server.QUICKDESK_DB_PATH,
            server.HUMAN_OVERRIDE_DB,
            server.SECRET_DIR,
        )
        server.DB_PATH = str(root / "simmu-sync-test.sqlite3")
        server.QUICKDESK_DB_PATH = str(root / "quickdesk-sync-test.sqlite3")
        server.HUMAN_OVERRIDE_DB = str(root / "override-sync-test.sqlite3")
        server.SECRET_DIR = root / "secrets"
        server.SECRET_DIR.mkdir()
        (server.SECRET_DIR / "quickdesk_execution_key").write_text("sync-test-key")
        (server.SECRET_DIR / "simmu_api_token").write_text("sync-admin-token")
        (server.SECRET_DIR / "simmu_vivobook_token").write_text("sync-vivobook-token")
        (server.SECRET_DIR / "simmu_s24_token").write_text("sync-s24-token")
        server.PAIR_ATTEMPTS = {}

        conn = sqlite3.connect(server.HUMAN_OVERRIDE_DB)
        conn.execute("CREATE TABLE settings(key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        conn.executemany(
            "INSERT INTO settings VALUES(?,?)",
            [
                ("lockdown", "false"),
                ("safe_mode", "true"),
                ("cap:device.read", "true"),
            ],
        )
        conn.commit()
        conn.close()

        # Pair KiratsPC, kirats-s24, and a Friend Session token
        pc_code = server.issue_pairing_code("KiratsPC")
        self.pc_token = server.consume_pairing_code(pc_code, "KiratsPC")
        s24_code = server.issue_pairing_code("kirats-s24")
        self.s24_token = server.consume_pairing_code(s24_code, "kirats-s24")
        friend_code = server.issue_pairing_code("Friend Session: Guest")
        self.friend_token = server.consume_pairing_code(friend_code, "Friend Session: Guest")

        self.pc_id = str(uuid.uuid4())
        self.s24_id = str(uuid.uuid4())

        self._start_server()

    def _start_server(self):
        self.httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}"

    def _stop_server(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join()

    def tearDown(self):
        self._stop_server()
        server.DB_PATH, server.QUICKDESK_DB_PATH, server.HUMAN_OVERRIDE_DB, server.SECRET_DIR = self.old
        self.tmp.cleanup()

    def _req(self, method: str, path: str, token: str, payload: dict | None = None):
        headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
        data = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(payload).encode("utf-8")
        req = Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except HTTPError as exc:
            raw = exc.read().decode("utf-8")
            return exc.code, json.loads(raw) if raw else {}

    def _heartbeat_pc(self, completed_commands=None):
        payload = {
            "device_id": self.pc_id,
            "name": "KiratsPC",
            "platform": "Windows",
            "agent_version": "1.0.0",
            "inventory": {"hostname": "KiratsPC", "os": "Windows"},
            "capabilities": ["pc.control"],
        }
        if completed_commands is not None:
            payload["completed_commands"] = completed_commands
        return self._req("POST", "/v1/sdcp/heartbeat", self.pc_token, payload)

    def _heartbeat_s24(self, token=None, name="kirats-s24", completed_commands=None):
        payload = {
            "device_id": self.s24_id,
            "name": name,
            "platform": "Android",
            "agent_version": "1.0.0",
            "inventory": {"android_model": "SM-S921W", "battery_level": 88},
            "capabilities": ["phone.call"],
        }
        if completed_commands is not None:
            payload["completed_commands"] = completed_commands
        return self._req("POST", "/v1/sdcp/heartbeat", token or self.s24_token, payload)

    def test_kiratspc_queues_phone_call_delivered_in_s24_heartbeat_and_completed(self):
        # KiratsPC queues phone.call targeting kirats-s24 (default Level 2 Standard allows it)
        code, body = self._req(
            "POST",
            "/v1/sdcp/commands",
            self.pc_token,
            {
                "target_device": "kirats-s24",
                "command": "phone.call",
                "args": {"target": "Mom", "speakerphone": True},
            },
        )
        self.assertEqual(code, 201)
        cmd = body["command"]
        self.assertEqual(cmd["command"], "phone.call")
        self.assertEqual(cmd["target_device"], "kirats-s24")
        self.assertEqual(cmd["source_device"], "KiratsPC")
        self.assertEqual(cmd["args"], {"target": "Mom", "speakerphone": True})
        cmd_id = cmd["command_id"]

        # kirats-s24 heartbeat (also works with legacy simmu_s24_token alias!) receives pending_commands
        hb_code, hb = self._heartbeat_s24(token="sync-s24-token", name="kirats-s24")
        self.assertEqual(hb_code, 201)
        self.assertEqual(len(hb["pending_commands"]), 1)
        delivered = hb["pending_commands"][0]
        self.assertEqual(delivered["command_id"], cmd_id)
        self.assertEqual(delivered["command"], "phone.call")
        self.assertEqual(delivered["args"], {"target": "Mom", "speakerphone": True})
        self.assertEqual(delivered["status"], "delivered")

        # Next heartbeat must NOT re-deliver the same command
        hb_code2, hb2 = self._heartbeat_s24()
        self.assertEqual(hb_code2, 201)
        self.assertEqual(hb2["pending_commands"], [])

        # kirats-s24 marks command completed cleanly
        done_code, done = self._req(
            "POST",
            f"/v1/sdcp/commands/{cmd_id}/complete",
            self.s24_token,
            {"status": "completed", "result": {"dialed": "Mom", "speakerphone": True}},
        )
        self.assertEqual(done_code, 200)
        self.assertEqual(done["status"], "completed")

        # KiratsPC can read back the completed command status and result
        get_code, status = self._req("GET", f"/v1/sdcp/commands/{cmd_id}", self.pc_token)
        self.assertEqual(get_code, 200)
        self.assertEqual(status["status"], "completed")
        self.assertEqual(status["result"], {"dialed": "Mom", "speakerphone": True})

    def test_s24_queues_pc_commands_enforcing_permission_levels_and_inline_heartbeat_ack(self):
        # At default Level 2, pc.open_app and pc.close_app succeed
        code, open_res = self._req(
            "POST",
            "/v1/sdcp/commands",
            self.s24_token,
            {"target_device": "KiratsPC", "command": "pc.open_app", "args": {"app": "spotify"}},
        )
        self.assertEqual(code, 201)
        open_id = open_res["command"]["command_id"]

        code, close_res = self._req(
            "POST",
            "/v1/sdcp/commands",
            self.s24_token,
            {"target_device": "KiratsPC", "command": "pc.close_app", "args": {"app": "notepad", "force": True}},
        )
        self.assertEqual(code, 201)
        close_id = close_res["command"]["command_id"]

        # Elevated PC commands require Level 3 and are rejected at Level 2
        for cmd_name, args in (
            ("pc.restart", {"delay_seconds": 5}),
            ("pc.shutdown", {"delay_seconds": 10}),
            ("pc.registry.set", {"path": r"HKCU\Software\Simmu", "name": "Mode", "value": "On"}),
            ("pc.shell", {"command": "Get-Date"}),
        ):
            code, err = self._req(
                "POST",
                "/v1/sdcp/commands",
                self.s24_token,
                {"target_device": "KiratsPC", "command": cmd_name, "args": args},
            )
            self.assertEqual(code, 403, f"expected 403 for {cmd_name}")
            self.assertEqual(err["error"], "insufficient_permission_level")
            self.assertEqual(err["required_level"], 3)

        # Master controller kirats-s24 raises level to 3 (Elevated System)
        pcode, perm = self._req("POST", "/v1/permissions", self.s24_token, {"level": 3, "reason": "maintenance"})
        self.assertEqual(pcode, 200)
        self.assertEqual(perm["level"], 3)
        self.assertEqual(perm["level_name"], "Free")

        # Now all 4 elevated commands succeed
        elevated_ids = []
        for cmd_name, args in (
            ("pc.restart", {"delay_seconds": 5}),
            ("pc.shutdown", {"delay_seconds": 10}),
            ("pc.registry.set", {"path": r"HKCU\Software\Simmu", "name": "Mode", "value": "On"}),
            ("pc.shell", {"command": "Get-Date"}),
        ):
            code, res = self._req(
                "POST",
                "/v1/sdcp/commands",
                self.s24_token,
                {"target_device": "KiratsPC", "command": cmd_name, "args": args},
            )
            self.assertEqual(code, 201, f"expected 201 for {cmd_name}: {res}")
            elevated_ids.append(res["command"]["command_id"])

        # Elevated shell requires Level 4
        code, err = self._req(
            "POST",
            "/v1/sdcp/commands",
            self.s24_token,
            {"target_device": "KiratsPC", "command": "pc.shell", "args": {"command": "sfc /scannow", "elevated": True}},
        )
        self.assertEqual(code, 403)
        self.assertEqual(err["required_level"], 4)

        # KiratsPC heartbeat receives all 6 pending commands in FIFO order
        hb_code, hb = self._heartbeat_pc()
        self.assertEqual(hb_code, 201)
        got_ids = [item["command_id"] for item in hb["pending_commands"]]
        self.assertEqual(got_ids, [open_id, close_id] + elevated_ids)

        # KiratsPC acknowledges completion inline on next heartbeat
        hb_code2, hb2 = self._heartbeat_pc(
            completed_commands=[
                {"command_id": open_id, "status": "completed", "result": {"pid": 1234}},
                {"command_id": close_id, "status": "failed", "error_code": "process_not_running"},
            ]
        )
        self.assertEqual(hb_code2, 201)
        self.assertEqual(hb2["pending_commands"], [])
        self.assertEqual(len(hb2["acknowledged_commands"]), 2)

        _, st1 = self._req("GET", f"/v1/sdcp/commands/{open_id}", self.s24_token)
        self.assertEqual(st1["status"], "completed")
        self.assertEqual(st1["result"], {"pid": 1234})
        _, st2 = self._req("GET", f"/v1/sdcp/commands/{close_id}", self.s24_token)
        self.assertEqual(st2["status"], "failed")
        self.assertEqual(st2["error_code"], "process_not_running")

    def test_owner_chat_can_queue_pc_commands_and_friend_session_is_blocked(self):
        # Owner chat slash command queues pc.open_app
        code, body = self._req(
            "POST",
            "/v1/chat",
            self.s24_token,
            {"conversation_id": "owner-ops", "message": "/pc open vscode"},
        )
        self.assertEqual(code, 200)
        self.assertEqual(body["queued_command"]["command"], "pc.open_app")
        self.assertEqual(body["queued_command"]["args"]["app"], "vscode")

        # Friend session cannot queue commands
        fcode, ferr = self._req(
            "POST",
            "/v1/sdcp/commands",
            self.friend_token,
            {"target_device": "kirats-s24", "command": "phone.call", "args": {"target": "Mom"}},
        )
        self.assertEqual(fcode, 403)
        self.assertEqual(ferr["error"], "friend_session_not_allowed")

    def test_four_level_permission_sync_master_enforcement_and_level4_auto_revert(self):
        # KiratsPC can read permissions but CANNOT modify them
        gcode, p_pc = self._req("GET", "/v1/permissions", self.pc_token)
        self.assertEqual(gcode, 200)
        self.assertEqual(p_pc["level"], 2)
        self.assertEqual(p_pc["master_device"], "kirats-s24")
        self.assertFalse(p_pc["is_master_controller"])
        self.assertEqual(p_pc["level4_remaining_seconds"], 0)

        for method in ("POST", "PUT", "PATCH"):
            code, err = self._req(method, "/v1/permissions", self.pc_token, {"level": 4})
            self.assertEqual(code, 403)
            self.assertEqual(err["error"], "master_controller_required")

        # kirats-s24 sets Level 1 (Read-Only) -> phone.call blocked
        code, p1 = self._req("PUT", "/v1/permissions", self.s24_token, {"level": 1})
        self.assertEqual(code, 200)
        self.assertEqual(p1["level"], 1)
        self.assertEqual(p1["level_name"], "Restricted")
        self.assertTrue(p1["is_master_controller"])

        bcode, berr = self._req(
            "POST",
            "/v1/sdcp/commands",
            self.pc_token,
            {"target_device": "kirats-s24", "command": "phone.call", "args": {"target": "Mom"}},
        )
        self.assertEqual(bcode, 403)
        self.assertEqual(berr["error"], "insufficient_permission_level")

        # Exceeding strict 300s TTL for Level 4 is rejected
        bad_code, bad_err = self._req(
            "POST",
            "/v1/permissions",
            self.s24_token,
            {"level": 4, "ttl_seconds": 301},
        )
        self.assertEqual(bad_code, 400)
        self.assertEqual(bad_err["error"], "level4_ttl_must_be_1_to_300_seconds")

        # kirats-s24 elevates from Level 1 -> Level 4 (Max Override, 300s)
        code, p4 = self._req("PATCH", "/v1/permissions", self.s24_token, {"level": 4, "reason": "urgent fix"})
        self.assertEqual(code, 200)
        self.assertEqual(p4["level"], 4)
        self.assertEqual(p4["level_name"], "God Mode")
        self.assertEqual(p4["previous_level"], 1)
        self.assertTrue(p4["level4_active"])
        self.assertIsNotNone(p4["level4_expires_at"])
        self.assertGreater(p4["level4_remaining_seconds"], 290)
        self.assertLessEqual(p4["level4_remaining_seconds"], 300)

        # KiratsPC sees Level 4 + remaining seconds
        _, p_pc4 = self._req("GET", "/v1/permissions", self.pc_token)
        self.assertEqual(p_pc4["level"], 4)
        self.assertEqual(p_pc4["level4_expires_at"], p4["level4_expires_at"])
        self.assertGreater(p_pc4["level4_remaining_seconds"], 290)

        # Refreshing Level 4 keeps previous_level = 1 (never becomes 4)
        _, p4_refresh = self._req("POST", "/v1/permissions", self.s24_token, {"level": 4})
        self.assertEqual(p4_refresh["previous_level"], 1)

        # Simulate expiry past level4_expires_at -> automatically reverts to previous_level (1)
        past = (datetime.now(timezone.utc) - timedelta(seconds=5)).isoformat()
        conn = server.db_connect()
        try:
            conn.execute("UPDATE simmu_permission_state SET level4_expires_at=? WHERE singleton=1", (past,))
            conn.commit()
        finally:
            conn.close()

        _, reverted = self._req("GET", "/v1/permissions", self.pc_token)
        self.assertEqual(reverted["level"], 1)
        self.assertEqual(reverted["level_name"], "Restricted")
        self.assertFalse(reverted["level4_active"])
        self.assertIsNone(reverted["level4_expires_at"])
        self.assertEqual(reverted["level4_remaining_seconds"], 0)

    def test_conversation_history_persists_across_devices_and_restart(self):
        conv_id = "shared-s24-pc-thread"

        # Turn 1 from kirats-s24 (clock query works deterministically without external LLM calls)
        c1, r1 = self._req(
            "POST",
            "/v1/chat",
            self.s24_token,
            {"conversation_id": conv_id, "message": "What time is it?"},
        )
        self.assertEqual(c1, 200)
        self.assertEqual(r1["conversation_id"], conv_id)
        self.assertTrue(r1["persisted"])

        # Turn 2 from KiratsPC on same conversation_id
        c2, r2 = self._req(
            "POST",
            "/v1/chat",
            self.pc_token,
            {"conversation_id": conv_id, "message": "Remember that my PC is KiratsPC"},
        )
        self.assertEqual(c2, 200)
        self.assertEqual(r2["conversation_id"], conv_id)

        # Restart HTTP server to simulate container restart
        self._stop_server()
        self._start_server()

        # Both S24 and KiratsPC can fetch full persisted history after restart
        code, convo = self._req("GET", f"/v1/conversations/{conv_id}", self.pc_token)
        self.assertEqual(code, 200)
        self.assertTrue(convo["exists"])
        self.assertEqual(convo["message_count"], 4)
        self.assertEqual(len(convo["messages"]), 4)
        self.assertEqual([m["role"] for m in convo["messages"]], ["user", "assistant", "user", "assistant"])
        self.assertEqual(convo["messages"][0]["source_device"], "kirats-s24")
        self.assertEqual(convo["messages"][2]["source_device"], "KiratsPC")

        # Incremental sync using after_id
        second_id = convo["messages"][1]["id"]
        inc_code, inc = self._req("GET", f"/v1/conversations/{conv_id}?after_id={second_id}", self.s24_token)
        self.assertEqual(inc_code, 200)
        self.assertEqual(len(inc["messages"]), 2)
        self.assertEqual(inc["messages"][0]["content"], "Remember that my PC is KiratsPC")

        # Listing conversations includes shared thread
        lcode, listing = self._req("GET", "/v1/conversations", self.s24_token)
        self.assertEqual(lcode, 200)
        ids = [item["conversation_id"] for item in listing["conversations"]]
        self.assertIn(conv_id, ids)

        # Friend session cannot read owner conversations
        fcode, ferr = self._req("GET", f"/v1/conversations/{conv_id}", self.friend_token)
        self.assertEqual(fcode, 403)
        self.assertEqual(ferr["error"], "friend_session_not_allowed")

        # Delete conversation cleans up cleanly
        dcode, dres = self._req("DELETE", f"/v1/conversations/{conv_id}", self.s24_token)
        self.assertEqual(dcode, 200)
        self.assertEqual(dres["deleted_messages"], 4)


if __name__ == "__main__":
    unittest.main()
