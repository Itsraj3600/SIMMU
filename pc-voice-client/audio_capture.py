"""Microphone capture: PortAudio callback -> ring buffer. Nothing else.

The callback does exactly one thing: copy the incoming block into the ring buffer. It never runs
inference, never touches the network and never writes audio anywhere. All processing happens on
other threads that read from the ring buffer.

``sounddevice`` is imported lazily inside ``start()`` so this module (and its tests) can be
imported on machines without PortAudio.
"""
from __future__ import annotations

import time
from typing import Any, Optional

import numpy as np

from config import CaptureConfig
from ring_buffer import RingBuffer


class MicCapture:
    def __init__(self, cfg: CaptureConfig, ring: RingBuffer, sd_module: Optional[Any] = None):
        self._cfg = cfg
        self._ring = ring
        self._sd = sd_module
        self._stream = None
        self.callbacks = 0
        self.input_overflows = 0       # PortAudio reported it dropped input before we got it
        self.other_status = 0
        self.max_callback_us = 0.0
        self.total_callback_us = 0.0

    # ---- the real-time callback (keep it tiny) ----
    def _callback(self, indata, frames, time_info, status) -> None:
        t0 = time.perf_counter()
        if status:
            if getattr(status, "input_overflow", False):
                self.input_overflows += 1
            else:
                self.other_status += 1
        self._ring.write(np.frombuffer(indata, dtype=np.int16).reshape(-1, self._cfg.channels))
        self.callbacks += 1
        dt = (time.perf_counter() - t0) * 1e6
        self.total_callback_us += dt
        if dt > self.max_callback_us:
            self.max_callback_us = dt

    def start(self) -> None:
        if self._sd is None:
            import sounddevice as sd
            self._sd = sd
        self._stream = self._sd.RawInputStream(
            samplerate=self._cfg.sample_rate, blocksize=self._cfg.block_frames,
            device=self._cfg.device, dtype="int16", channels=self._cfg.channels,
            callback=self._callback)
        self._stream.start()

    def stop(self) -> None:
        stream, self._stream = self._stream, None
        if stream is not None:
            try:
                stream.stop()
            finally:
                stream.close()
        self._ring.close()

    def __enter__(self) -> "MicCapture":
        self.start()
        return self

    def __exit__(self, *exc) -> None:
        self.stop()

    def stats(self) -> dict:
        n = max(1, self.callbacks)
        return {"callbacks": self.callbacks, "portaudio_input_overflows": self.input_overflows,
                "other_status_flags": self.other_status,
                "callback_us_avg": round(self.total_callback_us / n, 1),
                "callback_us_max": round(self.max_callback_us, 1)}
