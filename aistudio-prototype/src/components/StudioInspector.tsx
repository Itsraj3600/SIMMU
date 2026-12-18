import React, { useState } from 'react';
import {
  AudioLines,
  Bell,
  Check,
  Clock,
  Code2,
  Copy,
  Image as ImageIcon,
  Laptop,
  Layers,
  Lock,
  MessageSquare,
  PanelLeft,
  Plug,
  Settings,
  Shield,
  Sliders,
  Terminal,
  WifiOff,
} from 'lucide-react';
import {
  BEFORE_AFTER_COMPARISONS,
  THEME_PRESETS,
  generateComposeThemeCode,
  generateMcpToolRouterKotlin,
  generateOfflineLlamaEngineKotlin,
  generateOfflineModelDownloaderKotlin,
} from '../data/simmuData';
import { AccentPresetId, OfflineEngineState, SimmuScreenId } from '../types/simmu';
import { formatOfflineStatus } from './BottomSheets';

interface StudioInspectorProps {
  activeScreen: SimmuScreenId;
  accentPreset: AccentPresetId;
  pureOled: boolean;
  drawerOpen: boolean;
  liveVoiceOpen: boolean;
  offlineState: OfflineEngineState;
  enabledIntegrationCount: number;
  totalIntegrationCount: number;
  onSelectScreen: (screen: SimmuScreenId) => void;
  onSelectPreset: (preset: AccentPresetId) => void;
  onTogglePureOled: () => void;
  onToggleDrawer: () => void;
  onOpenLiveVoice: () => void;
  onOpenModelSheet: () => void;
  onToggleOfflineMode: () => void;
  onOpenNewChat: () => void;
  onNotify: (msg: string) => void;
}

type InspectorTab = 'controls' | 'compare' | 'android';
type KotlinSnippetId = 'mcp' | 'engine' | 'downloader' | 'theme';

export const StudioInspector: React.FC<StudioInspectorProps> = ({
  activeScreen,
  accentPreset,
  pureOled,
  drawerOpen,
  liveVoiceOpen,
  offlineState,
  enabledIntegrationCount,
  totalIntegrationCount,
  onSelectScreen,
  onSelectPreset,
  onTogglePureOled,
  onToggleDrawer,
  onOpenLiveVoice,
  onOpenModelSheet,
  onToggleOfflineMode,
  onOpenNewChat,
  onNotify,
}) => {
  const [tab, setTab] = useState<InspectorTab>('controls');
  const [snippetTab, setSnippetTab] = useState<KotlinSnippetId>('mcp');
  const [compareIdx, setCompareIdx] = useState(0);
  const [copiedCode, setCopiedCode] = useState(false);

  const currentPreset = THEME_PRESETS[accentPreset];
  const currentCompare = BEFORE_AFTER_COMPARISONS[compareIdx];

  const activeKotlinSnippet =
    snippetTab === 'mcp'
      ? {
          fileName: 'SimmuMcpRouter.kt',
          subtitle: '3-tier security, max 8-step loop, Keystore vault & Offline Mode isolation',
          code: generateMcpToolRouterKotlin(),
        }
      : snippetTab === 'engine'
      ? {
          fileName: 'OfflineLlamaEngine.kt',
          subtitle: 'JNI/NDK llama.cpp wrapper · lazy load/unload · temp 0.2 · OOM fallback',
          code: generateOfflineLlamaEngineKotlin(),
        }
      : snippetTab === 'downloader'
      ? {
          fileName: 'OfflineModelManager.kt',
          subtitle: 'Wi-Fi-only GGUF downloader (/files/models/qwen3-4b-q6_k.gguf) + SHA-256 verify',
          code: generateOfflineModelDownloaderKotlin(),
        }
      : {
          fileName: 'SimmuTheme.kt',
          subtitle: 'AMOLED Material 3 ColorScheme & One UI 7 Shapes for com.kirxt.simmu',
          code: generateComposeThemeCode(currentPreset, pureOled),
        };

  const screenButtons: {
    id: SimmuScreenId;
    label: string;
    icon: React.ComponentType<{ className?: string; style?: React.CSSProperties }>;
  }[] = [
    { id: 'chat', label: 'Active Chat & Loop', icon: MessageSquare },
    {
      id: 'connectors',
      label: `Integrations (${enabledIntegrationCount}/${totalIntegrationCount})`,
      icon: Plug,
    },
    { id: 'homelab', label: 'Homelab, PC & TV', icon: Terminal },
    { id: 'settings', label: 'Settings & Offline', icon: Settings },
    { id: 'notifications', label: 'Notification Replies', icon: Bell },
    { id: 'scheduled', label: 'Scheduled Tasks', icon: Clock },
    { id: 'captures', label: 'Captures (1h)', icon: ImageIcon },
    { id: 'devices', label: 'Devices (S24/TV)', icon: Laptop },
    { id: 'permissions', label: 'Permissions & Policy', icon: Shield },
    { id: 'vault', label: 'Keystore Vault', icon: Lock },
  ];

  const handleCopyCode = () => {
    navigator.clipboard?.writeText(activeKotlinSnippet.code).catch(() => {});
    setCopiedCode(true);
    onNotify(`Copied ${activeKotlinSnippet.fileName}`);
    globalThis.setTimeout(() => setCopiedCode(false), 1800);
  };

  return (
    <div className="flex flex-col h-full min-h-0">
      {/* Inspector Header + Segmented Tabs */}
      <div className="pb-5 border-b border-white/[0.08]">
        <div>
          <h2 className="font-display text-[22px] font-semibold tracking-tight text-[#F4F6FA]">
            Simmu 2.0 Modular Agent Studio
          </h2>
          <p className="text-[13.5px] text-[#98A0B0] mt-1">
            Preview 26 zero-cost MCP modules, 3-tier safety gates, and Galaxy S24 Offline Mode
            live, or copy the Kotlin modules for{' '}
            <span className="font-mono-tabular text-[#D7DFEE]">com.kirxt.simmu</span>.
          </p>
        </div>

        <div className="mt-4 grid grid-cols-3 gap-1 p-1 rounded-[16px] bg-[#0D0F14] border border-white/[0.07]">
          {[
            { id: 'controls' as const, label: 'Prototype & Theme', icon: Sliders },
            { id: 'compare' as const, label: 'Before / After', icon: Layers },
            { id: 'android' as const, label: 'Android Kotlin Kit', icon: Code2 },
          ].map((item) => {
            const Icon = item.icon;
            const active = tab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setTab(item.id)}
                className={`min-h-[42px] px-3 rounded-[12px] flex items-center justify-center gap-2 text-[13px] font-medium whitespace-nowrap transition-colors ${
                  active ? 'bg-[#1A1E27] text-white' : 'text-[#98A0B0] hover:text-white'
                }`}
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span>{item.label}</span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Scrollable Inspector Content */}
      <div className="flex-1 overflow-y-auto simmu-scroll pt-5 pr-1 space-y-6">
        {tab === 'controls' && (
          <>
            {/* Live Galaxy S24 Offline Mode Quick Control */}
            <section className="p-4 rounded-[20px] border border-white/[0.08] bg-[#0E1015] flex items-center justify-between gap-4">
              <div className="min-w-0">
                <div className="flex items-center gap-2 text-[14px] font-semibold text-[#F4F6FA]">
                  <WifiOff className="w-4 h-4 shrink-0" style={{ color: 'var(--simmu-accent)' }} />
                  <span>Galaxy S24 Offline Mode</span>
                </div>
                <div className="text-[12px] font-mono-tabular text-[#98A0B0] mt-1 truncate">
                  {formatOfflineStatus(offlineState)}
                </div>
              </div>
              <button
                type="button"
                onClick={onToggleOfflineMode}
                className="h-[40px] px-4 rounded-[14px] text-[12.5px] font-semibold whitespace-nowrap shrink-0 transition-transform active:scale-95"
                style={{
                  backgroundColor: offlineState.enabled
                    ? 'var(--simmu-accent)'
                    : 'var(--simmu-surface-2)',
                  color: offlineState.enabled ? 'var(--simmu-accent-fg)' : '#F4F6FA',
                }}
              >
                {offlineState.enabled ? 'Turn Offline OFF' : 'Turn Offline ON'}
              </button>
            </section>

            {/* Interactive Overlays */}
            <section className="space-y-2.5">
              <div className="text-[12.5px] font-medium text-[#98A0B0]">
                Quick overlays & states
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                <button
                  type="button"
                  onClick={onToggleDrawer}
                  className="min-h-[44px] px-3 rounded-[14px] border text-[13px] font-medium flex items-center justify-center gap-2 transition-colors whitespace-nowrap"
                  style={{
                    backgroundColor: drawerOpen ? 'var(--simmu-accent-soft)' : '#101217',
                    borderColor: drawerOpen
                      ? 'var(--simmu-accent-border)'
                      : 'rgba(255,255,255,0.08)',
                    color: '#F4F6FA',
                  }}
                >
                  <PanelLeft className="w-4 h-4 shrink-0" />
                  <span>Drawer</span>
                </button>
                <button
                  type="button"
                  onClick={onOpenLiveVoice}
                  className="min-h-[44px] px-3 rounded-[14px] border text-[13px] font-medium flex items-center justify-center gap-2 transition-colors whitespace-nowrap"
                  style={{
                    backgroundColor: liveVoiceOpen ? 'var(--simmu-accent-soft)' : '#101217',
                    borderColor: liveVoiceOpen
                      ? 'var(--simmu-accent-border)'
                      : 'rgba(255,255,255,0.08)',
                    color: '#F4F6FA',
                  }}
                >
                  <AudioLines className="w-4 h-4 shrink-0" />
                  <span>Simmu Live</span>
                </button>
                <button
                  type="button"
                  onClick={onOpenModelSheet}
                  className="min-h-[44px] px-3 rounded-[14px] border border-white/[0.08] bg-[#101217] hover:bg-[#171A22] text-[13px] font-medium text-[#F4F6FA] whitespace-nowrap transition-colors"
                >
                  AI Selection
                </button>
                <button
                  type="button"
                  onClick={onOpenNewChat}
                  className="min-h-[44px] px-3 rounded-[14px] border border-white/[0.08] bg-[#101217] hover:bg-[#171A22] text-[13px] font-medium text-[#F4F6FA] whitespace-nowrap transition-colors"
                >
                  Test Starters
                </button>
              </div>
            </section>

            {/* Screen Navigator */}
            <section className="space-y-2.5">
              <div className="flex items-center justify-between">
                <span className="text-[12.5px] font-medium text-[#98A0B0]">
                  Jump to any Simmu screen
                </span>
                <span className="text-[12px] text-[#646C7C] font-mono-tabular">10 screens</span>
              </div>
              <div className="grid grid-cols-2 gap-2">
                {screenButtons.map((btn) => {
                  const Icon = btn.icon;
                  const active = activeScreen === btn.id && !drawerOpen && !liveVoiceOpen;
                  return (
                    <button
                      key={btn.id}
                      type="button"
                      onClick={() => onSelectScreen(btn.id)}
                      className="min-h-[46px] px-3.5 rounded-[16px] border flex items-center gap-2.5 text-left transition-all active:scale-[0.99]"
                      style={{
                        backgroundColor: active ? 'var(--simmu-accent-soft)' : '#0E1015',
                        borderColor: active
                          ? 'var(--simmu-accent-border)'
                          : 'rgba(255,255,255,0.07)',
                        color: active ? '#FFFFFF' : '#CBD5E1',
                      }}
                    >
                      <Icon
                        className="w-4 h-4 shrink-0"
                        style={{ color: active ? 'var(--simmu-accent)' : '#7D8699' }}
                      />
                      <span className="text-[13px] font-medium truncate">{btn.label}</span>
                    </button>
                  );
                })}
              </div>
            </section>

            {/* AMOLED Palette Tuner */}
            <section className="space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-[12.5px] font-medium text-[#98A0B0]">
                  AMOLED accent palette
                </span>
                <button
                  type="button"
                  onClick={onTogglePureOled}
                  className="text-[12px] font-medium transition-colors"
                  style={{ color: 'var(--simmu-accent)' }}
                >
                  Canvas: {pureOled ? 'Pure #000000 OLED' : 'Elevated #07080B'}
                </button>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                {Object.values(THEME_PRESETS).map((preset) => {
                  const selected = accentPreset === preset.id;
                  return (
                    <button
                      key={preset.id}
                      type="button"
                      onClick={() => onSelectPreset(preset.id)}
                      className="p-3.5 rounded-[18px] border text-left flex items-start gap-3 transition-colors"
                      style={{
                        backgroundColor: selected ? '#141821' : '#0E1015',
                        borderColor: selected ? preset.accentBorder : 'rgba(255,255,255,0.07)',
                      }}
                    >
                      <span
                        className="w-5 h-5 rounded-full shrink-0 mt-0.5 border border-white/20"
                        style={{ backgroundColor: preset.accent }}
                      />
                      <div className="min-w-0">
                        <div className="text-[13.5px] font-semibold text-[#F4F6FA]">
                          {preset.name}
                        </div>
                        <div className="text-[12px] text-[#8E96A8] mt-0.5 leading-snug">
                          {preset.subtitle}
                        </div>
                      </div>
                    </button>
                  );
                })}
              </div>
            </section>
          </>
        )}

        {tab === 'compare' && (
          <div className="space-y-5">
            <div className="flex flex-wrap gap-2">
              {BEFORE_AFTER_COMPARISONS.map((item, idx) => (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => {
                    setCompareIdx(idx);
                    if (item.id === 'drawer') {
                      if (!drawerOpen) onToggleDrawer();
                    } else {
                      onSelectScreen(item.screenTarget);
                    }
                  }}
                  className="min-h-[40px] px-3.5 rounded-[14px] border text-[12.5px] font-medium whitespace-nowrap transition-colors"
                  style={{
                    backgroundColor: compareIdx === idx ? 'var(--simmu-accent-soft)' : '#0F1116',
                    borderColor:
                      compareIdx === idx ? 'var(--simmu-accent-border)' : 'rgba(255,255,255,0.08)',
                    color: compareIdx === idx ? '#FFFFFF' : '#98A0B0',
                  }}
                >
                  {item.title}
                </button>
              ))}
            </div>

            <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
              <div className="xl:col-span-5 rounded-[22px] border border-white/[0.08] bg-[#0C0E13] p-3">
                <div className="flex items-center justify-between text-[12px] text-[#98A0B0] mb-2.5 px-1">
                  <span className="font-medium text-[#F4F6FA]">Before · v1.2.2</span>
                  <span className="font-mono-tabular text-[#646C7C]">Original APK</span>
                </div>
                <div className="rounded-[16px] overflow-hidden border border-white/[0.08] bg-black">
                  <img
                    src={currentCompare.screenshotUrl}
                    alt={`Original Simmu v1.2.2 ${currentCompare.title}`}
                    referrerPolicy="no-referrer"
                    className="w-full h-auto object-cover"
                  />
                </div>
              </div>

              <div className="xl:col-span-7 space-y-4">
                <div className="p-4 rounded-[20px] border border-white/[0.07] bg-[#0E1015] space-y-2.5">
                  <div className="text-[13px] font-semibold text-[#FCA5A5]">
                    What made v1.2.2 feel like a hobby app
                  </div>
                  <ul className="space-y-2 text-[13px] text-[#98A0B0] leading-relaxed">
                    {currentCompare.issues.map((issue) => (
                      <li key={issue} className="flex items-start gap-2">
                        <span className="text-[#646C7C] select-none">·</span>
                        <span>{issue}</span>
                      </li>
                    ))}
                  </ul>
                </div>

                <div
                  className="p-4 rounded-[20px] border space-y-2.5"
                  style={{
                    backgroundColor: '#0E1015',
                    borderColor: 'var(--simmu-accent-border)',
                  }}
                >
                  <div
                    className="text-[13px] font-semibold"
                    style={{ color: 'var(--simmu-accent)' }}
                  >
                    Simmu 2.0 Flagship Upgrade (live on left)
                  </div>
                  <ul className="space-y-2 text-[13px] text-[#E2E8F0] leading-relaxed">
                    {currentCompare.upgrades.map((up) => (
                      <li key={up} className="flex items-start gap-2">
                        <span style={{ color: 'var(--simmu-accent)' }} className="select-none">
                          ·
                        </span>
                        <span>{up}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            </div>
          </div>
        )}

        {tab === 'android' && (
          <div className="space-y-4">
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-1.5">
              {[
                { id: 'mcp' as const, label: 'SimmuMcpRouter.kt' },
                { id: 'engine' as const, label: 'OfflineLlamaEngine.kt' },
                { id: 'downloader' as const, label: 'OfflineModelManager.kt' },
                { id: 'theme' as const, label: 'SimmuTheme.kt' },
              ].map((file) => (
                <button
                  key={file.id}
                  type="button"
                  onClick={() => setSnippetTab(file.id)}
                  className="min-h-[40px] px-2 rounded-[12px] border text-[11px] font-mono-tabular truncate transition-colors"
                  style={{
                    backgroundColor:
                      snippetTab === file.id ? 'var(--simmu-accent-soft)' : '#0E1015',
                    borderColor:
                      snippetTab === file.id
                        ? 'var(--simmu-accent-border)'
                        : 'rgba(255,255,255,0.08)',
                    color: snippetTab === file.id ? '#FFFFFF' : '#98A0B0',
                  }}
                >
                  {file.label}
                </button>
              ))}
            </div>

            <div className="flex items-center justify-between gap-3">
              <div className="min-w-0">
                <div className="text-[14px] font-semibold text-[#F4F6FA] font-mono-tabular">
                  {activeKotlinSnippet.fileName}
                </div>
                <div className="text-[12px] text-[#98A0B0] mt-0.5">
                  {activeKotlinSnippet.subtitle}
                </div>
              </div>
              <button
                type="button"
                onClick={handleCopyCode}
                className="h-[40px] px-4 rounded-[14px] flex items-center gap-2 text-[13px] font-semibold whitespace-nowrap shrink-0 transition-transform active:scale-95"
                style={{
                  backgroundColor: 'var(--simmu-accent)',
                  color: 'var(--simmu-accent-fg)',
                }}
              >
                {copiedCode ? <Check className="w-4 h-4" /> : <Copy className="w-4 h-4" />}
                <span>{copiedCode ? 'Copied' : 'Copy Kotlin'}</span>
              </button>
            </div>

            <pre className="p-4 rounded-[20px] border border-white/[0.08] bg-[#090B0E] text-[11.5px] leading-[1.6] font-mono-tabular text-[#D8E1F0] overflow-x-auto simmu-scroll">
              {activeKotlinSnippet.code}
            </pre>
          </div>
        )}
      </div>
    </div>
  );
};
