#!/usr/bin/env python3
"""Unit tests for OnePlus USB ADB 2ndLine outbound calling & call-bridge status."""
from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "app") not in sys.path:
    sys.path.insert(0, str(ROOT / "app"))
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import mcp_registry
import simmu_bt_call_bridge
import simmu_mail


class OutboundCallBridgeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.mail_dir = Path(self.tmp.name)
        self._orig_mail_dir = simmu_mail.MAIL_AUDIO_DIR
        self._orig_queue = simmu_mail.OUTBOUND_QUEUE_PATH
        self._orig_status = simmu_mail.BRIDGE_STATUS_PATH
        simmu_mail.MAIL_AUDIO_DIR = self.mail_dir
        simmu_mail.OUTBOUND_QUEUE_PATH = self.mail_dir / "outbound_queue.json"
        simmu_mail.BRIDGE_STATUS_PATH = self.mail_dir / "bridge_status.json"
        self.conn = sqlite3.connect(":memory:")

    def tearDown(self) -> None:
        self.conn.close()
        simmu_mail.MAIL_AUDIO_DIR = self._orig_mail_dir
        simmu_mail.OUTBOUND_QUEUE_PATH = self._orig_queue
        simmu_mail.BRIDGE_STATUS_PATH = self._orig_status
        self.tmp.cleanup()

    def test_bridge_status_missing(self) -> None:
        st = simmu_mail.get_bridge_status()
        self.assertTrue(st["ok"])
        self.assertFalse(st["bridge_online"])
        self.assertFalse(st["adb_connected"])
        self.assertEqual(st["pending_calls"], 0)

    def test_bridge_status_fresh_and_stale(self) -> None:
        simmu_mail.BRIDGE_STATUS_PATH.write_text(
            json.dumps({
                "adb_connected": True,
                "device_serial": "ROP7AIJNLJ5XX47P",
                "device_model": "IV2201",
                "device_codename": "OP555BL1",
                "secondline_package": "com.enflick.android.tn2ndLine",
                "secondline_installed": True,
                "bt_mac": "48_74_12_48_61_80",
                "updated_at": time.time(),
            }),
            encoding="utf-8",
        )
        fresh = simmu_mail.get_bridge_status(stale_after_sec=45.0)
        self.assertTrue(fresh["bridge_online"])
        self.assertTrue(fresh["adb_connected"])
        self.assertTrue(fresh["secondline_installed"])
        self.assertEqual(fresh["device_serial"], "ROP7AIJNLJ5XX47P")

        simmu_mail.BRIDGE_STATUS_PATH.write_text(
            json.dumps({"adb_connected": True, "updated_at": time.time() - 120.0}),
            encoding="utf-8",
        )
        stale = simmu_mail.get_bridge_status(stale_after_sec=45.0)
        self.assertFalse(stale["bridge_online"])
        self.assertFalse(stale["adb_connected"])

    def test_queue_outbound_call_and_mcp_tools(self) -> None:
        res = simmu_mail.queue_outbound_call(self.conn, "807-555-1234", "Ask if dinner is ready")
        self.assertTrue(res["ok"])
        self.assertTrue(res["queued"])
        self.assertEqual(res["job"]["number"], "+18075551234")
        self.assertIn("bridge_status", res)
        self.assertEqual(res["bridge_status"]["pending_calls"], 1)

        st_mcp = mcp_registry.dispatch_tool(self.conn, "simmu_call_bridge_status", {})
        self.assertTrue(st_mcp["ok"])
        self.assertEqual(st_mcp["pending_calls"], 1)

    def test_detect_oneplus_adb_device_skips_wireless(self) -> None:
        fake_devices = (
            "List of devices attached\n"
            "192.168.1.50:5555      device product:sabrina model:Chromecast device:sabrina transport_id:2\n"
            "ROP7AIJNLJ5XX47P       device usb:1-1 product:IV2201_IND model:IV2201 device:OP555BL1 transport_id:9\n"
        )
        with mock.patch.object(
            simmu_bt_call_bridge,
            "_run",
            side_effect=[fake_devices, "package:com.enflick.android.tn2ndLine\n"],
        ):
            info = simmu_bt_call_bridge.detect_oneplus_adb_device()
        self.assertTrue(info["adb_connected"])
        self.assertEqual(info["device_serial"], "ROP7AIJNLJ5XX47P")
        self.assertEqual(info["device_model"], "IV2201")
        self.assertTrue(info["secondline_installed"])

    def test_dial_2ndline_adb_uses_serial(self) -> None:
        fake_res = mock.Mock(returncode=0)
        with mock.patch.object(simmu_bt_call_bridge.subprocess, "run", return_value=fake_res) as m_run:
            ok = simmu_bt_call_bridge.dial_2ndline_adb("+1 (807) 555-1234", serial="ROP7AIJNLJ5XX47P")
        self.assertTrue(ok)
        self.assertEqual(m_run.call_count, 2)
        dial_cmd = m_run.call_args_list[1].args[0]
        self.assertEqual(
            dial_cmd,
            [
                "adb", "-s", "ROP7AIJNLJ5XX47P", "shell", "am", "start",
                "-a", "android.intent.action.CALL", "-d", "tel:+18075551234",
                "-p", "com.enflick.android.tn2ndLine",
            ],
        )


if __name__ == "__main__":
    unittest.main()
