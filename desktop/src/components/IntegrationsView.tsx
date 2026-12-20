import { useEffect, useState } from "react";
import { RefreshCw, CheckCircle2, XCircle, ExternalLink } from "lucide-react";
import {
  fetchIntegrations,
  toggleIntegration,
  testIntegration,
  startOAuthSignIn,
  type IntegrationItem,
} from "../api/simmuApi";

export function IntegrationsView() {
  const [items, setItems] = useState<IntegrationItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [testingId, setTestingId] = useState<string | null>(null);
  const [testResults, setTestResults] = useState<Record<string, { ok: boolean; msg: string }>>({});

  async function load() {
    setLoading(true);
    const list = await fetchIntegrations();
    setItems(list);
    setLoading(false);
  }

  useEffect(() => {
    load();
  }, []);

  async function handleToggle(item: IntegrationItem) {
    const next = !item.enabled;
    setItems((prev) => prev.map((x) => (x.id === item.id ? { ...x, enabled: next } : x)));
    try {
      await toggleIntegration(item.id, next);
    } catch {
      // keep optimistic state if offline
    }
  }

  async function handleTest(id: string) {
    setTestingId(id);
    try {
      const res = await testIntegration(id);
      setTestResults((prev) => ({
        ...prev,
        [id]: { ok: res?.ok !== false, msg: res?.message || "Connected" },
      }));
    } catch (e: any) {
      setTestResults((prev) => ({
        ...prev,
        [id]: { ok: false, msg: e?.message || "Failed" },
      }));
    } finally {
      setTestingId(null);
    }
  }

  return (
    <div className="flex-1 overflow-y-auto p-6 bg-black space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-lg font-semibold text-zinc-100">Integrations Manager</h2>
          <p className="text-xs text-zinc-400">
            {items.length} connectors synced with simmu.kirxt.xyz
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={() => startOAuthSignIn("google")}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#0D0F13] hover:bg-[#131720] border border-[#1E2430] hover:border-[#3B82F6]/60 text-xs font-medium text-zinc-100"
          >
            <ExternalLink className="w-3.5 h-3.5 text-[#3B82F6]" />
            <span>Sign in with Google</span>
          </button>
          <button
            onClick={() => startOAuthSignIn("microsoft")}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#0D0F13] hover:bg-[#131720] border border-[#1E2430] hover:border-[#3B82F6]/60 text-xs font-medium text-zinc-100"
          >
            <ExternalLink className="w-3.5 h-3.5 text-[#3B82F6]" />
            <span>Sign in with Microsoft</span>
          </button>
          <button
            onClick={() => startOAuthSignIn("github")}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#0D0F13] hover:bg-[#131720] border border-[#1E2430] hover:border-[#3B82F6]/60 text-xs font-medium text-zinc-100"
          >
            <ExternalLink className="w-3.5 h-3.5 text-[#3B82F6]" />
            <span>Sign in with GitHub</span>
          </button>
          <button
            onClick={load}
            className="p-2 rounded-lg bg-[#0D0F13] border border-[#1E2430] text-zinc-400 hover:text-zinc-100"
            title="Refresh integrations"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
        {items.map((item) => {
          const testRes = testResults[item.id];
          return (
            <div
              key={item.id}
              className="p-3.5 rounded-xl bg-[#0D0F13] border border-[#1E2430] flex flex-col justify-between gap-3"
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="text-sm font-medium text-zinc-100">{item.name}</div>
                  <div className="text-[11px] text-zinc-500">{item.category}</div>
                </div>
                <button
                  onClick={() => handleToggle(item)}
                  className={`w-10 h-5 rounded-full transition-colors p-0.5 ${
                    item.enabled ? "bg-[#3B82F6]" : "bg-zinc-800"
                  }`}
                >
                  <div
                    className={`w-4 h-4 rounded-full bg-white transition-transform ${
                      item.enabled ? "translate-x-5" : "translate-x-0"
                    }`}
                  />
                </button>
              </div>

              <div className="flex items-center justify-between gap-2 pt-1 border-t border-[#1E2430]/70">
                <button
                  onClick={() => handleTest(item.id)}
                  disabled={testingId === item.id}
                  className="text-[11px] font-medium text-[#93C5FD] hover:text-white transition-colors"
                >
                  {testingId === item.id ? "Testing..." : "Test Connection"}
                </button>
                {testRes && (
                  <span
                    className={`flex items-center gap-1 text-[11px] ${
                      testRes.ok ? "text-emerald-400" : "text-red-400"
                    }`}
                  >
                    {testRes.ok ? (
                      <CheckCircle2 className="w-3.5 h-3.5" />
                    ) : (
                      <XCircle className="w-3.5 h-3.5" />
                    )}
                    <span className="truncate max-w-[120px]">{testRes.msg}</span>
                  </span>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
