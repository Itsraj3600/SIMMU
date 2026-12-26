import { getCurrentWindow } from "@tauri-apps/api/window";
import { Minus, Square, X, ShieldCheck, Radio, Mic, MicOff } from "lucide-react";
import type { DaemonStatus, WakeWordStatus } from "../api/simmuApi";

interface TitleBarProps {
  daemon: DaemonStatus | null;
  wakeStatus: WakeWordStatus | null;
  onToggleWake: () => void;
}

export function TitleBar({ daemon, wakeStatus, onToggleWake }: TitleBarProps) {
  const win = getCurrentWindow();

  return (
    <header
      data-tauri-drag-region
      className="h-10 bg-black hairline-b flex items-center justify-between px-3 select-none shrink-0"
    >
      <div className="flex items-center gap-2.5 pointer-events-none">
        <img
          src="/simmu-avatar.png"
          alt="Simmu"
          className="w-5 h-5 rounded-full object-cover ring-1 ring-[var(--accent-border)]"
        />
        <span className="font-display text-xs font-bold tracking-wider uppercase text-zinc-100">
          Simmu 2.0
        </span>
        <span className="text-[11px] text-zinc-500 font-mono">Desktop</span>
      </div>

      <div className="flex items-center gap-2">
        <button
          onClick={onToggleWake}
          title={wakeStatus?.status_text || "Toggle Wake Word"}
          className={`hidden sm:flex items-center gap-1.5 px-2.5 py-0.5 rounded-full hairline text-[11px] transition-colors ${
            wakeStatus?.enabled
              ? "bg-[var(--accent-soft)] border-[var(--accent-border)] text-zinc-100"
              : "bg-[#090B0F] text-zinc-500 hover:text-zinc-300"
          }`}
        >
          {wakeStatus?.enabled ? (
            <Mic className="w-3 h-3 text-[var(--accent)]" />
          ) : (
            <MicOff className="w-3 h-3" />
          )}
          <span>Hi Simmu</span>
        </button>

        <div className="hidden sm:flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-[#090B0F] hairline text-[11px] font-mono text-zinc-400">
          <Radio
            className={`w-3 h-3 ${
              daemon?.running ? "text-emerald-400" : "text-amber-400"
            }`}
          />
          <span>
            {daemon?.tailscale_ip
              ? `${daemon.tailscale_ip}:${daemon.port}`
              : "0.0.0.0:18877"}
          </span>
          {daemon?.token_configured && (
            <ShieldCheck className="w-3 h-3 text-[var(--accent)] ml-0.5" />
          )}
        </div>

        <span className="hidden md:inline text-[10px] font-mono text-zinc-500 px-1.5 py-0.5 rounded bg-[#090B0F] hairline">
          Alt+Space
        </span>

        <div className="flex items-center gap-0.5">
          <button
            onClick={() => win.minimize()}
            title="Minimize"
            className="w-8 h-7 flex items-center justify-center rounded hover:bg-[#090B0F] text-zinc-400 hover:text-zinc-100 transition-colors"
          >
            <Minus className="w-3.5 h-3.5" />
          </button>
          <button
            onClick={() => win.toggleMaximize()}
            title="Maximize"
            className="w-8 h-7 flex items-center justify-center rounded hover:bg-[#090B0F] text-zinc-400 hover:text-zinc-100 transition-colors"
          >
            <Square className="w-3 h-3" />
          </button>
          <button
            onClick={() => win.close()}
            title="Minimize to Tray (keeps :18877 daemon & Wake Word alive)"
            className="w-8 h-7 flex items-center justify-center rounded hover:bg-red-500/20 text-zinc-400 hover:text-red-400 transition-colors"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>
    </header>
  );
}
