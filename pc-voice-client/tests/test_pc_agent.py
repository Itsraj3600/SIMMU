import unittest
from unittest.mock import patch
import pc_agent


class ReadOnlyAgentTests(unittest.TestCase):
    def test_unknown_text_is_not_executed(self):
        self.assertIsNone(pc_agent.handle_command("run powershell and delete files"))

    def test_status_alias_is_allowlisted(self):
        with patch.object(pc_agent, "system_status", return_value="OK") as fn:
            self.assertEqual(pc_agent.handle_command("  PC   STATUS "), "OK")
            fn.assert_called_once()

    def test_process_alias(self):
        with patch.object(pc_agent, "running_processes", return_value="proc") as fn:
            self.assertEqual(pc_agent.handle_command("list running processes"), "proc")
            fn.assert_called_once()

    def test_help_is_read_only(self):
        result = pc_agent.handle_command("pc help")
        self.assertIn("No shell commands", result)
        self.assertIn("system changes are available", result.lower())

    def test_unapproved_variant_does_not_match(self):
        self.assertIsNone(pc_agent.handle_command("launch chrome"))

    def test_safe_open_actions_are_exact_allowlist_only(self):
        self.assertTrue(pc_agent.is_supported_action("OPEN    CALCULATOR"))
        self.assertFalse(pc_agent.is_supported_action("open powershell"))
        self.assertFalse(pc_agent.is_supported_action("open C:\\Windows\\System32\\calc.exe"))

    def test_safe_open_uses_windows_shell_execute_without_a_command_shell(self):
        with patch.object(pc_agent.os, "startfile", create=True) as start:
            result = pc_agent.execute_safe_action("open calculator")
        self.assertEqual(result, "Opening Calculator.")
        start.assert_called_once_with("calc.exe")

    def test_safe_actions_are_not_exposed_through_read_only_bridge(self):
        self.assertFalse(pc_agent.is_supported_command("open calculator"))

    def test_unknown_action_is_not_executed(self):
        with patch.object(pc_agent.os, "startfile", create=True) as start:
            self.assertIsNone(pc_agent.execute_safe_action("delete all files"))
        start.assert_not_called()


if __name__ == "__main__":
    unittest.main()
