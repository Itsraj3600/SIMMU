"""Diagnostic mode: capture + segmentation only.

  python wake_listener.py --diagnose [--seconds 30] [--config file.json]
  python wake_listener.py --diagnose --wav some_file.wav     (replay a file you supply; read-only)

Loads NO wake model and NO ASR model. Audio is processed in RAM and discarded: nothing is
recorded, written or transmitted. Output is metadata only, one ``DIAG:{json}`` line each:
segmentation events (times, durations, gain, probabilities) and periodic health stats
(ring-buffer fill / high-water / dropped frames, PortAudio overflows, callback timing,
per-frame processing time).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import wave
from pathlib import Path

import numpy as np

from config import DEFAULT_APP_DIR, load_config
from segmenter import Segmenter
from silero_vad import SileroVAD


def _emit(kind: str, **data) -> None:
    print("DIAG:" + json.dumps({"kind": kind, **data}, ensure_ascii=False, default=float), flush=True)


def _event_line(ev) -> None:
    _emit("event", event=ev.kind, utt=ev.utt_id, t_ms=round(ev.t_ms, 1), rev=ev.rev, **ev.info)


def _seg_stats(seg: Segmenter) -> dict:
    st = dict(seg.stats)
    frames = max(1, st["frames"])
    st["proc_ms_avg_per_frame"] = round(st.pop("proc_s_total") * 1000 / frames, 3)
    st["proc_ms_max_per_frame"] = round(st.pop("proc_s_max") * 1000, 3)
    return st


def run_wav(cfg, path: str) -> int:
    with wave.open(path, "rb") as w:
        if w.getsampwidth() != 2:
            print("DIAG: only 16-bit PCM WAV is supported", file=sys.stderr)
            return 2
        ch, rate, raw = w.getnchannels(), w.getframerate(), w.readframes(w.getnframes())
    data = np.frombuffer(raw, dtype=np.int16).reshape(-1, ch)
    if ch == 1:
        data = np.repeat(data, 2, axis=1)
    elif ch > 2:
        data = data[:, :2]
    if rate != 48000:
        from scipy.signal import resample_poly
        from math import gcd
        g = gcd(48000, rate)
        data = np.clip(np.rint(resample_poly(data.astype(np.float32), 48000 // g, rate // g, axis=0)),
                       -32768, 32767).astype(np.int16)
    seg = Segmenter(cfg, SileroVAD(cfg.vad.model_path, cfg.vad.onnx_threads))
    seg.start_active(0)
    _emit("start", mode="wav", seconds=round(len(data) / 48000, 2), recording="none")
    for i in range(0, len(data), cfg.capture.block_frames):
        for ev in seg.feed(data[i:i + cfg.capture.block_frames]):
            _event_line(ev)
    for ev in seg.flush():
        _event_line(ev)
    _emit("summary", **_seg_stats(seg))
    return 0


def run_live(cfg, seconds: float) -> int:
    from audio_capture import MicCapture
    from ring_buffer import RingBuffer
    ring = RingBuffer(int(cfg.capture.ring_seconds * cfg.capture.sample_rate), cfg.capture.channels)
    cap = MicCapture(cfg.capture, ring)
    seg = Segmenter(cfg, SileroVAD(cfg.vad.model_path, cfg.vad.onnx_threads))
    seg.start_active(0)
    _emit("start", mode="live", device=cfg.capture.device, seconds=seconds,
          recording="none", note="audio is processed in RAM only; nothing is saved or transmitted")
    t_end, t_stat = time.time() + seconds, time.time() + 2.0
    speech_ms_total = 0.0
    with cap:
        while time.time() < t_end:
            got = ring.read(cfg.capture.block_frames, timeout=cfg.capture.read_timeout_s)
            if got is not None:
                block, gap = got
                for ev in seg.feed(block, gap):
                    _event_line(ev)
                    if ev.kind == "final":
                        speech_ms_total += ev.info.get("speech_ms", 0)
            if time.time() >= t_stat:
                t_stat += 2.0
                rs = ring.stats()
                _emit("health", ring_fill_pct=round(rs.fill_ratio * 100, 2),
                      ring_high_water_pct=round(rs.high_water_ratio * 100, 2),
                      dropped_frames=rs.dropped_frames, overflow_events=rs.overflow_events,
                      speech_ms_total=speech_ms_total, **cap.stats())
    for ev in seg.flush():
        _event_line(ev)
    rs = ring.stats()
    _emit("summary", dropped_frames=rs.dropped_frames, ring_high_water_pct=round(rs.high_water_ratio * 100, 2),
          **cap.stats(), **_seg_stats(seg))
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="wake_listener.py --diagnose", add_help=True)
    p.add_argument("--seconds", type=float, default=30.0)
    p.add_argument("--wav", default=None)
    p.add_argument("--config", default=None)
    args, _ = p.parse_known_args(argv)
    cfg = load_config(args.config, app_dir=DEFAULT_APP_DIR)
    try:
        return run_wav(cfg, args.wav) if args.wav else run_live(cfg, args.seconds)
    except FileNotFoundError as exc:
        print(f"DIAG: {exc}", file=sys.stderr)
        return 2
