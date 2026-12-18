"""Configuration for the Simmu audio engine (phase 1: capture + segmentation).

Every tunable lives here. Defaults are the initial values requested for phase 1.
Override them with a JSON file (see README) -- never by editing the modules.

Config file lookup order:
  1. explicit ``path`` argument
  2. environment variable ``SIMMU_AUDIO_CONFIG``
  3. ``simmu_audio.json`` next to this file (optional)
"""
from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass, field, fields, is_dataclass
from pathlib import Path
from typing import Any, Optional

# Silero VAD (16 kHz model) consumes fixed 512-sample windows = 32 ms.
FRAME_MS = 32
VAD_FRAME_16K = 512
DEFAULT_APP_DIR = Path(r"C:\Users\Kirat\AppData\Local\KIRXT\Simmu")


def ms_to_frames(ms: float) -> int:
    """Convert milliseconds to whole 32 ms VAD frames (rounded up, 0 stays 0)."""
    if ms <= 0:
        return 0
    return max(1, int(math.ceil(ms / FRAME_MS)))


@dataclass
class CaptureConfig:
    device: int = 12                # same device index as the original wake_listener.py
    sample_rate: int = 48000        # must stay 48000: the unchanged ASR code resamples 1:3
    channels: int = 2               # must stay 2: the unchanged code reshapes (-1, 2)
    block_frames: int = 4800        # 100 ms blocks, same as the original (wake path unchanged)
    ring_seconds: float = 30.0      # ring-buffer capacity (RAM only, never written to disk)
    read_timeout_s: float = 0.5     # main loop wake-up interval when no audio arrives


@dataclass
class VadConfig:
    model_path: str = ""            # "" -> <app_dir>/models/silero_vad.onnx
    start_threshold: float = 0.5    # probability needed to START speech
    stop_threshold: float = 0.35    # probability below which speech is considered stopped
    onnx_threads: int = 1           # keep at 1 so VAD never competes with the ASR models
    input_gain: bool = True         # slow, capped (<=4x) level lift on the VAD INPUT only (quiet mics)
    input_gain_target_peak: float = 0.25   # recent-peak level (fraction of full scale) the lift aims for
    input_gain_decay_s: float = 3.0        # how slowly the tracked peak falls (seconds)


@dataclass
class SegmenterConfig:
    preroll_ms: int = 300           # audio kept before detected speech onset
    min_speech_ms: int = 300        # shorter bursts are discarded as noise
    soft_endpoint_ms: int = 600     # silence that starts a speculative decode
    hard_endpoint_ms: int = 1300    # silence that finalizes the utterance
    post_roll_ms: int = 200         # trailing audio kept after the last speech frame
    max_utterance_ms: int = 20000   # split at an internal pause beyond this length
    min_split_gap_ms: int = 160     # shortest pause considered a clean split point
    speculative_decode: bool = True # start decoding at the soft endpoint
    post_wake_holdoff_ms: int = 600 # audio discarded right after WAKE (wake phrase tail)


@dataclass
class GainConfig:
    mode: str = "capped"            # "capped" (phase 1) or "legacy" (exact original 12x behaviour)
    max_gain: float = 4.0           # hard ceiling requested for phase 1
    target_rms: float = 3000.0      # voiced-speech RMS (int16 units) the gain aims for
    peak_ceiling: float = 0.98      # never amplify past this fraction of full scale


@dataclass
class EngineConfig:
    capture: CaptureConfig = field(default_factory=CaptureConfig)
    vad: VadConfig = field(default_factory=VadConfig)
    segmenter: SegmenterConfig = field(default_factory=SegmenterConfig)
    gain: GainConfig = field(default_factory=GainConfig)

    def validate(self) -> "EngineConfig":
        c, v, s, g = self.capture, self.vad, self.segmenter, self.gain
        if c.sample_rate != 48000:
            raise ValueError("capture.sample_rate must be 48000: the existing ASR code (unchanged in "
                             "phase 1) resamples with a fixed 1:3 ratio.")
        if c.channels != 2:
            raise ValueError("capture.channels must be 2: the existing code reshapes audio to (-1, 2).")
        if c.block_frames < 480:
            raise ValueError("capture.block_frames must be >= 480 (10 ms).")
        if c.ring_seconds < 5:
            raise ValueError("capture.ring_seconds must be >= 5.")
        if c.read_timeout_s <= 0:
            raise ValueError("capture.read_timeout_s must be > 0.")
        if not (0.0 < v.stop_threshold <= v.start_threshold < 1.0):
            raise ValueError("vad thresholds must satisfy 0 < stop_threshold <= start_threshold < 1.")
        if not (0.0 < v.input_gain_target_peak <= 1.0) or v.input_gain_decay_s <= 0:
            raise ValueError("vad.input_gain_target_peak must be within (0, 1] and input_gain_decay_s > 0.")
        if v.onnx_threads < 1:
            raise ValueError("vad.onnx_threads must be >= 1.")
        if s.preroll_ms < 0 or s.post_roll_ms < 0 or s.post_wake_holdoff_ms < 0:
            raise ValueError("preroll_ms, post_roll_ms and post_wake_holdoff_ms must be >= 0.")
        if s.min_speech_ms <= 0:
            raise ValueError("segmenter.min_speech_ms must be > 0.")
        if s.soft_endpoint_ms <= 0:
            raise ValueError("segmenter.soft_endpoint_ms must be > 0.")
        if ms_to_frames(s.hard_endpoint_ms) <= ms_to_frames(s.soft_endpoint_ms):
            raise ValueError("segmenter.hard_endpoint_ms must be longer than soft_endpoint_ms "
                             f"(frame size is {FRAME_MS} ms).")
        if s.max_utterance_ms < 2000 or s.max_utterance_ms <= s.hard_endpoint_ms:
            raise ValueError("segmenter.max_utterance_ms must be >= 2000 and > hard_endpoint_ms.")
        if s.min_split_gap_ms <= 0:
            raise ValueError("segmenter.min_split_gap_ms must be > 0.")
        if g.mode not in ("capped", "legacy"):
            raise ValueError('gain.mode must be "capped" or "legacy".')
        if not (1.0 <= g.max_gain <= 4.0):
            raise ValueError("gain.max_gain must be within 1.0..4.0 (phase 1 requirement: no more than 4x).")
        if g.target_rms <= 0 or not (0.0 < g.peak_ceiling <= 1.0):
            raise ValueError("gain.target_rms must be > 0 and gain.peak_ceiling within (0, 1].")
        return self

    def to_dict(self) -> dict:
        def conv(obj: Any):
            if is_dataclass(obj):
                return {f.name: conv(getattr(obj, f.name)) for f in fields(obj)}
            return obj
        return conv(self)


def _apply(cfg: EngineConfig, data: dict) -> None:
    if not isinstance(data, dict):
        raise ValueError("config file must contain a JSON object")
    sections = {f.name for f in fields(cfg)}
    for name, values in data.items():
        if name not in sections:
            raise ValueError(f"unknown config section '{name}' (valid: {sorted(sections)})")
        section = getattr(cfg, name)
        if not isinstance(values, dict):
            raise ValueError(f"config section '{name}' must be an object")
        valid = {f.name: f for f in fields(section)}
        for key, value in values.items():
            if key not in valid:
                raise ValueError(f"unknown key '{name}.{key}' (valid: {sorted(valid)})")
            current = getattr(section, key)
            if isinstance(current, bool):
                if not isinstance(value, bool):
                    raise ValueError(f"'{name}.{key}' must be true/false")
            elif isinstance(current, int):
                if isinstance(value, bool) or not isinstance(value, (int, float)) or int(value) != value:
                    raise ValueError(f"'{name}.{key}' must be an integer")
                value = int(value)
            elif isinstance(current, float):
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    raise ValueError(f"'{name}.{key}' must be a number")
                value = float(value)
            elif isinstance(current, str):
                if not isinstance(value, str):
                    raise ValueError(f"'{name}.{key}' must be a string")
            setattr(section, key, value)


def load_config(path: Optional[str] = None, app_dir: Optional[Path] = None) -> EngineConfig:
    """Build a validated EngineConfig (defaults + optional JSON overrides)."""
    cfg = EngineConfig()
    source = path or os.environ.get("SIMMU_AUDIO_CONFIG")
    if not source:
        candidate = Path(__file__).with_name("simmu_audio.json")
        if candidate.exists():
            source = str(candidate)
    if source:
        _apply(cfg, json.loads(Path(source).read_text(encoding="utf-8")))
    if not cfg.vad.model_path:
        base = Path(app_dir) if app_dir else DEFAULT_APP_DIR
        cfg.vad.model_path = str(base / "models" / "silero_vad.onnx")
    return cfg.validate()
