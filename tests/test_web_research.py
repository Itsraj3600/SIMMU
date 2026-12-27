import unittest
from unittest.mock import patch, MagicMock
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

import web_research
import integrations
import agent_loop


class TestWebResearchAndClockGuard(unittest.TestCase):
    def test_extract_urls_deduplicates_and_strips_punctuation(self):
        msg = "Check https://example.com/a, https://example.com/a. and https://example.org/b)!"
        urls = web_research.extract_urls(msg)
        self.assertEqual(urls, ["https://example.com/a", "https://example.org/b"])

    @patch("web_research.urlopen")
    def test_fetch_jina_markdown_returns_markdown(self, mock_urlopen):
        mock_resp = MagicMock()
        mock_resp.read.return_value = b"# Hello Markdown\nContent here"
        mock_resp.__enter__.return_value = mock_resp
        mock_urlopen.return_value = mock_resp

        res = web_research.fetch_jina_markdown("https://example.com")
        self.assertIn("# Hello Markdown", res)

    @patch("web_research.urlopen")
    def test_fetch_jina_markdown_falls_back_to_direct_http(self, mock_urlopen):
        mock_resp = MagicMock()
        mock_resp.read.return_value = b"<html><body><h1>Fallback Title</h1><script>x=1</script></body></html>"
        mock_resp.__enter__.return_value = mock_resp
        # First two attempts (Jina + retry) fail; third attempt (direct HTTP) succeeds
        mock_urlopen.side_effect = [OSError("jina down"), OSError("jina down"), mock_resp]

        res = web_research.fetch_jina_markdown("https://example.com")
        self.assertEqual(res, "Fallback Title")

    def test_direct_clock_response_does_not_hijack_tasks_or_urls(self):
        self.assertIsNone(integrations.direct_clock_response("check the time in the logs for docker error"))
        self.assertIsNone(integrations.direct_clock_response("what time is it? also read https://example.com"))
        self.assertIsNone(integrations.direct_clock_response("spend time in Toronto with me"))
        ans = integrations.direct_clock_response("what time is it")
        self.assertIsNotNone(ans)
        self.assertIn("Today is", ans)

    def test_validate_timestamp_drift(self):
        import time
        ok, skew = agent_loop.validate_timestamp_drift(time.time())
        self.assertTrue(ok)
        self.assertLess(skew, 5.0)
        ok_bad, _ = agent_loop.validate_timestamp_drift(time.time() - 9999)
        self.assertFalse(ok_bad)


if __name__ == "__main__":
    unittest.main()
