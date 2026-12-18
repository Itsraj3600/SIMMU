"""Stateful integer-factor decimator (48 kHz -> 16 kHz).

The original code ran ``resample_poly`` on every 100 ms block independently, so the filter
restarted from zero at each block edge. This decimator keeps the FIR history and the decimation
phase between calls, so processing a stream in arbitrary chunk sizes gives (to float precision)
exactly the same output as processing it in one piece.

Group delay is (num_taps - 1) / 2 input samples = 2.5 ms at the defaults (below one VAD frame).
"""
from __future__ import annotations

import numpy as np
from scipy.signal import firwin


class StatefulDecimator:
    def __init__(self, in_rate: int = 48000, out_rate: int = 16000, num_taps: int = 241,
                 cutoff_hz: float = 7200.0, kaiser_beta: float = 5.65):
        if in_rate % out_rate != 0 or in_rate <= out_rate:
            raise ValueError("StatefulDecimator needs an integer in_rate/out_rate ratio > 1")
        if num_taps % 2 == 0:
            raise ValueError("num_taps must be odd (linear-phase FIR)")
        self.m = in_rate // out_rate
        self.num_taps = num_taps
        self.taps = firwin(num_taps, cutoff_hz, window=("kaiser", kaiser_beta), fs=in_rate).astype(np.float64)
        self.reset()

    def reset(self) -> None:
        self._hist = np.zeros(self.num_taps - 1, dtype=np.float64)
        self._pos = 0       # global index of the next input sample

    def process(self, x: np.ndarray) -> np.ndarray:
        """Filter and decimate one chunk of mono samples (any length). Returns float32."""
        x = np.asarray(x, dtype=np.float64)
        if x.size == 0:
            return np.zeros(0, dtype=np.float32)
        ext = np.concatenate((self._hist, x))
        y = np.convolve(ext, self.taps, mode="valid")      # len(y) == len(x)
        first = (-self._pos) % self.m                      # keep global indices divisible by m
        out = y[first::self.m]
        self._hist = ext[-(self.num_taps - 1):].copy()
        self._pos += x.size
        return out.astype(np.float32)
