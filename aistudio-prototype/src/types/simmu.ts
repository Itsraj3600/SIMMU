export type AccentPresetId = 'sapphire' | 'obsidian' | 'amber' | 'cobalt';

export type SimmuScreenId =
  | 'chat'
  | 'notifications'
  | 'scheduled'
  | 'homelab'
  | 'captures'
  | 'devices'
  | 'permissions'
  | 'vault'
  | 'connectors'
  | 'settings';

export type AIModelId = 'auto' | 'gemini-2.5' | 'groq' | 'openrouter' | 'offline-qwen';
export type ResponseSpeedId = 'fast' | 'balanced' | 'think';

export type OfflineQuantId = 'q6_k' | 'q4_k_m';

export type OfflineModelStatus =
  | 'not_downloaded'
  | 'downloading'
  | 'verifying'
  | 'unloaded'
  | 'loading'
  | 'ready'
  | 'oom_error';

export type PermissionTier = 'autonomous' | 'guarded' | 'hard_restricted';

export type IntegrationCategoryId =
  | 'comms'
  | 'docs'
  | 'web_code'
  | 'data'
  | 'routing_memory'
  | 'devices';

export type IntegrationConnectionStatus =
  | 'connected'
  | 'disabled'
  | 'testing'
  | 'offline_bypassed'
  | 'local_ready';

export interface OfflineEngineState {
  enabled: boolean;
  quant: OfflineQuantId;
  status: OfflineModelStatus;
  downloadProgress: number;
  ramUsedGb: number;
  wifiOnly: boolean;
  lastError: string | null;
}

export type MemorySyncProvider = 'local_only' | 'cloudflare_d1' | 'supabase_free';

export interface MemoryFact {
  id: string;
  key: string;
  value: string;
  updatedAt: string;
}

export interface ThemePreset {
  id: AccentPresetId;
  name: string;
  subtitle: string;
  accent: string;
  accentSoft: string;
  accentBorder: string;
  accentFg: string;
  composePrimaryHex: string;
  composeSecondaryHex: string;
  composeTertiaryHex: string;
}

export interface AgentToolStep {
  id: string;
  toolName: string;
  args: string;
  detail: string;
  tier: PermissionTier;
  status: 'ok' | 'pending_approval' | 'denied' | 'blocked' | 'cancelled';
  latencyMs: number;
}

export interface PendingGuardedAction {
  id: string;
  toolName: string;
  integrationName: string;
  summary: string;
  args: string;
  resolved?: 'approved' | 'denied';
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  timestamp: string;
  providerLabel?: string;
  isOfflineLocal?: boolean;
  steps?: AgentToolStep[];
  guardedAction?: PendingGuardedAction;
  hardBlockedReason?: string;
  attachmentLabel?: string;
}

export interface ChatThread {
  id: string;
  title: string;
  updatedAt: string;
  pinned?: boolean;
  messages: ChatMessage[];
}

export interface NotificationDraft {
  id: string;
  app: 'WhatsApp' | 'Gmail' | 'Messages' | 'Discord' | 'Telegram';
  sender: string;
  incomingPreview: string;
  draftReply: string;
  receivedAt: string;
  confidence: string;
}

export interface ScheduledTaskItem {
  id: string;
  title: string;
  schedule: string;
  target: string;
  lastRun: string;
  enabled: boolean;
}

export interface HomelabNode {
  id: string;
  name: string;
  host: string;
  os: string;
  cpuLoad: string;
  ramUsage: string;
  online: boolean;
  kind: 'pc' | 'homelab' | 'tv';
}

export interface HomelabCommandLog {
  id: string;
  nodeId: string;
  command: string;
  output: string;
  timestamp: string;
  mode: 'read-only' | 'confirmed';
}

export interface CaptureItem {
  id: string;
  title: string;
  source: string;
  capturedAt: string;
  expiresIn: string;
  kind: 'terminal' | 'inbox' | 'code' | 'chart';
  summary: string;
}

export interface SdcpDevice {
  id: string;
  name: string;
  role: string;
  transport: string;
  lastHeartbeat: string;
  batteryOrLoad: string;
  online: boolean;
}

export interface PermissionItem {
  id: string;
  name: string;
  scope: string;
  granted: boolean;
  privileged?: boolean;
}

export interface VaultSecret {
  id: string;
  label: string;
  category: string;
  maskedValue: string;
  revealedValue: string;
  updatedAt: string;
}

export interface McpIntegrationItem {
  id: string;
  name: string;
  category: IntegrationCategoryId;
  provider: string;
  capabilities: string;
  authMode: string;
  tier: 'Autonomous' | 'Guarded' | 'Autonomous + Guarded';
  enabled: boolean;
  requiresNetwork: boolean;
  lastLatencyMs: number;
  lastTested?: string;
}
