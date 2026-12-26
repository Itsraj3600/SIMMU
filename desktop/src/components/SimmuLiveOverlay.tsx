import { useEffect, useRef, useState } from "react";
import {
  Mic,
  MicOff,
  Monitor,
  Camera,
  VideoOff,
  X,
  Check,
  Volume2,
  Send,
} from "lucide-react";
import { sendLiveTask } from "../api/simmuApi";

interface SimmuLiveOverlayProps {
  open: boolean;
  initialPhrase?: string | null;
  onClose: () => void;
}

type LivePhase = "idle" | "listening" | "planning" | "confirming" | "executing";

export function SimmuLiveOverlay({ open, initialPhrase, onClose }: SimmuLiveOverlayProps) {
  const [phase, setPhase] = useState<LivePhase>("listening");
  const [micMuted, setMicMuted] = useState(false);
  const [videoMode, setVideoMode] = useState<"none" | "screen" | "webcam">("none");
  const [audioLevel, setAudioLevel] = useState(0);
  const [transcript, setTranscript] = useState("");
  const [manualInput, setManualInput] = useState("");
  const [planText, setPlanText] = useState<string | null>(null);
  const [narration, setNarration] = useState<string[]>([
    "Simmu Live ready — speak naturally or share your screen.",
  ]);

  const videoRef = useRef<HTMLVideoElement>(null);
  const mediaStreamRef = useRef<MediaStream | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const rafRef = useRef<number | null>(null);
  const recognitionRef = useRef<any>(null);

  useEffect(() => {
    if (!open) {
      cleanupStreams();
      return;
    }
    if (initialPhrase) {
      setNarration((prev) => [`Wake word detected: "${initialPhrase}"`, ...prev.slice(0, 6)]);
    }
    startMicVisualizer();
    startSpeechRecognition();
    return () => {
      cleanupStreams();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  function cleanupStreams() {
    if (rafRef.current) cancelAnimationFrame(rafRef.current);
    if (audioCtxRef.current) {
      audioCtxRef.current.close().catch(() => {});
      audioCtxRef.current = null;
    }
    if (mediaStreamRef.current) {
      mediaStreamRef.current.getTracks().forEach((t) => t.stop());
      mediaStreamRef.current = null;
    }
    if (recognitionRef.current) {
      try {
        recognitionRef.current.stop();
      } catch {
        // ignore
      }
      recognitionRef.current = null;
    }
    setVideoMode("none");
  }

  async function startMicVisualizer() {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const ctx = new AudioContext();
      audioCtxRef.current = ctx;
      const src = ctx.createMediaStreamSource(stream);
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 256;
      src.connect(analyser);
      const data = new Uint8Array(analyser.frequencyBinCount);

      const tick = () => {
        analyser.getByteFrequencyData(data);
        const avg = data.reduce((a, b) => a + b, 0) / data.length;
        setAudioLevel(micMuted ? 0 : Math.min(1, avg / 90));
        rafRef.current = requestAnimationFrame(tick);
      };
      tick();
    } catch {
      // mic unavailable
    }
  }

  function startSpeechRecognition() {
    const SpeechRec = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SpeechRec) return;
    try {
      const rec = new SpeechRec();
      rec.continuous = true;
      rec.interimResults = true;
      rec.lang = "en-IN";
      rec.onresult = (event: any) => {
        let finalText = "";
        let interim = "";
        for (let i = event.resultIndex; i < event.results.length; i++) {
          const chunk = event.results[i][0].transcript;
          if (event.results[i].isFinal) finalText += chunk;
          else interim += chunk;
        }
        setTranscript((finalText || interim).trim());
        if (finalText.trim()) {
          handleLiveUtterance(finalText.trim());
        }
      };
      rec.start();
      recognitionRef.current = rec;
    } catch {
      // ignore if speech recognition unavailable
    }
  }

  function captureVideoFrameBase64(): string | undefined {
    if (!videoRef.current || videoMode === "none") return undefined;
    const v = videoRef.current;
    if (!v.videoWidth || !v.videoHeight) return undefined;
    const canvas = document.createElement("canvas");
    canvas.width = Math.min(1280, v.videoWidth);
    canvas.height = Math.round((canvas.width / v.videoWidth) * v.videoHeight);
    const ctx = canvas.getContext("2d");
    if (!ctx) return undefined;
    ctx.drawImage(v, 0, 0, canvas.width, canvas.height);
    const dataUrl = canvas.toDataURL("image/jpeg", 0.72);
    return dataUrl.split(",")[1];
  }

  async function toggleVideo(mode: "screen" | "webcam") {
    if (videoMode === mode) {
      mediaStreamRef.current?.getTracks().forEach((t) => t.stop());
      mediaStreamRef.current = null;
      setVideoMode("none");
      return;
    }
    try {
      mediaStreamRef.current?.getTracks().forEach((t) => t.stop());
      const stream =
        mode === "screen"
          ? await navigator.mediaDevices.getDisplayMedia({ video: true, audio: false })
          : await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
      mediaStreamRef.current = stream;
      setVideoMode(mode);
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
      }
      setNarration((prev) => [
        mode === "screen" ? "Sharing PC screen with Simmu Live" : "Webcam feed active",
        ...prev.slice(0, 6),
      ]);
    } catch (e: any) {
      setNarration((prev) => [`Video share cancelled: ${e?.message || e}`, ...prev.slice(0, 6)]);
    }
  }

  async function handleLiveUtterance(text: string) {
    if (!text.trim()) return;
    // Verbal confirm shortcut when awaiting confirmation
    const lower = text.toLowerCase();
    if (phase === "confirming" && (lower.includes("yes") || lower.includes("confirm") || lower.includes("go ahead") || lower.includes("do it"))) {
      await handleConfirmPlan(true);
      return;
    }
    if (phase === "confirming" && (lower.includes("no") || lower.includes("cancel") || lower.includes("stop"))) {
      await handleConfirmPlan(false);
      return;
    }

    setPhase("planning");
    setNarration((prev) => [`You: "${text}"`, ...prev.slice(0, 6)]);
    try {
      const frame = captureVideoFrameBase64();
      const res = await sendLiveTask({
        transcript: text,
        phase: "plan",
        frame_jpeg_base64: frame,
        source: videoMode === "none" ? "audio" : videoMode,
      });
      if (res?.requires_confirmation || res?.plan) {
        setPlanText(res.plan || res.summary || res.reply);
        setPhase("confirming");
        setNarration((prev) => [
          `Plan ready — say "Yes" or tap Confirm to execute.`,
          ...prev.slice(0, 6),
        ]);
      } else {
        const reply = res?.narration || res?.reply || res?.message || "Done.";
        setNarration((prev) => [`Simmu: ${reply}`, ...prev.slice(0, 6)]);
        setPhase("listening");
      }
    } catch (err: any) {
      setNarration((prev) => [
        `Live task error: ${err?.message || err}`,
        ...prev.slice(0, 6),
      ]);
      setPhase("listening");
    }
  }

  async function handleConfirmPlan(confirmed: boolean) {
    if (!confirmed) {
      setPlanText(null);
      setPhase("listening");
      setNarration((prev) => ["Plan cancelled.", ...prev.slice(0, 6)]);
      return;
    }
    setPhase("executing");
    setNarration((prev) => ["Executing confirmed plan...", ...prev.slice(0, 6)]);
    try {
      const res = await sendLiveTask({
        transcript: planText || transcript,
        phase: "execute",
        confirmed: true,
        frame_jpeg_base64: captureVideoFrameBase64(),
        source: videoMode === "none" ? "audio" : videoMode,
      });
      const out = res?.narration || res?.reply || res?.message || "Action completed.";
      setNarration((prev) => [`Simmu: ${out}`, ...prev.slice(0, 6)]);
    } catch (err: any) {
      setNarration((prev) => [`Execution error: ${err?.message || err}`, ...prev.slice(0, 6)]);
    } finally {
      setPlanText(null);
      setPhase("listening");
    }
  }

  if (!open) return null;

  const orbScale = 1 + audioLevel * 0.28;

  return (
    <div className="fixed inset-0 z-50 bg-black/95 backdrop-blur-xl flex flex-col items-center justify-between p-6 select-none">
      {/* Top Bar */}
      <div className="w-full max-w-3xl flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <img
            src="/simmu-avatar.png"
            alt="Simmu"
            className="w-6 h-6 rounded-full object-cover ring-1 ring-[var(--accent-border)]"
          />
          <span className="font-display text-sm font-semibold tracking-wide text-zinc-100">
            Simmu Live
          </span>
          <span className="px-2 py-0.5 rounded-full text-[10px] font-mono uppercase bg-[#090B0F] hairline text-[#93C5FD]">
            {phase}
          </span>
        </div>
        <button
          onClick={onClose}
          className="p-2 rounded-full bg-[#090B0F] hairline text-zinc-400 hover:text-white transition-colors"
        >
          <X className="w-4 h-4" />
        </button>
      </div>

      {/* Center Aurora Orb + Optional Screen/Webcam Preview */}
      <div className="flex-1 flex flex-col items-center justify-center gap-6 w-full max-w-2xl">
        <div className="relative flex items-center justify-center">
          <div
            className="w-44 h-44 rounded-full aurora-orb transition-transform duration-100"
            style={{ transform: `scale(${orbScale})` }}
          />
          <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
            <Volume2 className="w-8 h-8 text-white/90 drop-shadow" />
          </div>
        </div>

        {videoMode !== "none" && (
          <video
            ref={videoRef}
            autoPlay
            muted
            playsInline
            className="w-72 h-40 object-cover rounded-xl hairline bg-[#090B0F]"
          />
        )}

        {/* Verbal Plan -> Verbal Confirm Card */}
        {planText && phase === "confirming" && (
          <div className="w-full p-4 rounded-2xl bg-[#090B0F] hairline border-[#3B82F6]/50 space-y-3">
            <div className="text-xs font-semibold text-[#93C5FD] uppercase tracking-wider">
              Verbal Plan — Confirm to Execute
            </div>
            <p className="text-sm text-zinc-100">{planText}</p>
            <div className="flex items-center gap-2">
              <button
                onClick={() => handleConfirmPlan(true)}
                className="flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-[#3B82F6] hover:bg-blue-500 text-white text-xs font-medium"
              >
                <Check className="w-3.5 h-3.5" />
                <span>Confirm & Execute</span>
              </button>
              <button
                onClick={() => handleConfirmPlan(false)}
                className="px-3.5 py-1.5 rounded-lg bg-black hairline text-zinc-300 hover:text-white text-xs"
              >
                Cancel
              </button>
            </div>
          </div>
        )}

        {/* Live Action Narration Feed */}
        <div className="w-full space-y-1.5 text-center max-h-32 overflow-y-auto">
          {transcript && (
            <div className="text-sm font-medium text-zinc-100">"{transcript}"</div>
          )}
          {narration.map((line, i) => (
            <div
              key={i}
              className={`text-xs ${i === 0 ? "text-zinc-300" : "text-zinc-500"}`}
            >
              {line}
            </div>
          ))}
        </div>
      </div>

      {/* Bottom Controls: Mic, Screen Share, Webcam, Quick Text Input */}
      <div className="w-full max-w-2xl space-y-3">
        <div className="flex items-center gap-2 bg-[#090B0F] hairline rounded-xl px-3 py-2">
          <input
            type="text"
            value={manualInput}
            onChange={(e) => setManualInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && manualInput.trim()) {
                handleLiveUtterance(manualInput.trim());
                setManualInput("");
              }
            }}
            placeholder="Or type a live command (e.g. 'Look at my screen and click...')..."
            className="flex-1 bg-transparent text-xs text-zinc-100 placeholder-zinc-500 focus:outline-none"
          />
          <button
            onClick={() => {
              if (manualInput.trim()) {
                handleLiveUtterance(manualInput.trim());
                setManualInput("");
              }
            }}
            className="p-1.5 rounded-lg bg-[#3B82F6] text-white"
          >
            <Send className="w-3.5 h-3.5" />
          </button>
        </div>

        <div className="flex items-center justify-center gap-3">
          <button
            onClick={() => setMicMuted((m) => !m)}
            className={`flex items-center gap-2 px-4 py-2.5 rounded-full text-xs font-medium transition-colors ${
              micMuted
                ? "bg-red-500/20 border border-red-500/40 text-red-300"
                : "bg-[#090B0F] hairline text-zinc-100 hover:border-[#3B82F6]/60"
            }`}
          >
            {micMuted ? <MicOff className="w-4 h-4" /> : <Mic className="w-4 h-4 text-[#3B82F6]" />}
            <span>{micMuted ? "Muted" : "Mic Live"}</span>
          </button>

          <button
            onClick={() => toggleVideo("screen")}
            className={`flex items-center gap-2 px-4 py-2.5 rounded-full text-xs font-medium transition-colors ${
              videoMode === "screen"
                ? "bg-[#3B82F6] text-white"
                : "bg-[#090B0F] hairline text-zinc-200 hover:border-[#3B82F6]/60"
            }`}
          >
            {videoMode === "screen" ? (
              <VideoOff className="w-4 h-4" />
            ) : (
              <Monitor className="w-4 h-4" />
            )}
            <span>{videoMode === "screen" ? "Stop Screen" : "Share Screen"}</span>
          </button>

          <button
            onClick={() => toggleVideo("webcam")}
            className={`flex items-center gap-2 px-4 py-2.5 rounded-full text-xs font-medium transition-colors ${
              videoMode === "webcam"
                ? "bg-[#3B82F6] text-white"
                : "bg-[#090B0F] hairline text-zinc-200 hover:border-[#3B82F6]/60"
            }`}
          >
            <Camera className="w-4 h-4" />
            <span>{videoMode === "webcam" ? "Stop Cam" : "Webcam"}</span>
          </button>
        </div>
      </div>
    </div>
  );
}
