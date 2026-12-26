import {
  MessageSquarePlus,
  MessageSquare,
  Plug,
  Voicemail,
  Server,
  Smartphone,
  Shield,
  Lock,
  Settings,
  PanelLeftClose,
  PanelLeftOpen,
  Radio,
} from "lucide-react";

export type NavSection =
  | "chat"
  | "voicemail"
  | "integrations"
  | "runner"
  | "permissions"
  | "devices"
  | "vault"
  | "settings";

export interface RecentChat {
  id: string;
  title: string;
  updatedAt: string;
}

interface SidebarProps {
  collapsed: boolean;
  onToggleCollapse: () => void;
  active: NavSection;
  onSelect: (section: NavSection) => void;
  recentChats: RecentChat[];
  activeChatId: string;
  onSelectChat: (id: string) => void;
  onNewChat: () => void;
  onStartLive: () => void;
  pendingApprovals: number;
}

export function Sidebar({
  collapsed,
  onToggleCollapse,
  active,
  onSelect,
  recentChats,
  activeChatId,
  onSelectChat,
  onNewChat,
  onStartLive,
  pendingApprovals,
}: SidebarProps) {
  const assistantItems: { id: NavSection; label: string; icon: any; badge?: number }[] = [
    { id: "voicemail", label: "Voicemail (simmu-mail)", icon: Voicemail },
    { id: "integrations", label: "Connectors", icon: Plug },
    { id: "permissions", label: "Permissions & Approvals", icon: Shield, badge: pendingApprovals || undefined },
    { id: "runner", label: "KiratsPC Runner", icon: Server },
  ];

  const systemItems: { id: NavSection; label: string; icon: any }[] = [
    { id: "devices", label: "Devices", icon: Smartphone },
    { id: "vault", label: "Vault", icon: Lock },
    { id: "settings", label: "Settings", icon: Settings },
  ];

  return (
    <aside
      className={`${
        collapsed ? "w-14" : "w-64"
      } bg-[#000000] hairline-r flex flex-col transition-all duration-150 shrink-0 select-none`}
    >
      <div className="p-2.5 flex items-center justify-between gap-1.5 hairline-b">
        {!collapsed && (
          <button
            onClick={onNewChat}
            className="flex-1 flex items-center gap-2 px-3 py-2 rounded-lg bg-[#090B0F] hover:bg-[#131720] hairline hover:border-[var(--accent-border)] text-xs font-medium text-zinc-100 transition-colors"
          >
            <MessageSquarePlus className="w-3.5 h-3.5 text-[var(--accent)]" />
            <span>New Chat</span>
          </button>
        )}
        <button
          onClick={onToggleCollapse}
          title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          className="p-2 rounded-lg hover:bg-[#090B0F] text-zinc-400 hover:text-zinc-100 transition-colors"
        >
          {collapsed ? (
            <PanelLeftOpen className="w-4 h-4" />
          ) : (
            <PanelLeftClose className="w-4 h-4" />
          )}
        </button>
      </div>

      {!collapsed && (
        <div className="px-2.5 pt-2.5">
          <button
            onClick={onStartLive}
            className="w-full flex items-center justify-center gap-2 px-3 py-2 rounded-lg bg-[var(--accent-soft)] border border-[var(--accent-border)] text-xs font-semibold text-zinc-100 hover:brightness-110 transition-all"
          >
            <Radio className="w-3.5 h-3.5 text-[var(--accent)]" />
            <span>Start Simmu Live</span>
          </button>
        </div>
      )}

      <div className="flex-1 overflow-y-auto px-2 py-2.5 space-y-5">
        {!collapsed && (
          <div>
            <div className="px-2 mb-1.5 text-[10px] font-semibold tracking-widest uppercase text-zinc-500">
              Recent Chats
            </div>
            <div className="space-y-0.5">
              {recentChats.map((c) => {
                const isSelected = active === "chat" && activeChatId === c.id;
                return (
                  <button
                    key={c.id}
                    onClick={() => {
                      onSelectChat(c.id);
                      onSelect("chat");
                    }}
                    className={`w-full flex items-center gap-2 px-2.5 py-1.5 rounded-lg text-xs text-left truncate transition-colors ${
                      isSelected
                        ? "bg-[var(--accent-soft)] text-zinc-100 border border-[var(--accent-border)]"
                        : "text-zinc-400 hover:text-zinc-100 hover:bg-[#090B0F] border border-transparent"
                    }`}
                  >
                    <MessageSquare className="w-3.5 h-3.5 shrink-0 opacity-75" />
                    <span className="truncate">{c.title}</span>
                  </button>
                );
              })}
            </div>
          </div>
        )}

        <div>
          {!collapsed && (
            <div className="px-2 mb-1.5 text-[10px] font-semibold tracking-widest uppercase text-zinc-500">
              Assistant
            </div>
          )}
          <div className="space-y-0.5">
            {assistantItems.map((item) => {
              const Icon = item.icon;
              const isSelected = active === item.id;
              return (
                <button
                  key={item.id}
                  onClick={() => onSelect(item.id)}
                  title={collapsed ? item.label : undefined}
                  className={`w-full flex items-center ${
                    collapsed ? "justify-center" : "justify-between"
                  } px-2.5 py-2 rounded-lg text-xs transition-colors ${
                    isSelected
                      ? "bg-[var(--accent-soft)] text-zinc-100 border border-[var(--accent-border)]"
                      : "text-zinc-400 hover:text-zinc-100 hover:bg-[#090B0F] border border-transparent"
                  }`}
                >
                  <div className="flex items-center gap-2.5 min-w-0">
                    <Icon className="w-4 h-4 shrink-0" />
                    {!collapsed && <span className="truncate">{item.label}</span>}
                  </div>
                  {!collapsed && item.badge ? (
                    <span className="px-1.5 py-0.5 text-[10px] font-mono rounded-full bg-[var(--accent)] text-white">
                      {item.badge}
                    </span>
                  ) : null}
                </button>
              );
            })}
          </div>
        </div>

        <div>
          {!collapsed && (
            <div className="px-2 mb-1.5 text-[10px] font-semibold tracking-widest uppercase text-zinc-500">
              System
            </div>
          )}
          <div className="space-y-0.5">
            {systemItems.map((item) => {
              const Icon = item.icon;
              const isSelected = active === item.id;
              return (
                <button
                  key={item.id}
                  onClick={() => onSelect(item.id)}
                  title={collapsed ? item.label : undefined}
                  className={`w-full flex items-center ${
                    collapsed ? "justify-center" : "gap-2.5"
                  } px-2.5 py-2 rounded-lg text-xs transition-colors ${
                    isSelected
                      ? "bg-[var(--accent-soft)] text-zinc-100 border border-[var(--accent-border)]"
                      : "text-zinc-400 hover:text-zinc-100 hover:bg-[#090B0F] border border-transparent"
                  }`}
                >
                  <Icon className="w-4 h-4 shrink-0" />
                  {!collapsed && <span className="truncate">{item.label}</span>}
                </button>
              );
            })}
          </div>
        </div>
      </div>
    </aside>
  );
}
