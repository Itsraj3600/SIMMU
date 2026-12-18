import React, { useMemo, useState } from 'react';
import {
  AlertTriangle,
  ArrowLeft,
  ChevronRight,
  Copy,
  Database,
  Download,
  Eye,
  EyeOff,
  Laptop,
  Loader2,
  Lock,
  Play,
  Plug,
  Plus,
  RefreshCw,
  Search,
  Send,
  ShieldCheck,
  Trash2,
  Tv,
  Wifi,
  WifiOff,
} from 'lucide-react';
import {
  INTEGRATION_CATEGORIES,
  MAX_AGENT_LOOP_STEPS,
  OFFLINE_INFERENCE_CONFIG,
  OFFLINE_MODEL_VARIANTS,
  OFFLINE_SYSTEM_PROMPT,
} from '../data/simmuData';
import {
  CaptureItem,
  HomelabCommandLog,
  HomelabNode,
  IntegrationCategoryId,
  McpIntegrationItem,
  MemoryFact,
  MemorySyncProvider,
  NotificationDraft,
  OfflineEngineState,
  OfflineQuantId,
  PermissionItem,
  ScheduledTaskItem,
  SdcpDevice,
  SimmuScreenId,
  VaultSecret,
} from '../types/simmu';
import { formatOfflineStatus, isOfflineModelBusy } from './BottomSheets';

interface AgentModuleScreensProps {
  screen: Exclude<SimmuScreenId, 'chat'>;
  onBack: () => void;
  onNavigate: (screen: SimmuScreenId) => void;
  onNotify: (msg: string) => void;
  // Notifications
  notifications: NotificationDraft[];
  extraNotificationCount: number;
  onApproveNotification: (id: string) => void;
  onDismissNotification: (id: string) => void;
  onClearExtraNotifications: () => void;
  // Scheduled Tasks
  tasks: ScheduledTaskItem[];
  onToggleTask: (id: string) => void;
  onAddTask: (title: string, schedule: string, target: string) => void;
  // Homelab / PC / Chromecast TV
  nodes: HomelabNode[];
  logs: HomelabCommandLog[];
  onRunCommand: (nodeId: string, command: string, mode: 'read-only' | 'confirmed') => void;
  // Captures
  captures: CaptureItem[];
  onAskAboutCapture: (capture: CaptureItem) => void;
  // Devices
  devices: SdcpDevice[];
  onPingDevices: () => void;
  // Permissions
  permissions: PermissionItem[];
  onTogglePermission: (id: string) => void;
  onVerifyShizuku: () => void;
  shizukuVerifiedNote: string;
  // Vault
  vaultSecrets: VaultSecret[];
  // Integrations Manager (26 MCP modules)
  integrations: McpIntegrationItem[];
  testingIntegrationIds: Record<string, boolean>;
  onToggleIntegration: (id: string) => void;
  onTestIntegration: (id: string) => void;
  // Persistent Memory (SQLite + FTS5)
  memoryFacts: MemoryFact[];
  memorySync: MemorySyncProvider;
  onChangeMemorySync: (sync: MemorySyncProvider) => void;
  onAddMemoryFact: (key: string, value: string) => void;
  // Settings + Offline Mode (Galaxy S24 llama.cpp)
  wakeWordEnabled: boolean;
  onToggleWakeWord: () => void;
  offlineState: OfflineEngineState;
  onToggleOfflineMode: () => void;
  onDownloadOfflineModel: (quant: OfflineQuantId) => void;
  onDeleteOfflineModel: () => void;
  onSelectOfflineQuant: (quant: OfflineQuantId) => void;
  onSimulateOomFallback: () => void;
  ttsLanguage: string;
  onChangeTtsLanguage: (lang: string) => void;
}

const SCREEN_META: Record<Exclude<SimmuScreenId, 'chat'>, { title: string; subtitle: string }> = {
  notifications: {
    title: 'Notification Replies',
    subtitle: 'Guarded QuickDesk drafts waiting for one-tap approval',
  },
  scheduled: {
    title: 'Scheduled Tasks',
    subtitle: 'Autonomous routines running on your schedule',
  },
  homelab: {
    title: 'Homelab, PC & TV',
    subtitle: 'kirxt-homelab, KiratsPC (Tailscale WS) & Chromecast ADB',
  },
  captures: {
    title: 'Captures (1h)',
    subtitle: 'Ephemeral Shizuku, Playwright & Paperless captures',
  },
  devices: {
    title: 'Devices',
    subtitle: 'Galaxy S24, kirxt-homelab, KiratsPC & Android TV',
  },
  permissions: {
    title: 'Permissions & Policy',
    subtitle: 'Shizuku uid=2000, Android Keystore & 3-tier safety rules',
  },
  vault: {
    title: 'Secure Vault',
    subtitle: 'Android Keystore / EncryptedSharedPreferences secrets',
  },
  connectors: {
    title: 'Integrations Manager',
    subtitle: '26 zero-cost MCP modules with toggles & live connection tests',
  },
  settings: {
    title: 'Settings',
    subtitle: 'Offline Mode, Integrations Manager, SQLite Memory & Voice',
  },
};

const ToggleSwitch: React.FC<{
  checked: boolean;
  disabled?: boolean;
  onChange: () => void;
  label: string;
}> = ({ checked, disabled = false, onChange, label }) => (
  <button
    type="button"
    role="switch"
    aria-checked={checked}
    aria-label={label}
    disabled={disabled}
    onClick={onChange}
    className="w-11 h-6 rounded-full p-0.5 transition-colors shrink-0 disabled:opacity-45 focus-visible:outline-2 focus-visible:outline-offset-2"
    style={{
      backgroundColor: checked ? 'var(--simmu-accent)' : 'rgba(255,255,255,0.14)',
    }}
  >
    <div
      className={`w-5 h-5 rounded-full bg-white transition-transform duration-150 ${
        checked ? 'translate-x-5' : 'translate-x-0'
      }`}
    />
  </button>
);

export const AgentModuleScreens: React.FC<AgentModuleScreensProps> = ({
  screen,
  onBack,
  onNavigate,
  onNotify,
  notifications,
  extraNotificationCount,
  onApproveNotification,
  onDismissNotification,
  onClearExtraNotifications,
  tasks,
  onToggleTask,
  onAddTask,
  nodes,
  logs,
  onRunCommand,
  captures,
  onAskAboutCapture,
  devices,
  onPingDevices,
  permissions,
  onTogglePermission,
  onVerifyShizuku,
  shizukuVerifiedNote,
  vaultSecrets,
  integrations,
  testingIntegrationIds,
  onToggleIntegration,
  onTestIntegration,
  memoryFacts,
  memorySync,
  onChangeMemorySync,
  onAddMemoryFact,
  wakeWordEnabled,
  onToggleWakeWord,
  offlineState,
  onToggleOfflineMode,
  onDownloadOfflineModel,
  onDeleteOfflineModel,
  onSelectOfflineQuant,
  onSimulateOomFallback,
  ttsLanguage,
  onChangeTtsLanguage,
}) => {
  const [selectedNodeId, setSelectedNodeId] = useState(nodes[0]?.id ?? 'node-lab');
  const [confirmDestructive, setConfirmDestructive] = useState(false);
  const [newTaskOpen, setNewTaskOpen] = useState(false);
  const [taskTitle, setTaskTitle] = useState('');
  const [taskSchedule, setTaskSchedule] = useState('Daily · 9:00 PM');
  const [revealedIds, setRevealedIds] = useState<Record<string, boolean>>({});
  const [checkingUpdate, setCheckingUpdate] = useState(false);
  const [updateNote, setUpdateNote] = useState('v2.0.0-amoled · Up to date');
  const [editingDraftId, setEditingDraftId] = useState<string | null>(null);
  const [editedText, setEditedText] = useState('');

  // Integrations Manager filter state
  const [categoryFilter, setCategoryFilter] = useState<'all' | IntegrationCategoryId>('all');
  const [integrationQuery, setIntegrationQuery] = useState('');

  // Persistent Memory quick-add state
  const [memoryKey, setMemoryKey] = useState('');
  const [memoryValue, setMemoryValue] = useState('');

  const meta = SCREEN_META[screen];
  const currentVariant = OFFLINE_MODEL_VARIANTS[offlineState.quant];
  const offlineBusy = isOfflineModelBusy(offlineState.status);
  const isModelDownloaded =
    offlineState.status !== 'not_downloaded' &&
    offlineState.status !== 'downloading' &&
    offlineState.status !== 'verifying';

  const selectedNode = nodes.find((n) => n.id === selectedNodeId) ?? nodes[0];
  const enabledIntegrationsCount = integrations.filter((i) => i.enabled).length;

  const filteredIntegrations = useMemo(() => {
    const q = integrationQuery.trim().toLowerCase();
    return integrations.filter((item) => {
      const catMatch = categoryFilter === 'all' || item.category === categoryFilter;
      const textMatch =
        !q ||
        item.name.toLowerCase().includes(q) ||
        item.provider.toLowerCase().includes(q) ||
        item.capabilities.toLowerCase().includes(q);
      return catMatch && textMatch;
    });
  }, [integrations, categoryFilter, integrationQuery]);

  const nodePresets =
    selectedNode?.kind === 'tv'
      ? [
          {
            label: 'Media State',
            cmd: 'adb -s 192.168.1.48:5555 shell dumpsys media_session | head -n 4',
          },
          {
            label: 'Sideload Check',
            cmd: 'adb -s 192.168.1.48:5555 shell pm list packages | grep smarttube',
          },
          {
            label: 'Launch SmartTube',
            cmd: 'adb -s 192.168.1.48:5555 shell monkey -p com.liskovsoft.smarttubetv 1',
          },
          {
            label: 'TV Display Status',
            cmd: 'adb -s 192.168.1.48:5555 shell dumpsys power | grep mWakefulness',
          },
        ]
      : selectedNode?.kind === 'pc'
      ? [
          { label: 'Docker Health', cmd: 'docker ps --format "{{.Names}} · {{.Status}}"' },
          { label: 'PowerShell RAM', cmd: 'powershell Get-CimInstance Win32_OperatingSystem' },
          { label: 'Tailscale Peers', cmd: 'tailscale status --peers' },
          { label: 'GPU & Temp', cmd: 'nvidia-smi --query-gpu=temp,util --format=csv' },
        ]
      : [
          {
            label: 'Docker + apps.kirxt',
            cmd: 'docker ps && curl -sI https://apps.kirxt.xyz/latest.json',
          },
          { label: 'AutoMorphe APKs', cmd: 'curl -s https://apps.kirxt.xyz/automorphe/status' },
          { label: 'Disk & Storage', cmd: 'df -h /mnt/storage --output=pcent,avail' },
          { label: 'Paperless + Immich', cmd: 'docker stats --no-stream paperless-ngx immich-server' },
        ];

  return (
    <div className="flex flex-col h-full min-h-0 animate-fade-in">
      {/* Compact Sticky Sub-screen Bar */}
      <div
        className="h-[54px] px-3 flex items-center justify-between shrink-0 border-b"
        style={{ borderColor: 'var(--simmu-border)' }}
      >
        <button
          type="button"
          onClick={onBack}
          aria-label="Back to chat"
          className="min-w-[44px] min-h-[44px] rounded-full flex items-center justify-center hover:bg-white/6 active:scale-95"
          style={{ color: 'var(--simmu-text)' }}
        >
          <ArrowLeft className="w-5 h-5" />
        </button>
        <span
          className="font-display text-[15px] font-semibold truncate px-2"
          style={{ color: 'var(--simmu-text)' }}
        >
          {meta.title}
        </span>
        <div className="w-[44px] flex justify-end">
          {screen === 'scheduled' && (
            <button
              type="button"
              onClick={() => setNewTaskOpen((v) => !v)}
              aria-label="Create scheduled task"
              className="w-[40px] h-[40px] rounded-full flex items-center justify-center hover:bg-white/6"
              style={{ color: 'var(--simmu-accent)' }}
            >
              <Plus className="w-5 h-5" />
            </button>
          )}
          {screen === 'devices' && (
            <button
              type="button"
              onClick={onPingDevices}
              aria-label="Send SDCP heartbeat"
              className="w-[40px] h-[40px] rounded-full flex items-center justify-center hover:bg-white/6"
              style={{ color: 'var(--simmu-accent)' }}
            >
              <RefreshCw className="w-4 h-4" />
            </button>
          )}
        </div>
      </div>

      {/* Scrollable One UI 7 Body */}
      <div className="flex-1 overflow-y-auto simmu-scroll px-4 pt-5 pb-8 space-y-5">
        <div className="px-1">
          <h1
            className="font-display text-[24px] font-semibold tracking-tight leading-tight"
            style={{ color: 'var(--simmu-text)' }}
          >
            {meta.title}
          </h1>
          <p className="text-[13px] mt-1 leading-snug" style={{ color: 'var(--simmu-text-muted)' }}>
            {meta.subtitle}
          </p>
        </div>

        {/* 1. NOTIFICATION REPLIES */}
        {screen === 'notifications' && (
          <div className="space-y-3">
            {notifications.length === 0 && extraNotificationCount === 0 ? (
              <div
                className="p-6 rounded-[24px] border text-center"
                style={{
                  backgroundColor: 'var(--simmu-surface-1)',
                  borderColor: 'var(--simmu-border)',
                }}
              >
                <div className="text-[15px] font-medium" style={{ color: 'var(--simmu-text)' }}>
                  Inbox queue is clear
                </div>
                <p className="text-[12.5px] mt-1" style={{ color: 'var(--simmu-text-muted)' }}>
                  New guarded drafts from Gmail, Telegram, Discord, and WhatsApp appear here.
                </p>
              </div>
            ) : (
              <>
                {notifications.map((item) => {
                  const isEditing = editingDraftId === item.id;
                  return (
                    <div
                      key={item.id}
                      className="p-4 rounded-[24px] border space-y-3"
                      style={{
                        backgroundColor: 'var(--simmu-surface-1)',
                        borderColor: 'var(--simmu-border)',
                      }}
                    >
                      <div className="flex items-center justify-between gap-2 text-[12px]">
                        <div className="flex items-center gap-1.5 min-w-0">
                          <span
                            className="font-semibold truncate"
                            style={{ color: 'var(--simmu-text)' }}
                          >
                            {item.sender}
                          </span>
                          <span style={{ color: 'var(--simmu-text-subtle)' }}>·</span>
                          <span style={{ color: 'var(--simmu-text-muted)' }}>{item.app}</span>
                        </div>
                        <span
                          className="font-mono-tabular shrink-0"
                          style={{ color: 'var(--simmu-text-subtle)' }}
                        >
                          {item.receivedAt}
                        </span>
                      </div>

                      <p
                        className="text-[13.5px] leading-snug"
                        style={{ color: 'var(--simmu-text-muted)' }}
                      >
                        “{item.incomingPreview}”
                      </p>

                      <div
                        className="p-3 rounded-[16px] border"
                        style={{
                          backgroundColor: 'var(--simmu-surface-2)',
                          borderColor: 'var(--simmu-border)',
                        }}
                      >
                        <div className="text-[11px] mb-1" style={{ color: 'var(--simmu-accent)' }}>
                          Guarded draft · {item.confidence}
                        </div>
                        {isEditing ? (
                          <textarea
                            rows={2}
                            value={editedText}
                            onChange={(e) => setEditedText(e.target.value)}
                            className="w-full bg-transparent text-[13.5px] leading-snug focus:outline-none resize-none"
                            style={{ color: 'var(--simmu-text)' }}
                          />
                        ) : (
                          <p
                            className="text-[13.5px] leading-snug"
                            style={{ color: 'var(--simmu-text)' }}
                          >
                            {item.draftReply}
                          </p>
                        )}
                      </div>

                      <div className="flex items-center gap-2 pt-0.5">
                        <button
                          type="button"
                          onClick={() => {
                            setEditingDraftId(null);
                            onApproveNotification(item.id);
                          }}
                          className="flex-1 h-[42px] rounded-[14px] flex items-center justify-center gap-1.5 text-[13px] font-semibold transition-transform active:scale-[0.98]"
                          style={{
                            backgroundColor: 'var(--simmu-accent)',
                            color: 'var(--simmu-accent-fg)',
                          }}
                        >
                          <Send className="w-3.5 h-3.5" />
                          <span>Approve & Send</span>
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            if (isEditing) {
                              setEditingDraftId(null);
                              onNotify('Draft updated');
                            } else {
                              setEditingDraftId(item.id);
                              setEditedText(item.draftReply);
                            }
                          }}
                          className="h-[42px] px-3.5 rounded-[14px] border text-[13px] font-medium"
                          style={{
                            borderColor: 'var(--simmu-border-strong)',
                            color: 'var(--simmu-text)',
                          }}
                        >
                          {isEditing ? 'Done' : 'Edit'}
                        </button>
                        <button
                          type="button"
                          onClick={() => onDismissNotification(item.id)}
                          aria-label="Dismiss draft"
                          className="w-[42px] h-[42px] rounded-[14px] border flex items-center justify-center"
                          style={{
                            borderColor: 'var(--simmu-border)',
                            color: 'var(--simmu-text-muted)',
                          }}
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </div>
                    </div>
                  );
                })}

                {extraNotificationCount > 0 && (
                  <div
                    className="p-4 rounded-[22px] border flex items-center justify-between gap-3"
                    style={{
                      backgroundColor: 'var(--simmu-surface-1)',
                      borderColor: 'var(--simmu-border)',
                    }}
                  >
                    <div>
                      <div
                        className="text-[14px] font-medium"
                        style={{ color: 'var(--simmu-text)' }}
                      >
                        {extraNotificationCount} low-priority alerts
                      </div>
                      <div className="text-[12px]" style={{ color: 'var(--simmu-text-muted)' }}>
                        Promos & automated digests ready to archive
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={onClearExtraNotifications}
                      className="h-[40px] px-3.5 rounded-[14px] border text-[12.5px] font-medium whitespace-nowrap shrink-0"
                      style={{
                        backgroundColor: 'var(--simmu-surface-2)',
                        borderColor: 'var(--simmu-border-strong)',
                        color: 'var(--simmu-text)',
                      }}
                    >
                      Clear all
                    </button>
                  </div>
                )}
              </>
            )}
          </div>
        )}

        {/* 2. SCHEDULED TASKS */}
        {screen === 'scheduled' && (
          <div className="space-y-4">
            {newTaskOpen && (
              <div
                className="p-4 rounded-[24px] border space-y-3 animate-fade-in"
                style={{
                  backgroundColor: 'var(--simmu-surface-1)',
                  borderColor: 'var(--simmu-accent-border)',
                }}
              >
                <div className="text-[14px] font-semibold" style={{ color: 'var(--simmu-text)' }}>
                  New scheduled routine
                </div>
                <input
                  type="text"
                  value={taskTitle}
                  onChange={(e) => setTaskTitle(e.target.value)}
                  placeholder="e.g., Check apps.kirxt.xyz & Weather"
                  className="w-full h-[44px] px-3.5 rounded-[14px] border bg-transparent text-[13.5px] focus:outline-none"
                  style={{ borderColor: 'var(--simmu-border-strong)', color: 'var(--simmu-text)' }}
                />
                <input
                  type="text"
                  value={taskSchedule}
                  onChange={(e) => setTaskSchedule(e.target.value)}
                  placeholder="Schedule (e.g., Daily · 9:00 PM)"
                  className="w-full h-[44px] px-3.5 rounded-[14px] border bg-transparent text-[13.5px] focus:outline-none"
                  style={{ borderColor: 'var(--simmu-border)', color: 'var(--simmu-text-muted)' }}
                />
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      if (!taskTitle.trim()) return;
                      onAddTask(
                        taskTitle.trim(),
                        taskSchedule.trim() || 'Daily',
                        'kirxt-homelab · MCP'
                      );
                      setTaskTitle('');
                      setNewTaskOpen(false);
                    }}
                    className="flex-1 h-[42px] rounded-[14px] text-[13px] font-semibold"
                    style={{
                      backgroundColor: 'var(--simmu-accent)',
                      color: 'var(--simmu-accent-fg)',
                    }}
                  >
                    Save routine
                  </button>
                  <button
                    type="button"
                    onClick={() => setNewTaskOpen(false)}
                    className="h-[42px] px-4 rounded-[14px] border text-[13px]"
                    style={{ borderColor: 'var(--simmu-border)', color: 'var(--simmu-text-muted)' }}
                  >
                    Cancel
                  </button>
                </div>
              </div>
            )}

            <div
              className="rounded-[24px] border overflow-hidden divide-y"
              style={{
                backgroundColor: 'var(--simmu-surface-1)',
                borderColor: 'var(--simmu-border)',
              }}
            >
              {tasks.map((task, idx) => (
                <div
                  key={task.id}
                  className="p-4 flex items-center justify-between gap-3"
                  style={{ borderTopColor: idx > 0 ? 'var(--simmu-border)' : 'transparent' }}
                >
                  <div className="min-w-0">
                    <div
                      className="text-[14.5px] font-medium"
                      style={{ color: 'var(--simmu-text)' }}
                    >
                      {task.title}
                    </div>
                    <div
                      className="text-[12px] mt-0.5"
                      style={{ color: 'var(--simmu-text-muted)' }}
                    >
                      {task.schedule} · {task.target}
                    </div>
                    <div
                      className="text-[11.5px] mt-1 font-mono-tabular"
                      style={{ color: 'var(--simmu-text-subtle)' }}
                    >
                      {task.lastRun}
                    </div>
                  </div>
                  <ToggleSwitch
                    checked={task.enabled}
                    onChange={() => onToggleTask(task.id)}
                    label={`Toggle ${task.title}`}
                  />
                </div>
              ))}
            </div>
          </div>
        )}

        {/* 3. HOMELAB, PC & CHROMECAST TV RUNNER */}
        {screen === 'homelab' && (
          <div className="space-y-4">
            <div className="grid grid-cols-1 gap-2">
              {nodes.map((node) => {
                const selected = selectedNodeId === node.id;
                return (
                  <button
                    key={node.id}
                    type="button"
                    onClick={() => setSelectedNodeId(node.id)}
                    className="p-3.5 rounded-[20px] border text-left flex items-center justify-between gap-3 transition-colors"
                    style={{
                      backgroundColor: selected
                        ? 'var(--simmu-accent-soft)'
                        : 'var(--simmu-surface-1)',
                      borderColor: selected ? 'var(--simmu-accent-border)' : 'var(--simmu-border)',
                    }}
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        {node.kind === 'tv' ? (
                          <Tv className="w-4 h-4 shrink-0" style={{ color: 'var(--simmu-accent)' }} />
                        ) : (
                          <Laptop
                            className="w-4 h-4 shrink-0"
                            style={{ color: 'var(--simmu-accent)' }}
                          />
                        )}
                        <span
                          className="text-[14px] font-semibold truncate"
                          style={{ color: 'var(--simmu-text)' }}
                        >
                          {node.name}
                        </span>
                      </div>
                      <div
                        className="text-[11.5px] mt-0.5 truncate"
                        style={{ color: 'var(--simmu-text-muted)' }}
                      >
                        {node.os} · {node.host}
                      </div>
                    </div>
                    <div
                      className="text-right text-[11px] font-mono-tabular shrink-0"
                      style={{ color: 'var(--simmu-text-subtle)' }}
                    >
                      <div>{node.cpuLoad}</div>
                      <div>{node.ramUsage}</div>
                    </div>
                  </button>
                );
              })}
            </div>

            <div
              className="p-4 rounded-[24px] border space-y-2.5"
              style={{
                backgroundColor: 'var(--simmu-surface-1)',
                borderColor: 'var(--simmu-border)',
              }}
            >
              <div className="text-[12px] font-medium" style={{ color: 'var(--simmu-text-muted)' }}>
                Autonomous read-only actions ({selectedNode?.name})
              </div>
              <div className="grid grid-cols-2 gap-2">
                {nodePresets.map((preset) => (
                  <button
                    key={preset.label}
                    type="button"
                    onClick={() => onRunCommand(selectedNodeId, preset.cmd, 'read-only')}
                    className="min-h-[44px] px-3 rounded-[14px] border flex items-center gap-2 text-[12px] font-medium text-left transition-transform active:scale-[0.98]"
                    style={{
                      backgroundColor: 'var(--simmu-surface-2)',
                      borderColor: 'var(--simmu-border)',
                      color: 'var(--simmu-text)',
                    }}
                  >
                    <Play
                      className="w-3.5 h-3.5 shrink-0"
                      style={{ color: 'var(--simmu-accent)' }}
                    />
                    <span className="truncate">{preset.label}</span>
                  </button>
                ))}
              </div>

              <div className="pt-2">
                {!confirmDestructive ? (
                  <button
                    type="button"
                    onClick={() => setConfirmDestructive(true)}
                    className="w-full min-h-[44px] px-3.5 rounded-[14px] border flex items-center justify-between text-[13px] font-medium"
                    style={{
                      borderColor: 'rgba(248, 113, 113, 0.28)',
                      color: '#FCA5A5',
                    }}
                  >
                    <span className="flex items-center gap-2">
                      <AlertTriangle className="w-4 h-4" />
                      {selectedNode?.kind === 'tv'
                        ? 'Sideload APK via ADB-over-LAN'
                        : 'Restart Docker Compose Stack'}
                    </span>
                    <span className="text-[11px] opacity-75">Guarded</span>
                  </button>
                ) : (
                  <div
                    className="p-3 rounded-[16px] border space-y-2.5 animate-fade-in"
                    style={{
                      backgroundColor: 'rgba(239, 68, 68, 0.08)',
                      borderColor: 'rgba(248, 113, 113, 0.35)',
                    }}
                  >
                    <div className="text-[12.5px] font-medium text-[#FECACA]">
                      Confirm guarded execution on {selectedNode?.name}?
                    </div>
                    <div className="flex gap-2">
                      <button
                        type="button"
                        onClick={() => {
                          onRunCommand(
                            selectedNodeId,
                            selectedNode?.kind === 'tv'
                              ? 'adb -s 192.168.1.48:5555 install -r automorphe-tv.apk'
                              : 'docker compose restart',
                            'confirmed'
                          );
                          setConfirmDestructive(false);
                        }}
                        className="flex-1 h-[38px] rounded-[12px] bg-[#DC2626] text-white text-[12.5px] font-semibold"
                      >
                        Approve & Run
                      </button>
                      <button
                        type="button"
                        onClick={() => setConfirmDestructive(false)}
                        className="h-[38px] px-3.5 rounded-[12px] border text-[12.5px]"
                        style={{ borderColor: 'var(--simmu-border)', color: 'var(--simmu-text)' }}
                      >
                        Cancel
                      </button>
                    </div>
                  </div>
                )}
              </div>
            </div>

            <div className="space-y-2.5">
              <div
                className="px-1 text-[12px] font-medium"
                style={{ color: 'var(--simmu-text-muted)' }}
              >
                Recent output
              </div>
              {logs.map((log) => (
                <div
                  key={log.id}
                  className="p-3.5 rounded-[20px] border space-y-2"
                  style={{
                    backgroundColor: '#0A0C10',
                    borderColor: 'var(--simmu-border)',
                  }}
                >
                  <div className="flex items-center justify-between gap-2 text-[11px] font-mono-tabular">
                    <span className="truncate" style={{ color: 'var(--simmu-accent)' }}>
                      $ {log.command}
                    </span>
                    <span className="shrink-0" style={{ color: 'var(--simmu-text-subtle)' }}>
                      {log.timestamp}
                    </span>
                  </div>
                  <pre
                    className="text-[11.5px] leading-relaxed font-mono-tabular whitespace-pre-wrap overflow-x-auto"
                    style={{ color: '#CBD5E1' }}
                  >
                    {log.output}
                  </pre>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* 4. CAPTURES (1H) */}
        {screen === 'captures' && (
          <div className="grid grid-cols-1 gap-3">
            {captures.map((cap) => (
              <div
                key={cap.id}
                className="p-4 rounded-[24px] border space-y-3"
                style={{
                  backgroundColor: 'var(--simmu-surface-1)',
                  borderColor: 'var(--simmu-border)',
                }}
              >
                <div
                  className="h-24 rounded-[16px] border px-3.5 py-3 flex flex-col justify-between"
                  style={{
                    background:
                      'linear-gradient(135deg, rgba(255,255,255,0.03) 0%, var(--simmu-accent-soft) 100%)',
                    borderColor: 'var(--simmu-border)',
                  }}
                >
                  <div className="flex items-center justify-between text-[11px] font-mono-tabular">
                    <span style={{ color: 'var(--simmu-accent)' }}>{cap.source}</span>
                    <span style={{ color: 'var(--simmu-text-subtle)' }}>{cap.expiresIn}</span>
                  </div>
                  <div
                    className="text-[12px] font-mono-tabular truncate"
                    style={{ color: 'var(--simmu-text)' }}
                  >
                    {cap.summary}
                  </div>
                </div>

                <div className="flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <div
                      className="text-[14px] font-medium truncate"
                      style={{ color: 'var(--simmu-text)' }}
                    >
                      {cap.title}
                    </div>
                    <div className="text-[12px]" style={{ color: 'var(--simmu-text-muted)' }}>
                      Captured {cap.capturedAt}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => onAskAboutCapture(cap)}
                    className="h-[40px] px-3.5 rounded-[14px] text-[12.5px] font-semibold whitespace-nowrap shrink-0 transition-transform active:scale-95"
                    style={{
                      backgroundColor: 'var(--simmu-accent)',
                      color: 'var(--simmu-accent-fg)',
                    }}
                  >
                    Ask Simmu
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}

        {/* 5. DEVICES */}
        {screen === 'devices' && (
          <div className="space-y-3">
            {devices.map((dev) => (
              <div
                key={dev.id}
                className="p-4 rounded-[24px] border flex items-start justify-between gap-3"
                style={{
                  backgroundColor: 'var(--simmu-surface-1)',
                  borderColor: 'var(--simmu-border)',
                }}
              >
                <div className="flex items-start gap-3 min-w-0">
                  <div
                    className="w-10 h-10 rounded-[14px] flex items-center justify-center shrink-0"
                    style={{
                      backgroundColor: 'var(--simmu-surface-2)',
                      color: 'var(--simmu-accent)',
                    }}
                  >
                    {dev.id === 'dev-tv' ? (
                      <Tv className="w-[18px] h-[18px]" />
                    ) : (
                      <Laptop className="w-[18px] h-[18px]" />
                    )}
                  </div>
                  <div className="min-w-0">
                    <div
                      className="text-[14.5px] font-semibold"
                      style={{ color: 'var(--simmu-text)' }}
                    >
                      {dev.name}
                    </div>
                    <div
                      className="text-[12.5px] mt-0.5 leading-snug"
                      style={{ color: 'var(--simmu-text-muted)' }}
                    >
                      {dev.role}
                    </div>
                    <div
                      className="text-[11.5px] font-mono-tabular mt-1.5"
                      style={{ color: 'var(--simmu-text-subtle)' }}
                    >
                      {dev.transport} · {dev.batteryOrLoad} · {dev.lastHeartbeat}
                    </div>
                  </div>
                </div>
              </div>
            ))}
            <button
              type="button"
              onClick={onPingDevices}
              className="w-full h-[46px] rounded-[18px] border text-[13.5px] font-medium transition-transform active:scale-[0.985]"
              style={{
                backgroundColor: 'var(--simmu-surface-2)',
                borderColor: 'var(--simmu-border-strong)',
                color: 'var(--simmu-text)',
              }}
            >
              Send Tailscale & ADB Heartbeat
            </button>
          </div>
        )}

        {/* 6. PERMISSIONS & TIERED SECURITY POLICY */}
        {screen === 'permissions' && (
          <div className="space-y-4">
            {/* 3-Tier Policy Summary */}
            <div
              className="p-4 rounded-[24px] border space-y-2.5"
              style={{
                backgroundColor: 'var(--simmu-surface-1)',
                borderColor: 'var(--simmu-border)',
              }}
            >
              <div className="text-[14px] font-semibold" style={{ color: 'var(--simmu-text)' }}>
                3-Tier Security Policy (Max {MAX_AGENT_LOOP_STEPS} Steps)
              </div>
              <div className="space-y-2 text-[12px] leading-snug">
                <div>
                  <span className="font-semibold" style={{ color: 'var(--simmu-accent)' }}>
                    Autonomous:
                  </span>{' '}
                  <span style={{ color: 'var(--simmu-text-muted)' }}>
                    Read/search/list, weather, maps, finance, screenshots, server health, app launch.
                  </span>
                </div>
                <div>
                  <span className="font-semibold text-[#FBBF24]">Guarded (Confirm Card):</span>{' '}
                  <span style={{ color: 'var(--simmu-text-muted)' }}>
                    Sending email/messages, Calendar edits, Drive/OneDrive writes, settings changes,
                    destructive Docker/shell, PR pushes.
                  </span>
                </div>
                <div>
                  <span className="font-semibold text-[#FCA5A5]">Hard-Restricted (Blocked):</span>{' '}
                  <span style={{ color: 'var(--simmu-text-muted)' }}>
                    Password/auth changes, financial transfers, disk wipes, factory resets.
                  </span>
                </div>
              </div>
            </div>

            <div
              className="p-4 rounded-[24px] border space-y-3"
              style={{
                backgroundColor: 'var(--simmu-surface-1)',
                borderColor: 'var(--simmu-accent-border)',
              }}
            >
              <div className="flex items-center gap-2.5">
                <ShieldCheck className="w-5 h-5" style={{ color: 'var(--simmu-accent)' }} />
                <div
                  className="text-[14.5px] font-semibold"
                  style={{ color: 'var(--simmu-text)' }}
                >
                  Shizuku Shell Bridge (Galaxy S24)
                </div>
              </div>
              <p
                className="text-[12.5px] font-mono-tabular leading-relaxed"
                style={{ color: 'var(--simmu-text-muted)' }}
              >
                {shizukuVerifiedNote}
              </p>
              <button
                type="button"
                onClick={onVerifyShizuku}
                className="w-full h-[42px] rounded-[14px] text-[13px] font-semibold transition-transform active:scale-[0.98]"
                style={{
                  backgroundColor: 'var(--simmu-accent)',
                  color: 'var(--simmu-accent-fg)',
                }}
              >
                Verify Shizuku Binder Identity
              </button>
            </div>

            <div
              className="rounded-[24px] border overflow-hidden divide-y"
              style={{
                backgroundColor: 'var(--simmu-surface-1)',
                borderColor: 'var(--simmu-border)',
              }}
            >
              {permissions.map((perm, idx) => (
                <div
                  key={perm.id}
                  className="p-4 flex items-center justify-between gap-3"
                  style={{ borderTopColor: idx > 0 ? 'var(--simmu-border)' : 'transparent' }}
                >
                  <div className="min-w-0">
                    <div className="text-[14px] font-medium" style={{ color: 'var(--simmu-text)' }}>
                      {perm.name}
                    </div>
                    <div
                      className="text-[12px] mt-0.5 leading-snug"
                      style={{ color: 'var(--simmu-text-muted)' }}
                    >
                      {perm.scope}
                    </div>
                  </div>
                  <ToggleSwitch
                    checked={perm.granted}
                    onChange={() => onTogglePermission(perm.id)}
                    label={`Toggle ${perm.name}`}
                  />
                </div>
              ))}
            </div>
          </div>
        )}

        {/* 7. SECURE VAULT */}
        {screen === 'vault' && (
          <div className="space-y-3">
            {vaultSecrets.map((secret) => {
              const revealed = !!revealedIds[secret.id];
              return (
                <div
                  key={secret.id}
                  className="p-4 rounded-[24px] border space-y-2.5"
                  style={{
                    backgroundColor: 'var(--simmu-surface-1)',
                    borderColor: 'var(--simmu-border)',
                  }}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2 min-w-0">
                      <Lock className="w-4 h-4 shrink-0" style={{ color: 'var(--simmu-accent)' }} />
                      <span
                        className="text-[14px] font-semibold truncate"
                        style={{ color: 'var(--simmu-text)' }}
                      >
                        {secret.label}
                      </span>
                    </div>
                    <span
                      className="text-[11px] shrink-0"
                      style={{ color: 'var(--simmu-text-subtle)' }}
                    >
                      {secret.updatedAt}
                    </span>
                  </div>
                  <div className="text-[12px]" style={{ color: 'var(--simmu-text-muted)' }}>
                    {secret.category}
                  </div>
                  <div
                    className="p-3 rounded-[14px] border flex items-center justify-between gap-2"
                    style={{
                      backgroundColor: '#0A0C10',
                      borderColor: 'var(--simmu-border)',
                    }}
                  >
                    <span
                      className="text-[12px] font-mono-tabular truncate"
                      style={{ color: revealed ? 'var(--simmu-text)' : 'var(--simmu-text-muted)' }}
                    >
                      {revealed ? secret.revealedValue : secret.maskedValue}
                    </span>
                    <div className="flex items-center gap-1 shrink-0">
                      <button
                        type="button"
                        onClick={() =>
                          setRevealedIds((prev) => ({ ...prev, [secret.id]: !prev[secret.id] }))
                        }
                        aria-label={revealed ? 'Hide secret' : 'Reveal secret'}
                        className="w-[36px] h-[36px] rounded-full flex items-center justify-center hover:bg-white/6"
                        style={{ color: 'var(--simmu-text-muted)' }}
                      >
                        {revealed ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          navigator.clipboard?.writeText(secret.revealedValue).catch(() => {});
                          onNotify(`${secret.label} copied`);
                        }}
                        aria-label={`Copy ${secret.label}`}
                        className="w-[36px] h-[36px] rounded-full flex items-center justify-center hover:bg-white/6"
                        style={{ color: 'var(--simmu-text-muted)' }}
                      >
                        <Copy className="w-4 h-4" />
                      </button>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}

        {/* 8. INTEGRATIONS MANAGER (26 ZERO-COST MCP MODULES) */}
        {screen === 'connectors' && (
          <div className="space-y-4">
            {offlineState.enabled && (
              <div
                className="p-3.5 rounded-[18px] border flex items-center gap-2.5 text-[12.5px]"
                style={{
                  backgroundColor: 'var(--simmu-accent-soft)',
                  borderColor: 'var(--simmu-accent-border)',
                  color: 'var(--simmu-text)',
                }}
              >
                <WifiOff className="w-4 h-4 shrink-0" style={{ color: 'var(--simmu-accent)' }} />
                <span>
                  Offline Mode is ON — all cloud & LAN MCP tools are isolated and bypassed. Only
                  on-device modules remain active.
                </span>
              </div>
            )}

            {/* Search bar */}
            <div
              className="h-[44px] px-3.5 rounded-[16px] border flex items-center gap-2.5"
              style={{
                backgroundColor: 'var(--simmu-surface-1)',
                borderColor: 'var(--simmu-border-strong)',
              }}
            >
              <Search className="w-4 h-4 shrink-0" style={{ color: 'var(--simmu-text-subtle)' }} />
              <input
                type="text"
                value={integrationQuery}
                onChange={(e) => setIntegrationQuery(e.target.value)}
                placeholder="Search 26 MCP tools (Gmail, Paperless, Tavily…)"
                className="w-full bg-transparent text-[13.5px] focus:outline-none placeholder:text-[#646C7C]"
                style={{ color: 'var(--simmu-text)' }}
              />
            </div>

            {/* Category filter tabs */}
            <div className="flex items-center gap-1.5 overflow-x-auto pb-1 simmu-scroll">
              {INTEGRATION_CATEGORIES.map((cat) => {
                const active = categoryFilter === cat.id;
                return (
                  <button
                    key={cat.id}
                    type="button"
                    onClick={() => setCategoryFilter(cat.id)}
                    className="h-[36px] px-3 rounded-[12px] border text-[12px] font-medium whitespace-nowrap shrink-0 transition-colors"
                    style={{
                      backgroundColor: active
                        ? 'var(--simmu-accent-soft)'
                        : 'var(--simmu-surface-1)',
                      borderColor: active ? 'var(--simmu-accent-border)' : 'var(--simmu-border)',
                      color: active ? 'var(--simmu-text)' : 'var(--simmu-text-muted)',
                    }}
                  >
                    {cat.label}
                  </button>
                );
              })}
            </div>

            <div
              className="flex items-center justify-between px-1 text-[12px]"
              style={{ color: 'var(--simmu-text-muted)' }}
            >
              <span>Showing {filteredIntegrations.length} modules</span>
              <span className="font-mono-tabular">
                {enabledIntegrationsCount}/{integrations.length} enabled
              </span>
            </div>

            {/* Individual MCP Module Cards */}
            <div className="space-y-2.5">
              {filteredIntegrations.map((item) => {
                const isTesting = !!testingIntegrationIds[item.id];
                const bypassedOffline = offlineState.enabled && item.requiresNetwork;
                const statusText = isTesting
                  ? 'Testing…'
                  : !item.enabled
                  ? 'Disabled'
                  : bypassedOffline
                  ? 'Bypassed · Offline'
                  : item.requiresNetwork
                  ? `Ready · ${item.lastLatencyMs}ms`
                  : `On-Device · ${item.lastLatencyMs}ms`;

                return (
                  <div
                    key={item.id}
                    className="p-4 rounded-[22px] border space-y-2.5"
                    style={{
                      backgroundColor: 'var(--simmu-surface-1)',
                      borderColor:
                        item.enabled && !bypassedOffline
                          ? 'var(--simmu-border-strong)'
                          : 'var(--simmu-border)',
                      opacity: item.enabled ? 1 : 0.72,
                    }}
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <div
                          className="text-[14px] font-semibold leading-snug"
                          style={{ color: 'var(--simmu-text)' }}
                        >
                          {item.name}
                        </div>
                        <div
                          className="text-[11.5px] mt-0.5"
                          style={{ color: 'var(--simmu-text-muted)' }}
                        >
                          {item.provider} · {item.authMode}
                        </div>
                      </div>
                      <ToggleSwitch
                        checked={item.enabled}
                        onChange={() => onToggleIntegration(item.id)}
                        label={`Enable ${item.name}`}
                      />
                    </div>

                    <p
                      className="text-[12.5px] leading-snug"
                      style={{ color: 'var(--simmu-text-muted)' }}
                    >
                      {item.capabilities}
                    </p>

                    <div
                      className="pt-2 border-t flex items-center justify-between gap-2 text-[11.5px]"
                      style={{ borderColor: 'var(--simmu-border)' }}
                    >
                      <div className="flex items-center gap-1.5 min-w-0 font-mono-tabular">
                        <span
                          className="truncate"
                          style={{
                            color: isTesting
                              ? 'var(--simmu-accent)'
                              : !item.enabled || bypassedOffline
                              ? 'var(--simmu-text-subtle)'
                              : '#6EE7B7',
                          }}
                        >
                          {statusText}
                        </span>
                        <span style={{ color: 'var(--simmu-text-subtle)' }}>·</span>
                        <span
                          className="truncate"
                          style={{ color: 'var(--simmu-text-subtle)' }}
                        >
                          {item.tier}
                        </span>
                      </div>
                      <button
                        type="button"
                        disabled={!item.enabled || isTesting}
                        onClick={() => onTestIntegration(item.id)}
                        className="h-[34px] px-3 rounded-[10px] border text-[11.5px] font-medium whitespace-nowrap shrink-0 disabled:opacity-40"
                        style={{
                          backgroundColor: 'var(--simmu-surface-2)',
                          borderColor: 'var(--simmu-border-strong)',
                          color: 'var(--simmu-text)',
                        }}
                      >
                        {isTesting ? 'Pinging…' : 'Test'}
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {/* 9. SETTINGS — OFFLINE MODE, INTEGRATIONS MANAGER, SQLITE FTS5 MEMORY & VOICE */}
        {screen === 'settings' && (
          <div className="space-y-4">
            {/* Quick Link into Integrations Manager */}
            <button
              type="button"
              onClick={() => onNavigate('connectors')}
              className="w-full p-4 rounded-[24px] border flex items-center justify-between gap-3 text-left transition-transform active:scale-[0.985]"
              style={{
                backgroundColor: 'var(--simmu-surface-1)',
                borderColor: 'var(--simmu-accent-border)',
              }}
            >
              <div className="flex items-center gap-3 min-w-0">
                <div
                  className="w-10 h-10 rounded-[14px] flex items-center justify-center shrink-0"
                  style={{
                    backgroundColor: 'var(--simmu-accent-soft)',
                    color: 'var(--simmu-accent)',
                  }}
                >
                  <Plug className="w-[18px] h-[18px]" />
                </div>
                <div className="min-w-0">
                  <div
                    className="text-[14.5px] font-semibold"
                    style={{ color: 'var(--simmu-text)' }}
                  >
                    Integrations Manager
                  </div>
                  <div className="text-[12px] mt-0.5" style={{ color: 'var(--simmu-text-muted)' }}>
                    {enabledIntegrationsCount} of {integrations.length} zero-cost MCP modules active
                  </div>
                </div>
              </div>
              <ChevronRight className="w-5 h-5 shrink-0" style={{ color: 'var(--simmu-text-muted)' }} />
            </button>

            {/* Offline Mode (llama.cpp JNI on Galaxy S24 8 GB RAM) */}
            <div
              className="p-4 rounded-[24px] border space-y-3.5"
              style={{
                backgroundColor: 'var(--simmu-surface-1)',
                borderColor: offlineState.enabled
                  ? 'var(--simmu-accent-border)'
                  : 'var(--simmu-border-strong)',
              }}
            >
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-start gap-2.5 min-w-0">
                  {offlineBusy ? (
                    <Loader2
                      className="w-5 h-5 shrink-0 mt-0.5 animate-spin"
                      style={{ color: 'var(--simmu-accent)' }}
                    />
                  ) : (
                    <WifiOff
                      className="w-5 h-5 shrink-0 mt-0.5"
                      style={{ color: 'var(--simmu-accent)' }}
                    />
                  )}
                  <div className="min-w-0">
                    <div
                      className="text-[15px] font-semibold"
                      style={{ color: 'var(--simmu-text)' }}
                    >
                      Offline Mode · llama.cpp
                    </div>
                    <div
                      className="text-[12px] mt-0.5"
                      style={{ color: 'var(--simmu-text-muted)' }}
                    >
                      {OFFLINE_INFERENCE_CONFIG.deviceProfile} · Isolated from cloud MCP
                    </div>
                  </div>
                </div>
                <ToggleSwitch
                  checked={offlineState.enabled}
                  disabled={offlineBusy}
                  onChange={onToggleOfflineMode}
                  label="Toggle Offline Mode"
                />
              </div>

              <div
                className="p-3 rounded-[16px] border space-y-1.5"
                style={{
                  backgroundColor: '#0A0C10',
                  borderColor:
                    offlineState.status === 'oom_error'
                      ? 'rgba(248, 113, 113, 0.38)'
                      : 'var(--simmu-border)',
                }}
              >
                <div className="flex items-center justify-between gap-2 text-[12px]">
                  <span style={{ color: 'var(--simmu-text-muted)' }}>Engine status</span>
                  <span
                    className="font-mono-tabular font-medium"
                    style={{
                      color:
                        offlineState.status === 'oom_error'
                          ? '#FCA5A5'
                          : offlineState.status === 'ready'
                          ? 'var(--simmu-accent)'
                          : 'var(--simmu-text)',
                    }}
                  >
                    {formatOfflineStatus(offlineState)}
                  </span>
                </div>
                <div
                  className="text-[11px] font-mono-tabular truncate"
                  style={{ color: 'var(--simmu-text-subtle)' }}
                >
                  Path: {currentVariant.storagePath}
                </div>
                <div
                  className="text-[11px] font-mono-tabular"
                  style={{ color: 'var(--simmu-text-subtle)' }}
                >
                  temp {OFFLINE_INFERENCE_CONFIG.temperature} · top_p{' '}
                  {OFFLINE_INFERENCE_CONFIG.topP} · n_ctx {OFFLINE_INFERENCE_CONFIG.nCtx}
                </div>
              </div>

              {(offlineState.status === 'downloading' || offlineState.status === 'verifying') && (
                <div className="space-y-1.5">
                  <div className="h-2 rounded-full bg-white/10 overflow-hidden">
                    <div
                      className="h-full rounded-full transition-all duration-150"
                      style={{
                        width: `${offlineState.downloadProgress}%`,
                        backgroundColor: 'var(--simmu-accent)',
                      }}
                    />
                  </div>
                  <div
                    className="flex items-center justify-between text-[11px] font-mono-tabular"
                    style={{ color: 'var(--simmu-text-muted)' }}
                  >
                    <span className="inline-flex items-center gap-1">
                      <Wifi className="w-3 h-3" /> Wi-Fi verified
                    </span>
                    <span>
                      {offlineState.status === 'verifying'
                        ? 'SHA-256 checking…'
                        : `${offlineState.downloadProgress}% of ${currentVariant.fileSizeGb}`}
                    </span>
                  </div>
                </div>
              )}

              <div className="grid grid-cols-2 gap-2">
                {(['q6_k', 'q4_k_m'] as OfflineQuantId[]).map((qId) => {
                  const spec = OFFLINE_MODEL_VARIANTS[qId];
                  const selected = offlineState.quant === qId;
                  return (
                    <button
                      key={qId}
                      type="button"
                      disabled={offlineBusy}
                      onClick={() => onSelectOfflineQuant(qId)}
                      className="p-3 rounded-[16px] border text-left transition-colors disabled:opacity-50"
                      style={{
                        backgroundColor: selected
                          ? 'var(--simmu-accent-soft)'
                          : 'var(--simmu-surface-2)',
                        borderColor: selected
                          ? 'var(--simmu-accent-border)'
                          : 'var(--simmu-border)',
                      }}
                    >
                      <div
                        className="text-[12.5px] font-semibold"
                        style={{ color: 'var(--simmu-text)' }}
                      >
                        {qId === 'q6_k' ? 'Q6_K Primary' : 'Q4_K_M Fallback'}
                      </div>
                      <div
                        className="text-[11px] font-mono-tabular mt-0.5"
                        style={{ color: 'var(--simmu-text-muted)' }}
                      >
                        {spec.fileSizeGb} · ~{spec.ramFootprintGb} GB RAM
                      </div>
                    </button>
                  );
                })}
              </div>

              <div className="flex flex-wrap gap-2">
                {!isModelDownloaded ? (
                  <button
                    type="button"
                    disabled={offlineBusy}
                    onClick={() => onDownloadOfflineModel(offlineState.quant)}
                    className="flex-1 h-[44px] px-4 rounded-[14px] flex items-center justify-center gap-2 text-[13px] font-semibold transition-transform active:scale-[0.98] disabled:opacity-50"
                    style={{
                      backgroundColor: 'var(--simmu-accent)',
                      color: 'var(--simmu-accent-fg)',
                    }}
                  >
                    <Download className="w-4 h-4" />
                    <span>
                      {offlineState.status === 'downloading'
                        ? `Downloading (${offlineState.downloadProgress}%)`
                        : offlineState.status === 'verifying'
                        ? 'Verifying File…'
                        : `Download Offline Model (${currentVariant.fileSizeGb})`}
                    </span>
                  </button>
                ) : (
                  <>
                    <button
                      type="button"
                      disabled={offlineBusy}
                      onClick={onSimulateOomFallback}
                      className="flex-1 h-[42px] px-3 rounded-[14px] border text-[12px] font-medium whitespace-nowrap disabled:opacity-50"
                      style={{
                        backgroundColor: 'var(--simmu-surface-2)',
                        borderColor: 'var(--simmu-border-strong)',
                        color: 'var(--simmu-text)',
                      }}
                    >
                      Test OOM Fallback
                    </button>
                    <button
                      type="button"
                      disabled={offlineBusy}
                      onClick={onDeleteOfflineModel}
                      className="h-[42px] px-3.5 rounded-[14px] border text-[12px] font-medium whitespace-nowrap disabled:opacity-50"
                      style={{
                        borderColor: 'rgba(248, 113, 113, 0.3)',
                        color: '#FCA5A5',
                      }}
                    >
                      Remove GGUF
                    </button>
                  </>
                )}
              </div>

              <div
                className="p-3 rounded-[14px] border text-[11.5px] leading-relaxed"
                style={{
                  backgroundColor: '#0A0C10',
                  borderColor: 'var(--simmu-border)',
                  color: 'var(--simmu-text-muted)',
                }}
              >
                <div className="text-[11px] font-medium mb-1" style={{ color: 'var(--simmu-text)' }}>
                  Offline System Prompt
                </div>
                “{OFFLINE_SYSTEM_PROMPT}”
              </div>
            </div>

            {/* Persistent Memory Layer (SQLite + FTS5 + Optional Cloud Sync) */}
            <div
              className="p-4 rounded-[24px] border space-y-3"
              style={{
                backgroundColor: 'var(--simmu-surface-1)',
                borderColor: 'var(--simmu-border)',
              }}
            >
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Database className="w-4 h-4" style={{ color: 'var(--simmu-accent)' }} />
                  <div className="text-[14px] font-semibold" style={{ color: 'var(--simmu-text)' }}>
                    Memory Layer · SQLite FTS5
                  </div>
                </div>
                <span
                  className="text-[11.5px] font-mono-tabular"
                  style={{ color: 'var(--simmu-text-subtle)' }}
                >
                  {memoryFacts.length} facts
                </span>
              </div>

              <div
                className="grid grid-cols-3 gap-1 p-1 rounded-[14px] border"
                style={{ backgroundColor: '#0A0C10', borderColor: 'var(--simmu-border)' }}
              >
                {(
                  [
                    { id: 'local_only', label: 'Local Only' },
                    { id: 'cloudflare_d1', label: 'CF D1 Sync' },
                    { id: 'supabase_free', label: 'Supabase' },
                  ] as { id: MemorySyncProvider; label: string }[]
                ).map((opt) => (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() => onChangeMemorySync(opt.id)}
                    className="h-[36px] rounded-[10px] text-[11.5px] font-medium whitespace-nowrap"
                    style={{
                      backgroundColor:
                        memorySync === opt.id ? 'var(--simmu-surface-2)' : 'transparent',
                      color:
                        memorySync === opt.id ? 'var(--simmu-text)' : 'var(--simmu-text-muted)',
                    }}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>

              <div className="space-y-1.5">
                {memoryFacts.slice(0, 3).map((fact) => (
                  <div
                    key={fact.id}
                    className="px-3 py-2 rounded-[14px] border text-[12px]"
                    style={{
                      backgroundColor: '#0A0C10',
                      borderColor: 'var(--simmu-border)',
                    }}
                  >
                    <span className="font-medium" style={{ color: 'var(--simmu-text)' }}>
                      {fact.key}:
                    </span>{' '}
                    <span style={{ color: 'var(--simmu-text-muted)' }}>{fact.value}</span>
                  </div>
                ))}
              </div>

              <div className="flex gap-2">
                <input
                  type="text"
                  value={memoryKey}
                  onChange={(e) => setMemoryKey(e.target.value)}
                  placeholder="Fact label"
                  className="w-1/3 h-[40px] px-3 rounded-[12px] border bg-transparent text-[12px] focus:outline-none"
                  style={{ borderColor: 'var(--simmu-border)', color: 'var(--simmu-text)' }}
                />
                <input
                  type="text"
                  value={memoryValue}
                  onChange={(e) => setMemoryValue(e.target.value)}
                  placeholder="Remember detail…"
                  className="flex-1 h-[40px] px-3 rounded-[12px] border bg-transparent text-[12px] focus:outline-none"
                  style={{ borderColor: 'var(--simmu-border)', color: 'var(--simmu-text)' }}
                />
                <button
                  type="button"
                  onClick={() => {
                    if (!memoryKey.trim() || !memoryValue.trim()) return;
                    onAddMemoryFact(memoryKey.trim(), memoryValue.trim());
                    setMemoryKey('');
                    setMemoryValue('');
                  }}
                  className="h-[40px] px-3 rounded-[12px] text-[12px] font-semibold shrink-0"
                  style={{
                    backgroundColor: 'var(--simmu-accent)',
                    color: 'var(--simmu-accent-fg)',
                  }}
                >
                  Save
                </button>
              </div>
            </div>

            {/* Connection & Wake Word Group */}
            <div
              className="rounded-[24px] border overflow-hidden divide-y"
              style={{
                backgroundColor: 'var(--simmu-surface-1)',
                borderColor: 'var(--simmu-border)',
              }}
            >
              <div className="p-4 flex items-center justify-between gap-3">
                <div>
                  <div
                    className="text-[14px] font-semibold"
                    style={{ color: 'var(--simmu-text)' }}
                  >
                    Private Backend
                  </div>
                  <div
                    className="text-[12px] font-mono-tabular mt-0.5"
                    style={{ color: 'var(--simmu-text-muted)' }}
                  >
                    simmu.kirxt.xyz · Tailscale Paired
                  </div>
                </div>
                <span className="text-[12px] font-medium" style={{ color: 'var(--simmu-accent)' }}>
                  {offlineState.enabled ? 'Isolated' : 'Connected'}
                </span>
              </div>

              <div
                className="p-4 flex items-center justify-between gap-3"
                style={{ borderTopColor: 'var(--simmu-border)' }}
              >
                <div>
                  <div className="text-[14px] font-medium" style={{ color: 'var(--simmu-text)' }}>
                    Sherpa-ONNX Wake Word
                  </div>
                  <div className="text-[12px] mt-0.5" style={{ color: 'var(--simmu-text-muted)' }}>
                    Listen on-device for “Hey Simmu”
                  </div>
                </div>
                <ToggleSwitch
                  checked={wakeWordEnabled}
                  onChange={onToggleWakeWord}
                  label="Wake Word"
                />
              </div>
            </div>

            {/* Multilingual TTS Voice Preference */}
            <div
              className="p-4 rounded-[24px] border space-y-3"
              style={{
                backgroundColor: 'var(--simmu-surface-1)',
                borderColor: 'var(--simmu-border)',
              }}
            >
              <div>
                <div className="text-[14px] font-medium" style={{ color: 'var(--simmu-text)' }}>
                  Voice & Speech Locale
                </div>
                <div className="text-[12px] mt-0.5" style={{ color: 'var(--simmu-text-muted)' }}>
                  Auto-matches Gurmukhi, Devanagari, and English
                </div>
              </div>
              <div
                className="grid grid-cols-3 gap-1 p-1 rounded-[14px] border"
                style={{ backgroundColor: '#0A0C10', borderColor: 'var(--simmu-border)' }}
              >
                {['Auto', 'Punjabi (IN)', 'English'].map((lang) => (
                  <button
                    key={lang}
                    type="button"
                    onClick={() => onChangeTtsLanguage(lang)}
                    className="h-[38px] rounded-[10px] text-[12px] font-medium whitespace-nowrap"
                    style={{
                      backgroundColor:
                        ttsLanguage === lang ? 'var(--simmu-surface-2)' : 'transparent',
                      color:
                        ttsLanguage === lang ? 'var(--simmu-text)' : 'var(--simmu-text-muted)',
                    }}
                  >
                    {lang}
                  </button>
                ))}
              </div>
            </div>

            {/* App Updates */}
            <div
              className="p-4 rounded-[24px] border flex items-center justify-between gap-3"
              style={{
                backgroundColor: 'var(--simmu-surface-1)',
                borderColor: 'var(--simmu-border)',
              }}
            >
              <div className="min-w-0">
                <div className="text-[14px] font-medium" style={{ color: 'var(--simmu-text)' }}>
                  App Updates
                </div>
                <div
                  className="text-[12px] font-mono-tabular mt-0.5 truncate"
                  style={{ color: 'var(--simmu-text-muted)' }}
                >
                  {updateNote}
                </div>
              </div>
              <button
                type="button"
                disabled={checkingUpdate}
                onClick={() => {
                  setCheckingUpdate(true);
                  setUpdateNote('Checking GitHub releases…');
                  globalThis.setTimeout(() => {
                    setCheckingUpdate(false);
                    setUpdateNote('Simmu 2.0 AMOLED · Latest verified');
                    onNotify('Update check completed');
                  }, 900);
                }}
                className="h-[40px] px-3.5 rounded-[14px] border text-[12.5px] font-medium whitespace-nowrap shrink-0"
                style={{
                  backgroundColor: 'var(--simmu-surface-2)',
                  borderColor: 'var(--simmu-border-strong)',
                  color: 'var(--simmu-text)',
                }}
              >
                {checkingUpdate ? 'Checking…' : 'Check'}
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
