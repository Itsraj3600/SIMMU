import { invoke } from "@tauri-apps/api/core";
import { open } from "@tauri-apps/plugin-shell";

export const SIMMU_BASE_URL = "https://simmu.kirxt.xyz";

export type ModelRouter = "auto" | "gemini" | "groq" | "openrouter";
export type SpeedMode = "fast" | "balanced" | "think";
export type AccentTheme = "cobalt" | "emerald" | "violet" | "amber" | "rose" | "oled";

export interface ActionLogStep {
  tool: string;
  status: "ok" | "error" | "running" | "pending";
  summary?: string;
  detail?: string;
  duration_ms?: number;
}

export interface GuardedActionCard {
  id: string;
  title: string;
  tool: string;
  summary: string;
  source: "remote" | "local";
  status: "pending" | "approved" | "denied" | "executed" | "failed";
  result?: unknown;
  isBuild?: boolean;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  timestamp: string;
  model?: string;
  actionLog?: ActionLogStep[];
  jobId?: string;
  actionCard?: GuardedActionCard;
}

export interface IntegrationItem {
  id: string;
  name: string;
  category: string;
  enabled: boolean;
  connected?: boolean;
  description?: string;
}

export interface DaemonStatus {
  running: boolean;
  bound_addresses: string[];
  tailscale_ip: string | null;
  port: number;
  token_configured: boolean;
  pending_approvals: number;
  permission_level: number;
}

export interface WakeWordStatus {
  enabled: boolean;
  running: boolean;
  status_text: string;
  last_phrase: string | null;
}

export interface AdminSetupStatus {
  is_elevated: boolean;
  task_installed: boolean;
  firewall_configured: boolean;
  detail: string;
}

export interface PendingLocalApproval {
  id: string;
  tool: string;
  arguments: Record<string, unknown>;
  summary: string;
  peer_ip: string;
  created_at: string;
  status: "pending" | "approved" | "denied" | "executed" | "failed";
  result?: unknown;
}

export interface VoicemailItem {
  id: string;
  caller: string;
  timestamp: string;
  duration_sec?: number;
  transcript: string;
  summary?: string;
  audio_url?: string;
  read?: boolean;
}

export interface JobStep {
  step?: number;
  title?: string;
  label?: string;
  status: string;
  detail?: string;
  timestamp?: string;
}

export interface UnseenNotification {
  id: string;
  title: string;
  body: string;
  conversation_id?: string;
  created_at?: string;
}

export const DEFAULT_CONNECTORS: IntegrationItem[] = [
  { id: "google_workspace", name: "Google Workspace (Gmail / Cal / Drive)", category: "Google", enabled: true, connected: true },
  { id: "nextcloud", name: "Nextcloud", category: "Homelab", enabled: true, connected: true },
  { id: "homelab_docker", name: "kirxt-homelab (Docker & Infra)", category: "Homelab", enabled: true, connected: true },
  { id: "immich", name: "Immich Photos", category: "Homelab", enabled: true, connected: true },
  { id: "stirling_pdf", name: "Stirling-PDF", category: "Homelab", enabled: true, connected: true },
  { id: "paperless_ngx", name: "Paperless-ngx", category: "Homelab", enabled: true, connected: true },
  { id: "windows_pc_bridge", name: "KiratsPC Control Daemon (:18877)", category: "Devices", enabled: true, connected: true },
  { id: "android_sdcp", name: "Galaxy S24 (SDCP)", category: "Devices", enabled: true, connected: true },
  { id: "github", name: "GitHub", category: "Developer", enabled: true, connected: true },
  { id: "tailscale", name: "Tailscale Mesh", category: "Homelab", enabled: true, connected: true },
  { id: "home_assistant", name: "Home Assistant", category: "Homelab", enabled: true },
  { id: "cloudflare", name: "Cloudflare DNS", category: "Infrastructure", enabled: true },
  { id: "tavily_search", name: "Tavily Web Research", category: "AI & Search", enabled: true },
  { id: "spotify", name: "Spotify", category: "Media", enabled: true },
  { id: "notion", name: "Notion", category: "Productivity", enabled: true },
  { id: "discord", name: "Discord", category: "Communication", enabled: true },
];

async function authHeaders(): Promise<Record<string, string>> {
  const token = await invoke<string | null>("get_device_token").catch(() => null);
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  return headers;
}

export async function apiRequest<T = any>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const headers = await authHeaders();
  const res = await fetch(`${SIMMU_BASE_URL}${path}`, {
    ...options,
    headers: { ...headers, ...(options.headers || {}) },
  });
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(`HTTP ${res.status}: ${text || res.statusText}`);
  }
  return res.json();
}

export async function sendChat(params: {
  message: string;
  model: ModelRouter;
  speed: SpeedMode;
  requestId: string;
  conversationId?: string;
}) {
  // Think mode uses gemini-2.5-pro for deep reasoning
  const effectiveModel =
    params.speed === "think" && params.model === "auto" ? "gemini-2.5-pro" : params.model;
  return apiRequest("/v1/chat", {
    method: "POST",
    body: JSON.stringify({
      message: params.message,
      model: effectiveModel,
      speed: params.speed,
      request_id: params.requestId,
      conversation_id: params.conversationId,
      client: "simmu-desktop-windows",
    }),
  });
}

export async function getChatProgress(requestId: string) {
  return apiRequest(`/v1/chat/progress/${encodeURIComponent(requestId)}`);
}

export async function cancelChat(requestId: string) {
  return apiRequest(`/api/agent/cancel/${encodeURIComponent(requestId)}`, {
    method: "POST",
  });
}

export async function confirmRemoteAction(actionId: string, approved: boolean) {
  return apiRequest(`/api/agent/confirm/${encodeURIComponent(actionId)}`, {
    method: "POST",
    body: JSON.stringify({ approved }),
  });
}

export async function getAntigravityJobSteps(jobId: string): Promise<{ status: string; steps: JobStep[] }> {
  return apiRequest(`/api/antigravity/jobs/${encodeURIComponent(jobId)}/steps`);
}

export async function sendLiveTask(payload: {
  transcript: string;
  phase?: "plan" | "confirm" | "execute";
  confirmed?: boolean;
  frame_jpeg_base64?: string;
  source?: "screen" | "webcam" | "audio";
}) {
  return apiRequest("/api/live/task", {
    method: "POST",
    body: JSON.stringify({
      ...payload,
      client: "simmu-desktop-windows",
    }),
  });
}

export async function fetchVoicemails(): Promise<VoicemailItem[]> {
  try {
    const data = await apiRequest<any>("/api/voicemail");
    const list = Array.isArray(data) ? data : data?.voicemails || data?.items || [];
    return list;
  } catch {
    return [];
  }
}

export async function fetchPermissionLevel(): Promise<number> {
  try {
    const data = await apiRequest<any>("/api/permissions/level");
    const lvl = Number(data?.level ?? data?.permission_level ?? 2);
    if (lvl >= 1 && lvl <= 4) {
      await invoke("set_permission_level", { level: lvl }).catch(() => {});
      return lvl;
    }
  } catch {
    // fallback to local daemon level
  }
  return invoke<number>("get_permission_level").catch(() => 2);
}

export async function setSyncedPermissionLevel(level: number): Promise<number> {
  await invoke("set_permission_level", { level }).catch(() => {});
  try {
    await apiRequest("/api/permissions/level", {
      method: "POST",
      body: JSON.stringify({ level, source: "KiratsPC" }),
    });
  } catch {
    // local level still updated
  }
  return level;
}

export async function fetchUnseenNotifications(): Promise<UnseenNotification[]> {
  try {
    const data = await apiRequest<any>("/api/notifications/unseen");
    const list = Array.isArray(data) ? data : data?.notifications || [];
    return list;
  } catch {
    return [];
  }
}

export async function fetchIntegrations(): Promise<IntegrationItem[]> {
  try {
    const data = await apiRequest<any>("/api/integrations");
    const list = Array.isArray(data) ? data : data?.integrations || data?.modules;
    if (Array.isArray(list) && list.length > 0) {
      return list;
    }
  } catch {
    // Fallback to built-in connectors catalog
  }
  return DEFAULT_CONNECTORS;
}

export async function toggleIntegration(moduleId: string, enabled: boolean) {
  return apiRequest(`/api/integrations/${encodeURIComponent(moduleId)}/toggle`, {
    method: "POST",
    body: JSON.stringify({ enabled }),
  });
}

export async function testIntegration(moduleId: string) {
  return apiRequest(`/api/integrations/${encodeURIComponent(moduleId)}/test`, {
    method: "POST",
  });
}

export async function startOAuthSignIn(provider: "google" | "microsoft" | "github") {
  const url = `${SIMMU_BASE_URL}/api/oauth/${provider}/start`;
  await open(url);
}
