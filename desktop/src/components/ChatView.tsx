import { useState, useRef, useEffect } from "react";
import {
  Send,
  Square,
  Sparkles,
  Zap,
  Scale,
  Brain,
  ShieldAlert,
  Check,
  X,
} from "lucide-react";
import {
  sendChat,
  getChatProgress,
  cancelChat,
  confirmRemoteAction,
  type ChatMessage,
  type ModelRouter,
  type SpeedMode,
  type PendingLocalApproval,
} from "../api/simmuApi";
import { invoke } from "@tauri-apps/api/core";

interface ChatViewProps {
  messages: ChatMessage[];
  setMessages: React.Dispatch<React.SetStateAction<ChatMessage[]>>;
  localApprovals: PendingLocalApproval[];
  onRefreshApprovals: () => void;
}

const MODELS: { id: ModelRouter; label: string }[] = [
  { id: "auto", label: "Auto" },
  { id: "gemini", label: "Gemini" },
  { id: "groq", label: "Groq" },
  { id: "openrouter", label: "OpenRouter" },
];

const SPEEDS: { id: SpeedMode; label: string; icon: any }[] = [
  { id: "fast", label: "Fast", icon: Zap },
  { id: "balanced", label: "Balanced", icon: Scale },
  { id: "think", label: "Think", icon: Brain },
];

export function ChatView({
  messages,
  setMessages,
  localApprovals,
  onRefreshApprovals,
}: ChatViewProps) {
  const [input, setInput] = useState("");
  const [model, setModel] = useState<ModelRouter>("auto");
  const [speed, setSpeed] = useState<SpeedMode>("balanced");
  const [sending, setSending] = useState(false);
  const [activeRequestId, setActiveRequestId] = useState<string | null>(null);
  const [stepIndex, setStepIndex] = useState(0);
  const [stepLabel, setStepLabel] = useState("");
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, localApprovals, stepIndex]);

  async function handleSend() {
    const trimmed = input.trim();
    if (!trimmed || sending) return;

    const reqId = `desk_${Date.now()}`;
    const userMsg: ChatMessage = {
      id: `u_${Date.now()}`,
      role: "user",
      content: trimmed,
      timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
    };
    setMessages((prev) => [...prev, userMsg]);
    setInput("");
    setSending(true);
    setActiveRequestId(reqId);
    setStepIndex(1);
    setStepLabel("Routing via Simmu 2.0...");

    const poller = setInterval(async () => {
      try {
        const prog = await getChatProgress(reqId);
        if (typeof prog?.step === "number") {
          setStepIndex(Math.min(8, Math.max(1, prog.step)));
        }
        if (prog?.status || prog?.label) {
          setStepLabel(prog.label || prog.status);
        }
      } catch {
        // ignore transient poll errors
      }
    }, 900);

    try {
      const res = await sendChat({
        message: trimmed,
        model,
        speed,
        requestId: reqId,
      });
      const replyText =
        res?.reply || res?.response || res?.message || JSON.stringify(res, null, 2);

      const pendingAction = res?.pending_action || res?.confirmation;
      const assistantMsg: ChatMessage = {
        id: `a_${Date.now()}`,
        role: "assistant",
        content: replyText,
        timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
        model: res?.model || model,
        actionCard: pendingAction
          ? {
              id: pendingAction.id || pendingAction.action_id || `act_${Date.now()}`,
              title: pendingAction.title || "Guarded Action Confirmation",
              tool: pendingAction.tool || "remote_action",
              summary: pendingAction.summary || pendingAction.description || "Requires explicit approval",
              source: "remote",
              status: "pending",
            }
          : undefined,
      };
      setMessages((prev) => [...prev, assistantMsg]);
    } catch (err: any) {
      setMessages((prev) => [
        ...prev,
        {
          id: `e_${Date.now()}`,
          role: "system",
          content: `Could not reach https://simmu.kirxt.xyz (${err?.message || err}). Verify your SIMMU Device Bearer Token in Settings.`,
          timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
        },
      ]);
    } finally {
      clearInterval(poller);
      setSending(false);
      setActiveRequestId(null);
      setStepIndex(0);
      setStepLabel("");
    }
  }

  async function handleCancel() {
    if (!activeRequestId) return;
    try {
      await cancelChat(activeRequestId);
    } catch {
      // ignore
    }
    setSending(false);
    setActiveRequestId(null);
    setStepIndex(0);
    setStepLabel("");
  }

  async function handleRemoteConfirm(msgId: string, actionId: string, approve: boolean) {
    try {
      const res = await confirmRemoteAction(actionId, approve);
      setMessages((prev) =>
        prev.map((m) =>
          m.id === msgId && m.actionCard
            ? {
                ...m,
                actionCard: {
                  ...m.actionCard,
                  status: approve ? "executed" : "denied",
                  result: res,
                },
              }
            : m
        )
      );
    } catch (err: any) {
      setMessages((prev) =>
        prev.map((m) =>
          m.id === msgId && m.actionCard
            ? {
                ...m,
                actionCard: { ...m.actionCard, status: "failed", result: String(err) },
              }
            : m
        )
      );
    }
  }

  async function handleLocalApproval(id: string, approve: boolean) {
    await invoke("resolve_local_approval", { id, approve });
    onRefreshApprovals();
  }

  const pendingLocal = localApprovals.filter((a) => a.status === "pending");

  return (
    <div className="flex-1 flex flex-col h-full bg-black min-w-0">
      {/* Top Bar: Model Router + Speed Selector */}
      <div className="px-4 py-2.5 border-b border-[#1E2430] bg-black flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1 p-0.5 rounded-lg bg-[#0D0F13] border border-[#1E2430]">
          {MODELS.map((m) => (
            <button
              key={m.id}
              onClick={() => setModel(m.id)}
              className={`px-2.5 py-1 rounded-md text-xs font-medium transition-colors ${
                model === m.id
                  ? "bg-[#3B82F6] text-white"
                  : "text-zinc-400 hover:text-zinc-100"
              }`}
            >
              {m.label}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-1 p-0.5 rounded-lg bg-[#0D0F13] border border-[#1E2430]">
          {SPEEDS.map((s) => {
            const Icon = s.icon;
            return (
              <button
                key={s.id}
                onClick={() => setSpeed(s.id)}
                className={`flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-medium transition-colors ${
                  speed === s.id
                    ? "bg-[#3B82F6]/20 text-[#93C5FD] border border-[#3B82F6]/50"
                    : "text-zinc-400 hover:text-zinc-100 border border-transparent"
                }`}
              >
                <Icon className="w-3 h-3" />
                <span>{s.label}</span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Live Step X / 8 + Cancel Bar */}
      {sending && (
        <div className="px-4 py-2 bg-[#0D0F13] border-b border-[#1E2430] flex items-center justify-between gap-4">
          <div className="flex-1 min-w-0">
            <div className="flex items-center justify-between text-xs mb-1">
              <span className="text-[#93C5FD] font-mono font-medium">
                Step {stepIndex || 1} / 8
              </span>
              <span className="text-zinc-400 truncate ml-2">{stepLabel}</span>
            </div>
            <div className="h-1.5 w-full bg-black rounded-full overflow-hidden border border-[#1E2430]">
              <div
                className="h-full bg-[#3B82F6] transition-all duration-300"
                style={{ width: `${((stepIndex || 1) / 8) * 100}%` }}
              />
            </div>
          </div>
          <button
            onClick={handleCancel}
            className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-red-500/15 hover:bg-red-500/25 border border-red-500/40 text-red-300 text-xs font-medium shrink-0"
          >
            <Square className="w-3 h-3 fill-current" />
            <span>Cancel</span>
          </button>
        </div>
      )}

      {/* Messages + Inline Guarded Action Confirmation Cards */}
      <div className="flex-1 overflow-y-auto px-4 py-5 space-y-4">
        {messages.length === 0 && pendingLocal.length === 0 && (
          <div className="h-full flex flex-col items-center justify-center text-center max-w-md mx-auto">
            <div className="w-12 h-12 rounded-2xl bg-[#0D0F13] border border-[#3B82F6]/40 flex items-center justify-center mb-4 shadow-[0_0_24px_rgba(59,130,246,0.2)]">
              <Sparkles className="w-6 h-6 text-[#3B82F6]" />
            </div>
            <h1 className="text-lg font-semibold text-zinc-100 mb-1">Simmu 2.0 Desktop</h1>
            <p className="text-xs text-zinc-400 leading-relaxed">
              Connected live to <span className="text-[#93C5FD] font-mono">simmu.kirxt.xyz</span>{" "}
              with your Tailscale-only KiratsPC Control Daemon running in the background.
            </p>
          </div>
        )}

        {/* Inline Guarded Action Cards from Local Tailscale PC Daemon */}
        {pendingLocal.map((req) => (
          <div
            key={req.id}
            className="max-w-2xl mx-auto p-4 rounded-xl bg-[#0D0F13] border border-amber-500/40 space-y-3"
          >
            <div className="flex items-start justify-between gap-2">
              <div className="flex items-center gap-2 text-amber-300 text-xs font-semibold">
                <ShieldAlert className="w-4 h-4" />
                <span>Guarded PC Action Request (from {req.peer_ip})</span>
              </div>
              <span className="text-[10px] font-mono text-zinc-500">{req.tool}</span>
            </div>
            <p className="text-sm text-zinc-100 font-medium">{req.summary}</p>
            <pre className="text-[11px] font-mono text-zinc-400 bg-black p-2.5 rounded-lg border border-[#1E2430] overflow-x-auto">
              {JSON.stringify(req.arguments, null, 2)}
            </pre>
            <div className="flex items-center gap-2 pt-1">
              <button
                onClick={() => handleLocalApproval(req.id, true)}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#3B82F6] hover:bg-blue-500 text-white text-xs font-medium"
              >
                <Check className="w-3.5 h-3.5" />
                <span>Approve & Execute</span>
              </button>
              <button
                onClick={() => handleLocalApproval(req.id, false)}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-black hover:bg-red-500/15 border border-[#1E2430] hover:border-red-500/40 text-zinc-300 hover:text-red-300 text-xs font-medium"
              >
                <X className="w-3.5 h-3.5" />
                <span>Deny</span>
              </button>
            </div>
          </div>
        ))}

        {messages.map((m) => (
          <div
            key={m.id}
            className={`max-w-3xl mx-auto flex flex-col ${
              m.role === "user" ? "items-end" : "items-start"
            }`}
          >
            <div
              className={`px-4 py-3 rounded-2xl text-sm leading-relaxed whitespace-pre-wrap max-w-[85%] ${
                m.role === "user"
                  ? "bg-[#3B82F6] text-white"
                  : m.role === "system"
                  ? "bg-[#0D0F13] border border-amber-500/30 text-amber-200 text-xs"
                  : "bg-[#0D0F13] border border-[#1E2430] text-zinc-100"
              }`}
            >
              {m.content}
            </div>

            {m.actionCard && (
              <div className="mt-2 w-full max-w-[85%] p-3.5 rounded-xl bg-[#0D0F13] border border-[#3B82F6]/40 space-y-2.5">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2 text-xs font-semibold text-[#93C5FD]">
                    <ShieldAlert className="w-4 h-4" />
                    <span>{m.actionCard.title}</span>
                  </div>
                  <span className="text-[10px] font-mono uppercase text-zinc-400">
                    {m.actionCard.status}
                  </span>
                </div>
                <p className="text-xs text-zinc-300">{m.actionCard.summary}</p>
                {m.actionCard.status === "pending" && (
                  <div className="flex items-center gap-2 pt-1">
                    <button
                      onClick={() => handleRemoteConfirm(m.id, m.actionCard!.id, true)}
                      className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#3B82F6] hover:bg-blue-500 text-white text-xs font-medium"
                    >
                      <Check className="w-3.5 h-3.5" />
                      <span>Approve & Execute</span>
                    </button>
                    <button
                      onClick={() => handleRemoteConfirm(m.id, m.actionCard!.id, false)}
                      className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-black hover:bg-red-500/15 border border-[#1E2430] hover:border-red-500/40 text-zinc-300 hover:text-red-300 text-xs font-medium"
                    >
                      <X className="w-3.5 h-3.5" />
                      <span>Deny</span>
                    </button>
                  </div>
                )}
              </div>
            )}

            <span className="text-[10px] text-zinc-600 mt-1 px-1">
              {m.timestamp} {m.model ? `• ${m.model}` : ""}
            </span>
          </div>
        ))}
        <div ref={bottomRef} />
      </div>

      {/* Composer */}
      <div className="p-3.5 border-t border-[#1E2430] bg-black">
        <div className="max-w-3xl mx-auto flex items-center gap-2 bg-[#0D0F13] border border-[#1E2430] focus-within:border-[#3B82F6] rounded-xl px-3 py-2 transition-colors">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                handleSend();
              }
            }}
            placeholder="Message Simmu..."
            className="flex-1 bg-transparent text-sm text-zinc-100 placeholder-zinc-500 focus:outline-none"
          />
          <button
            onClick={handleSend}
            disabled={!input.trim() || sending}
            className="p-2 rounded-lg bg-[#3B82F6] hover:bg-blue-500 disabled:opacity-40 text-white transition-colors"
          >
            <Send className="w-4 h-4" />
          </button>
        </div>
      </div>
    </div>
  );
}
