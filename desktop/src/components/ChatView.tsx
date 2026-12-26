import { useState, useRef, useEffect } from "react";
import {
  Send,
  Square,
  Zap,
  Scale,
  Brain,
  ShieldAlert,
  Check,
  X,
  ChevronDown,
  ChevronRight,
  Terminal,
  Radio,
  Rocket,
  Loader2,
} from "lucide-react";
import {
  sendChat,
  getChatProgress,
  cancelChat,
  confirmRemoteAction,
  getAntigravityJobSteps,
  type ChatMessage,
  type ModelRouter,
  type SpeedMode,
  type PendingLocalApproval,
  type JobStep,
} from "../api/simmuApi";
import { invoke } from "@tauri-apps/api/core";

interface ChatViewProps {
  conversationId: string;
  messages: ChatMessage[];
  setMessages: React.Dispatch<React.SetStateAction<ChatMessage[]>>;
  localApprovals: PendingLocalApproval[];
  onRefreshApprovals: () => void;
  onStartLive: () => void;
}

const MODELS: { id: ModelRouter; label: string }[] = [
  { id: "auto", label: "Auto" },
  { id: "gemini", label: "Gemini" },
  { id: "groq", label: "Groq" },
  { id: "openrouter", label: "OpenRouter" },
];

const SPEEDS: { id: SpeedMode; label: string; icon: any; hint?: string }[] = [
  { id: "fast", label: "Fast", icon: Zap },
  { id: "balanced", label: "Balanced", icon: Scale },
  { id: "think", label: "Think", icon: Brain, hint: "gemini-2.5-pro" },
];

/** Lightweight markdown renderer for bold, inline code, and fenced code blocks. */
function RenderMarkdown({ text }: { text: string }) {
  const blocks = text.split(/(```[\s\S]*?```)/g);
  return (
    <div className="space-y-2">
      {blocks.map((block, idx) => {
        if (block.startsWith("```") && block.endsWith("```")) {
          const inner = block.slice(3, -3).replace(/^[a-zA-Z0-9_-]+\n/, "");
          return (
            <pre
              key={idx}
              className="p-3 rounded-lg bg-black hairline text-[11px] font-mono text-zinc-200 overflow-x-auto"
            >
              {inner}
            </pre>
          );
        }
        const parts = block.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
        return (
          <p key={idx} className="whitespace-pre-wrap leading-relaxed">
            {parts.map((p, i) => {
              if (p.startsWith("**") && p.endsWith("**")) {
                return (
                  <strong key={i} className="font-semibold text-white">
                    {p.slice(2, -2)}
                  </strong>
                );
              }
              if (p.startsWith("`") && p.endsWith("`")) {
                return (
                  <code
                    key={i}
                    className="px-1.5 py-0.5 rounded bg-black hairline font-mono text-[11px] text-[#93C5FD]"
                  >
                    {p.slice(1, -1)}
                  </code>
                );
              }
              return <span key={i}>{p}</span>;
            })}
          </p>
        );
      })}
    </div>
  );
}

/** Polls /api/antigravity/jobs/<id>/steps every 2.5s until completed/failed. */
function LiveJobTimelineCard({ jobId }: { jobId: string }) {
  const [steps, setSteps] = useState<JobStep[]>([]);
  const [status, setStatus] = useState<string>("running");

  useEffect(() => {
    let active = true;
    const poll = async () => {
      try {
        const res = await getAntigravityJobSteps(jobId);
        if (!active) return;
        setSteps(res.steps || []);
        setStatus(res.status || "running");
      } catch {
        // ignore transient errors
      }
    };
    poll();
    const timer = setInterval(() => {
      if (status === "completed" || status === "failed" || status === "done") return;
      poll();
    }, 2500);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [jobId, status]);

  const isDone = status === "completed" || status === "done";
  return (
    <div className="mt-2 w-full max-w-[85%] p-3.5 rounded-xl bg-[#090B0F] hairline border-[#3B82F6]/40 space-y-2">
      <div className="flex items-center justify-between text-xs">
        <div className="flex items-center gap-2 font-semibold text-[#93C5FD]">
          {isDone ? (
            <Check className="w-3.5 h-3.5 text-emerald-400" />
          ) : (
            <Loader2 className="w-3.5 h-3.5 animate-spin text-[#3B82F6]" />
          )}
          <span>Antigravity Build Job • {jobId.slice(0, 10)}</span>
        </div>
        <span className="text-[10px] font-mono uppercase text-zinc-400">{status}</span>
      </div>
      <div className="space-y-1.5 pl-1">
        {steps.length === 0 ? (
          <div className="text-[11px] text-zinc-500">Waiting for worker steps...</div>
        ) : (
          steps.map((s, i) => (
            <div key={i} className="flex items-start gap-2 text-xs">
              <span
                className={`mt-1 w-1.5 h-1.5 rounded-full shrink-0 ${
                  s.status === "done" || s.status === "completed"
                    ? "bg-emerald-400"
                    : s.status === "failed"
                    ? "bg-red-400"
                    : "bg-[#3B82F6]"
                }`}
              />
              <div className="min-w-0">
                <div className="text-zinc-200">{s.title || s.label || `Step ${i + 1}`}</div>
                {s.detail && <div className="text-[11px] text-zinc-500">{s.detail}</div>}
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}

export function ChatView({
  conversationId,
  messages,
  setMessages,
  localApprovals,
  onRefreshApprovals,
  onStartLive,
}: ChatViewProps) {
  const [input, setInput] = useState("");
  const [model, setModel] = useState<ModelRouter>("auto");
  const [speed, setSpeed] = useState<SpeedMode>("balanced");
  const [sending, setSending] = useState(false);
  const [activeRequestId, setActiveRequestId] = useState<string | null>(null);
  const [stepIndex, setStepIndex] = useState(0);
  const [stepLabel, setStepLabel] = useState("");
  const [expandedLogs, setExpandedLogs] = useState<Record<string, boolean>>({});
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
    setStepLabel(speed === "think" ? "Thinking with gemini-2.5-pro..." : "Routing via Simmu 2.0...");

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
        conversationId,
      });
      const replyText =
        res?.reply || res?.response || res?.message || JSON.stringify(res, null, 2);

      const pendingAction = res?.pending_action || res?.confirmation;
      const rawSteps = res?.action_log || res?.tool_calls || res?.steps;
      const actionLog = Array.isArray(rawSteps)
        ? rawSteps.map((s: any) => ({
            tool: s.tool || s.name || "tool",
            status: (s.status || "ok") as "ok" | "error" | "running" | "pending",
            summary: s.summary || s.result_preview || "",
            duration_ms: s.duration_ms,
          }))
        : undefined;

      const assistantMsg: ChatMessage = {
        id: `a_${Date.now()}`,
        role: "assistant",
        content: replyText,
        timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
        model: res?.model || (speed === "think" ? "gemini-2.5-pro" : model),
        actionLog,
        jobId: res?.job_id || res?.antigravity_job_id,
        actionCard: pendingAction
          ? {
              id: pendingAction.id || pendingAction.action_id || `act_${Date.now()}`,
              title: pendingAction.title || "Guarded Action Confirmation",
              tool: pendingAction.tool || "remote_action",
              summary:
                pendingAction.summary || pendingAction.description || "Requires explicit approval",
              source: "remote",
              status: "pending",
              isBuild:
                String(pendingAction.tool || "").includes("build") ||
                String(pendingAction.title || "").toLowerCase().includes("build"),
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
                jobId: res?.job_id || m.jobId,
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
      {/* Top Bar: Model Router + Speed Selector + Simmu Live */}
      <div className="px-4 py-2.5 hairline-b bg-black flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1 p-0.5 rounded-lg bg-[#090B0F] hairline">
          {MODELS.map((m) => (
            <button
              key={m.id}
              onClick={() => setModel(m.id)}
              className={`px-2.5 py-1 rounded-md text-xs font-medium transition-colors ${
                model === m.id
                  ? "bg-[var(--accent)] text-white"
                  : "text-zinc-400 hover:text-zinc-100"
              }`}
            >
              {m.label}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-2">
          <div className="flex items-center gap-1 p-0.5 rounded-lg bg-[#090B0F] hairline">
            {SPEEDS.map((s) => {
              const Icon = s.icon;
              return (
                <button
                  key={s.id}
                  onClick={() => setSpeed(s.id)}
                  title={s.hint}
                  className={`flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-medium transition-colors ${
                    speed === s.id
                      ? "bg-[var(--accent-soft)] text-zinc-100 border border-[var(--accent-border)]"
                      : "text-zinc-400 hover:text-zinc-100 border border-transparent"
                  }`}
                >
                  <Icon className="w-3 h-3" />
                  <span>{s.label}</span>
                </button>
              );
            })}
          </div>

          <button
            onClick={onStartLive}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[var(--accent-soft)] border border-[var(--accent-border)] text-xs font-medium text-zinc-100 hover:brightness-110 transition-all"
          >
            <Radio className="w-3.5 h-3.5 text-[var(--accent)]" />
            <span>Simmu Live</span>
          </button>
        </div>
      </div>

      {/* Live Step X / 8 + Cancel Bar */}
      {sending && (
        <div className="px-4 py-2 bg-[#090B0F] hairline-b flex items-center justify-between gap-4">
          <div className="flex-1 min-w-0">
            <div className="flex items-center justify-between text-xs mb-1">
              <span className="text-[#93C5FD] font-mono font-medium">
                Step {stepIndex || 1} / 8
              </span>
              <span className="text-zinc-400 truncate ml-2">{stepLabel}</span>
            </div>
            <div className="h-1.5 w-full bg-black rounded-full overflow-hidden hairline">
              <div
                className="h-full bg-[var(--accent)] transition-all duration-300"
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

      {/* Messages + Inline Action Logs + LiveJobTimelineCard + Guarded Cards */}
      <div className="flex-1 overflow-y-auto px-4 py-5 space-y-4">
        {messages.length === 0 && pendingLocal.length === 0 && (
          <div className="h-full flex flex-col items-center justify-center text-center max-w-md mx-auto">
            <img
              src="/simmu-avatar.png"
              alt="Simmu"
              className="w-16 h-16 rounded-2xl object-cover mb-4 hairline ring-1 ring-[var(--accent-border)] shadow-[0_0_28px_rgba(59,130,246,0.28)]"
            />
            <h1 className="font-display text-lg font-semibold text-zinc-100 mb-1">
              Simmu 2.0 Desktop
            </h1>
            <p className="text-xs text-zinc-400 leading-relaxed">
              Say <span className="text-zinc-100 font-medium">"Hi Simmu"</span> anytime, or chat
              live with full KiratsPC control on{" "}
              <span className="text-[#93C5FD] font-mono">:18877</span>.
            </p>
          </div>
        )}

        {/* Inline Guarded Action Cards from Local PC Daemon */}
        {pendingLocal.map((req) => (
          <div
            key={req.id}
            className="max-w-2xl mx-auto p-4 rounded-xl bg-[#090B0F] border border-amber-500/40 space-y-3"
          >
            <div className="flex items-start justify-between gap-2">
              <div className="flex items-center gap-2 text-amber-300 text-xs font-semibold">
                <ShieldAlert className="w-4 h-4" />
                <span>Guarded PC Action Request (from {req.peer_ip})</span>
              </div>
              <span className="text-[10px] font-mono text-zinc-500">{req.tool}</span>
            </div>
            <p className="text-sm text-zinc-100 font-medium">{req.summary}</p>
            <pre className="text-[11px] font-mono text-zinc-400 bg-black p-2.5 rounded-lg hairline overflow-x-auto">
              {JSON.stringify(req.arguments, null, 2)}
            </pre>
            <div className="flex items-center gap-2 pt-1">
              <button
                onClick={() => handleLocalApproval(req.id, true)}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[var(--accent)] hover:brightness-110 text-white text-xs font-medium"
              >
                <Check className="w-3.5 h-3.5" />
                <span>Approve & Execute</span>
              </button>
              <button
                onClick={() => handleLocalApproval(req.id, false)}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-black hover:bg-red-500/15 hairline hover:border-red-500/40 text-zinc-300 hover:text-red-300 text-xs font-medium"
              >
                <X className="w-3.5 h-3.5" />
                <span>Deny</span>
              </button>
            </div>
          </div>
        ))}

        {messages.map((m) => {
          const logOpen = !!expandedLogs[m.id];
          return (
            <div
              key={m.id}
              className={`max-w-3xl mx-auto flex flex-col ${
                m.role === "user" ? "items-end" : "items-start"
              }`}
            >
              {/* Inline Collapsible Action Log */}
              {m.actionLog && m.actionLog.length > 0 && (
                <div className="mb-1.5 w-full max-w-[85%]">
                  <button
                    onClick={() =>
                      setExpandedLogs((prev) => ({ ...prev, [m.id]: !prev[m.id] }))
                    }
                    className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-[#090B0F] hairline text-[11px] text-zinc-400 hover:text-zinc-200"
                  >
                    {logOpen ? (
                      <ChevronDown className="w-3 h-3" />
                    ) : (
                      <ChevronRight className="w-3 h-3" />
                    )}
                    <Terminal className="w-3 h-3 text-[var(--accent)]" />
                    <span>Action Log ({m.actionLog.length} steps)</span>
                  </button>
                  {logOpen && (
                    <div className="mt-1.5 p-2.5 rounded-lg bg-[#090B0F] hairline space-y-1.5">
                      {m.actionLog.map((step, idx) => (
                        <div
                          key={idx}
                          className="flex items-center justify-between gap-2 text-[11px] font-mono"
                        >
                          <span className="text-zinc-200 truncate">
                            {step.tool}
                            {step.summary ? ` — ${step.summary}` : ""}
                          </span>
                          <span
                            className={
                              step.status === "error" ? "text-red-400" : "text-emerald-400"
                            }
                          >
                            {step.status}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}

              <div className="flex items-start gap-2.5 max-w-[85%]">
                {m.role === "assistant" && (
                  <img
                    src="/simmu-avatar.png"
                    alt="Simmu"
                    className="w-7 h-7 rounded-full object-cover shrink-0 mt-0.5 ring-1 ring-[var(--accent-border)]"
                  />
                )}
                <div
                  className={`px-4 py-3 rounded-2xl text-sm ${
                    m.role === "user"
                      ? "bg-[var(--accent)] text-white"
                      : m.role === "system"
                      ? "bg-[#090B0F] border border-amber-500/30 text-amber-200 text-xs"
                      : "bg-[#090B0F] hairline text-zinc-100"
                  }`}
                >
                  <RenderMarkdown text={m.content} />
                </div>
              </div>

              {m.jobId && <LiveJobTimelineCard jobId={m.jobId} />}

              {m.actionCard && (
                <div className="mt-2 w-full max-w-[85%] p-3.5 rounded-xl bg-[#090B0F] border border-[var(--accent-border)] space-y-2.5">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2 text-xs font-semibold text-[#93C5FD]">
                      {m.actionCard.isBuild ? (
                        <Rocket className="w-4 h-4" />
                      ) : (
                        <ShieldAlert className="w-4 h-4" />
                      )}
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
                        className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[var(--accent)] hover:brightness-110 text-white text-xs font-medium"
                      >
                        <Check className="w-3.5 h-3.5" />
                        <span>{m.actionCard.isBuild ? "Approve & Build" : "Approve & Execute"}</span>
                      </button>
                      <button
                        onClick={() => handleRemoteConfirm(m.id, m.actionCard!.id, false)}
                        className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-black hover:bg-red-500/15 hairline hover:border-red-500/40 text-zinc-300 hover:text-red-300 text-xs font-medium"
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
          );
        })}
        <div ref={bottomRef} />
      </div>

      {/* Composer */}
      <div className="p-3.5 hairline-t bg-black">
        <div className="max-w-3xl mx-auto flex items-center gap-2 bg-[#090B0F] hairline focus-within:border-[var(--accent)] rounded-xl px-3 py-2 transition-colors">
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
            className="p-2 rounded-lg bg-[var(--accent)] hover:brightness-110 disabled:opacity-40 text-white transition-colors"
          >
            <Send className="w-4 h-4" />
          </button>
        </div>
      </div>
    </div>
  );
}
