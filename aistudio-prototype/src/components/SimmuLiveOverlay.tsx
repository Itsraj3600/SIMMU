import React, { useEffect, useState } from 'react';
import { Camera, CameraOff, Mic, MicOff, X } from 'lucide-react';

interface SimmuLiveOverlayProps {
  open: boolean;
  wakeWordEnabled: boolean;
  offlineEnabled: boolean;
  onClose: () => void;
  onCommitTranscript: (userSpeech: string, reply: string) => void;
}

const SAMPLE_ONLINE_TURNS = [
  {
    user: 'Simmu, check if KiratsPC is still awake and tell me my unread count.',
    simmu:
      'KiratsPC is awake and healthy at 14% CPU, Kirat. You have 17 notification drafts waiting—want me to read the WhatsApp ones first?',
  },
  {
    user: 'Haan Mom te Harman wale message dass de.',
    simmu:
      'Mom ne puchheya khana kha liya te late na soyin. Te Harman puchh riha Android APK build ajj raat push kar rahe ho ke kal.',
  },
];

const SAMPLE_OFFLINE_TURNS = [
  {
    user: 'Summarize the key rule for running Qwen3-4B safely on my Galaxy S24.',
    simmu:
      'Keep the GGUF file unloaded while online, lazy-load it on toggle, and explicitly free the native llama.cpp context the moment Offline Mode turns off.',
  },
  {
    user: 'Can you check my Gmail inbox right now?',
    simmu:
      'I am running offline on-device right now, so cloud APIs and Gmail are bypassed. Turn Offline Mode off whenever you want me to check live messages.',
  },
];

export const SimmuLiveOverlay: React.FC<SimmuLiveOverlayProps> = ({
  open,
  wakeWordEnabled,
  offlineEnabled,
  onClose,
  onCommitTranscript,
}) => {
  const [muted, setMuted] = useState(false);
  const [visionOn, setVisionOn] = useState(false);
  const [phase, setPhase] = useState<'listening' | 'speaking'>('listening');
  const [turnIndex, setTurnIndex] = useState(0);

  useEffect(() => {
    if (!open) return;
    setPhase('listening');
    const t = globalThis.setTimeout(() => setPhase('speaking'), 1700);
    return () => globalThis.clearTimeout(t);
  }, [open, turnIndex]);

  if (!open) return null;

  const pool = offlineEnabled ? SAMPLE_OFFLINE_TURNS : SAMPLE_ONLINE_TURNS;
  const currentTurn = pool[turnIndex % pool.length];

  const handleNextTurn = () => {
    setTurnIndex((prev) => prev + 1);
  };

  const handleEnd = () => {
    onCommitTranscript(currentTurn.user, currentTurn.simmu);
    onClose();
  };

  return (
    <div
      className="absolute inset-0 z-50 flex flex-col justify-between px-6 py-8 animate-fade-in"
      style={{ backgroundColor: '#000000' }}
      role="dialog"
      aria-label="Simmu Live Voice"
    >
      {/* Top quiet session metadata */}
      <div className="flex items-center justify-between pt-3">
        <div>
          <div
            className="font-display text-[17px] font-semibold tracking-tight"
            style={{ color: 'var(--simmu-text)' }}
          >
            Simmu Live
          </div>
          <div className="text-[12px] mt-0.5" style={{ color: 'var(--simmu-text-muted)' }}>
            {offlineEnabled ? 'On-Device STT + Qwen3-4B Offline' : 'Gemini Live Audio'} ·{' '}
            {wakeWordEnabled ? 'Sherpa-ONNX Active' : 'Manual Mic'}
          </div>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Minimize Simmu Live"
          className="w-[44px] h-[44px] rounded-full border flex items-center justify-center transition-transform active:scale-95"
          style={{
            backgroundColor: 'var(--simmu-surface-1)',
            borderColor: 'var(--simmu-border)',
            color: 'var(--simmu-text)',
          }}
        >
          <X className="w-5 h-5" />
        </button>
      </div>

      {/* Center acoustic ring & caption */}
      <div className="flex flex-col items-center text-center my-auto">
        <button
          type="button"
          onClick={handleNextTurn}
          className="relative w-52 h-52 flex items-center justify-center rounded-full focus-visible:outline-2 focus-visible:outline-offset-4"
          aria-label="Simulate next live voice turn"
        >
          <div
            className="absolute inset-0 rounded-full animate-voice-breath"
            style={{
              background: 'radial-gradient(circle, var(--simmu-accent-soft) 0%, transparent 72%)',
            }}
          />
          <div
            className="absolute inset-5 rounded-full border animate-voice-orbit"
            style={{
              borderColor: 'var(--simmu-accent-border)',
              borderTopColor: 'var(--simmu-accent)',
            }}
          />
          <div
            className="relative w-32 h-32 rounded-full border flex items-center justify-center gap-1.5"
            style={{
              backgroundColor: '#0A0C10',
              borderColor: 'var(--simmu-border-strong)',
            }}
          >
            {[0, 1, 2, 3, 4].map((bar) => (
              <span
                key={bar}
                className="w-1 rounded-full transition-all"
                style={{
                  height: muted
                    ? '8px'
                    : phase === 'speaking'
                    ? `${18 + (bar % 3) * 14}px`
                    : '14px',
                  backgroundColor: muted ? 'var(--simmu-text-subtle)' : 'var(--simmu-accent)',
                  animation: muted
                    ? 'none'
                    : `simmuBarWave ${0.75 + bar * 0.14}s ease-in-out infinite`,
                }}
              />
            ))}
          </div>
        </button>

        <div className="mt-8 max-w-[310px] space-y-2.5">
          <div className="text-[12px] font-medium" style={{ color: 'var(--simmu-accent)' }}>
            {muted ? 'Microphone muted' : phase === 'listening' ? 'Listening…' : 'Simmu speaking'}
          </div>
          <p className="text-[14px] leading-relaxed" style={{ color: 'var(--simmu-text-muted)' }}>
            “{currentTurn.user}”
          </p>
          {phase === 'speaking' && (
            <p
              className="text-[15.5px] leading-relaxed font-medium animate-fade-in"
              style={{ color: 'var(--simmu-text)' }}
            >
              {currentTurn.simmu}
            </p>
          )}
          <div className="pt-1 text-[11.5px]" style={{ color: 'var(--simmu-text-subtle)' }}>
            Tap the orb to test another voice turn
          </div>
        </div>
      </div>

      {/* Bottom thumb-zone controls */}
      <div className="flex items-center justify-center gap-4 pb-3">
        <button
          type="button"
          onClick={() => setMuted((m) => !m)}
          aria-label={muted ? 'Unmute microphone' : 'Mute microphone'}
          className="w-14 h-14 rounded-full border flex items-center justify-center transition-transform active:scale-95"
          style={{
            backgroundColor: muted ? 'var(--simmu-surface-3)' : 'var(--simmu-surface-1)',
            borderColor: 'var(--simmu-border-strong)',
            color: muted ? '#F87171' : 'var(--simmu-text)',
          }}
        >
          {muted ? <MicOff className="w-5 h-5" /> : <Mic className="w-5 h-5" />}
        </button>

        <button
          type="button"
          onClick={() => setVisionOn((v) => !v)}
          aria-label={visionOn ? 'Turn off Live Vision' : 'Turn on Live Vision'}
          className="w-14 h-14 rounded-full border flex items-center justify-center transition-transform active:scale-95"
          style={{
            backgroundColor: visionOn ? 'var(--simmu-accent-soft)' : 'var(--simmu-surface-1)',
            borderColor: visionOn ? 'var(--simmu-accent-border)' : 'var(--simmu-border-strong)',
            color: visionOn ? 'var(--simmu-accent)' : 'var(--simmu-text)',
          }}
        >
          {visionOn ? <Camera className="w-5 h-5" /> : <CameraOff className="w-5 h-5" />}
        </button>

        <button
          type="button"
          onClick={handleEnd}
          aria-label="End live session and save transcript"
          className="h-14 px-6 rounded-full flex items-center justify-center gap-2 text-[14px] font-semibold transition-transform active:scale-95"
          style={{
            backgroundColor: '#E5484D',
            color: '#FFFFFF',
          }}
        >
          <span>End</span>
        </button>
      </div>
    </div>
  );
};
