import { useEffect, useRef, useState } from "react";
import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import { TitleBar } from "./components/TitleBar";
import { Sidebar, type NavSection, type RecentChat } from "./components/Sidebar";
import { ChatView } from "./components/ChatView";
import { IntegrationsView } from "./components/IntegrationsView";
import { VoicemailView } from "./components/VoicemailView";
import { SimmuLiveOverlay } from "./components/SimmuLiveOverlay";
import {
  RunnerView,
  PermissionsView,
  SettingsView,
  SimpleSectionView,
} from "./components/SystemViews";
import {
  fetchUnseenNotifications,
  type AccentTheme,
  type ChatMessage,
  type DaemonStatus,
  type PendingLocalApproval,
  type WakeWordStatus,
} from "./api/simmuApi";

export function App() {
  const [collapsed, setCollapsed] = useState(false);
  const [section, setSection] = useState<NavSection>("chat");
  const [daemon, setDaemon] = useState<DaemonStatus | null>(null);
  const [wakeStatus, setWakeStatus] = useState<WakeWordStatus | null>(null);
  const [approvals, setApprovals] = useState<PendingLocalApproval[]>([]);
  const [liveOpen, setLiveOpen] = useState(false);
  const [livePhrase, setLivePhrase] = useState<string | null>(null);
  const [accent, setAccent] = useState<AccentTheme>(
    () => (localStorage.getItem("simmu_accent") as AccentTheme) || "cobalt"
  );
  const [recentChats, setRecentChats] = useState<RecentChat[]>([
    { id: "main", title: "Simmu 2.0 Live Session", updatedAt: "Now" },
  ]);
  const [activeChatId, setActiveChatId] = useState("main");
  const [messagesByChat, setMessagesByChat] = useState<Record<string, ChatMessage[]>>({
    main: [],
  });
  const seenNotifIds = useRef<Set<string>>(new Set());

  useEffect(() => {
    document.documentElement.setAttribute("data-accent", accent);
    localStorage.setItem("simmu_accent", accent);
  }, [accent]);

  async function refreshDaemon() {
    try {
      const [status, list, wake] = await Promise.all([
        invoke<DaemonStatus>("get_daemon_status"),
        invoke<PendingLocalApproval[]>("list_local_approvals"),
        invoke<WakeWordStatus>("get_wake_word_status"),
      ]);
      setDaemon(status);
      setApprovals(list);
      setWakeStatus(wake);
    } catch {
      // ignore if running outside Tauri
    }
  }

  async function handleToggleWake() {
    try {
      const next = await invoke<WakeWordStatus>("toggle_wake_word");
      setWakeStatus(next);
    } catch {
      // ignore
    }
  }

  useEffect(() => {
    refreshDaemon();
    const unlistenReq = listen("simmu://approval-requested", () => refreshDaemon());
    const unlistenUpd = listen("simmu://approval-updated", () => refreshDaemon());
    const unlistenWakeStatus = listen<WakeWordStatus>("simmu://wake-word-status", (e) => {
      setWakeStatus(e.payload);
    });
    const unlistenWake = listen<string>("simmu://wake-word", (e) => {
      setLivePhrase(e.payload || "Hi Simmu");
      setLiveOpen(true);
    });
    const unlistenLive = listen("simmu://start-live", () => {
      setLivePhrase(null);
      setLiveOpen(true);
    });

    const timer = setInterval(refreshDaemon, 5000);

    // Poll /api/notifications/unseen every 15s when window is hidden/minimized -> fire Windows Toast
    const notifTimer = setInterval(async () => {
      try {
        const visible = await invoke<boolean>("is_window_visible");
        if (visible) return;
        const unseen = await fetchUnseenNotifications();
        for (const n of unseen) {
          if (seenNotifIds.current.has(n.id)) continue;
          seenNotifIds.current.add(n.id);
          await invoke("show_windows_toast", {
            title: n.title || "Simmu 2.0",
            body: n.body || "Background task completed.",
          });
          if (n.conversation_id) {
            setActiveChatId(n.conversation_id);
            setSection("chat");
          }
        }
      } catch {
        // ignore offline/unpaired
      }
    }, 15000);

    return () => {
      clearInterval(timer);
      clearInterval(notifTimer);
      unlistenReq.then((fn) => fn());
      unlistenUpd.then((fn) => fn());
      unlistenWakeStatus.then((fn) => fn());
      unlistenWake.then((fn) => fn());
      unlistenLive.then((fn) => fn());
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
      <TitleBar daemon={daemon} wakeStatus={wakeStatus} onToggleWake={handleToggleWake} />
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
          onStartLive={() => {
            setLivePhrase(null);
            setLiveOpen(true);
          }}
          pendingApprovals={approvals.filter((a) => a.status === "pending").length}
        />

        {section === "chat" && (
          <ChatView
            conversationId={activeChatId}
            messages={activeMessages}
            setMessages={setActiveMessages}
            localApprovals={approvals}
            onRefreshApprovals={refreshDaemon}
            onStartLive={() => {
              setLivePhrase(null);
              setLiveOpen(true);
            }}
          />
        )}
        {section === "voicemail" && <VoicemailView />}
        {section === "integrations" && <IntegrationsView />}
        {section === "runner" && (
          <RunnerView daemon={daemon} approvals={approvals} onRefresh={refreshDaemon} />
        )}
        {section === "permissions" && (
          <PermissionsView approvals={approvals} onRefresh={refreshDaemon} />
        )}
        {section === "settings" && (
          <SettingsView
            onTokenSaved={refreshDaemon}
            accent={accent}
            onAccentChange={setAccent}
            wakeStatus={wakeStatus}
            onToggleWake={handleToggleWake}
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

      <SimmuLiveOverlay
        open={liveOpen}
        initialPhrase={livePhrase}
        onClose={() => setLiveOpen(false)}
      />
    </div>
  );
}

export default App;
