"""Thread-safe ring buffer for raw microphone frames.

* The PortAudio callback thread calls ``write`` (a memcpy under a short lock, no inference).
* The consumer thread calls ``read`` for fixed-size blocks.
* Capacity is fixed RAM (default 30 s). Nothing is ever written to disk or sent anywhere.
* If the consumer ever stalls long enough for the buffer to fill, the OLDEST unread frames are
  dropped (so the newest audio survives), the loss is counted, and the next ``read`` reports the
  size of the discontinuity so the segmenter can reset instead of splicing audio together.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Optional, Tuple

import numpy as np


@dataclass
class RingStats:
    capacity_frames: int
    fill_frames: int
    high_water_frames: int
    frames_written: int
    frames_read: int
    dropped_frames: int
    overflow_events: int

    @property
    def fill_ratio(self) -> float:
        return self.fill_frames / self.capacity_frames if self.capacity_frames else 0.0

    @property
    def high_water_ratio(self) -> float:
        return self.high_water_frames / self.capacity_frames if self.capacity_frames else 0.0


class RingBuffer:
    def __init__(self, capacity_frames: int, channels: int = 2, dtype=np.int16):
        if capacity_frames <= 0:
            raise ValueError("capacity_frames must be > 0")
        self._cap = int(capacity_frames)
        self._channels = int(channels)
        self._buf = np.zeros((self._cap, self._channels), dtype=dtype)
        self._head = 0          # absolute frames ever written
        self._tail = 0          # absolute frames consumed or dropped
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._closed = False
        self._pending_gap = 0   # frames dropped since the last successful read
        self._frames_read = 0
        self._dropped = 0
        self._overflow_events = 0
        self._high_water = 0

    # ----------------------------------------------------------------- producer side
    def write(self, data: np.ndarray) -> int:
        """Append frames shaped (n, channels). Returns the number of frames lost to overflow."""
        n = int(data.shape[0])
        if n == 0:
            return 0
        lost = 0
        with self._cond:
            cap = self._cap
            src = data
            start_abs = self._head
            if n > cap:                     # block bigger than the whole ring: keep the newest part
                src = data[n - cap:]
                start_abs = self._head + (n - cap)
            pos = start_abs % cap
            first = min(len(src), cap - pos)
            self._buf[pos:pos + first] = src[:first]
            if first < len(src):
                self._buf[:len(src) - first] = src[first:]
            self._head += n
            unread = self._head - self._tail
            if unread > cap:
                lost = unread - cap
                self._tail += lost
                self._dropped += lost
                self._pending_gap += lost
                self._overflow_events += 1
                unread = cap
            if unread > self._high_water:
                self._high_water = unread
            self._cond.notify()
        return lost

    def close(self) -> None:
        with self._cond:
            self._closed = True
            self._cond.notify_all()

    # ----------------------------------------------------------------- consumer side
    def read(self, n_frames: int, timeout: Optional[float] = None) -> Optional[Tuple[np.ndarray, int]]:
        """Return ``(block, gap_frames)`` with exactly ``n_frames`` frames, or None on timeout/close.

        ``gap_frames`` > 0 means audio was lost immediately BEFORE this block.
        """
        if n_frames <= 0 or n_frames > self._cap:
            raise ValueError("n_frames must be within 1..capacity")
        with self._cond:
            ok = self._cond.wait_for(lambda: (self._head - self._tail) >= n_frames or self._closed,
                                     timeout=timeout)
            if not ok or (self._head - self._tail) < n_frames:
                return None
            pos = self._tail % self._cap
            first = min(n_frames, self._cap - pos)
            if first == n_frames:
                block = self._buf[pos:pos + n_frames].copy()
            else:
                block = np.concatenate((self._buf[pos:pos + first], self._buf[:n_frames - first]), axis=0)
            self._tail += n_frames
            self._frames_read += n_frames
            gap, self._pending_gap = self._pending_gap, 0
            return block, gap

    def clear(self) -> int:
        """Discard all unread frames (used only when entering a new capture state). Returns count."""
        with self._cond:
            n = self._head - self._tail
            self._tail = self._head
            self._pending_gap = 0
            return n

    # ----------------------------------------------------------------- introspection
    def stats(self) -> RingStats:
        with self._lock:
            return RingStats(self._cap, self._head - self._tail, self._high_water, self._head,
                             self._frames_read, self._dropped, self._overflow_events)

    def reset_high_water(self) -> None:
        with self._lock:
            self._high_water = self._head - self._tail
