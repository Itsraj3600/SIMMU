import { useEffect, useState } from "react";
import { Voicemail, RefreshCw, Play, Clock } from "lucide-react";
import { fetchVoicemails, SIMMU_BASE_URL, type VoicemailItem } from "../api/simmuApi";

export function VoicemailView() {
  const [items, setItems] = useState<VoicemailItem[]>([]);
  const [loading, setLoading] = useState(true);

  async function load() {
    setLoading(true);
    const list = await fetchVoicemails();
    setItems(list);
    setLoading(false);
  }

  useEffect(() => {
    load();
  }, []);

  return (
    <div className="flex-1 overflow-y-auto p-6 bg-black space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="font-display text-lg font-semibold text-zinc-100">
            Voicemail (simmu-mail)
          </h2>
          <p className="text-xs text-zinc-400">
            WAV recordings & AI transcripts synced from kirxt-homelab
          </p>
        </div>
        <button
          onClick={load}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#090B0F] hairline text-xs text-zinc-300 hover:text-white"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
          <span>Refresh</span>
        </button>
      </div>

      {items.length === 0 && !loading ? (
        <div className="p-8 rounded-2xl bg-[#090B0F] hairline text-center space-y-2">
          <Voicemail className="w-7 h-7 text-zinc-600 mx-auto" />
          <div className="text-sm font-medium text-zinc-300">No voicemails yet</div>
          <p className="text-xs text-zinc-500">
            Incoming simmu-mail recordings and transcripts will appear here with inline WAV playback.
          </p>
        </div>
      ) : (
        <div className="space-y-3">
          {items.map((vm) => {
            const audioSrc = vm.audio_url
              ? vm.audio_url.startsWith("http")
                ? vm.audio_url
                : `${SIMMU_BASE_URL}${vm.audio_url}`
              : `${SIMMU_BASE_URL}/api/voicemail/${encodeURIComponent(vm.id)}/audio`;
            return (
              <div
                key={vm.id}
                className="p-4 rounded-xl bg-[#090B0F] hairline space-y-3"
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Play className="w-3.5 h-3.5 text-[#3B82F6]" />
                    <span className="text-sm font-semibold text-zinc-100">
                      {vm.caller || "Unknown Caller"}
                    </span>
                  </div>
                  <div className="flex items-center gap-1.5 text-[11px] font-mono text-zinc-500">
                    <Clock className="w-3 h-3" />
                    <span>{vm.timestamp}</span>
                    {vm.duration_sec ? <span>• {vm.duration_sec}s</span> : null}
                  </div>
                </div>
                {vm.summary && (
                  <div className="text-xs text-[#93C5FD] bg-[#3B82F6]/10 border border-[#3B82F6]/30 rounded-lg px-3 py-1.5">
                    {vm.summary}
                  </div>
                )}
                <p className="text-xs text-zinc-300 leading-relaxed whitespace-pre-wrap">
                  {vm.transcript || "No transcript available."}
                </p>
                <audio controls preload="none" className="w-full h-8">
                  <source src={audioSrc} type="audio/wav" />
                </audio>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
