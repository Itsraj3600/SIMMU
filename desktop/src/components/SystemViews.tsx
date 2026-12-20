import { useEffect, useState } from "react";
import { invoke } from "@tauri-apps/api/core";
import { enable, disable, isEnabled } from "@tauri-apps/plugin-autostart";
import {
  Server,
  Shield,
  Lock,
  KeyRound,
  Cpu,
  HardDrive,
  RefreshCw,
  Check,
  X,
  Smartphone,
  Clock,
} from "lucide-react";
import type { DaemonStatus, PendingLocalApproval } from "../api/simmuApi";

export function RunnerView({
  daemon,
  approvals,
  onRefresh,
}: {
  daemon: DaemonStatus | null;
  approvals: PendingLocalApproval[];
  onRefresh: () => void;
}) {
  const [stats, setStats] = useState<any>(null);

  async function loadStats() {
    try {
      const s = await invoke("get_local_system_stats");
      setStats(s);
    } catch {
      // ignore
    }
  }

  useEffect(() => {
    loadStats();
  }, []);

  async function resolve(id: string, approve: boolean) {
    await invoke("resolve_local_approval", { id, approve });
    onRefresh();
  }

  return (
    <div className="flex-1 overflow-y-auto p-6 bg-black space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-semibold text-zinc-100">Homelab & KiratsPC Runner</h2>
          <p className="text-xs text-zinc-400">
            Tailscale-only PC Control Daemon (never binds to 0.0.0.0)
          </p>
        </div>
        <button
          onClick={() => {
            onRefresh();
            loadStats();
          }}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#0D0F13] border border-[#1E2430] text-xs text-zinc-300 hover:text-white"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          <span>Refresh</span>
        </button>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
        <div className="p-4 rounded-xl bg-[#0D0F13] border border-[#1E2430] space-y-1">
          <div className="flex items-center gap-2 text-xs text-zinc-400">
            <Server className="w-3.5 h-3.5 text-[#3B82F6]" />
            <span>Bound Interfaces</span>
          </div>
          <div className="text-xs font-mono text-emerald-400">
            {daemon?.bound_addresses?.join(", ") || "Starting..."}
          </div>
        </div>
        <div className="p-4 rounded-xl bg-[#0D0F13] border border-[#1E2430] space-y-1">
          <div className="flex items-center gap-2 text-xs text-zinc-400">
            <Cpu className="w-3.5 h-3.5 text-[#3B82F6]" />
            <span>CPU & RAM</span>
          </div>
          <div className="text-sm font-mono text-zinc-100">
            {stats
              ? `${stats.cpu_percent}% CPU • ${Math.round(stats.memory_used_mb / 1024)} / ${Math.round(
                  stats.memory_total_mb / 1024
                )} GB`
              : "Loading..."}
          </div>
        </div>
        <div className="p-4 rounded-xl bg-[#0D0F13] border border-[#1E2430] space-y-1">
          <div className="flex items-center gap-2 text-xs text-zinc-400">
            <HardDrive className="w-3.5 h-3.5 text-[#3B82F6]" />
            <span>GPU</span>
          </div>
          <div className="text-xs font-mono text-zinc-200 truncate">
            {stats?.gpu || "Detecting..."}
          </div>
        </div>
      </div>

      <div className="space-y-3">
        <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-500">
          Guarded Action Queue ({approvals.length})
        </h3>
        {approvals.length === 0 ? (
          <div className="p-6 rounded-xl bg-[#0D0F13] border border-[#1E2430] text-xs text-zinc-500 text-center">
            No guarded PC actions queued. Requests from Galaxy S24 / simmu-api appear here in real time.
          </div>
        ) : (
          approvals.map((a) => (
            <div
              key={a.id}
              className="p-4 rounded-xl bg-[#0D0F13] border border-[#1E2430] flex items-center justify-between gap-4"
            >
              <div className="min-w-0">
                <div className="text-sm font-medium text-zinc-100">{a.summary}</div>
                <div className="text-[11px] font-mono text-zinc-500">
                  {a.tool} • peer {a.peer_ip} • {a.status}
                </div>
              </div>
              {a.status === "pending" && (
                <div className="flex items-center gap-2 shrink-0">
                  <button
                    onClick={() => resolve(a.id, true)}
                    className="flex items-center gap-1 px-3 py-1.5 rounded-lg bg-[#3B82F6] text-white text-xs"
                  >
                    <Check className="w-3.5 h-3.5" />
                    Approve
                  </button>
                  <button
                    onClick={() => resolve(a.id, false)}
                    className="flex items-center gap-1 px-3 py-1.5 rounded-lg bg-black border border-[#1E2430] text-zinc-300 text-xs"
                  >
                    <X className="w-3.5 h-3.5" />
                    Deny
                  </button>
                </div>
              )}
            </div>
          ))
        )}
      </div>
    </div>
  );
}

export function PermissionsView() {
  return (
    <div className="flex-1 overflow-y-auto p-6 bg-black space-y-5">
      <div>
        <h2 className="text-lg font-semibold text-zinc-100">3-Tier PC Security Policy</h2>
        <p className="text-xs text-zinc-400">
          Enforced natively inside Simmu.exe on every Tailscale request.
        </p>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="p-4 rounded-xl bg-[#0D0F13] border border-emerald-500/30 space-y-2">
          <div className="flex items-center gap-2 text-xs font-semibold text-emerald-400">
            <Shield className="w-4 h-4" />
            <span>Tier 1: Autonomous (Instant)</span>
          </div>
          <ul className="text-xs text-zinc-400 space-y-1 list-disc list-inside">
            <li>System stats (CPU, RAM, GPU, disks, processes)</li>
            <li>List / search / read files in user dirs</li>
            <li>Desktop screenshot (PNG)</li>
            <li>Read / set clipboard</li>
            <li>Media play/pause/volume</li>
            <li>Open URLs & launch apps</li>
            <li>Check active foreground window</li>
          </ul>
        </div>
        <div className="p-4 rounded-xl bg-[#0D0F13] border border-amber-500/30 space-y-2">
          <div className="flex items-center gap-2 text-xs font-semibold text-amber-400">
            <Shield className="w-4 h-4" />
            <span>Tier 2: Guarded (Inline Approve)</span>
          </div>
          <ul className="text-xs text-zinc-400 space-y-1 list-disc list-inside">
            <li>Arbitrary PowerShell / CMD commands</li>
            <li>Close / kill running apps</li>
            <li>Move / write / delete files</li>
            <li>Mouse & keyboard UI automation</li>
            <li>Lock / sleep / restart / shutdown PC</li>
            <li>Trigger Antigravity / Git builds</li>
          </ul>
        </div>
        <div className="p-4 rounded-xl bg-[#0D0F13] border border-red-500/30 space-y-2">
          <div className="flex items-center gap-2 text-xs font-semibold text-red-400">
            <Lock className="w-4 h-4" />
            <span>Tier 3: Hard-Restricted (Blocked)</span>
          </div>
          <ul className="text-xs text-zinc-400 space-y-1 list-disc list-inside">
            <li>Credential dumping (LSASS, SAM, Mimikatz)</li>
            <li>Registry security tampering</li>
            <li>Disk formatting / DiskPart wiping</li>
            <li>Disabling Windows Defender or Firewall</li>
          </ul>
        </div>
      </div>
    </div>
  );
}

export function SettingsView({ onTokenSaved }: { onTokenSaved: () => void }) {
  const [deviceToken, setDeviceToken] = useState("");
  const [maintToken, setMaintToken] = useState("");
  const [autostart, setAutostart] = useState(false);
  const [statusMsg, setStatusMsg] = useState("");

  useEffect(() => {
    isEnabled().then(setAutostart).catch(() => {});
  }, []);

  async function saveDeviceToken() {
    if (!deviceToken.trim()) return;
    await invoke("set_device_token", { token: deviceToken.trim() });
    setDeviceToken("");
    setStatusMsg("SIMMU Device Bearer token saved in Windows Credential Manager.");
    onTokenSaved();
  }

  async function saveMaintToken() {
    if (!maintToken.trim()) return;
    await invoke("set_maintenance_token", { token: maintToken.trim() });
    setMaintToken("");
    setStatusMsg("windows_maintenance_token saved in Windows Credential Manager.");
    onTokenSaved();
  }

  async function toggleAutostart() {
    try {
      if (autostart) {
        await disable();
        setAutostart(false);
      } else {
        await enable();
        setAutostart(true);
      }
    } catch (e: any) {
      setStatusMsg(`Autostart error: ${e?.message || e}`);
    }
  }

  return (
    <div className="flex-1 overflow-y-auto p-6 bg-black space-y-6 max-w-2xl">
      <div>
        <h2 className="text-lg font-semibold text-zinc-100">Settings & Windows Credential Manager</h2>
        <p className="text-xs text-zinc-400">
          Tokens are encrypted natively in Windows Credential Manager — never stored in plain text.
        </p>
      </div>

      {statusMsg && (
        <div className="p-3 rounded-lg bg-[#3B82F6]/15 border border-[#3B82F6]/40 text-xs text-[#93C5FD]">
          {statusMsg}
        </div>
      )}

      <div className="p-4 rounded-xl bg-[#0D0F13] border border-[#1E2430] space-y-3">
        <div className="flex items-center gap-2 text-xs font-semibold text-zinc-200">
          <KeyRound className="w-4 h-4 text-[#3B82F6]" />
          <span>SIMMU Device Bearer Token (https://simmu.kirxt.xyz)</span>
        </div>
        <div className="flex gap-2">
          <input
            type="password"
            value={deviceToken}
            onChange={(e) => setDeviceToken(e.target.value)}
            placeholder="Paste SIMMU Device Bearer token..."
            className="flex-1 px-3 py-2 rounded-lg bg-black border border-[#1E2430] text-xs text-zinc-100 focus:outline-none focus:border-[#3B82F6]"
          />
          <button
            onClick={saveDeviceToken}
            className="px-4 py-2 rounded-lg bg-[#3B82F6] hover:bg-blue-500 text-white text-xs font-medium"
          >
            Save
          </button>
        </div>
      </div>

      <div className="p-4 rounded-xl bg-[#0D0F13] border border-[#1E2430] space-y-3">
        <div className="flex items-center gap-2 text-xs font-semibold text-zinc-200">
          <Lock className="w-4 h-4 text-[#3B82F6]" />
          <span>Tailscale PC Daemon Token (windows_maintenance_token)</span>
        </div>
        <div className="flex gap-2">
          <input
            type="password"
            value={maintToken}
            onChange={(e) => setMaintToken(e.target.value)}
            placeholder="Paste windows_maintenance_token secret..."
            className="flex-1 px-3 py-2 rounded-lg bg-black border border-[#1E2430] text-xs text-zinc-100 focus:outline-none focus:border-[#3B82F6]"
          />
          <button
            onClick={saveMaintToken}
            className="px-4 py-2 rounded-lg bg-[#3B82F6] hover:bg-blue-500 text-white text-xs font-medium"
          >
            Save
          </button>
        </div>
      </div>

      <div className="p-4 rounded-xl bg-[#0D0F13] border border-[#1E2430] flex items-center justify-between">
        <div>
          <div className="text-sm font-medium text-zinc-100">Start with Windows</div>
          <div className="text-xs text-zinc-500">
            Launch Simmu Desktop silently to the system tray on login
          </div>
        </div>
        <button
          onClick={toggleAutostart}
          className={`w-11 h-6 rounded-full transition-colors p-0.5 ${
            autostart ? "bg-[#3B82F6]" : "bg-zinc-800"
          }`}
        >
          <div
            className={`w-5 h-5 rounded-full bg-white transition-transform ${
              autostart ? "translate-x-5" : "translate-x-0"
            }`}
          />
        </button>
      </div>
    </div>
  );
}

export function SimpleSectionView({
  title,
  subtitle,
  icon,
}: {
  title: string;
  subtitle: string;
  icon: "tasks" | "devices" | "vault";
}) {
  const Icon = icon === "tasks" ? Clock : icon === "devices" ? Smartphone : Lock;
  return (
    <div className="flex-1 overflow-y-auto p-6 bg-black space-y-4">
      <div className="flex items-center gap-3">
        <div className="w-9 h-9 rounded-lg bg-[#0D0F13] border border-[#1E2430] flex items-center justify-center">
          <Icon className="w-4 h-4 text-[#3B82F6]" />
        </div>
        <div>
          <h2 className="text-lg font-semibold text-zinc-100">{title}</h2>
          <p className="text-xs text-zinc-400">{subtitle}</p>
        </div>
      </div>
      <div className="p-5 rounded-xl bg-[#0D0F13] border border-[#1E2430] text-xs text-zinc-400">
        Connected to <span className="font-mono text-[#93C5FD]">https://simmu.kirxt.xyz</span>. Configure your SIMMU Device Bearer token in Settings to sync live records.
      </div>
    </div>
  );
}
