import { invoke } from "@tauri-apps/api/core";
import { open } from "@tauri-apps/plugin-shell";

export const SIMMU_BASE_URL = "https://simmu.kirxt.xyz";

export type ModelRouter = "auto" | "gemini" | "groq" | "openrouter";
export type SpeedMode = "fast" | "balanced" | "think";

export interface GuardedActionCard {
  id: string;
  title: string;
  tool: string;
  summary: string;
  source: "remote" | "local";
  status: "pending" | "approved" | "denied" | "executed" | "failed";
  result?: unknown;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  timestamp: string;
  model?: string;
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

export const DEFAULT_26_INTEGRATIONS: IntegrationItem[] = [
  { id: "google_calendar", name: "Google Calendar", category: "Productivity", enabled: true },
  { id: "gmail", name: "Gmail", category: "Communication", enabled: true },
  { id: "google_drive", name: "Google Drive", category: "Storage", enabled: true },
  { id: "google_tasks", name: "Google Tasks", category: "Productivity", enabled: false },
  { id: "microsoft_outlook", name: "Microsoft Outlook", category: "Communication", enabled: false },
  { id: "microsoft_teams", name: "Microsoft Teams", category: "Communication", enabled: false },
  { id: "onedrive", name: "OneDrive", category: "Storage", enabled: false },
  { id: "github", name: "GitHub", category: "Developer", enabled: true },
  { id: "gitlab", name: "GitLab", category: "Developer", enabled: false },
  { id: "linear", name: "Linear", category: "Developer", enabled: false },
  { id: "jira", name: "Jira", category: "Developer", enabled: false },
  { id: "notion", name: "Notion", category: "Productivity", enabled: true },
  { id: "obsidian", name: "Obsidian Vault", category: "Productivity", enabled: false },
  { id: "slack", name: "Slack", category: "Communication", enabled: false },
  { id: "discord", name: "Discord", category: "Communication", enabled: true },
  { id: "telegram", name: "Telegram", category: "Communication", enabled: false },
  { id: "whatsapp", name: "WhatsApp Bridge", category: "Communication", enabled: false },
  { id: "spotify", name: "Spotify", category: "Media", enabled: true },
  { id: "home_assistant", name: "Home Assistant", category: "Homelab", enabled: true },
  { id: "tailscale", name: "Tailscale Mesh", category: "Homelab", enabled: true },
  { id: "docker_homelab", name: "Docker (kirxt-homelab)", category: "Homelab", enabled: true },
  { id: "proxmox", name: "Proxmox VE", category: "Homelab", enabled: false },
  { id: "cloudflare", name: "Cloudflare DNS", category: "Infrastructure", enabled: true },
  { id: "tavily_search", name: "Tavily Web Research", category: "AI & Search", enabled: true },
  { id: "windows_pc_bridge", name: "KiratsPC Control Daemon", category: "Devices", enabled: true },
  { id: "android_sdcp", name: "Galaxy S24 (SDCP)", category: "Devices", enabled: true },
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
}) {
  return apiRequest("/v1/chat", {
    method: "POST",
    body: JSON.stringify({
      message: params.message,
      model: params.model,
      speed: params.speed,
      request_id: params.requestId,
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

export async function fetchIntegrations(): Promise<IntegrationItem[]> {
  try {
    const data = await apiRequest<any>("/api/integrations");
    const list = Array.isArray(data) ? data : data?.integrations || data?.modules;
    if (Array.isArray(list) && list.length > 0) {
      return list;
    }
  } catch {
    // Fallback to built-in 26-integration catalog when offline/unpaired
  }
  return DEFAULT_26_INTEGRATIONS;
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
