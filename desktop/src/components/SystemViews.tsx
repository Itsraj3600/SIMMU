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
  Mic,
  ShieldCheck,
  Palette,
  Flame,
} from "lucide-react";
import {
  fetchPermissionLevel,
  setSyncedPermissionLevel,
  type AccentTheme,
  type AdminSetupStatus,
  type DaemonStatus,
  type PendingLocalApproval,
  type WakeWordStatus,
} from "../api/simmuApi";

const PERM_LEVELS = [
  {
    level: 1,
    name: "1 Restricted",
    desc: "Read-only stats & files. All actions require explicit approval.",
    color: "text-zinc-300 border-zinc-700",
  },
  {
    level: 2,
    name: "2 Normal",
    desc: "Autonomous read/media/apps. Guarded approval for shell, files, power.",
    color: "text-[#93C5FD] border-[#3B82F6]/50",
  },
  {
    level: 3,
    name: "3 Free",
    desc: "Expanded automation with inline confirmation for destructive actions.",
    color: "text-emerald-300 border-emerald-500/50",
  },
  {
    level: 4,
    name: "4 God Mode",
    desc: "Auto-executes elevated PC tools (PowerShell, UI automation, Admin) without prompts.",
    color: "text-amber-300 border-amber-500/50",
  },
];

const ACCENT_THEMES: { id: AccentTheme; label: string; swatch: string }[] = [
  { id: "cobalt", label: "Cobalt", swatch: "#3B82F6" },
  { id: "emerald", label: "Emerald", swatch: "#10B981" },
  { id: "violet", label: "Violet", swatch: "#8B5CF6" },
  { id: "amber", label: "Amber", swatch: "#F59E0B" },
  { id: "rose", label: "Rose", swatch: "#F43F5E" },
  { id: "oled", label: "Pure OLED", swatch: "#E4E4E7" },
];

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
          <h2 className="font-display text-lg font-semibold text-zinc-100">
            KiratsPC Control Daemon (:18877)
          </h2>
          <p className="text-xs text-zinc-400">
            Bound on 0.0.0.0:18877 • Token-protected • Firewall restricted to 100.86.4.2 (kirxt-homelab)
          </p>
        </div>
        <button
          onClick={() => {
            onRefresh();
            loadStats();
          }}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#090B0F] hairline text-xs text-zinc-300 hover:text-white"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          <span>Refresh</span>
        </button>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
        <div className="p-4 rounded-xl bg-[#090B0F] hairline space-y-1">
          <div className="flex items-center gap-2 text-xs text-zinc-400">
            <Server className="w-3.5 h-3.5 text-[var(--accent)]" />
            <span>Daemon Binding</span>
          </div>
          <div className="text-xs font-mono text-emerald-400">
            {daemon?.bound_addresses?.join(", ") || "Starting..."}
          </div>
          <div className="text-[11px] font-mono text-zinc-500">
            Tailscale: {daemon?.tailscale_ip || "100.98.67.23"}
          </div>
        </div>
        <div className="p-4 rounded-xl bg-[#090B0F] hairline space-y-1">
          <div className="flex items-center gap-2 text-xs text-zinc-400">
            <Cpu className="w-3.5 h-3.5 text-[var(--accent)]" />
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
        <div className="p-4 rounded-xl bg-[#090B0F] hairline space-y-1">
          <div className="flex items-center gap-2 text-xs text-zinc-400">
            <HardDrive className="w-3.5 h-3.5 text-[var(--accent)]" />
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
          <div className="p-6 rounded-xl bg-[#090B0F] hairline text-xs text-zinc-500 text-center">
            No guarded PC actions queued. Requests from Galaxy S24 / simmu-api appear here in real time.
          </div>
        ) : (
          approvals.map((a) => (
            <div
              key={a.id}
              className="p-4 rounded-xl bg-[#090B0F] hairline flex items-center justify-between gap-4"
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
                    className="flex items-center gap-1 px-3 py-1.5 rounded-lg bg-[var(--accent)] text-white text-xs"
                  >
                    <Check className="w-3.5 h-3.5" />
                    Approve
                  </button>
                  <button
                    onClick={() => resolve(a.id, false)}
                    className="flex items-center gap-1 px-3 py-1.5 rounded-lg bg-black hairline text-zinc-300 text-xs"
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

export function PermissionsView({
  approvals,
  onRefresh,
}: {
  approvals: PendingLocalApproval[];
  onRefresh: () => void;
}) {
  const [level, setLevel] = useState<number>(2);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    fetchPermissionLevel().then(setLevel);
  }, []);

  async function selectLevel(lvl: number) {
    setSaving(true);
    setLevel(lvl);
    await setSyncedPermissionLevel(lvl);
    onRefresh();
    setSaving(false);
  }

  async function resolve(id: string, approve: boolean) {
    await invoke("resolve_local_approval", { id, approve });
    onRefresh();
  }

  return (
    <div className="flex-1 overflow-y-auto p-6 bg-black space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="font-display text-lg font-semibold text-zinc-100">
            Permissions & Approvals (4-Level Engine)
          </h2>
          <p className="text-xs text-zinc-400">
            Live synced across KiratsPC, Galaxy S24, and kirxt-homelab.
          </p>
        </div>
        {saving && <span className="text-xs text-[#93C5FD] font-mono">Syncing...</span>}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-3">
        {PERM_LEVELS.map((p) => {
          const active = level === p.level;
          return (
            <button
              key={p.level}
              onClick={() => selectLevel(p.level)}
              className={`p-4 rounded-xl text-left transition-all space-y-2 ${
                active
                  ? "bg-[var(--accent-soft)] border border-[var(--accent-border)]"
                  : "bg-[#090B0F] hairline hover:border-zinc-700"
              }`}
            >
              <div className="flex items-center justify-between">
                <span className={`text-xs font-semibold ${active ? "text-white" : "text-zinc-200"}`}>
                  {p.name}
                </span>
                {p.level === 4 ? (
                  <Flame className="w-4 h-4 text-amber-400" />
                ) : (
                  <Shield className="w-4 h-4 text-[var(--accent)]" />
                )}
              </div>
              <p className="text-[11px] text-zinc-400 leading-relaxed">{p.desc}</p>
            </button>
          );
        })}
      </div>

      <div className="space-y-3">
        <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-500">
          Pending PC Approvals ({approvals.filter((a) => a.status === "pending").length})
        </h3>
        {approvals.length === 0 ? (
          <div className="p-5 rounded-xl bg-[#090B0F] hairline text-xs text-zinc-500">
            No pending approvals. In Level 4 God Mode, privileged tools execute automatically.
          </div>
        ) : (
          approvals.map((a) => (
            <div
              key={a.id}
              className="p-4 rounded-xl bg-[#090B0F] hairline flex items-center justify-between gap-4"
            >
              <div>
                <div className="text-sm font-medium text-zinc-100">{a.summary}</div>
                <div className="text-[11px] font-mono text-zinc-500">
                  {a.tool} • {a.status}
                </div>
              </div>
              {a.status === "pending" && (
                <div className="flex items-center gap-2">
                  <button
                    onClick={() => resolve(a.id, true)}
                    className="px-3 py-1.5 rounded-lg bg-[var(--accent)] text-white text-xs"
                  >
                    Approve
                  </button>
                  <button
                    onClick={() => resolve(a.id, false)}
                    className="px-3 py-1.5 rounded-lg bg-black hairline text-zinc-300 text-xs"
                  >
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

export function SettingsView({
  onTokenSaved,
  accent,
  onAccentChange,
  wakeStatus,
  onToggleWake,
}: {
  onTokenSaved: () => void;
  accent: AccentTheme;
  onAccentChange: (theme: AccentTheme) => void;
  wakeStatus: WakeWordStatus | null;
  onToggleWake: () => void;
}) {
  const [deviceToken, setDeviceToken] = useState("");
  const [maintToken, setMaintToken] = useState("");
  const [autostart, setAutostart] = useState(false);
  const [adminSetup, setAdminSetup] = useState<AdminSetupStatus | null>(null);
  const [installingAdmin, setInstallingAdmin] = useState(false);
  const [statusMsg, setStatusMsg] = useState("");

  useEffect(() => {
    isEnabled().then(setAutostart).catch(() => {});
    invoke<AdminSetupStatus>("check_admin_setup").then(setAdminSetup).catch(() => {});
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

  async function installAdminDaemon() {
    setInstallingAdmin(true);
    try {
      const res = await invoke<AdminSetupStatus>("install_admin_task_and_firewall");
      setAdminSetup(res);
      setStatusMsg("Installed SimmuDesktopAdminDaemon (RunLevel Highest) & Homelab Firewall rule.");
    } catch (e: any) {
      setStatusMsg(`Admin setup error: ${e?.message || e}`);
    } finally {
      setInstallingAdmin(false);
    }
  }

  return (
    <div className="flex-1 overflow-y-auto p-6 bg-black space-y-6 max-w-2xl">
      <div>
        <h2 className="font-display text-lg font-semibold text-zinc-100">
          Settings & System Controls
        </h2>
        <p className="text-xs text-zinc-400">
          Pure AMOLED theming, Wake Word, elevated Scheduled Task, and Windows Credential Manager.
        </p>
      </div>

      {statusMsg && (
        <div className="p-3 rounded-lg bg-[var(--accent-soft)] border border-[var(--accent-border)] text-xs text-zinc-100">
          {statusMsg}
        </div>
      )}

      {/* Accent Themes & Pure OLED */}
      <div className="p-4 rounded-xl bg-[#090B0F] hairline space-y-3">
        <div className="flex items-center gap-2 text-xs font-semibold text-zinc-200">
          <Palette className="w-4 h-4 text-[var(--accent)]" />
          <span>Accent Theme & Pure OLED</span>
        </div>
        <div className="flex flex-wrap gap-2">
          {ACCENT_THEMES.map((t) => (
            <button
              key={t.id}
              onClick={() => onAccentChange(t.id)}
              className={`flex items-center gap-2 px-3 py-1.5 rounded-lg text-xs transition-all ${
                accent === t.id
                  ? "bg-black border border-[var(--accent-border)] text-white"
                  : "bg-black hairline text-zinc-400 hover:text-zinc-200"
              }`}
            >
              <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: t.swatch }} />
              <span>{t.label}</span>
            </button>
          ))}
        </div>
      </div>

      {/* Wake Word Toggle */}
      <div className="p-4 rounded-xl bg-[#090B0F] hairline flex items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 text-sm font-medium text-zinc-100">
            <Mic className="w-4 h-4 text-[var(--accent)]" />
            <span>Local Wake Word ("Hi Simmu")</span>
          </div>
          <div className="text-xs text-zinc-500 mt-0.5">
            {wakeStatus?.status_text || "Offline sherpa-onnx listener"}
          </div>
        </div>
        <button
          onClick={onToggleWake}
          className={`w-11 h-6 rounded-full transition-colors p-0.5 ${
            wakeStatus?.enabled ? "bg-[var(--accent)]" : "bg-zinc-800"
          }`}
        >
          <div
            className={`w-5 h-5 rounded-full bg-white transition-transform ${
              wakeStatus?.enabled ? "translate-x-5" : "translate-x-0"
            }`}
          />
        </button>
      </div>

      {/* Elevated Scheduled Task & Firewall */}
      <div className="p-4 rounded-xl bg-[#090B0F] hairline space-y-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 text-xs font-semibold text-zinc-200">
            <ShieldCheck className="w-4 h-4 text-[var(--accent)]" />
            <span>Elevated Auto-Start & Firewall (SimmuDesktopAdminDaemon)</span>
          </div>
          <span className="text-[10px] font-mono text-zinc-400">
            {adminSetup?.task_installed && adminSetup?.firewall_configured ? "ACTIVE" : "SETUP NEEDED"}
          </span>
        </div>
        <p className="text-xs text-zinc-400">{adminSetup?.detail || "Checking Windows Task Scheduler..."}</p>
        <button
          onClick={installAdminDaemon}
          disabled={installingAdmin}
          className="px-3.5 py-2 rounded-lg bg-[var(--accent)] hover:brightness-110 disabled:opacity-50 text-white text-xs font-medium"
        >
          {installingAdmin ? "Configuring..." : "Install Admin Daemon Task & Homelab Firewall"}
        </button>
      </div>

      {/* Tokens */}
      <div className="p-4 rounded-xl bg-[#090B0F] hairline space-y-3">
        <div className="flex items-center gap-2 text-xs font-semibold text-zinc-200">
          <KeyRound className="w-4 h-4 text-[var(--accent)]" />
          <span>SIMMU Device Bearer Token (https://simmu.kirxt.xyz)</span>
        </div>
        <div className="flex gap-2">
          <input
            type="password"
            value={deviceToken}
            onChange={(e) => setDeviceToken(e.target.value)}
            placeholder="Paste SIMMU Device Bearer token..."
            className="flex-1 px-3 py-2 rounded-lg bg-black hairline text-xs text-zinc-100 focus:outline-none focus:border-[var(--accent)]"
          />
          <button
            onClick={saveDeviceToken}
            className="px-4 py-2 rounded-lg bg-[var(--accent)] hover:brightness-110 text-white text-xs font-medium"
          >
            Save
          </button>
        </div>
      </div>

      <div className="p-4 rounded-xl bg-[#090B0F] hairline space-y-3">
        <div className="flex items-center gap-2 text-xs font-semibold text-zinc-200">
          <Lock className="w-4 h-4 text-[var(--accent)]" />
          <span>PC Daemon Token (windows_maintenance_token)</span>
        </div>
        <div className="flex gap-2">
          <input
            type="password"
            value={maintToken}
            onChange={(e) => setMaintToken(e.target.value)}
            placeholder="Paste windows_maintenance_token secret..."
            className="flex-1 px-3 py-2 rounded-lg bg-black hairline text-xs text-zinc-100 focus:outline-none focus:border-[var(--accent)]"
          />
          <button
            onClick={saveMaintToken}
            className="px-4 py-2 rounded-lg bg-[var(--accent)] hover:brightness-110 text-white text-xs font-medium"
          >
            Save
          </button>
        </div>
      </div>

      <div className="p-4 rounded-xl bg-[#090B0F] hairline flex items-center justify-between">
        <div>
          <div className="text-sm font-medium text-zinc-100">Standard User Autostart</div>
          <div className="text-xs text-zinc-500">
            Fallback login launcher (use Admin Daemon Task above for RunLevel Highest)
          </div>
        </div>
        <button
          onClick={toggleAutostart}
          className={`w-11 h-6 rounded-full transition-colors p-0.5 ${
            autostart ? "bg-[var(--accent)]" : "bg-zinc-800"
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
  icon: "devices" | "vault";
}) {
  const Icon = icon === "devices" ? Smartphone : Lock;
  return (
    <div className="flex-1 overflow-y-auto p-6 bg-black space-y-4">
      <div className="flex items-center gap-3">
        <div className="w-9 h-9 rounded-lg bg-[#090B0F] hairline flex items-center justify-center">
          <Icon className="w-4 h-4 text-[var(--accent)]" />
        </div>
        <div>
          <h2 className="font-display text-lg font-semibold text-zinc-100">{title}</h2>
          <p className="text-xs text-zinc-400">{subtitle}</p>
        </div>
      </div>
      {icon === "devices" ? (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          {[
            { name: "KiratsPC", role: "Windows 11 Desktop + :18877 Daemon", ip: "100.98.67.23", online: true },
            { name: "Galaxy S24", role: "Android v1.3.9 (SDCP)", ip: "Tailscale Mesh", online: true },
            { name: "kirxt-homelab", role: "simmu-api & Docker Host", ip: "100.86.4.2", online: true },
          ].map((d) => (
            <div key={d.name} className="p-4 rounded-xl bg-[#090B0F] hairline space-y-1">
              <div className="flex items-center justify-between">
                <span className="text-sm font-semibold text-zinc-100">{d.name}</span>
                <span className="w-2 h-2 rounded-full bg-emerald-400" />
              </div>
              <div className="text-xs text-zinc-400">{d.role}</div>
              <div className="text-[11px] font-mono text-zinc-500">{d.ip}</div>
            </div>
          ))}
        </div>
      ) : (
        <div className="p-5 rounded-xl bg-[#090B0F] hairline text-xs text-zinc-400 space-y-2">
          <div>
            Credentials are stored natively in <span className="text-zinc-200 font-medium">Windows Credential Manager</span> (`xyz.kirxt.simmu.desktop`) and synced over TLS with <span className="font-mono text-[#93C5FD]">https://simmu.kirxt.xyz</span>.
          </div>
        </div>
      )}
    </div>
  );
}
