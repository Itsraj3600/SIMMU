import React from 'react';
import {
  Camera,
  Check,
  Cpu,
  Download,
  FileText,
  Image as ImageIcon,
  Loader2,
  Pin,
  Share2,
  Terminal,
  Trash2,
  WifiOff,
} from 'lucide-react';
import {
  AI_MODELS,
  OFFLINE_INFERENCE_CONFIG,
  OFFLINE_MODEL_VARIANTS,
  SPEED_MODES,
} from '../data/simmuData';
import {
  AIModelId,
  OfflineEngineState,
  OfflineModelStatus,
  ResponseSpeedId,
} from '../types/simmu';

interface SheetFrameProps {
  open: boolean;
  title: string;
  subtitle?: string;
  onClose: () => void;
  children: React.ReactNode;
}

const SheetFrame: React.FC<SheetFrameProps> = ({ open, title, subtitle, onClose, children }) => {
  if (!open) return null;
  return (
    <div
      className="absolute inset-0 z-50 flex flex-col justify-end animate-fade-in"
      role="dialog"
      aria-label={title}
    >
      <div onClick={onClose} className="absolute inset-0 bg-black/70 backdrop-blur-[3px]" />
      <div
        className="relative rounded-t-[30px] border-t px-5 pt-3 pb-7 max-h-[85%] overflow-y-auto simmu-scroll animate-sheet-up"
        style={{
          backgroundColor: '#101217',
          borderColor: 'var(--simmu-border-strong)',
        }}
      >
        <div className="w-10 h-1 rounded-full mx-auto mb-4 bg-white/15" />
        <div className="mb-4">
          <h2
            className="font-display text-[18px] font-semibold tracking-tight"
            style={{ color: 'var(--simmu-text)' }}
          >
            {title}
          </h2>
          {subtitle && (
            <p className="text-[12.5px] mt-0.5" style={{ color: 'var(--simmu-text-muted)' }}>
              {subtitle}
            </p>
          )}
        </div>
        {children}
      </div>
    </div>
  );
};

export function formatOfflineStatus(state: OfflineEngineState): string {
  const variant = OFFLINE_MODEL_VARIANTS[state.quant];
  switch (state.status) {
    case 'not_downloaded':
      return 'Not downloaded';
    case 'downloading':
      return `Downloading over Wi-Fi · ${state.downloadProgress}%`;
    case 'verifying':
      return 'Verifying GGUF checksum…';
    case 'unloaded':
      return `Downloaded · Unloaded (0 MB RAM)`;
    case 'loading':
      return `Loading ${variant.fileName} into RAM…`;
    case 'ready':
      return `Ready · ${state.ramUsedGb.toFixed(1)} GB RAM · 0 network calls`;
    case 'oom_error':
      return 'Low memory — switch to Q4_K_M fallback';
  }
}

export function isOfflineModelBusy(status: OfflineModelStatus): boolean {
  return status === 'downloading' || status === 'verifying' || status === 'loading';
}

interface ModelRouterSheetProps {
  open: boolean;
  activeModel: AIModelId;
  activeSpeed: ResponseSpeedId;
  offlineState: OfflineEngineState;
  onSelectModel: (id: AIModelId) => void;
  onSelectSpeed: (id: ResponseSpeedId) => void;
  onToggleOfflineMode: () => void;
  onOpenOfflineSettings: () => void;
  onClose: () => void;
}

export const ModelRouterSheet: React.FC<ModelRouterSheetProps> = ({
  open,
  activeModel,
  activeSpeed,
  offlineState,
  onSelectModel,
  onSelectSpeed,
  onToggleOfflineMode,
  onOpenOfflineSettings,
  onClose,
}) => {
  const variant = OFFLINE_MODEL_VARIANTS[offlineState.quant];
  const busy = isOfflineModelBusy(offlineState.status);
  const needsDownload = offlineState.status === 'not_downloaded';

  return (
    <SheetFrame
      open={open}
      title="Simmu AI Selection"
      subtitle="Cloud Gemini & Grok online, or 100% local llama.cpp offline"
      onClose={onClose}
    >
      {/* Dedicated Offline Mode Toggle Card */}
      <div
        className="mb-4 p-3.5 rounded-[22px] border space-y-2.5"
        style={{
          backgroundColor: offlineState.enabled
            ? 'var(--simmu-accent-soft)'
            : 'var(--simmu-surface-1)',
          borderColor: offlineState.enabled
            ? 'var(--simmu-accent-border)'
            : 'var(--simmu-border-strong)',
        }}
      >
        <div className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 min-w-0">
            {busy ? (
              <Loader2
                className="w-[18px] h-[18px] shrink-0 animate-spin"
                style={{ color: 'var(--simmu-accent)' }}
              />
            ) : (
              <WifiOff
                className="w-[18px] h-[18px] shrink-0"
                style={{
                  color: offlineState.enabled ? 'var(--simmu-accent)' : 'var(--simmu-text-muted)',
                }}
              />
            )}
            <div className="min-w-0">
              <div className="text-[14px] font-semibold" style={{ color: 'var(--simmu-text)' }}>
                Offline Mode (On-Device)
              </div>
              <div
                className="text-[11.5px] font-mono-tabular truncate"
                style={{
                  color:
                    offlineState.status === 'oom_error'
                      ? '#FCA5A5'
                      : offlineState.status === 'ready'
                      ? 'var(--simmu-accent)'
                      : 'var(--simmu-text-muted)',
                }}
              >
                {formatOfflineStatus(offlineState)}
              </div>
            </div>
          </div>

          <button
            type="button"
            role="switch"
            aria-checked={offlineState.enabled}
            aria-label="Toggle Offline Mode"
            disabled={busy}
            onClick={onToggleOfflineMode}
            className="w-11 h-6 rounded-full p-0.5 transition-colors shrink-0 disabled:opacity-50"
            style={{
              backgroundColor: offlineState.enabled
                ? 'var(--simmu-accent)'
                : 'rgba(255,255,255,0.15)',
            }}
          >
            <div
              className={`w-5 h-5 rounded-full bg-white transition-transform duration-150 ${
                offlineState.enabled ? 'translate-x-5' : 'translate-x-0'
              }`}
            />
          </button>
        </div>

        <div
          className="flex items-center justify-between gap-2 text-[11.5px] pt-1 border-t"
          style={{ borderColor: 'var(--simmu-border)', color: 'var(--simmu-text-muted)' }}
        >
          <span className="font-mono-tabular truncate">
            {variant.fileName} · temp {OFFLINE_INFERENCE_CONFIG.temperature} · n_ctx{' '}
            {OFFLINE_INFERENCE_CONFIG.nCtx}
          </span>
          <button
            type="button"
            onClick={() => {
              onClose();
              onOpenOfflineSettings();
            }}
            className="font-medium whitespace-nowrap shrink-0"
            style={{ color: 'var(--simmu-accent)' }}
          >
            {needsDownload ? 'Download in Settings' : 'Manage'}
          </button>
        </div>
      </div>

      {/* Response posture segmented control (online cloud models) */}
      {!offlineState.enabled && (
        <div
          className="grid grid-cols-3 gap-1 p-1 rounded-[16px] border mb-4"
          style={{
            backgroundColor: '#090B0E',
            borderColor: 'var(--simmu-border)',
          }}
        >
          {SPEED_MODES.map((mode) => {
            const selected = activeSpeed === mode.id;
            return (
              <button
                key={mode.id}
                type="button"
                onClick={() => onSelectSpeed(mode.id)}
                className="min-h-[40px] rounded-[12px] text-[12.5px] font-medium whitespace-nowrap transition-colors"
                style={{
                  backgroundColor: selected ? 'var(--simmu-surface-2)' : 'transparent',
                  color: selected ? 'var(--simmu-text)' : 'var(--simmu-text-muted)',
                }}
              >
                {mode.label}
              </button>
            );
          })}
        </div>
      )}

      {/* AI Engine Options */}
      <div className="space-y-2">
        {AI_MODELS.map((model) => {
          const isOfflineOption = model.id === 'offline-qwen';
          const selected = isOfflineOption
            ? offlineState.enabled
            : !offlineState.enabled && activeModel === model.id;

          return (
            <button
              key={model.id}
              type="button"
              onClick={() => {
                if (isOfflineOption) {
                  if (!offlineState.enabled) onToggleOfflineMode();
                } else {
                  onSelectModel(model.id);
                  onClose();
                }
              }}
              className="w-full p-3.5 rounded-[20px] border text-left flex items-start justify-between gap-3 transition-transform active:scale-[0.985]"
              style={{
                backgroundColor: selected ? 'var(--simmu-accent-soft)' : 'var(--simmu-surface-1)',
                borderColor: selected ? 'var(--simmu-accent-border)' : 'var(--simmu-border)',
              }}
            >
              <div className="min-w-0">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="text-[14px] font-semibold" style={{ color: 'var(--simmu-text)' }}>
                    {model.name}
                  </span>
                  <span className="text-[11.5px]" style={{ color: 'var(--simmu-text-subtle)' }}>
                    {isOfflineOption ? `${variant.label} · llama.cpp` : model.engine}
                  </span>
                </div>
                <p
                  className="text-[12.5px] leading-snug mt-1"
                  style={{ color: 'var(--simmu-text-muted)' }}
                >
                  {model.description}
                </p>
              </div>
              {selected ? (
                <div
                  className="w-6 h-6 rounded-full flex items-center justify-center shrink-0 mt-0.5"
                  style={{
                    backgroundColor: 'var(--simmu-accent)',
                    color: 'var(--simmu-accent-fg)',
                  }}
                >
                  <Check className="w-3.5 h-3.5 stroke-[2.5]" />
                </div>
              ) : isOfflineOption ? (
                <Cpu
                  className="w-4 h-4 shrink-0 mt-1"
                  style={{ color: 'var(--simmu-text-subtle)' }}
                />
              ) : null}
            </button>
          );
        })}
      </div>
    </SheetFrame>
  );
};

interface AttachSheetProps {
  open: boolean;
  onAttach: (label: string) => void;
  onOpenCaptures: () => void;
  onClose: () => void;
}

export const AttachSheet: React.FC<AttachSheetProps> = ({
  open,
  onAttach,
  onOpenCaptures,
  onClose,
}) => {
  const actions = [
    {
      label: 'Camera',
      detail: 'Snap photo',
      icon: Camera,
      onClick: () => onAttach('Camera_20261218.jpg'),
    },
    {
      label: 'Gallery',
      detail: 'Pick image',
      icon: ImageIcon,
      onClick: () => onAttach('Screenshot_AndroidUI.png'),
    },
    {
      label: 'Files',
      detail: 'Code or PDF',
      icon: FileText,
      onClick: () => onAttach('MainActivity.kt (24 KB)'),
    },
    {
      label: '1h Captures',
      detail: 'Recent screen',
      icon: Terminal,
      onClick: () => {
        onClose();
        onOpenCaptures();
      },
    },
  ];

  return (
    <SheetFrame
      open={open}
      title="Add context"
      subtitle="Attach media, code files, or a recent 1-hour capture"
      onClose={onClose}
    >
      <div className="grid grid-cols-2 gap-2.5">
        {actions.map((act) => {
          const Icon = act.icon;
          return (
            <button
              key={act.label}
              type="button"
              onClick={() => {
                act.onClick();
                onClose();
              }}
              className="p-4 rounded-[22px] border flex flex-col items-start gap-2.5 text-left transition-transform active:scale-[0.98]"
              style={{
                backgroundColor: 'var(--simmu-surface-1)',
                borderColor: 'var(--simmu-border)',
              }}
            >
              <div
                className="w-10 h-10 rounded-[14px] flex items-center justify-center"
                style={{
                  backgroundColor: 'var(--simmu-surface-2)',
                  color: 'var(--simmu-accent)',
                }}
              >
                <Icon className="w-[18px] h-[18px]" />
              </div>
              <div>
                <div className="text-[14px] font-medium" style={{ color: 'var(--simmu-text)' }}>
                  {act.label}
                </div>
                <div className="text-[12px]" style={{ color: 'var(--simmu-text-muted)' }}>
                  {act.detail}
                </div>
              </div>
            </button>
          );
        })}
      </div>
    </SheetFrame>
  );
};

interface ChatActionsSheetProps {
  open: boolean;
  onShare: () => void;
  onExport: () => void;
  onPin: () => void;
  onClear: () => void;
  onClose: () => void;
}

export const ChatActionsSheet: React.FC<ChatActionsSheetProps> = ({
  open,
  onShare,
  onExport,
  onPin,
  onClear,
  onClose,
}) => {
  const rows = [
    { label: 'Share conversation', icon: Share2, onClick: onShare, danger: false },
    { label: 'Export transcript (.txt)', icon: Download, onClick: onExport, danger: false },
    { label: 'Pin to top of drawer', icon: Pin, onClick: onPin, danger: false },
    { label: 'Clear messages', icon: Trash2, onClick: onClear, danger: true },
  ];

  return (
    <SheetFrame
      open={open}
      title="Conversation actions"
      subtitle="Replaces the old top-right dropdown menu"
      onClose={onClose}
    >
      <div
        className="rounded-[22px] border overflow-hidden divide-y"
        style={{
          backgroundColor: 'var(--simmu-surface-1)',
          borderColor: 'var(--simmu-border)',
        }}
      >
        {rows.map((row, idx) => {
          const Icon = row.icon;
          return (
            <button
              key={row.label}
              type="button"
              onClick={() => {
                row.onClick();
                onClose();
              }}
              className="w-full min-h-[52px] px-4 flex items-center gap-3 text-left transition-colors hover:bg-white/[0.03]"
              style={{
                borderTopColor: idx > 0 ? 'var(--simmu-border)' : 'transparent',
                color: row.danger ? '#F87171' : 'var(--simmu-text)',
              }}
            >
              <Icon className="w-[18px] h-[18px]" />
              <span className="text-[14px] font-medium">{row.label}</span>
            </button>
          );
        })}
      </div>
    </SheetFrame>
  );
};
