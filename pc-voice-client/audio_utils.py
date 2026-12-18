"""Small, dependency-free audio helpers (gain control and channel mixing)."""
from __future__ import annotations

import numpy as np


def mix_to_mono(stereo: np.ndarray) -> np.ndarray:
    """Average channels exactly like the original code (int16 stereo -> float32 mono, int16 units)."""
    return np.mean(stereo.astype(np.float32), axis=1)


def capped_gain_factor(voiced_rms: float, peak: float, max_gain: float = 4.0,
                       target_rms: float = 3000.0, peak_ceiling: float = 0.98) -> float:
    """Gain in [1.0, max_gain]; never attenuates, never pushes the peak past ``peak_ceiling``."""
    if voiced_rms <= 0.0:
        return 1.0
    gain = min(float(max_gain), max(1.0, target_rms / voiced_rms))
    if peak > 0.0:
        gain = min(gain, peak_ceiling * 32767.0 / peak)
    return max(1.0, gain)


def apply_gain_int16(clip: np.ndarray, gain: float) -> np.ndarray:
    if gain == 1.0:
        return clip
    return np.clip(np.rint(clip.astype(np.float32) * gain), -32768, 32767).astype(np.int16)


# ---- Gain conditioning used by the (otherwise unchanged) language-detection / ASR functions ----
# "legacy" reproduces the original expressions exactly (up to 12x gain).
# "capped" applies no extra gain: the segmenter has already applied the capped (<=4x) gain.

def condition_peak(mono: np.ndarray, mode: str) -> np.ndarray:
    """Replacement for the peak-based 12x block in detect_language() / transcribe_mixed()."""
    if mode == "legacy":
        peak = float(np.max(np.abs(mono))) if mono.size else 0.0
        if peak > 0:
            mono = np.clip(mono * min(12.0, 12000.0 / max(peak, 1.0)) / 32768.0, -1.0, 1.0)
        return mono
    return np.clip(mono / 32768.0, -1.0, 1.0).astype(np.float32)


def condition_rms(mono: np.ndarray, rms: float, mode: str) -> np.ndarray:
    """Replacement for the rms-based 12x gain lines in transcribe()."""
    if mode == "legacy":
        gain = min(12.0, 3000.0 / rms)
        return np.clip(mono * gain / 32768.0, -1.0, 1.0).astype(np.float32)
    return np.clip(mono / 32768.0, -1.0, 1.0).astype(np.float32)
