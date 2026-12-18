import React, { useMemo, useState } from 'react';
import {
  Bell,
  Clock,
  Image as ImageIcon,
  Laptop,
  Lock,
  MessageSquare,
  PenSquare,
  Plug,
  Search,
  Settings,
  Shield,
  Terminal,
  Trash2,
  X,
} from 'lucide-react';
import { ChatThread, SimmuScreenId } from '../types/simmu';
import { SimmuAvatar } from './SimmuAvatar';

interface NavigationDrawerProps {
  open: boolean;
  activeScreen: SimmuScreenId;
  activeThreadId: string | null;
  threads: ChatThread[];
  unreadNotifications: number;
  activeTaskCount: number;
  captureCount: number;
  onClose: () => void;
  onNewChat: () => void;
  onSelectThread: (id: string) => void;
  onDeleteThread: (id: string) => void;
  onNavigate: (screen: SimmuScreenId) => void;
}

export const NavigationDrawer: React.FC<NavigationDrawerProps> = ({
  open,
  activeScreen,
  activeThreadId,
  threads,
  unreadNotifications,
  activeTaskCount,
  captureCount,
  onClose,
  onNewChat,
  onSelectThread,
  onDeleteThread,
  onNavigate,
}) => {
  const [search, setSearch] = useState('');

  const filteredThreads = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return threads;
    return threads.filter((t) => t.title.toLowerCase().includes(q));
  }, [threads, search]);

  const moduleGroups: {
    label: string;
    items: {
      id: SimmuScreenId;
      label: string;
      icon: React.ComponentType<{ className?: string; style?: React.CSSProperties }>;
      meta?: string;
    }[];
  }[] = [
    {
      label: 'Automation',
      items: [
        {
          id: 'notifications',
          label: 'Notification Replies',
          icon: Bell,
          meta: unreadNotifications > 0 ? String(unreadNotifications) : undefined,
        },
        {
          id: 'scheduled',
          label: 'Scheduled Tasks',
          icon: Clock,
          meta: `${activeTaskCount} active`,
        },
      ],
    },
    {
      label: 'Compute & Media',
      items: [
        { id: 'homelab', label: 'Homelab / PC Runner', icon: Terminal, meta: '2 online' },
        { id: 'captures', label: 'Captures (1h)', icon: ImageIcon, meta: String(captureCount) },
        { id: 'devices', label: 'Devices', icon: Laptop, meta: 'SDCP' },
      ],
    },
    {
      label: 'Security & Integrations',
      items: [
        { id: 'permissions', label: 'Permissions', icon: Shield },
        { id: 'vault', label: 'Secure Vault', icon: Lock },
        { id: 'connectors', label: 'Connectors', icon: Plug },
      ],
    },
  ];

  return (
    <div
      className={`absolute inset-0 z-40 transition-opacity duration-200 ${
        open ? 'opacity-100 pointer-events-auto' : 'opacity-0 pointer-events-none'
      }`}
      aria-hidden={!open}
    >
      {/* Backdrop scrim */}
      <div
        onClick={onClose}
        className="absolute inset-0 bg-black/70 backdrop-blur-[3px]"
      />

      {/* Drawer panel */}
      <aside
        className={`absolute inset-y-0 left-0 w-[85%] max-w-[332px] flex flex-col border-r transition-transform duration-250 ease-out ${
          open ? 'translate-x-0' : '-translate-x-full'
        }`}
        style={{
          backgroundColor: '#080A0E',
          borderColor: 'var(--simmu-border)',
        }}
      >
        {/* Top brand bar */}
        <div className="px-4 pt-5 pb-3 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <SimmuAvatar size="sm" />
            <div>
              <div
                className="font-display text-[17px] font-semibold leading-tight"
                style={{ color: 'var(--simmu-text)' }}
              >
                Simmu
              </div>
              <div
                className="text-[11px] font-mono-tabular"
                style={{ color: 'var(--simmu-text-subtle)' }}
              >
                v2.0 · Tailscale Private
              </div>
            </div>
          </div>

          <button
            type="button"
            onClick={onClose}
            aria-label="Close drawer"
            className="w-[40px] h-[40px] rounded-full flex items-center justify-center hover:bg-white/6"
            style={{ color: 'var(--simmu-text-muted)' }}
          >
            <X className="w-[18px] h-[18px]" />
          </button>
        </div>

        {/* New chat & Search */}
        <div className="px-3.5 pb-3 space-y-2">
          <button
            type="button"
            onClick={() => {
              onNewChat();
              onClose();
            }}
            className="w-full h-[46px] px-4 rounded-[18px] border flex items-center gap-3 text-[14px] font-medium transition-transform active:scale-[0.985]"
            style={{
              backgroundColor: 'var(--simmu-surface-2)',
              borderColor: 'var(--simmu-border-strong)',
              color: 'var(--simmu-text)',
            }}
          >
            <PenSquare className="w-[17px] h-[17px]" style={{ color: 'var(--simmu-accent)' }} />
            <span>New chat</span>
          </button>

          <div
            className="h-[40px] px-3 rounded-[14px] border flex items-center gap-2"
            style={{
              backgroundColor: 'var(--simmu-surface-1)',
              borderColor: 'var(--simmu-border)',
            }}
          >
            <Search className="w-3.5 h-3.5 shrink-0" style={{ color: 'var(--simmu-text-subtle)' }} />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search chats"
              className="w-full bg-transparent text-[13px] focus:outline-none placeholder:text-[#646C7C]"
              style={{ color: 'var(--simmu-text)' }}
            />
          </div>
        </div>

        {/* Scrollable body: Recents + One UI Grouped Agent Modules */}
        <div className="flex-1 overflow-y-auto simmu-scroll px-3.5 pb-4 space-y-5">
          {/* Recent Chats */}
          <div>
            <div
              className="px-2 mb-1.5 text-[11.5px] font-medium"
              style={{ color: 'var(--simmu-text-subtle)' }}
            >
              Recent
            </div>
            <div className="space-y-1">
              {filteredThreads.map((thread) => {
                const selected = activeScreen === 'chat' && activeThreadId === thread.id;
                return (
                  <div
                    key={thread.id}
                    className="group flex items-center rounded-[16px] transition-colors"
                    style={{
                      backgroundColor: selected ? 'var(--simmu-accent-soft)' : 'transparent',
                    }}
                  >
                    <button
                      type="button"
                      onClick={() => {
                        onSelectThread(thread.id);
                        onClose();
                      }}
                      className="flex-1 min-h-[44px] px-3 py-2 flex items-center gap-2.5 text-left min-w-0"
                    >
                      <MessageSquare
                        className="w-4 h-4 shrink-0"
                        style={{
                          color: selected ? 'var(--simmu-accent)' : 'var(--simmu-text-subtle)',
                        }}
                      />
                      <span
                        className="text-[13.5px] truncate"
                        style={{
                          color: selected ? 'var(--simmu-text)' : 'var(--simmu-text-muted)',
                          fontWeight: selected ? 600 : 400,
                        }}
                      >
                        {thread.title}
                      </span>
                    </button>
                    {threads.length > 1 && (
                      <button
                        type="button"
                        onClick={() => onDeleteThread(thread.id)}
                        aria-label={`Delete ${thread.title}`}
                        className="w-[38px] h-[38px] mr-1 rounded-full flex items-center justify-center opacity-55 hover:opacity-100 hover:bg-white/6 shrink-0"
                        style={{ color: 'var(--simmu-text-muted)' }}
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    )}
                  </div>
                );
              })}
            </div>
          </div>

          {/* One UI 7 Grouped Surface Cards for the 9 Agent Modules */}
          {moduleGroups.map((group) => (
            <div key={group.label}>
              <div
                className="px-2 mb-1.5 text-[11.5px] font-medium"
                style={{ color: 'var(--simmu-text-subtle)' }}
              >
                {group.label}
              </div>
              <div
                className="rounded-[20px] border overflow-hidden divide-y"
                style={{
                  backgroundColor: 'var(--simmu-surface-1)',
                  borderColor: 'var(--simmu-border)',
                  ['--tw-divide-opacity' as string]: 1,
                }}
              >
                {group.items.map((item, idx) => {
                  const Icon = item.icon;
                  const active = activeScreen === item.id;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => {
                        onNavigate(item.id);
                        onClose();
                      }}
                      className="w-full min-h-[48px] px-3.5 py-2.5 flex items-center justify-between gap-2 text-left transition-colors hover:bg-white/[0.03] active:bg-white/[0.05]"
                      style={{
                        borderTopColor: idx > 0 ? 'var(--simmu-border)' : 'transparent',
                        backgroundColor: active ? 'var(--simmu-accent-soft)' : undefined,
                      }}
                    >
                      <div className="flex items-center gap-3 min-w-0">
                        <Icon
                          className="w-[17px] h-[17px] shrink-0"
                          style={{
                            color: active ? 'var(--simmu-accent)' : 'var(--simmu-text-muted)',
                          }}
                        />
                        <span
                          className="text-[13.5px] truncate"
                          style={{
                            color: active ? 'var(--simmu-text)' : 'var(--simmu-text)',
                            fontWeight: active ? 600 : 500,
                          }}
                        >
                          {item.label}
                        </span>
                      </div>
                      {item.meta && (
                        <span
                          className="text-[12px] font-mono-tabular shrink-0"
                          style={{
                            color:
                              item.id === 'notifications' && unreadNotifications > 0
                                ? 'var(--simmu-accent)'
                                : 'var(--simmu-text-subtle)',
                            fontWeight: item.id === 'notifications' ? 600 : 400,
                          }}
                        >
                          {item.meta}
                        </span>
                      )}
                    </button>
                  );
                })}
              </div>
            </div>
          ))}
        </div>

        {/* Pinned Settings Footer */}
        <div className="p-3 border-t" style={{ borderColor: 'var(--simmu-border)' }}>
          <button
            type="button"
            onClick={() => {
              onNavigate('settings');
              onClose();
            }}
            className="w-full min-h-[46px] px-3.5 rounded-[16px] flex items-center justify-between transition-colors hover:bg-white/[0.04]"
            style={{
              backgroundColor:
                activeScreen === 'settings' ? 'var(--simmu-accent-soft)' : 'transparent',
            }}
          >
            <div className="flex items-center gap-3">
              <Settings
                className="w-[18px] h-[18px]"
                style={{
                  color:
                    activeScreen === 'settings'
                      ? 'var(--simmu-accent)'
                      : 'var(--simmu-text-muted)',
                }}
              />
              <span className="text-[14px] font-medium" style={{ color: 'var(--simmu-text)' }}>
                Settings
              </span>
            </div>
            <span className="text-[11.5px]" style={{ color: 'var(--simmu-text-subtle)' }}>
              Kirat
            </span>
          </button>
        </div>
      </aside>
    </div>
  );
};
