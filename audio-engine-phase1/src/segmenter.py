"""Utterance segmentation on top of Silero VAD.

Input : raw 48 kHz stereo int16 blocks (any block size) from the ring buffer.
Output: ``SegEvent`` objects. ``speculate`` / ``final`` events carry a 48 kHz stereo int16 clip,
        i.e. exactly the type the existing ``detect_language()`` / ``transcribe()`` already take.

Behaviour (all thresholds come from config.py):
  * VAD runs on 32 ms frames (512 samples @16 kHz, produced by a *stateful* 48k->16k decimator).
  * Hysteresis: speech starts at prob >= start_threshold and continues while prob >= stop_threshold.
  * ``preroll_ms`` of audio before the onset is kept so soft consonants are not clipped.
  * Bursts shorter than ``min_speech_ms`` are dropped.
  * After ``soft_endpoint_ms`` of silence a ``speculate`` event is emitted (decode may start early).
  * If speech resumes before ``hard_endpoint_ms`` the speculation is cancelled and the utterance
    simply continues -- the complete merged utterance is what finally gets decoded.
  * After ``hard_endpoint_ms`` of silence a ``final`` event commits the utterance.
  * Utterances reaching ``max_utterance_ms`` are split at the longest internal pause.
  * After a wake event the first ``post_wake_holdoff_ms`` of audio is discarded (wake phrase tail);
    VAD state and pre-roll are reset when the holdoff ends so nothing from it can leak into a clip.
  * Capped gain (<= 4x) is applied to emitted clips (``gain.mode == "capped"``).
"""
from __future__ import annotations

import math
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Deque, List, Optional

import numpy as np

from audio_utils import apply_gain_int16, capped_gain_factor, mix_to_mono
from config import FRAME_MS, EngineConfig, ms_to_frames
from resampler import StatefulDecimator

FRAME_SAMPLES_48K = 48 * FRAME_MS          # 1536


@dataclass
class SegEvent:
    kind: str                       # speech_start|speculate|cancel|final|dropped|split|gap|holdoff_end
    utt_id: int
    t_ms: float                     # stream time (ms since start_active) at which the event fired
    clip: Optional[np.ndarray] = None
    rev: Optional[int] = None       # speculation revision (speculate / cancel)
    info: dict = field(default_factory=dict)


class Segmenter:
    def __init__(self, cfg: EngineConfig, vad, decimator: Optional[StatefulDecimator] = None):
        self.cfg = cfg
        s = cfg.segmenter
        self._vad = vad
        self._dec = decimator or StatefulDecimator(cfg.capture.sample_rate, 16000)
        self._start_th = cfg.vad.start_threshold
        self._stop_th = cfg.vad.stop_threshold
        self._preroll_n = ms_to_frames(s.preroll_ms)
        self._min_speech_n = ms_to_frames(s.min_speech_ms)
        self._soft_n = ms_to_frames(s.soft_endpoint_ms)
        self._hard_n = ms_to_frames(s.hard_endpoint_ms)
        self._post_n = ms_to_frames(s.post_roll_ms)
        self._max_n = ms_to_frames(s.max_utterance_ms)
        self._gap_n = ms_to_frames(s.min_split_gap_ms)
        self._speculative = s.speculative_decode
        self._vgain_on = cfg.vad.input_gain
        self._vgain_target = cfg.vad.input_gain_target_peak
        self._vgain_max = cfg.gain.max_gain                       # same <=4x ceiling as the clip gain
        self._vgain_decay = 0.5 ** (FRAME_MS / 1000.0 / cfg.vad.input_gain_decay_s)
        self._holdoff_default_ms = s.post_wake_holdoff_ms
        self._active = False
        self._reset_counters()
        self._reset_stream_state()

    # ------------------------------------------------------------------ public API
    @property
    def active(self) -> bool:
        return self._active

    def start_active(self, holdoff_ms: Optional[int] = None) -> None:
        """Begin segmenting. Called right after WAKE; the first ``holdoff_ms`` of audio is dropped."""
        ms = self._holdoff_default_ms if holdoff_ms is None else holdoff_ms
        self._reset_stream_state()
        self._holdoff_left = ms_to_frames(ms)
        self._holdoff_total = self._holdoff_left
        self._dec.reset()
        self._vad.reset()
        self._active = True

    def stop_active(self) -> None:
        self._active = False
        self._reset_stream_state()

    def feed(self, samples: np.ndarray, gap_frames: int = 0) -> List[SegEvent]:
        """Feed raw (n, 2) int16 audio. ``gap_frames`` > 0: audio was lost right before ``samples``."""
        events: List[SegEvent] = []
        if not self._active:
            return events
        if gap_frames:
            events.extend(self._on_gap(gap_frames))
        if samples.size == 0:
            return events
        buf = samples if self._carry.shape[0] == 0 else np.concatenate((self._carry, samples), axis=0)
        n_full = buf.shape[0] // FRAME_SAMPLES_48K
        for i in range(n_full):
            frame = buf[i * FRAME_SAMPLES_48K:(i + 1) * FRAME_SAMPLES_48K]
            t0 = time.perf_counter()
            events.extend(self._on_frame(frame))
            dt = time.perf_counter() - t0
            self.stats["proc_s_total"] += dt
            if dt > self.stats["proc_s_max"]:
                self.stats["proc_s_max"] = dt
        self._carry = buf[n_full * FRAME_SAMPLES_48K:].copy()
        return events

    def flush(self) -> List[SegEvent]:
        """Finalize an in-progress utterance (shutdown / end of file)."""
        events: List[SegEvent] = []
        if self._active and self._in_utt:
            if self._speech_n >= self._min_speech_n:
                events.append(self._finalize("flush"))
            else:
                events.append(self._drop("flush"))
            self._to_idle()
        return events

    # ------------------------------------------------------------------ internals
    def _reset_counters(self) -> None:
        self.stats = {"frames": 0, "speech_frames": 0, "speech_starts": 0, "speculations": 0,
                      "cancels": 0, "finals": 0, "drops": 0, "splits": 0, "gaps": 0,
                      "holdoff_frames_dropped": 0, "proc_s_total": 0.0, "proc_s_max": 0.0,
                      "utt_speech_ms_total": 0.0}

    def _reset_stream_state(self) -> None:
        self._carry = np.zeros((0, 2), dtype=np.int16)
        self._preroll: Deque[np.ndarray] = deque(maxlen=max(1, self._preroll_n))
        if self._preroll_n == 0:
            self._preroll = deque(maxlen=1)
        self._holdoff_left = 0
        self._holdoff_total = 0
        self._flag = False
        self._level = 0.0
        self._frames_seen = 0
        self._utt_counter = 0
        self._rev_counter = 0
        self._to_idle()

    def _to_idle(self, tail: Optional[List[np.ndarray]] = None) -> None:
        self._in_utt = False
        self._frames: List[np.ndarray] = []
        self._flags: List[bool] = []
        self._probs: List[float] = []
        self._energy: List[float] = []
        self._speech_n = 0
        self._silence_run = 0
        self._last_speech_idx = -1
        self._spec_rev: Optional[int] = None
        self._spec_clip: Optional[np.ndarray] = None
        self._spec_info: dict = {}
        if tail is not None:
            self._preroll.clear()
            if self._preroll_n > 0:
                for fr in tail[-self._preroll_n:]:
                    self._preroll.append(fr)

    def _t_ms(self) -> float:
        return self._frames_seen * FRAME_MS

    def _on_gap(self, gap_frames: int) -> List[SegEvent]:
        events = [SegEvent("gap", self._utt_counter, self._t_ms(),
                           info={"gap_ms": gap_frames * 1000.0 / self.cfg.capture.sample_rate})]
        self.stats["gaps"] += 1
        if self._in_utt:
            if self._speech_n >= self._min_speech_n:
                events.append(self._finalize("gap"))
            else:
                events.append(self._drop("gap"))
        self._to_idle()
        self._preroll.clear()
        self._carry = np.zeros((0, 2), dtype=np.int16)
        self._flag = False
        self._level = 0.0
        self._dec.reset()
        self._vad.reset()
        return events

    def _on_frame(self, frame: np.ndarray) -> List[SegEvent]:
        t_ms = self._t_ms()
        self._frames_seen += 1
        self.stats["frames"] += 1

        if self._holdoff_left > 0:                       # post-wake holdoff: drop, do not even run VAD
            self._holdoff_left -= 1
            self.stats["holdoff_frames_dropped"] += 1
            if self._holdoff_left == 0:
                self._dec.reset()
                self._vad.reset()
                self._preroll.clear()
                self._flag = False
                self._level = 0.0
                return [SegEvent("holdoff_end", self._utt_counter, t_ms + FRAME_MS,
                                 info={"holdoff_ms": self._holdoff_total * FRAME_MS})]
            return []

        mono = mix_to_mono(frame)
        x16 = self._dec.process(mono)
        x = x16 / 32768.0
        if self._vgain_on:                       # VAD-input only; emitted clips use the separate capped gain
            self._level = max(float(np.max(np.abs(x))), self._level * self._vgain_decay)
            if self._level > 1e-5:
                x = x * min(self._vgain_max, max(1.0, self._vgain_target / self._level))
        prob = self._vad(np.clip(x, -1.0, 1.0).astype(np.float32))
        flag = prob >= (self._stop_th if self._flag else self._start_th)
        self._flag = flag
        energy = float(np.mean(mono * mono))
        if flag:
            self.stats["speech_frames"] += 1
        events: List[SegEvent] = []
        frame = frame.copy()

        if not self._in_utt:
            if not flag:
                self._preroll.append(frame)
                return events
            self._utt_counter += 1
            pre = list(self._preroll) if self._preroll_n > 0 else []
            self._preroll.clear()
            self._in_utt = True
            self._frames = pre + [frame]
            self._flags = [False] * len(pre) + [True]
            self._probs = [0.0] * len(pre) + [prob]
            self._energy = [0.0] * len(pre) + [energy]
            self._speech_n = 1
            self._silence_run = 0
            self._last_speech_idx = len(self._frames) - 1
            self.stats["speech_starts"] += 1
            events.append(SegEvent("speech_start", self._utt_counter, t_ms,
                                   info={"preroll_ms": len(pre) * FRAME_MS, "prob": round(prob, 3)}))
            return events

        # ---- inside an utterance
        self._frames.append(frame)
        self._flags.append(flag)
        self._probs.append(prob)
        self._energy.append(energy)
        if flag:
            self._speech_n += 1
            self._last_speech_idx = len(self._frames) - 1
            if self._silence_run > 0 and self._spec_rev is not None:
                events.append(SegEvent("cancel", self._utt_counter, t_ms, rev=self._spec_rev,
                                       info={"silence_ms": self._silence_run * FRAME_MS}))
                self.stats["cancels"] += 1
                self._spec_rev = None
                self._spec_clip = None
            self._silence_run = 0
        else:
            self._silence_run += 1
            if self._silence_run == self._soft_n:
                if self._speech_n < self._min_speech_n:
                    events.append(self._drop("too_short"))
                    self._to_idle(tail=self._frames)
                    return events
                if self._speculative:
                    clip, info = self._build_clip(self._clip_end())
                    self._rev_counter += 1
                    self._spec_rev, self._spec_clip, self._spec_info = self._rev_counter, clip, info
                    self.stats["speculations"] += 1
                    events.append(SegEvent("speculate", self._utt_counter, t_ms, clip=clip,
                                           rev=self._spec_rev, info=dict(info)))
            if self._silence_run >= self._hard_n:
                events.append(self._finalize("endpoint", t_ms))
                self._to_idle(tail=self._frames)
                return events

        if len(self._frames) >= self._max_n and self._spec_rev is None:
            events.extend(self._split_long(t_ms))
        return events

    # ---- helpers
    def _clip_end(self) -> int:
        return min(len(self._frames), self._last_speech_idx + 1 + self._post_n)

    def _build_clip(self, end: int):
        audio = np.concatenate(self._frames[:end], axis=0)
        voiced = [self._energy[i] for i in range(end) if self._flags[i]]
        voiced_rms = math.sqrt(sum(voiced) / len(voiced)) if voiced else 0.0
        peak = float(max(int(audio.max()), -int(audio.min()))) if audio.size else 0.0
        gain = 1.0
        g = self.cfg.gain
        if g.mode == "capped":
            gain = capped_gain_factor(voiced_rms, peak, g.max_gain, g.target_rms, g.peak_ceiling)
            audio = apply_gain_int16(audio, gain)
        speech_n = sum(1 for i in range(end) if self._flags[i])
        info = {"duration_ms": round(audio.shape[0] * 1000.0 / self.cfg.capture.sample_rate, 1),
                "speech_ms": speech_n * FRAME_MS, "gain": round(gain, 3),
                "voiced_rms": round(voiced_rms, 1)}
        return audio, info

    def _finalize(self, reason: str, t_ms: Optional[float] = None) -> SegEvent:
        t = self._t_ms() if t_ms is None else t_ms
        if self._spec_rev is not None and self._spec_clip is not None:
            clip, info, spec = self._spec_clip, dict(self._spec_info), self._spec_rev
        else:
            clip, info = self._build_clip(self._clip_end())
            spec = None
        info.update(reason=reason, spec_rev=spec)
        self.stats["finals"] += 1
        self.stats["utt_speech_ms_total"] += info["speech_ms"]
        return SegEvent("final", self._utt_counter, t, clip=clip, rev=spec, info=info)

    def _drop(self, reason: str) -> SegEvent:
        self.stats["drops"] += 1
        return SegEvent("dropped", self._utt_counter, self._t_ms(),
                        info={"reason": reason, "speech_ms": self._speech_n * FRAME_MS})

    def _split_long(self, t_ms: float) -> List[SegEvent]:
        """Utterance hit max length: cut at the longest internal pause, keep the remainder going."""
        n = len(self._frames)
        lo = int(n * 0.3)
        best = None                                 # (start_idx, run_len)
        i = lo
        while i < n:
            if not self._flags[i]:
                j = i
                while j < n and not self._flags[j]:
                    j += 1
                run = j - i
                if run >= self._gap_n and (best is None or run >= best[1]):
                    best = (i, run)                 # ">=": prefer the later pause on ties
                i = j
            else:
                i += 1
        if best is not None:
            cut, reason = best[0] + best[1] // 2, "pause"
        else:
            half = n // 2
            cut, reason = half + int(np.argmin(self._probs[half:])), "forced"
        cut = max(1, min(cut, n - 1))

        last_in_first = max((k for k in range(cut) if self._flags[k]), default=-1)
        end = min(cut, last_in_first + 1 + self._post_n)
        first_speech = sum(1 for k in range(cut) if self._flags[k])
        events: List[SegEvent] = []
        if first_speech >= self._min_speech_n:
            clip, info = self._build_clip(end)
            info.update(reason="max_length_" + reason, spec_rev=None)
            self.stats["finals"] += 1
            self.stats["splits"] += 1
            self.stats["utt_speech_ms_total"] += info["speech_ms"]
            events.append(SegEvent("final", self._utt_counter, t_ms, clip=clip, info=info))
        else:
            events.append(self._drop("split_too_short"))

        rest_frames, rest_flags = self._frames[cut:], self._flags[cut:]
        rest_probs, rest_energy = self._probs[cut:], self._energy[cut:]
        self._utt_counter += 1
        speech = sum(1 for f in rest_flags if f)
        if speech == 0:
            self._to_idle(tail=rest_frames)
            return events
        self._frames, self._flags, self._probs, self._energy = rest_frames, rest_flags, rest_probs, rest_energy
        self._speech_n = speech
        self._last_speech_idx = max(k for k, f in enumerate(rest_flags) if f)
        run = 0
        for f in reversed(rest_flags):
            if f:
                break
            run += 1
        self._silence_run = run
        self._spec_rev, self._spec_clip = None, None
        events.append(SegEvent("speech_start", self._utt_counter, t_ms,
                               info={"continued_from_split": True, "split_reason": reason}))
        return events
