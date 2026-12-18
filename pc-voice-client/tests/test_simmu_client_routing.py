import sys
import unittest
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP_DIR))

from simmu_client import select_chat_mode


class SmartRoutingTests(unittest.TestCase):
    def test_short_everyday_question_uses_fast_mode(self):
        self.assertEqual(select_chat_mode("What is the weather today?"), "fast")

    def test_complex_troubleshooting_uses_reasoning(self):
        self.assertEqual(
            select_chat_mode("Explain how to troubleshoot DNS failures step by step."),
            "reasoning",
        )

    def test_long_requests_use_reasoning(self):
        self.assertEqual(select_chat_mode("details " * 40), "reasoning")

    def test_mode_selection_is_case_insensitive(self):
        self.assertEqual(select_chat_mode("PLEASE EXPLAIN THIS"), "reasoning")


if __name__ == "__main__":
    unittest.main(verbosity=2)
