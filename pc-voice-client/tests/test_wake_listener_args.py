import unittest

from wake_listener import parse_args


class WakeListenerArgsTests(unittest.TestCase):
    def test_default_mode_is_wake(self):
        args = parse_args([])
        self.assertFalse(args.active)
        self.assertIsNone(args.config)

    def test_active_session_mode_is_explicit(self):
        args = parse_args(["--active"])
        self.assertTrue(args.active)


if __name__ == "__main__":
    unittest.main()
