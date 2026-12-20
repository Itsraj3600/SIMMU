import { useEffect, useState } from "react";
import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import { TitleBar } from "./components/TitleBar";
import { Sidebar, type NavSection, type RecentChat } from "./components/Sidebar";
import { ChatView } from "./components/ChatView";
import { IntegrationsView } from "./components/IntegrationsView";
import {
  RunnerView,
  PermissionsView,
  SettingsView,
  SimpleSectionView,
} from "./components/SystemViews";
import type {
  ChatMessage,
  DaemonStatus,
  PendingLocalApproval,
} from "./api/simmuApi";

export function App() {
  const [collapsed, setCollapsed] = useState(false);
  const [section, setSection] = useState<NavSection>("chat");
  const [daemon, setDaemon] = useState<DaemonStatus | null>(null);
  const [approvals, setApprovals] = useState<PendingLocalApproval[]>([]);
  const [recentChats, setRecentChats] = useState<RecentChat[]>([
    { id: "main", title: "Simmu 2.0 Live Session", updatedAt: "Now" },
  ]);
  const [activeChatId, setActiveChatId] = useState("main");
  const [messagesByChat, setMessagesByChat] = useState<Record<string, ChatMessage[]>>({
    main: [],
  });

  async function refreshDaemon() {
    try {
      const [status, list] = await Promise.all([
        invoke<DaemonStatus>("get_daemon_status"),
        invoke<PendingLocalApproval[]>("list_local_approvals"),
      ]);
      setDaemon(status);
      setApprovals(list);
    } catch {
      // ignore if running outside Tauri
    }
  }

  useEffect(() => {
    refreshDaemon();
    const unlistenReq = listen("simmu://approval-requested", () => refreshDaemon());
    const unlistenUpd = listen("simmu://approval-updated", () => refreshDaemon());
    const timer = setInterval(refreshDaemon, 5000);
    return () => {
      clearInterval(timer);
      unlistenReq.then((fn) => fn());
      unlistenUpd.then((fn) => fn());
    };
  }, []);

  function handleNewChat() {
    const id = `chat_${Date.now()}`;
    setRecentChats((prev) => [{ id, title: "New Conversation", updatedAt: "Now" }, ...prev]);
    setMessagesByChat((prev) => ({ ...prev, [id]: [] }));
    setActiveChatId(id);
    setSection("chat");
  }

  const activeMessages = messagesByChat[activeChatId] || [];
  const setActiveMessages: React.Dispatch<React.SetStateAction<ChatMessage[]>> = (updater) => {
    setMessagesByChat((prev) => {
      const cur = prev[activeChatId] || [];
      const next = typeof updater === "function" ? updater(cur) : updater;
      return { ...prev, [activeChatId]: next };
    });
  };

  return (
    <div className="h-screen w-screen flex flex-col bg-black text-zinc-100 overflow-hidden">
      <TitleBar daemon={daemon} />
      <div className="flex-1 flex min-h-0">
        <Sidebar
          collapsed={collapsed}
          onToggleCollapse={() => setCollapsed((c) => !c)}
          active={section}
          onSelect={setSection}
          recentChats={recentChats}
          activeChatId={activeChatId}
          onSelectChat={setActiveChatId}
          onNewChat={handleNewChat}
          pendingApprovals={approvals.filter((a) => a.status === "pending").length}
        />

        {section === "chat" && (
          <ChatView
            messages={activeMessages}
            setMessages={setActiveMessages}
            localApprovals={approvals}
            onRefreshApprovals={refreshDaemon}
          />
        )}
        {section === "integrations" && <IntegrationsView />}
        {section === "runner" && (
          <RunnerView daemon={daemon} approvals={approvals} onRefresh={refreshDaemon} />
        )}
        {section === "permissions" && <PermissionsView />}
        {section === "settings" && <SettingsView onTokenSaved={refreshDaemon} />}
        {section === "tasks" && (
          <SimpleSectionView
            title="Scheduled Tasks"
            subtitle="Automated recurring routines synced with Simmu 2.0"
            icon="tasks"
          />
        )}
        {section === "devices" && (
          <SimpleSectionView
            title="Connected Devices"
            subtitle="KiratsPC (100.98.67.23) • Galaxy S24 (SDCP) • kirxt-homelab (100.86.4.2)"
            icon="devices"
          />
        )}
        {section === "vault" && (
          <SimpleSectionView
            title="Secure Vault"
            subtitle="Encrypted secrets and Windows Credential Manager bindings"
            icon="vault"
          />
        )}
      </div>
    </div>
  );
}

export default App;
