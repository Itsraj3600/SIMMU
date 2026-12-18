import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Bell, ChevronDown, Loader2, Menu, PenSquare, WifiOff } from 'lucide-react';
import { AgentModuleScreens } from './components/AgentModuleScreens';
import { AttachSheet, ChatActionsSheet, ModelRouterSheet } from './components/BottomSheets';
import { ChatView } from './components/ChatView';
import { NavigationDrawer } from './components/NavigationDrawer';
import { SimmuLiveOverlay } from './components/SimmuLiveOverlay';
import { StudioInspector } from './components/StudioInspector';
import {
  AI_MODELS,
  INITIAL_CAPTURES,
  INITIAL_DEVICES,
  INITIAL_HOMELAB_LOGS,
  INITIAL_HOMELAB_NODES,
  INITIAL_MCP_INTEGRATIONS,
  INITIAL_MEMORY_FACTS,
  INITIAL_NOTIFICATIONS,
  INITIAL_PERMISSIONS,
  INITIAL_SCHEDULED_TASKS,
  INITIAL_THREADS,
  INITIAL_VAULT_SECRETS,
  OFFLINE_MODEL_VARIANTS,
  SPEED_MODES,
  THEME_PRESETS,
  buildSimulatedAgentPlan,
} from './data/simmuData';
import {
  AccentPresetId,
  AIModelId,
  AgentToolStep,
  CaptureItem,
  ChatMessage,
  ChatThread,
  MemorySyncProvider,
  OfflineEngineState,
  OfflineQuantId,
  ResponseSpeedId,
  SimmuScreenId,
} from './types/simmu';

const STORAGE_KEY = 'simmu_redesign_prefs_v3';

interface StoredPrefs {
  accentPreset: AccentPresetId;
  pureOled: boolean;
  wakeWordEnabled: boolean;
  offlineQuant: OfflineQuantId;
  offlineDownloaded: boolean;
  memorySync: MemorySyncProvider;
}

function loadPrefs(): StoredPrefs {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw) as Partial<StoredPrefs>;
      return {
        accentPreset:
          parsed.accentPreset && parsed.accentPreset in THEME_PRESETS
            ? parsed.accentPreset
            : 'sapphire',
        pureOled: typeof parsed.pureOled === 'boolean' ? parsed.pureOled : true,
        wakeWordEnabled:
          typeof parsed.wakeWordEnabled === 'boolean' ? parsed.wakeWordEnabled : true,
        offlineQuant: parsed.offlineQuant === 'q4_k_m' ? 'q4_k_m' : 'q6_k',
        offlineDownloaded:
          typeof parsed.offlineDownloaded === 'boolean' ? parsed.offlineDownloaded : false,
        memorySync:
          parsed.memorySync === 'cloudflare_d1' || parsed.memorySync === 'supabase_free'
            ? parsed.memorySync
            : 'local_only',
      };
    }
  } catch {
    // ignore storage failures
  }
  return {
    accentPreset: 'sapphire',
    pureOled: true,
    wakeWordEnabled: true,
    offlineQuant: 'q6_k',
    offlineDownloaded: false,
    memorySync: 'local_only',
  };
}

export default function App() {
  const initialPrefs = useMemo(() => loadPrefs(), []);

  // Theme & Studio state
  const [accentPreset, setAccentPreset] = useState<AccentPresetId>(initialPrefs.accentPreset);
  const [pureOled, setPureOled] = useState<boolean>(initialPrefs.pureOled);

  // App navigation & overlays
  const [activeScreen, setActiveScreen] = useState<SimmuScreenId>('chat');
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [liveVoiceOpen, setLiveVoiceOpen] = useState(false);
  const [modelSheetOpen, setModelSheetOpen] = useState(false);
  const [attachSheetOpen, setAttachSheetOpen] = useState(false);
  const [shareSheetOpen, setShareSheetOpen] = useState(false);

  // Chat & 8-step Autonomous Agent Loop state
  const [threads, setThreads] = useState<ChatThread[]>(INITIAL_THREADS);
  const [activeThreadId, setActiveThreadId] = useState<string>(INITIAL_THREADS[0].id);
  const [activeModel, setActiveModel] = useState<AIModelId>('auto');
  const [activeSpeed, setActiveSpeed] = useState<ResponseSpeedId>('fast');
  const [pendingAttachment, setPendingAttachment] = useState<string | null>(null);
  const [isStreaming, setIsStreaming] = useState(false);
  const [streamingText, setStreamingText] = useState('');
  const [liveAgentSteps, setLiveAgentSteps] = useState<AgentToolStep[]>([]);
  const streamTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const stepTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const activeRunThreadRef = useRef<string | null>(null);

  // Galaxy S24 Offline Mode (llama.cpp JNI) lazy lifecycle state — starts UNLOADED (0 MB RAM)
  const [offlineState, setOfflineState] = useState<OfflineEngineState>({
    enabled: false,
    quant: initialPrefs.offlineQuant,
    status: initialPrefs.offlineDownloaded ? 'unloaded' : 'not_downloaded',
    downloadProgress: initialPrefs.offlineDownloaded ? 100 : 0,
    ramUsedGb: 0,
    wifiOnly: true,
    lastError: null,
  });
  const offlineTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  // 26 Zero-Cost MCP Integrations + Connection Testing
  const [integrations, setIntegrations] = useState(INITIAL_MCP_INTEGRATIONS);
  const [testingIntegrationIds, setTestingIntegrationIds] = useState<Record<string, boolean>>({});

  // Persistent Memory (SQLite FTS5)
  const [memoryFacts, setMemoryFacts] = useState(INITIAL_MEMORY_FACTS);
  const [memorySync, setMemorySync] = useState<MemorySyncProvider>(initialPrefs.memorySync);

  // Agent modules state
  const [notifications, setNotifications] = useState(INITIAL_NOTIFICATIONS);
  const [extraNotificationCount, setExtraNotificationCount] = useState(12);
  const [tasks, setTasks] = useState(INITIAL_SCHEDULED_TASKS);
  const [nodes] = useState(INITIAL_HOMELAB_NODES);
  const [logs, setLogs] = useState(INITIAL_HOMELAB_LOGS);
  const [captures] = useState(INITIAL_CAPTURES);
  const [devices, setDevices] = useState(INITIAL_DEVICES);
  const [permissions, setPermissions] = useState(INITIAL_PERMISSIONS);
  const [shizukuVerifiedNote, setShizukuVerifiedNote] = useState(
    'Shizuku connected · uid=2000 ADB privileges verified (u:r:shell:s0) · Termux & UI tree ready'
  );
  const [wakeWordEnabled, setWakeWordEnabled] = useState<boolean>(initialPrefs.wakeWordEnabled);
  const [ttsLanguage, setTtsLanguage] = useState('Auto');

  // Toast state
  const [toast, setToast] = useState<string | null>(null);
  const toastTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const showToast = (msg: string) => {
    setToast(msg);
    if (toastTimerRef.current) globalThis.clearTimeout(toastTimerRef.current);
    toastTimerRef.current = globalThis.setTimeout(() => setToast(null), 2400);
  };

  useEffect(() => {
    try {
      const offlineDownloaded =
        offlineState.status !== 'not_downloaded' &&
        offlineState.status !== 'downloading' &&
        offlineState.status !== 'verifying';
      localStorage.setItem(
        STORAGE_KEY,
        JSON.stringify({
          accentPreset,
          pureOled,
          wakeWordEnabled,
          offlineQuant: offlineState.quant,
          offlineDownloaded,
          memorySync,
        })
      );
    } catch {
      // ignore storage errors
    }
  }, [accentPreset, pureOled, wakeWordEnabled, offlineState.quant, offlineState.status, memorySync]);

  useEffect(() => {
    return () => {
      if (streamTimerRef.current) globalThis.clearInterval(streamTimerRef.current);
      if (stepTimerRef.current) globalThis.clearTimeout(stepTimerRef.current);
      if (toastTimerRef.current) globalThis.clearTimeout(toastTimerRef.current);
      if (offlineTimerRef.current) globalThis.clearInterval(offlineTimerRef.current);
    };
  }, []);

  const currentPreset = THEME_PRESETS[accentPreset];
  const themeStyle = useMemo(
    () =>
      ({
        '--simmu-bg': pureOled ? '#000000' : '#07080B',
        '--simmu-surface-1': pureOled ? '#0F1115' : '#12151B',
        '--simmu-surface-2': pureOled ? '#171A21' : '#1B1F28',
        '--simmu-surface-3': '#20242E',
        '--simmu-accent': currentPreset.accent,
        '--simmu-accent-soft': currentPreset.accentSoft,
        '--simmu-accent-border': currentPreset.accentBorder,
        '--simmu-accent-fg': currentPreset.accentFg,
      }) as React.CSSProperties,
    [currentPreset, pureOled]
  );

  const activeThread = useMemo(
    () => threads.find((t) => t.id === activeThreadId) ?? threads[0],
    [threads, activeThreadId]
  );

  const enabledIntegrationIds = useMemo(
    () => new Set(integrations.filter((i) => i.enabled).map((i) => i.id)),
    [integrations]
  );

  const totalUnreadNotifications = notifications.length + extraNotificationCount;
  const activeTaskCount = tasks.filter((t) => t.enabled).length;
  const currentModelMeta = AI_MODELS.find((m) => m.id === activeModel) ?? AI_MODELS[0];

  // Offline Mode: Wi-Fi Download -> SHA-256 Verify -> Unloaded (0 MB RAM)
  const handleDownloadOfflineModel = (quant: OfflineQuantId) => {
    if (offlineTimerRef.current) globalThis.clearInterval(offlineTimerRef.current);
    const variant = OFFLINE_MODEL_VARIANTS[quant];
    setOfflineState((prev) => ({
      ...prev,
      quant,
      status: 'downloading',
      downloadProgress: 6,
      lastError: null,
    }));
    showToast(`Downloading ${variant.fileName} over Wi-Fi…`);

    let progress = 6;
    offlineTimerRef.current = globalThis.setInterval(() => {
      progress += 14;
      if (progress >= 100) {
        if (offlineTimerRef.current) globalThis.clearInterval(offlineTimerRef.current);
        offlineTimerRef.current = null;
        setOfflineState((prev) => ({
          ...prev,
          status: 'verifying',
          downloadProgress: 100,
        }));
        globalThis.setTimeout(() => {
          setOfflineState((prev) => ({
            ...prev,
            status: 'unloaded',
            downloadProgress: 100,
            ramUsedGb: 0,
          }));
          showToast(`${variant.fileName} verified · Unloaded (0 MB RAM)`);
        }, 650);
      } else {
        setOfflineState((prev) => ({
          ...prev,
          downloadProgress: progress,
        }));
      }
    }, 180);
  };

  // Lazy Load into RAM on toggle ON, Explicit Free / Unload on toggle OFF
  const handleToggleOfflineMode = () => {
    if (
      offlineState.status === 'downloading' ||
      offlineState.status === 'verifying' ||
      offlineState.status === 'loading'
    ) {
      return;
    }

    if (offlineState.enabled) {
      setOfflineState((prev) => ({
        ...prev,
        enabled: false,
        status: prev.downloadProgress === 100 ? 'unloaded' : 'not_downloaded',
        ramUsedGb: 0,
        lastError: null,
      }));
      if (activeModel === 'offline-qwen') {
        setActiveModel('auto');
      }
      showToast('Offline model unloaded · RAM freed · Cloud MCP restored');
      return;
    }

    if (offlineState.status === 'not_downloaded') {
      setModelSheetOpen(false);
      setActiveScreen('settings');
      showToast('Download the offline GGUF model over Wi-Fi first');
      return;
    }

    const variant = OFFLINE_MODEL_VARIANTS[offlineState.quant];
    setOfflineState((prev) => ({
      ...prev,
      status: 'loading',
      lastError: null,
    }));
    showToast(`Loading ${variant.fileName} into RAM…`);

    globalThis.setTimeout(() => {
      setOfflineState((prev) => ({
        ...prev,
        enabled: true,
        status: 'ready',
        ramUsedGb: variant.ramFootprintGb,
      }));
      setActiveModel('offline-qwen');
      showToast(`Offline Mode ready · Cloud MCP tools isolated`);
    }, 950);
  };

  const handleSelectOfflineQuant = (quant: OfflineQuantId) => {
    if (quant === offlineState.quant) return;
    const wasReady = offlineState.enabled && offlineState.status === 'ready';
    const nextVariant = OFFLINE_MODEL_VARIANTS[quant];
    setOfflineState((prev) => ({
      ...prev,
      quant,
      status: wasReady ? 'ready' : prev.downloadProgress === 100 ? 'unloaded' : 'not_downloaded',
      ramUsedGb: wasReady ? nextVariant.ramFootprintGb : 0,
      lastError: null,
    }));
    showToast(`Selected ${nextVariant.fileName}`);
  };

  const handleDeleteOfflineModel = () => {
    setOfflineState((prev) => ({
      ...prev,
      enabled: false,
      status: 'not_downloaded',
      downloadProgress: 0,
      ramUsedGb: 0,
      lastError: null,
    }));
    if (activeModel === 'offline-qwen') setActiveModel('auto');
    showToast('Removed GGUF file from internal storage');
  };

  const handleSimulateOomFallback = () => {
    if (offlineState.quant === 'q6_k') {
      setOfflineState((prev) => ({
        ...prev,
        enabled: false,
        status: 'oom_error',
        ramUsedGb: 0,
        lastError: 'OutOfMemoryError loading Q6_K on 8 GB RAM — falling back to Q4_K_M',
      }));
      showToast('OOM caught gracefully · switching to Q4_K_M fallback…');
      globalThis.setTimeout(() => {
        const fb = OFFLINE_MODEL_VARIANTS.q4_k_m;
        setOfflineState((prev) => ({
          ...prev,
          enabled: true,
          quant: 'q4_k_m',
          status: 'ready',
          ramUsedGb: fb.ramFootprintGb,
          lastError: null,
        }));
        setActiveModel('offline-qwen');
        showToast(`Recovered on ${fb.fileName} (${fb.ramFootprintGb} GB RAM)`);
      }, 1250);
    } else {
      showToast('Already running lightweight Q4_K_M fallback (2.8 GB RAM)');
    }
  };

  const handleCancelAgentRun = () => {
    if (streamTimerRef.current) {
      globalThis.clearInterval(streamTimerRef.current);
      streamTimerRef.current = null;
    }
    if (stepTimerRef.current) {
      globalThis.clearTimeout(stepTimerRef.current);
      stepTimerRef.current = null;
    }
    const threadId = activeRunThreadRef.current;
    if (threadId && (liveAgentSteps.length > 0 || streamingText)) {
      const cancelledMsg: ChatMessage = {
        id: `msg-cancel-${Date.now()}`,
        role: 'assistant',
        timestamp: 'Just now',
        providerLabel: offlineState.enabled ? 'Simmu · Offline (Cancelled)' : 'Simmu · Cancelled',
        isOfflineLocal: offlineState.enabled,
        steps: [
          ...liveAgentSteps,
          {
            id: `st-cancel-${Date.now()}`,
            toolName: 'agent.loop_cancelled',
            args: '{"reason":"user_cancelled"}',
            detail: 'Autonomous agent loop stopped immediately by user',
            tier: 'autonomous',
            status: 'cancelled',
            latencyMs: 0,
          },
        ],
        content: streamingText
          ? `${streamingText} [Cancelled by user]`
          : 'Agent loop cancelled before completion.',
      };
      setThreads((prev) =>
        prev.map((t) => (t.id === threadId ? { ...t, messages: [...t.messages, cancelledMsg] } : t))
      );
    }
    setIsStreaming(false);
    setStreamingText('');
    setLiveAgentSteps([]);
    activeRunThreadRef.current = null;
    showToast('Agent loop cancelled');
  };

  // Run multi-step autonomous loop (up to 8 steps) then stream final reply
  const runAgentLoopAndStream = (threadId: string, userText: string) => {
    if (streamTimerRef.current) globalThis.clearInterval(streamTimerRef.current);
    if (stepTimerRef.current) globalThis.clearTimeout(stepTimerRef.current);

    const plan = buildSimulatedAgentPlan(
      userText,
      activeModel,
      activeSpeed,
      offlineState.enabled,
      offlineState.quant,
      enabledIntegrationIds
    );

    activeRunThreadRef.current = threadId;
    setIsStreaming(true);
    setStreamingText('');
    setLiveAgentSteps([]);

    const stepQueue = plan.plannedSteps;
    let stepCursor = 0;

    const startTokenStream = () => {
      const words = plan.reply.content.split(' ');
      let idx = 0;
      streamTimerRef.current = globalThis.setInterval(() => {
        idx += 2;
        if (idx >= words.length) {
          if (streamTimerRef.current) globalThis.clearInterval(streamTimerRef.current);
          streamTimerRef.current = null;
          const finalMessage: ChatMessage = {
            id: `msg-${Date.now()}`,
            timestamp: 'Just now',
            ...plan.reply,
            steps: stepQueue.length > 0 ? stepQueue : plan.reply.steps,
          };
          setThreads((prev) =>
            prev.map((t) =>
              t.id === threadId
                ? { ...t, updatedAt: 'Just now', messages: [...t.messages, finalMessage] }
                : t
            )
          );
          setIsStreaming(false);
          setStreamingText('');
          setLiveAgentSteps([]);
          activeRunThreadRef.current = null;
        } else {
          setStreamingText(words.slice(0, idx).join(' '));
        }
      }, 32);
    };

    const advanceStep = () => {
      if (stepCursor >= stepQueue.length) {
        startTokenStream();
        return;
      }
      const nextStep = stepQueue[stepCursor];
      stepCursor += 1;
      setLiveAgentSteps((prev) => [...prev, nextStep]);
      stepTimerRef.current = globalThis.setTimeout(advanceStep, 280);
    };

    stepTimerRef.current = globalThis.setTimeout(advanceStep, 180);
  };

  const handleResolveGuardedAction = (messageId: string, approved: boolean) => {
    setThreads((prev) =>
      prev.map((t) =>
        t.id !== activeThread.id
          ? t
          : {
              ...t,
              messages: t.messages.map((m) => {
                if (m.id !== messageId || !m.guardedAction) return m;
                const updatedSteps = m.steps?.map((s) =>
                  s.status === 'pending_approval'
                    ? {
                        ...s,
                        status: approved ? ('ok' as const) : ('denied' as const),
                        latencyMs: approved ? 186 : 0,
                        detail: approved
                          ? 'Approved by Kirat & executed successfully'
                          : 'Denied by user — no external write performed',
                      }
                    : s
                );
                return {
                  ...m,
                  steps: updatedSteps,
                  guardedAction: {
                    ...m.guardedAction,
                    resolved: approved ? 'approved' : 'denied',
                  },
                };
              }),
            }
      )
    );
    showToast(approved ? 'Guarded action approved & executed' : 'Guarded action denied');
  };

  const handleSendMessage = (text: string) => {
    const userMsg: ChatMessage = {
      id: `user-${Date.now()}`,
      role: 'user',
      content: text,
      timestamp: 'Just now',
      attachmentLabel: pendingAttachment ?? undefined,
    };

    const targetId = activeThread.id;
    setPendingAttachment(null);
    setThreads((prev) =>
      prev.map((t) =>
        t.id === targetId
          ? {
              ...t,
              title: t.messages.length === 0 ? text.slice(0, 42) : t.title,
              updatedAt: 'Just now',
              messages: [...t.messages, userMsg],
            }
          : t
      )
    );
    runAgentLoopAndStream(targetId, text);
  };

  const handleNewChat = () => {
    const existingEmpty = threads.find((t) => t.messages.length === 0);
    if (existingEmpty) {
      setActiveThreadId(existingEmpty.id);
      setActiveScreen('chat');
      return;
    }
    const newThread: ChatThread = {
      id: `thread-${Date.now()}`,
      title: 'New chat',
      updatedAt: 'Just now',
      messages: [],
    };
    setThreads((prev) => [newThread, ...prev]);
    setActiveThreadId(newThread.id);
    setActiveScreen('chat');
  };

  const handleDeleteThread = (id: string) => {
    setThreads((prev) => {
      const next = prev.filter((t) => t.id !== id);
      if (next.length === 0) return prev;
      if (activeThreadId === id) setActiveThreadId(next[0].id);
      return next;
    });
    showToast('Conversation deleted');
  };

  const handleRegenerateLast = () => {
    if (isStreaming || activeThread.messages.length < 2) return;
    const lastUser = [...activeThread.messages].reverse().find((m) => m.role === 'user');
    if (!lastUser) return;
    setThreads((prev) =>
      prev.map((t) =>
        t.id === activeThread.id ? { ...t, messages: t.messages.slice(0, -1) } : t
      )
    );
    runAgentLoopAndStream(activeThread.id, lastUser.content);
  };

  const handleCycleSpeed = () => {
    const order: ResponseSpeedId[] = ['fast', 'balanced', 'think'];
    const next = order[(order.indexOf(activeSpeed) + 1) % order.length];
    setActiveSpeed(next);
    const meta = SPEED_MODES.find((s) => s.id === next);
    if (meta) showToast(`Posture: ${meta.label}`);
  };

  const handleExportChat = () => {
    const text = activeThread.messages
      .map((m) => `${m.role === 'user' ? 'Kirat' : 'Simmu'}: ${m.content}`)
      .join('\n\n');
    navigator.clipboard?.writeText(text || 'Empty Simmu chat').catch(() => {});
    showToast('Transcript copied for export');
  };

  const handleToggleIntegration = (id: string) => {
    setIntegrations((prev) =>
      prev.map((item) => (item.id === id ? { ...item, enabled: !item.enabled } : item))
    );
  };

  const handleTestIntegration = (id: string) => {
    const target = integrations.find((i) => i.id === id);
    if (!target) return;
    if (offlineState.enabled && target.requiresNetwork) {
      showToast(`${target.name} is isolated while Offline Mode is ON`);
      return;
    }
    setTestingIntegrationIds((prev) => ({ ...prev, [id]: true }));
    globalThis.setTimeout(() => {
      const nextLatency = Math.max(
        4,
        target.lastLatencyMs + Math.round((Math.random() - 0.5) * 24)
      );
      setIntegrations((prev) =>
        prev.map((i) =>
          i.id === id ? { ...i, lastLatencyMs: nextLatency, lastTested: 'Just now' } : i
        )
      );
      setTestingIntegrationIds((prev) => ({ ...prev, [id]: false }));
      showToast(`${target.name} healthy · ${nextLatency}ms`);
    }, 650);
  };

  const handleRunHomelabCommand = (
    nodeId: string,
    command: string,
    mode: 'read-only' | 'confirmed'
  ) => {
    if (offlineState.enabled) {
      showToast('Offline Mode active · turn Offline OFF to reach LAN/Tailscale hosts');
      return;
    }
    const outputs: Record<string, string> = {
      'docker ps && curl -sI https://apps.kirxt.xyz/latest.json':
        'paperless-ngx · Up 14d (healthy)\nstirling-pdf · Up 14d (healthy)\nimmich-server · Up 14d (healthy)\nplaywright-mcp · Up 6d (healthy)\napps.kirxt.xyz · HTTP/2 200 · AutoMorphe v2.4.1',
      'curl -s https://apps.kirxt.xyz/automorphe/status':
        'AutoMorphe Pipeline: PASS\n• YouTube ReVanced v20.14.43 (signed)\n• Reddit Patch v2026.08 (signed)\n• Updated 18 mins ago',
      'docker stats --no-stream paperless-ngx immich-server':
        'paperless-ngx   CPU 1.2%   MEM 412MiB\nimmich-server   CPU 2.8%   MEM 1.14GiB',
      'docker ps --format "{{.Names}} · {{.Status}}"':
        'simmu-backend · Up 9 days (healthy)\ntailscale-sidecar · Up 9 days (healthy)\nmcp-bridge · Up 4 days (healthy)\nopenhands-sandbox · Up 2 days (healthy)',
      'powershell Get-CimInstance Win32_OperatingSystem':
        'FreePhysicalMemory: 18.6 GB / 32.0 GB · Uptime: 4d 11h',
      'df -h /mnt/storage --output=pcent,avail': 'USE%  AVAIL\n 38%   1.1T',
      'tailscale status --peers':
        '100.84.12.42  kirxt-homelab  linux    active; direct 8ms\n100.84.12.19  kiratspc       windows  active; direct 11ms\n100.84.12.88  galaxy-s24     android  active; local',
      'nvidia-smi --query-gpu=temp,util --format=csv': 'temperature.gpu, utilization.gpu [%]\n44, 6 %',
      'adb -s 192.168.1.48:5555 shell dumpsys media_session | head -n 4':
        'Active session: SmartTube · State: PLAYING (4K HDR) · Volume 62%',
      'adb -s 192.168.1.48:5555 shell pm list packages | grep smarttube':
        'package:com.liskovsoft.smarttubetv (v26.44 · matches apps.kirxt.xyz)',
      'adb -s 192.168.1.48:5555 shell monkey -p com.liskovsoft.smarttubetv 1':
        'Events injected: 1 · SmartTube launched on Living Room TV',
      'adb -s 192.168.1.48:5555 shell dumpsys power | grep mWakefulness':
        'mWakefulness=Awake · HDMI-CEC active',
      'adb -s 192.168.1.48:5555 install -r automorphe-tv.apk':
        'Performing Streamed Install\nSuccess (verified signature)',
      'docker compose restart':
        'Restarting paperless-ngx ... done\nRestarting immich-server ... done\nAll services passed healthcheck in 3.2s.',
    };
    const nextLog = {
      id: `log-${Date.now()}`,
      nodeId,
      command,
      output: outputs[command] ?? 'Command executed with exit code 0.',
      timestamp: 'Just now',
      mode,
    };
    setLogs((prev) => [nextLog, ...prev]);
    showToast(mode === 'confirmed' ? 'Guarded action executed' : 'Autonomous check completed');
  };

  const handleAskAboutCapture = (cap: CaptureItem) => {
    setPendingAttachment(`${cap.title} (${cap.capturedAt})`);
    setActiveScreen('chat');
    showToast('Capture attached to composer');
  };

  // Shared interactive Simmu Phone Viewport
  const phoneViewport = (
    <div
      style={themeStyle}
      className="relative w-full h-full flex flex-col overflow-hidden select-none"
    >
      <div
        className="flex flex-col flex-1 min-h-0 relative"
        style={{ backgroundColor: 'var(--simmu-bg)', color: 'var(--simmu-text)' }}
      >
        {/* Subtle Android Status Bar (Galaxy S24 desktop frame) */}
        <div className="hidden lg:flex items-center justify-between px-6 pt-3 pb-1 text-[11.5px] font-medium shrink-0 text-white/80 font-mono-tabular">
          <span>12:44</span>
          <div className="w-20 h-4 rounded-full bg-[#090A0D] border border-white/[0.05]" />
          <div className="flex items-center gap-1.5 text-[10.5px]">
            <span>{offlineState.enabled ? 'OFFLINE' : '5G'}</span>
            <span>82%</span>
          </div>
        </div>

        {/* Main Chat Top Bar */}
        {activeScreen === 'chat' && (
          <header className="h-[56px] px-3 flex items-center justify-between gap-2 shrink-0">
            <button
              type="button"
              onClick={() => setDrawerOpen(true)}
              aria-label="Open navigation drawer"
              className="w-[44px] h-[44px] rounded-full flex items-center justify-center transition-colors hover:bg-white/6 active:scale-95 shrink-0"
              style={{ color: 'var(--simmu-text)' }}
            >
              <Menu className="w-[21px] h-[21px]" />
            </button>

            <button
              type="button"
              onClick={() => setModelSheetOpen(true)}
              className="h-[40px] px-3.5 rounded-full border flex items-center gap-1.5 transition-all active:scale-95 min-w-0"
              style={{
                backgroundColor: offlineState.enabled
                  ? 'var(--simmu-accent-soft)'
                  : 'var(--simmu-surface-1)',
                borderColor: offlineState.enabled
                  ? 'var(--simmu-accent-border)'
                  : 'var(--simmu-border)',
              }}
            >
              {offlineState.status === 'loading' ? (
                <Loader2
                  className="w-3.5 h-3.5 shrink-0 animate-spin"
                  style={{ color: 'var(--simmu-accent)' }}
                />
              ) : offlineState.enabled ? (
                <WifiOff
                  className="w-3.5 h-3.5 shrink-0"
                  style={{ color: 'var(--simmu-accent)' }}
                />
              ) : null}
              <span
                className="font-display text-[15px] font-semibold tracking-tight whitespace-nowrap"
                style={{ color: 'var(--simmu-text)' }}
              >
                Simmu
              </span>
              <span
                className="text-[12.5px] whitespace-nowrap"
                style={{
                  color: offlineState.enabled ? 'var(--simmu-accent)' : 'var(--simmu-text-muted)',
                }}
              >
                {offlineState.status === 'loading'
                  ? 'Loading'
                  : offlineState.enabled
                  ? 'Offline'
                  : currentModelMeta.shortName}
              </span>
              <ChevronDown
                className="w-3.5 h-3.5 shrink-0"
                style={{ color: 'var(--simmu-text-subtle)' }}
              />
            </button>

            <div className="flex items-center gap-0.5 shrink-0">
              <button
                type="button"
                onClick={handleToggleOfflineMode}
                aria-label={offlineState.enabled ? 'Turn Offline Mode off' : 'Turn Offline Mode on'}
                title={offlineState.enabled ? 'Offline Mode ON (tap to unload)' : 'Enable Offline Mode'}
                className="w-[42px] h-[42px] rounded-full flex items-center justify-center transition-colors hover:bg-white/6 active:scale-95"
                style={{
                  color: offlineState.enabled ? 'var(--simmu-accent)' : 'var(--simmu-text-muted)',
                }}
              >
                <WifiOff className="w-[18px] h-[18px]" />
              </button>

              <button
                type="button"
                onClick={() => setActiveScreen('notifications')}
                aria-label={`Notification replies (${totalUnreadNotifications} pending)`}
                className="relative w-[42px] h-[42px] rounded-full flex items-center justify-center transition-colors hover:bg-white/6 active:scale-95"
                style={{ color: 'var(--simmu-text)' }}
              >
                <Bell className="w-[18px] h-[18px]" />
                {totalUnreadNotifications > 0 && (
                  <span
                    className="absolute top-1.5 right-0.5 min-w-[17px] h-[15px] px-1 rounded-full flex items-center justify-center text-[9.5px] font-mono-tabular font-semibold"
                    style={{
                      backgroundColor: 'var(--simmu-accent)',
                      color: 'var(--simmu-accent-fg)',
                    }}
                  >
                    {totalUnreadNotifications > 9 ? '9+' : totalUnreadNotifications}
                  </span>
                )}
              </button>

              <button
                type="button"
                onClick={handleNewChat}
                aria-label="Start new chat"
                className="w-[42px] h-[42px] rounded-full flex items-center justify-center transition-colors hover:bg-white/6 active:scale-95"
                style={{ color: 'var(--simmu-text)' }}
              >
                <PenSquare className="w-[18px] h-[18px]" />
              </button>
            </div>
          </header>
        )}

        {/* Active Screen Router */}
        <main className="flex-1 min-h-0 flex flex-col">
          {activeScreen === 'chat' ? (
            <ChatView
              messages={activeThread.messages}
              isStreaming={isStreaming}
              streamingText={streamingText}
              liveAgentSteps={liveAgentSteps}
              activeModel={activeModel}
              activeSpeed={activeSpeed}
              offlineState={offlineState}
              pendingAttachment={pendingAttachment}
              onClearAttachment={() => setPendingAttachment(null)}
              onSendMessage={handleSendMessage}
              onCancelAgentRun={handleCancelAgentRun}
              onResolveGuardedAction={handleResolveGuardedAction}
              onRegenerateLast={handleRegenerateLast}
              onOpenAttachSheet={() => setAttachSheetOpen(true)}
              onOpenModelSheet={() => setModelSheetOpen(true)}
              onOpenOfflineSettings={() => setActiveScreen('settings')}
              onCycleSpeed={handleCycleSpeed}
              onOpenLiveVoice={() => setLiveVoiceOpen(true)}
              onOpenShareSheet={() => setShareSheetOpen(true)}
              onNotify={showToast}
            />
          ) : (
            <AgentModuleScreens
              screen={activeScreen}
              onBack={() => setActiveScreen('chat')}
              onNavigate={(scr) => setActiveScreen(scr)}
              onNotify={showToast}
              notifications={notifications}
              extraNotificationCount={extraNotificationCount}
              onApproveNotification={(id) => {
                setNotifications((prev) => prev.filter((n) => n.id !== id));
                showToast('Guarded reply approved & sent');
              }}
              onDismissNotification={(id) => {
                setNotifications((prev) => prev.filter((n) => n.id !== id));
                showToast('Draft dismissed');
              }}
              onClearExtraNotifications={() => {
                setExtraNotificationCount(0);
                showToast('Low-priority alerts cleared');
              }}
              tasks={tasks}
              onToggleTask={(id) => {
                setTasks((prev) =>
                  prev.map((t) => (t.id === id ? { ...t, enabled: !t.enabled } : t))
                );
              }}
              onAddTask={(title, schedule, target) => {
                setTasks((prev) => [
                  {
                    id: `task-${Date.now()}`,
                    title,
                    schedule,
                    target,
                    lastRun: 'Scheduled · Not run yet',
                    enabled: true,
                  },
                  ...prev,
                ]);
                showToast('Scheduled routine created');
              }}
              nodes={nodes}
              logs={logs}
              onRunCommand={handleRunHomelabCommand}
              captures={captures}
              onAskAboutCapture={handleAskAboutCapture}
              devices={devices}
              onPingDevices={() => {
                setDevices((prev) => prev.map((d) => ({ ...d, lastHeartbeat: 'Just now' })));
                showToast('Heartbeat acknowledged by 4 devices');
              }}
              permissions={permissions}
              onTogglePermission={(id) => {
                setPermissions((prev) =>
                  prev.map((p) => (p.id === id ? { ...p, granted: !p.granted } : p))
                );
              }}
              onVerifyShizuku={() => {
                setShizukuVerifiedNote(
                  `Verified just now · uid=2000 · u:r:shell:s0 · UI tree, input & Termux ready`
                );
                showToast('Shizuku shell identity verified');
              }}
              shizukuVerifiedNote={shizukuVerifiedNote}
              vaultSecrets={INITIAL_VAULT_SECRETS}
              integrations={integrations}
              testingIntegrationIds={testingIntegrationIds}
              onToggleIntegration={handleToggleIntegration}
              onTestIntegration={handleTestIntegration}
              memoryFacts={memoryFacts}
              memorySync={memorySync}
              onChangeMemorySync={(sync) => {
                setMemorySync(sync);
                showToast(
                  sync === 'local_only'
                    ? 'Memory set to Local SQLite FTS5 only'
                    : `Memory sync enabled (${sync === 'cloudflare_d1' ? 'Cloudflare D1' : 'Supabase Free'})`
                );
              }}
              onAddMemoryFact={(key, value) => {
                setMemoryFacts((prev) => [
                  { id: `mem-${Date.now()}`, key, value, updatedAt: 'Just now' },
                  ...prev,
                ]);
                showToast('Saved to local SQLite FTS5 memory');
              }}
              wakeWordEnabled={wakeWordEnabled}
              onToggleWakeWord={() => {
                setWakeWordEnabled((v) => !v);
                showToast(!wakeWordEnabled ? 'Sherpa-ONNX wake word enabled' : 'Wake word paused');
              }}
              offlineState={offlineState}
              onToggleOfflineMode={handleToggleOfflineMode}
              onDownloadOfflineModel={handleDownloadOfflineModel}
              onDeleteOfflineModel={handleDeleteOfflineModel}
              onSelectOfflineQuant={handleSelectOfflineQuant}
              onSimulateOomFallback={handleSimulateOomFallback}
              ttsLanguage={ttsLanguage}
              onChangeTtsLanguage={(lang) => {
                setTtsLanguage(lang);
                showToast(`Speech locale: ${lang}`);
              }}
            />
          )}
        </main>

        {/* Android Gesture Navigation Pill (desktop frame only) */}
        <div className="hidden lg:flex justify-center py-2 shrink-0">
          <div className="w-28 h-1 rounded-full bg-white/25" />
        </div>

        {/* Slide-Out One UI Navigation Drawer */}
        <NavigationDrawer
          open={drawerOpen}
          activeScreen={activeScreen}
          activeThreadId={activeThread.id}
          threads={threads}
          unreadNotifications={totalUnreadNotifications}
          activeTaskCount={activeTaskCount}
          captureCount={captures.length}
          onClose={() => setDrawerOpen(false)}
          onNewChat={handleNewChat}
          onSelectThread={(id) => {
            setActiveThreadId(id);
            setActiveScreen('chat');
          }}
          onDeleteThread={handleDeleteThread}
          onNavigate={(screen) => setActiveScreen(screen)}
        />

        {/* Bottom Sheets */}
        <ModelRouterSheet
          open={modelSheetOpen}
          activeModel={activeModel}
          activeSpeed={activeSpeed}
          offlineState={offlineState}
          onSelectModel={(id) => {
            if (offlineState.enabled && id !== 'offline-qwen') {
              setOfflineState((prev) => ({
                ...prev,
                enabled: false,
                status: prev.downloadProgress === 100 ? 'unloaded' : 'not_downloaded',
                ramUsedGb: 0,
              }));
              showToast(`Switched to ${AI_MODELS.find((m) => m.id === id)?.name} · Offline RAM freed`);
            } else {
              showToast(`Engine: ${AI_MODELS.find((m) => m.id === id)?.name ?? id}`);
            }
            setActiveModel(id);
          }}
          onSelectSpeed={(id) => setActiveSpeed(id)}
          onToggleOfflineMode={handleToggleOfflineMode}
          onOpenOfflineSettings={() => setActiveScreen('settings')}
          onClose={() => setModelSheetOpen(false)}
        />

        <AttachSheet
          open={attachSheetOpen}
          onAttach={(label) => {
            setPendingAttachment(label);
            showToast(`Attached ${label}`);
          }}
          onOpenCaptures={() => setActiveScreen('captures')}
          onClose={() => setAttachSheetOpen(false)}
        />

        <ChatActionsSheet
          open={shareSheetOpen}
          onShare={() => showToast('Share sheet prepared')}
          onExport={handleExportChat}
          onPin={() => showToast('Conversation pinned to drawer')}
          onClear={() => {
            setThreads((prev) =>
              prev.map((t) => (t.id === activeThread.id ? { ...t, messages: [] } : t))
            );
            showToast('Conversation cleared');
          }}
          onClose={() => setShareSheetOpen(false)}
        />

        {/* Full-Screen Simmu Live Voice Mode */}
        <SimmuLiveOverlay
          open={liveVoiceOpen}
          wakeWordEnabled={wakeWordEnabled}
          offlineEnabled={offlineState.enabled}
          onClose={() => setLiveVoiceOpen(false)}
          onCommitTranscript={(userSpeech, reply) => {
            const uMsg: ChatMessage = {
              id: `live-u-${Date.now()}`,
              role: 'user',
              content: userSpeech,
              timestamp: 'Just now',
            };
            const aMsg: ChatMessage = {
              id: `live-a-${Date.now() + 1}`,
              role: 'assistant',
              content: reply,
              timestamp: 'Just now',
              providerLabel: offlineState.enabled
                ? 'Simmu Live · Offline Qwen3-4B'
                : 'Simmu Live · Gemini',
              isOfflineLocal: offlineState.enabled,
            };
            setThreads((prev) =>
              prev.map((t) =>
                t.id === activeThread.id ? { ...t, messages: [...t.messages, uMsg, aMsg] } : t
              )
            );
            showToast('Simmu Live transcript saved');
          }}
        />

        {/* Subtle bottom toast inside phone viewport */}
        {toast && (
          <div className="pointer-events-none absolute bottom-20 inset-x-0 flex justify-center z-50 px-6 animate-fade-in">
            <div
              className="px-4 py-2 rounded-full border text-[12.5px] font-medium shadow-lg backdrop-blur-md text-center"
              style={{
                backgroundColor: 'rgba(20, 23, 30, 0.94)',
                borderColor: 'var(--simmu-border-strong)',
                color: '#F4F6FA',
              }}
            >
              {toast}
            </div>
          </div>
        )}
      </div>
    </div>
  );

  return (
    <div className="min-h-dvh bg-[#06070A] text-[#F4F6FA]">
      {/* Mobile (<1024px): Edge-to-edge full-screen Simmu app */}
      <div className="lg:hidden h-dvh w-full">{phoneViewport}</div>

      {/* Desktop (>=1024px): Full-viewport Flagship Redesign Studio */}
      <div className="hidden lg:flex h-screen max-w-[1440px] mx-auto px-8 py-6 gap-10 items-center justify-center">
        {/* Left Stage: Interactive AMOLED Android Phone Chassis (Galaxy S24) */}
        <div className="shrink-0 flex flex-col items-center">
          <div
            className="w-[398px] h-[828px] max-h-[calc(100vh-48px)] rounded-[46px] p-[9px] border border-white/[0.12] shadow-[0_28px_80px_rgba(0,0,0,0.85)]"
            style={{
              background:
                'linear-gradient(180deg, rgba(36,40,49,0.9) 0%, rgba(16,18,23,0.98) 100%)',
            }}
          >
            <div className="w-full h-full rounded-[38px] overflow-hidden border border-white/[0.06] bg-black">
              {phoneViewport}
            </div>
          </div>
        </div>

        {/* Right Stage: Companion Redesign & Modular Agent Studio */}
        <div
          style={themeStyle}
          className="flex-1 min-w-0 h-[828px] max-h-[calc(100vh-48px)] rounded-[32px] border border-white/[0.075] bg-[#0A0C10] p-7 flex flex-col overflow-hidden"
        >
          <StudioInspector
            activeScreen={activeScreen}
            accentPreset={accentPreset}
            pureOled={pureOled}
            drawerOpen={drawerOpen}
            liveVoiceOpen={liveVoiceOpen}
            offlineState={offlineState}
            enabledIntegrationCount={enabledIntegrationIds.size}
            totalIntegrationCount={integrations.length}
            onSelectScreen={(scr) => {
              setDrawerOpen(false);
              setLiveVoiceOpen(false);
              setActiveScreen(scr);
            }}
            onSelectPreset={(preset) => {
              setAccentPreset(preset);
              showToast(`Palette: ${THEME_PRESETS[preset].name}`);
            }}
            onTogglePureOled={() => setPureOled((v) => !v)}
            onToggleDrawer={() => {
              setLiveVoiceOpen(false);
              setDrawerOpen((v) => !v);
            }}
            onOpenLiveVoice={() => {
              setDrawerOpen(false);
              setLiveVoiceOpen(true);
            }}
            onOpenModelSheet={() => {
              setDrawerOpen(false);
              setLiveVoiceOpen(false);
              setActiveScreen('chat');
              setModelSheetOpen(true);
            }}
            onToggleOfflineMode={handleToggleOfflineMode}
            onOpenNewChat={() => {
              setDrawerOpen(false);
              setLiveVoiceOpen(false);
              handleNewChat();
            }}
            onNotify={showToast}
          />
        </div>
      </div>
    </div>
  );
}
