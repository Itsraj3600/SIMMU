import sqlite3
import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

import tools_infra
import mcp_registry
import vault_store
import inference_router


class TestToolsInfraAndFreeProviders(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")

    def tearDown(self):
        self.conn.close()

    def test_homelab_sandbox_run_python(self):
        res = tools_infra.homelab_sandbox_run(self.conn, {"code": "print(2 + 2)", "language": "python"})
        self.assertTrue(res["ok"])
        self.assertEqual(res["stdout"].strip(), "4")
        self.assertEqual(res["sandbox"], "homelab_local")

    def test_homelab_sandbox_blocks_dangerous_commands(self):
        res = tools_infra.homelab_sandbox_run(self.conn, {"code": "rm -rf /", "language": "bash"})
        self.assertFalse(res["ok"])
        self.assertIn("Blocked", res["error"])

    def test_cloud_gpu_tools_report_missing_keys_cleanly(self):
        k = tools_infra.kaggle_gpu_run(self.conn, {"kernel_slug": "u/k"})
        self.assertFalse(k["ok"])
        self.assertTrue(k.get("missing_key"))

        m = tools_infra.modal_gpu_run(self.conn, {"code": "print(1)"})
        self.assertFalse(m["ok"])
        self.assertTrue(m.get("missing_key"))

        e = tools_infra.e2b_sandbox_run(self.conn, {"template": "base"})
        self.assertFalse(e["ok"])
        self.assertTrue(e.get("missing_key"))

    def test_list_missing_free_service_keys_and_vault_roundtrip(self):
        vault_store.set_service_key(self.conn, "cerebras_api_key", "test-cerebras-secret")
        res = tools_infra.list_missing_free_service_keys(self.conn)
        self.assertTrue(res["ok"])
        configured_services = {x["service"] for x in res["configured"]}
        self.assertIn("cerebras", configured_services)
        # Ensure secret value is never leaked
        self.assertNotIn("test-cerebras-secret", str(res))

    def test_mcp_registry_registers_gpu_and_sandbox_tools(self):
        all_tool_names = {t["name"] for s in mcp_registry.MODULE_DEFINITIONS for t in s.get("tools", [])}
        for expected in (
            "homelab_sandbox_run",
            "kaggle_gpu_run",
            "modal_gpu_run",
            "e2b_sandbox_run",
            "list_missing_free_service_keys",
        ):
            self.assertIn(expected, all_tool_names)

    def test_six_free_llm_providers_registered(self):
        for prov in ("openrouter", "cerebras", "sambanova", "mistral", "huggingface", "github_models"):
            self.assertIn(prov, inference_router.FREE_LLM_PROVIDERS)
            self.assertIn(prov, inference_router.ZERO_COST_PROVIDERS)
        order = inference_router.resolve_provider_order("cerebras")
        self.assertEqual(order[0], "cerebras")


if __name__ == "__main__":
    unittest.main()
