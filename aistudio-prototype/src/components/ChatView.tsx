import React, { useEffect, useRef, useState } from 'react';
import {
  ArrowUp,
  AudioLines,
  Brain,
  Check,
  ChevronDown,
  ChevronRight,
  Copy,
  Cpu,
  Loader2,
  Mic,
  Paperclip,
  Plus,
  RefreshCw,
  Share2,
  ShieldAlert,
  ShieldCheck,
  Square,
  Volume2,
  WifiOff,
  X,
  Zap,
} from 'lucide-react';
import {
  MAX_AGENT_LOOP_STEPS,
  OFFLINE_INFERENCE_CONFIG,
  OFFLINE_MODEL_VARIANTS,
  QUICK_STARTERS,
  SPEED_MODES,
} from '../data/simmuData';
import {
  AIModelId,
  AgentToolStep,
  ChatMessage,
  OfflineEngineState,
  ResponseSpeedId,
} from '../types/simmu';
import { SimmuAvatar } from './SimmuAvatar';

interface ChatViewProps {
  messages: ChatMessage[];
  isStreaming: boolean;
  streamingText: string;
  liveAgentSteps: AgentToolStep[];
  activeModel: AIModelId;
  activeSpeed: ResponseSpeedId;
  offlineState: OfflineEngineState;
  pendingAttachment: string | null;
  onClearAttachment: () => void;
  onSendMessage: (text: string) => void;
  onCancelAgentRun: () => void;
  onResolveGuardedAction: (messageId: string, approved: boolean) => void;
  onRegenerateLast: () => void;
  onOpenAttachSheet: () => void;
  onOpenModelSheet: () => void;
  onOpenOfflineSettings: () => void;
  onCycleSpeed: () => void;
  onOpenLiveVoice: () => void;
  onOpenShareSheet: () => void;
  onNotify: (msg: string) => void;
}

export const ChatView: React.FC<ChatViewProps> = ({
  messages,
  isStreaming,
  streamingText,
  liveAgentSteps,
  activeSpeed,
  offlineState,
  pendingAttachment,
  onClearAttachment,
  onSendMessage,
  onCancelAgentRun,
  onResolveGuardedAction,
  onRegenerateLast,
  onOpenAttachSheet,
  onOpenModelSheet,
  onOpenOfflineSettings,
  onCycleSpeed,
  onOpenLiveVoice,
  onOpenShareSheet,
  onNotify,
}) => {
  const [input, setInput] = useState('');
  const [dictating, setDictating] = useState(false);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [speakingId, setSpeakingId] = useState<string | null>(null);
  const [expandedSteps, setExpandedSteps] = useState<Record<string, boolean>>({});
  const scrollEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    scrollEndRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [messages.length, streamingText, liveAgentSteps.length]);

  const offlineLoading = offlineState.status === 'loading';
  const offlineReady = offlineState.enabled && offlineState.status === 'ready';
  const variant = OFFLINE_MODEL_VARIANTS[offlineState.quant];

  const handleSubmit = () => {
    const trimmed = input.trim();
    if (!trimmed || isStreaming || offlineLoading) return;
    onSendMessage(trimmed);
    setInput('');
    if (inputRef.current) {
      inputRef.current.style.height = 'auto';
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  const handleDictate = () => {
    if (dictating) {
      setDictating(false);
      return;
    }
    setDictating(true);
    globalThis.setTimeout(() => {
      setInput((prev) =>
        prev
          ? `${prev} check status`
          : offlineState.enabled
          ? 'Explain how JNI manages llama.cpp memory safely on an 8 GB Android phone.'
          : 'Check weather, Bitcoin price on CoinGecko, and kirxt-homelab AutoMorphe APK status.'
      );
      setDictating(false);
      onNotify('Voice dictation captured (Whisper STT)');
    }, 950);
  };

  const handleCopy = (msg: ChatMessage) => {
    navigator.clipboard?.writeText(msg.content).catch(() => {});
    setCopiedId(msg.id);
    onNotify('Copied response');
    globalThis.setTimeout(() => setCopiedId(null), 1600);
  };

  const handleSpeak = (msg: ChatMessage) => {
    if (speakingId === msg.id) {
      window.speechSynthesis?.cancel();
      setSpeakingId(null);
      return;
    }
    setSpeakingId(msg.id);
    if (typeof window.speechSynthesis !== 'undefined') {
      try {
        window.speechSynthesis.cancel();
        const utter = new SpeechSynthesisUtterance(msg.content);
        utter.rate = 0.98;
        utter.onend = () => setSpeakingId(null);
        utter.onerror = () => setSpeakingId(null);
        window.speechSynthesis.speak(utter);
      } catch {
        globalThis.setTimeout(() => setSpeakingId(null), 2200);
      }
    } else {
      globalThis.setTimeout(() => setSpeakingId(null), 2200);
    }
  };

  const currentSpeedMeta = SPEED_MODES.find((s) => s.id === activeSpeed) ?? SPEED_MODES[0];
  const hasInput = input.trim().length > 0;

  return (
    <div className="flex flex-col h-full min-h-0">
      {/* Compact Offline Lifecycle Status Strip */}
      {(offlineState.enabled ||
        offlineState.status === 'loading' ||
        offlineState.status === 'oom_error') && (
        <div
          className="mx-4 mb-1 px-3.5 py-2 rounded-[16px] border flex items-center justify-between gap-2 text-[12px] animate-fade-in shrink-0"
          style={{
            backgroundColor:
              offlineState.status === 'oom_error'
                ? 'rgba(239, 68, 68, 0.09)'
                : 'var(--simmu-surface-1)',
            borderColor:
              offlineState.status === 'oom_error'
                ? 'rgba(248, 113, 113, 0.35)'
                : 'var(--simmu-accent-border)',
          }}
        >
          <div className="flex items-center gap-2 min-w-0">
            {offlineLoading ? (
              <Loader2
                className="w-3.5 h-3.5 shrink-0 animate-spin"
                style={{ color: 'var(--simmu-accent)' }}
              />
            ) : (
              <WifiOff
                className="w-3.5 h-3.5 shrink-0"
                style={{
                  color: offlineState.status === 'oom_error' ? '#FCA5A5' : 'var(--simmu-accent)',
                }}
              />
            )}
            <span
              className="truncate font-mono-tabular text-[11.5px]"
              style={{
                color: offlineState.status === 'oom_error' ? '#FECACA' : 'var(--simmu-text)',
              }}
            >
              {offlineLoading
                ? `Loading ${variant.fileName} into RAM…`
                : offlineState.status === 'oom_error'
                ? 'RAM limit reached · switch to Q4_K_M'
                : `Offline · ${variant.fileName} · Cloud MCP bypassed`}
            </span>
          </div>
          <button
            type="button"
            onClick={offlineState.status === 'oom_error' ? onOpenOfflineSettings : onOpenModelSheet}
            className="text-[11.5px] font-medium whitespace-nowrap shrink-0"
            style={{
              color: offlineState.status === 'oom_error' ? '#FCA5A5' : 'var(--simmu-accent)',
            }}
          >
            {offlineState.status === 'oom_error' ? 'Fix' : 'Switch'}
          </button>
        </div>
      )}

      {/* Scrollable Thread or Empty State */}
      <div className="flex-1 overflow-y-auto simmu-scroll px-4 pt-2 pb-4">
        {messages.length === 0 ? (
          <div className="flex flex-col justify-between min-h-full py-5">
            <div className="mt-4 px-1">
              <SimmuAvatar size="lg" />
              <h1
                className="font-display text-[26px] leading-[1.2] font-semibold tracking-tight mt-5"
                style={{ color: 'var(--simmu-text)' }}
              >
                {offlineReady ? 'SIMMU Offline.' : 'Good evening, Kirat.'}
              </h1>
              <p
                className="text-[14px] leading-relaxed mt-2 max-w-[32ch]"
                style={{ color: 'var(--simmu-text-muted)' }}
              >
                {offlineReady
                  ? `Running ${variant.fileName} locally with zero network calls. Cloud MCP tools are isolated.`
                  : '26 zero-cost MCP tools ready online across Workspace, kirxt-homelab, Web, Shizuku, and TV.'}
              </p>
              {offlineReady && (
                <div
                  className="mt-3 inline-flex items-center gap-1.5 text-[11.5px] font-mono-tabular"
                  style={{ color: 'var(--simmu-accent)' }}
                >
                  <Cpu className="w-3.5 h-3.5" />
                  <span>
                    temp {OFFLINE_INFERENCE_CONFIG.temperature} · top_p{' '}
                    {OFFLINE_INFERENCE_CONFIG.topP} · n_ctx {OFFLINE_INFERENCE_CONFIG.nCtx}
                  </span>
                </div>
              )}
            </div>

            <div className="grid grid-cols-1 gap-2.5 mt-7">
              {QUICK_STARTERS.map((starter) => (
                <button
                  key={starter.title}
                  type="button"
                  onClick={() => onSendMessage(starter.prompt)}
                  className="w-full text-left px-4 py-3.5 rounded-[22px] border transition-transform duration-150 active:scale-[0.985] focus-visible:outline-2 focus-visible:outline-offset-2"
                  style={{
                    backgroundColor: 'var(--simmu-surface-1)',
                    borderColor: 'var(--simmu-border)',
                  }}
                >
                  <div
                    className="text-[14px] font-medium leading-snug"
                    style={{ color: 'var(--simmu-text)' }}
                  >
                    {starter.title}
                  </div>
                  <div
                    className="text-[12px] mt-0.5 leading-snug"
                    style={{ color: 'var(--simmu-text-muted)' }}
                  >
                    {starter.subtitle}
                  </div>
                </button>
              ))}
            </div>
          </div>
        ) : (
          <div className="space-y-6 pb-2">
            {messages.map((msg, idx) => {
              const isUser = msg.role === 'user';
              const isLastAssistant = !isUser && idx === messages.length - 1;
              const stepsOpen = !!expandedSteps[msg.id];
              const totalLatency = msg.steps
                ? msg.steps.reduce((acc, s) => acc + s.latencyMs, 0)
                : 0;

              if (isUser) {
                return (
                  <div key={msg.id} className="flex flex-col items-end">
                    {msg.attachmentLabel && (
                      <div
                        className="mb-1.5 flex items-center gap-1.5 text-[11px] px-2"
                        style={{ color: 'var(--simmu-text-muted)' }}
                      >
                        <Paperclip className="w-3 h-3" />
                        <span>{msg.attachmentLabel}</span>
                      </div>
                    )}
                    <div
                      className="max-w-[84%] px-4 py-3 rounded-[22px] rounded-br-[8px] border text-[15px] leading-[1.58] whitespace-pre-wrap"
                      style={{
                        backgroundColor: 'var(--simmu-surface-2)',
                        borderColor: 'var(--simmu-border)',
                        color: 'var(--simmu-text)',
                      }}
                    >
                      {msg.content}
                    </div>
                  </div>
                );
              }

              return (
                <div key={msg.id} className="flex flex-col items-start">
                  {/* Quiet unboxed attribution line */}
                  <div className="flex items-center gap-2.5 mb-2">
                    <SimmuAvatar size="xs" speaking={speakingId === msg.id} />
                    <div
                      className="flex items-center gap-1.5 text-[12px] leading-none flex-wrap"
                      style={{ color: 'var(--simmu-text-muted)' }}
                    >
                      <span className="font-medium" style={{ color: 'var(--simmu-text)' }}>
                        Simmu
                      </span>
                      <span aria-hidden="true">·</span>
                      <span>{msg.providerLabel?.replace(/^Simmu\s*·\s*/, '') ?? 'Auto'}</span>
                      {msg.isOfflineLocal && (
                        <>
                          <span aria-hidden="true">·</span>
                          <span
                            className="inline-flex items-center gap-1"
                            style={{ color: 'var(--simmu-accent)' }}
                          >
                            <WifiOff className="w-3 h-3" />
                            On-Device
                          </span>
                        </>
                      )}
                    </div>
                  </div>

                  {/* Collapsible Action Log (tool name, args, tier, status, latency) */}
                  {msg.steps && msg.steps.length > 0 && (
                    <div
                      className="w-full mb-3 rounded-[18px] border overflow-hidden"
                      style={{
                        backgroundColor: 'var(--simmu-surface-1)',
                        borderColor: 'var(--simmu-border)',
                      }}
                    >
                      <button
                        type="button"
                        onClick={() =>
                          setExpandedSteps((prev) => ({ ...prev, [msg.id]: !prev[msg.id] }))
                        }
                        className="w-full min-h-[44px] px-3.5 py-2.5 flex items-center justify-between text-left transition-colors"
                      >
                        <div className="flex items-center gap-2 min-w-0">
                          {stepsOpen ? (
                            <ChevronDown
                              className="w-4 h-4 shrink-0"
                              style={{ color: 'var(--simmu-text-muted)' }}
                            />
                          ) : (
                            <ChevronRight
                              className="w-4 h-4 shrink-0"
                              style={{ color: 'var(--simmu-text-muted)' }}
                            />
                          )}
                          <span
                            className="text-[12.5px] font-medium truncate"
                            style={{ color: 'var(--simmu-text)' }}
                          >
                            Action Log · {msg.steps.length}/{MAX_AGENT_LOOP_STEPS} steps
                          </span>
                        </div>
                        <span
                          className="text-[11px] font-mono-tabular shrink-0 ml-2"
                          style={{ color: 'var(--simmu-text-subtle)' }}
                        >
                          {totalLatency}ms
                        </span>
                      </button>

                      {stepsOpen && (
                        <div
                          className="px-3.5 pb-3 pt-1.5 space-y-3 border-t"
                          style={{ borderColor: 'var(--simmu-border)' }}
                        >
                          {msg.steps.map((step) => (
                            <div key={step.id} className="space-y-1">
                              <div className="flex items-center justify-between gap-2 text-[12px] font-mono-tabular">
                                <span
                                  className="font-medium truncate"
                                  style={{
                                    color:
                                      step.status === 'blocked' || step.status === 'denied'
                                        ? '#FCA5A5'
                                        : 'var(--simmu-accent)',
                                  }}
                                >
                                  {step.toolName}
                                </span>
                                <span
                                  className="shrink-0 text-[11px]"
                                  style={{ color: 'var(--simmu-text-subtle)' }}
                                >
                                  {step.status.toUpperCase()} · {step.latencyMs}ms
                                </span>
                              </div>
                              <div
                                className="text-[11px] font-mono-tabular truncate"
                                style={{ color: 'var(--simmu-text-subtle)' }}
                              >
                                args: {step.args}
                              </div>
                              <div
                                className="text-[11.5px] leading-snug"
                                style={{ color: 'var(--simmu-text-muted)' }}
                              >
                                {step.detail}
                              </div>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}

                  {/* Hard-Restricted Safety Policy Block */}
                  {msg.hardBlockedReason && (
                    <div
                      className="w-full mb-3 p-3.5 rounded-[18px] border space-y-1.5"
                      style={{
                        backgroundColor: 'rgba(239, 68, 68, 0.09)',
                        borderColor: 'rgba(248, 113, 113, 0.35)',
                      }}
                    >
                      <div className="flex items-center gap-2 text-[12.5px] font-semibold text-[#FCA5A5]">
                        <ShieldAlert className="w-4 h-4 shrink-0" />
                        <span>Hard-Restricted · Blocked by Default</span>
                      </div>
                      <p className="text-[12px] leading-relaxed text-[#FECACA]">
                        {msg.hardBlockedReason}
                      </p>
                    </div>
                  )}

                  {/* Message prose directly on AMOLED black */}
                  <div
                    className="text-[15.5px] leading-[1.66] whitespace-pre-wrap pr-1"
                    style={{ color: 'var(--simmu-text)' }}
                  >
                    {msg.content}
                  </div>

                  {/* Mandatory Inline Guarded Action Confirmation Card */}
                  {msg.guardedAction && (
                    <div
                      className="w-full mt-3.5 p-4 rounded-[22px] border space-y-3"
                      style={{
                        backgroundColor: 'var(--simmu-surface-1)',
                        borderColor:
                          msg.guardedAction.resolved === 'approved'
                            ? 'rgba(52, 211, 153, 0.35)'
                            : msg.guardedAction.resolved === 'denied'
                            ? 'rgba(248, 113, 113, 0.35)'
                            : 'var(--simmu-accent-border)',
                      }}
                    >
                      <div className="flex items-center justify-between gap-2 text-[12px]">
                        <span
                          className="inline-flex items-center gap-1.5 font-semibold"
                          style={{
                            color:
                              msg.guardedAction.resolved === 'approved'
                                ? '#6EE7B7'
                                : msg.guardedAction.resolved === 'denied'
                                ? '#FCA5A5'
                                : 'var(--simmu-accent)',
                          }}
                        >
                          <ShieldCheck className="w-4 h-4" />
                          {msg.guardedAction.resolved === 'approved'
                            ? 'Guarded Action Executed'
                            : msg.guardedAction.resolved === 'denied'
                            ? 'Guarded Action Denied'
                            : 'Guarded Action · Approval Required'}
                        </span>
                        <span
                          className="text-[11px] font-mono-tabular"
                          style={{ color: 'var(--simmu-text-subtle)' }}
                        >
                          {msg.guardedAction.integrationName}
                        </span>
                      </div>

                      <div
                        className="text-[13.5px] font-medium leading-snug"
                        style={{ color: 'var(--simmu-text)' }}
                      >
                        {msg.guardedAction.summary}
                      </div>

                      <div
                        className="p-2.5 rounded-[12px] border text-[11px] font-mono-tabular break-all"
                        style={{
                          backgroundColor: '#090B0E',
                          borderColor: 'var(--simmu-border)',
                          color: 'var(--simmu-text-muted)',
                        }}
                      >
                        {msg.guardedAction.toolName}({msg.guardedAction.args})
                      </div>

                      {!msg.guardedAction.resolved && (
                        <div className="flex items-center gap-2 pt-0.5">
                          <button
                            type="button"
                            onClick={() => onResolveGuardedAction(msg.id, true)}
                            className="flex-1 h-[42px] rounded-[14px] text-[13px] font-semibold transition-transform active:scale-[0.98]"
                            style={{
                              backgroundColor: 'var(--simmu-accent)',
                              color: 'var(--simmu-accent-fg)',
                            }}
                          >
                            Approve & Execute
                          </button>
                          <button
                            type="button"
                            onClick={() => onResolveGuardedAction(msg.id, false)}
                            className="h-[42px] px-4 rounded-[14px] border text-[13px] font-medium"
                            style={{
                              borderColor: 'var(--simmu-border-strong)',
                              color: 'var(--simmu-text-muted)',
                            }}
                          >
                            Deny
                          </button>
                        </div>
                      )}
                    </div>
                  )}

                  {/* Subtle tactile response actions */}
                  <div className="flex items-center gap-0.5 mt-2 -ml-2">
                    <button
                      type="button"
                      onClick={() => handleSpeak(msg)}
                      aria-label="Read aloud"
                      className="min-w-[40px] min-h-[40px] rounded-full flex items-center justify-center transition-colors hover:bg-white/5 active:scale-95"
                      style={{
                        color:
                          speakingId === msg.id
                            ? 'var(--simmu-accent)'
                            : 'var(--simmu-text-subtle)',
                      }}
                    >
                      <Volume2 className="w-[17px] h-[17px]" />
                    </button>
                    <button
                      type="button"
                      onClick={() => handleCopy(msg)}
                      aria-label="Copy message"
                      className="min-w-[40px] min-h-[40px] rounded-full flex items-center justify-center transition-colors hover:bg-white/5 active:scale-95"
                      style={{
                        color:
                          copiedId === msg.id ? 'var(--simmu-accent)' : 'var(--simmu-text-subtle)',
                      }}
                    >
                      {copiedId === msg.id ? (
                        <Check className="w-[17px] h-[17px]" />
                      ) : (
                        <Copy className="w-[17px] h-[17px]" />
                      )}
                    </button>
                    {isLastAssistant && (
                      <button
                        type="button"
                        onClick={onRegenerateLast}
                        aria-label="Regenerate response"
                        className="min-w-[40px] min-h-[40px] rounded-full flex items-center justify-center transition-colors hover:bg-white/5 active:scale-95"
                        style={{ color: 'var(--simmu-text-subtle)' }}
                      >
                        <RefreshCw className="w-[16px] h-[16px]" />
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={onOpenShareSheet}
                      aria-label="Share or export conversation"
                      className="min-w-[40px] min-h-[40px] rounded-full flex items-center justify-center transition-colors hover:bg-white/5 active:scale-95"
                      style={{ color: 'var(--simmu-text-subtle)' }}
                    >
                      <Share2 className="w-[16px] h-[16px]" />
                    </button>
                  </div>
                </div>
              );
            })}

            {/* Live Autonomous Loop & Streaming Card with Cancel Button */}
            {isStreaming && (
              <div className="flex flex-col items-start animate-fade-in space-y-2.5">
                <div className="w-full flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2.5 min-w-0">
                    <SimmuAvatar size="xs" speaking />
                    <span
                      className="text-[12px] font-mono-tabular truncate"
                      style={{ color: 'var(--simmu-text-muted)' }}
                    >
                      {offlineState.enabled
                        ? 'llama.cpp streaming locally'
                        : liveAgentSteps.length > 0
                        ? `Agent Loop · Step ${liveAgentSteps.length}/${MAX_AGENT_LOOP_STEPS}`
                        : 'Routing request…'}
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={onCancelAgentRun}
                    className="h-[32px] px-3 rounded-full border flex items-center gap-1.5 text-[11.5px] font-medium whitespace-nowrap shrink-0"
                    style={{
                      backgroundColor: 'var(--simmu-surface-1)',
                      borderColor: 'rgba(248, 113, 113, 0.35)',
                      color: '#FCA5A5',
                    }}
                  >
                    <Square className="w-3 h-3 fill-current" />
                    <span>Cancel</span>
                  </button>
                </div>

                {liveAgentSteps.length > 0 && (
                  <div
                    className="w-full p-3 rounded-[16px] border space-y-1.5"
                    style={{
                      backgroundColor: 'var(--simmu-surface-1)',
                      borderColor: 'var(--simmu-border)',
                    }}
                  >
                    {liveAgentSteps.map((step) => (
                      <div
                        key={step.id}
                        className="flex items-center justify-between gap-2 text-[11.5px] font-mono-tabular"
                      >
                        <span className="truncate" style={{ color: 'var(--simmu-accent)' }}>
                          {step.toolName}
                        </span>
                        <span className="shrink-0" style={{ color: 'var(--simmu-text-subtle)' }}>
                          {step.latencyMs}ms
                        </span>
                      </div>
                    ))}
                  </div>
                )}

                {streamingText && (
                  <div
                    className="text-[15.5px] leading-[1.66] whitespace-pre-wrap"
                    style={{ color: 'var(--simmu-text)' }}
                  >
                    {streamingText}
                    <span
                      className="inline-block w-[2px] h-[15px] ml-1 align-middle animate-pulse"
                      style={{ backgroundColor: 'var(--simmu-accent)' }}
                    />
                  </div>
                )}
              </div>
            )}
            <div ref={scrollEndRef} />
          </div>
        )}
      </div>

      {/* Floating One UI 7 AMOLED Composer Dock */}
      <div className="px-3 pt-1 pb-2.5 shrink-0">
        {pendingAttachment && (
          <div
            className="mb-2 mx-1 px-3 py-2 rounded-[16px] border flex items-center justify-between gap-2 animate-fade-in"
            style={{
              backgroundColor: 'var(--simmu-surface-1)',
              borderColor: 'var(--simmu-accent-border)',
            }}
          >
            <div className="flex items-center gap-2 min-w-0">
              <Paperclip
                className="w-3.5 h-3.5 shrink-0"
                style={{ color: 'var(--simmu-accent)' }}
              />
              <span className="text-[12.5px] truncate" style={{ color: 'var(--simmu-text)' }}>
                {pendingAttachment}
              </span>
            </div>
            <button
              type="button"
              onClick={onClearAttachment}
              aria-label="Remove attachment"
              className="p-1 rounded-full hover:bg-white/10"
              style={{ color: 'var(--simmu-text-muted)' }}
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        )}

        <div
          className="rounded-[28px] border px-3 pt-3 pb-2 transition-colors"
          style={{
            backgroundColor: 'var(--simmu-surface-1)',
            borderColor: offlineState.enabled
              ? 'var(--simmu-accent-border)'
              : 'var(--simmu-border-strong)',
          }}
        >
          <textarea
            ref={inputRef}
            rows={1}
            value={input}
            onChange={(e) => {
              setInput(e.target.value);
              e.target.style.height = 'auto';
              e.target.style.height = `${Math.min(e.target.scrollHeight, 108)}px`;
            }}
            onKeyDown={handleKeyDown}
            placeholder={
              dictating
                ? 'Listening via Whisper STT…'
                : offlineState.enabled
                ? 'Ask SIMMU offline (on-device)…'
                : 'Ask Simmu'
            }
            className="w-full bg-transparent resize-none px-2 text-[15.5px] leading-snug focus:outline-none placeholder:text-[#6B7280]"
            style={{ color: 'var(--simmu-text)' }}
          />

          <div className="flex items-center justify-between gap-2 mt-2">
            {/* Left controls: Attach + Speed or Offline Local indicator */}
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={onOpenAttachSheet}
                aria-label="Add attachment or context"
                className="w-[44px] h-[44px] rounded-full flex items-center justify-center transition-all active:scale-95 hover:bg-white/6"
                style={{ color: 'var(--simmu-text)' }}
              >
                <Plus className="w-5 h-5" />
              </button>

              {offlineState.enabled ? (
                <button
                  type="button"
                  onClick={onOpenModelSheet}
                  className="h-[38px] px-3 rounded-full border flex items-center gap-1.5 text-[12px] font-medium whitespace-nowrap shrink-0 transition-all active:scale-95"
                  style={{
                    backgroundColor: 'var(--simmu-accent-soft)',
                    borderColor: 'var(--simmu-accent-border)',
                    color: 'var(--simmu-accent)',
                  }}
                >
                  <WifiOff className="w-3.5 h-3.5" />
                  <span>Qwen3-4B · Local</span>
                </button>
              ) : (
                <button
                  type="button"
                  onClick={onCycleSpeed}
                  onContextMenu={(e) => {
                    e.preventDefault();
                    onOpenModelSheet();
                  }}
                  className="h-[38px] px-3 rounded-full border flex items-center gap-1.5 text-[12.5px] font-medium whitespace-nowrap shrink-0 transition-all active:scale-95"
                  style={{
                    backgroundColor: 'var(--simmu-surface-2)',
                    borderColor: 'var(--simmu-border)',
                    color: 'var(--simmu-text)',
                  }}
                >
                  {activeSpeed === 'think' ? (
                    <Brain className="w-3.5 h-3.5" style={{ color: 'var(--simmu-accent)' }} />
                  ) : (
                    <Zap className="w-3.5 h-3.5" style={{ color: 'var(--simmu-accent)' }} />
                  )}
                  <span>{currentSpeedMeta.label}</span>
                </button>
              )}
            </div>

            {/* Right controls: Dictate Mic + Send/Cancel or Simmu Live */}
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={handleDictate}
                aria-label="Voice dictation"
                className="w-[44px] h-[44px] rounded-full flex items-center justify-center transition-all active:scale-95 hover:bg-white/6"
                style={{
                  color: dictating ? 'var(--simmu-accent)' : 'var(--simmu-text-muted)',
                  backgroundColor: dictating ? 'var(--simmu-accent-soft)' : 'transparent',
                }}
              >
                <Mic className="w-[19px] h-[19px]" />
              </button>

              {isStreaming ? (
                <button
                  type="button"
                  onClick={onCancelAgentRun}
                  aria-label="Cancel running agent"
                  className="w-[44px] h-[44px] rounded-full flex items-center justify-center transition-transform active:scale-95"
                  style={{
                    backgroundColor: '#DC2626',
                    color: '#FFFFFF',
                  }}
                >
                  <Square className="w-4 h-4 fill-current" />
                </button>
              ) : hasInput ? (
                <button
                  type="button"
                  onClick={handleSubmit}
                  disabled={offlineLoading}
                  aria-label="Send message"
                  className="w-[44px] h-[44px] rounded-full flex items-center justify-center transition-transform active:scale-95 disabled:opacity-40"
                  style={{
                    backgroundColor: 'var(--simmu-accent)',
                    color: 'var(--simmu-accent-fg)',
                  }}
                >
                  <ArrowUp className="w-5 h-5 stroke-[2.4]" />
                </button>
              ) : (
                <button
                  type="button"
                  onClick={onOpenLiveVoice}
                  aria-label="Open Simmu Live voice mode"
                  className="w-[44px] h-[44px] rounded-full border flex items-center justify-center transition-transform active:scale-95"
                  style={{
                    backgroundColor: 'var(--simmu-accent-soft)',
                    borderColor: 'var(--simmu-accent-border)',
                    color: 'var(--simmu-accent)',
                  }}
                >
                  <AudioLines className="w-5 h-5" />
                </button>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
