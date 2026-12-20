import { getCurrentWindow } from "@tauri-apps/api/window";
import { Minus, Square, X, ShieldCheck, Radio } from "lucide-react";
import type { DaemonStatus } from "../api/simmuApi";

interface TitleBarProps {
  daemon: DaemonStatus | null;
}

export function TitleBar({ daemon }: TitleBarProps) {
  const win = getCurrentWindow();

  return (
    <header
      data-tauri-drag-region
      className="h-10 bg-black border-b border-[#1E2430] flex items-center justify-between px-3 select-none shrink-0"
    >
      <div className="flex items-center gap-2.5 pointer-events-none">
        <div className="w-2.5 h-2.5 rounded-full bg-[#3B82F6] shadow-[0_0_8px_#3B82F6]" />
        <span className="text-xs font-semibold tracking-wider uppercase text-zinc-100">
          Simmu 2.0
        </span>
        <span className="text-[11px] text-zinc-500 font-mono">Desktop</span>
      </div>

      <div className="flex items-center gap-3">
        <div className="hidden sm:flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-[#0D0F13] border border-[#1E2430] text-[11px] font-mono text-zinc-400">
          <Radio
            className={`w-3 h-3 ${
              daemon?.running ? "text-emerald-400" : "text-amber-400"
            }`}
          />
          <span>
            {daemon?.tailscale_ip
              ? `${daemon.tailscale_ip}:${daemon.port}`
              : "127.0.0.1:18877"}
          </span>
          {daemon?.token_configured && (
            <ShieldCheck className="w-3 h-3 text-[#3B82F6] ml-0.5" />
          )}
        </div>

        <span className="hidden md:inline text-[10px] font-mono text-zinc-500 px-1.5 py-0.5 rounded bg-[#0D0F13] border border-[#1E2430]">
          Alt+Space
        </span>

        <div className="flex items-center gap-0.5">
          <button
            onClick={() => win.minimize()}
            title="Minimize"
            className="w-8 h-7 flex items-center justify-center rounded hover:bg-[#0D0F13] text-zinc-400 hover:text-zinc-100 transition-colors"
          >
            <Minus className="w-3.5 h-3.5" />
          </button>
          <button
            onClick={() => win.toggleMaximize()}
            title="Maximize"
            className="w-8 h-7 flex items-center justify-center rounded hover:bg-[#0D0F13] text-zinc-400 hover:text-zinc-100 transition-colors"
          >
            <Square className="w-3 h-3" />
          </button>
          <button
            onClick={() => win.close()}
            title="Minimize to Tray (keeps PC daemon online)"
            className="w-8 h-7 flex items-center justify-center rounded hover:bg-red-500/20 text-zinc-400 hover:text-red-400 transition-colors"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>
    </header>
  );
}
