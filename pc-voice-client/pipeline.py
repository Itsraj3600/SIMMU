"""Glue between the segmenter and the (unchanged) language-detection / ASR code.

* ``AsrWorker``  - one background thread that runs the existing per-clip function, so the audio
                   loop never blocks on inference (this is what prevents audio loss).
* ``DecodeJob``  - one speculative or committed decode. Speculative jobs are cancelled if speech
                   resumes; their output is only released once the utterance is committed.
* ``StdoutGate`` - lets the unchanged ASR code keep calling ``print(...)`` while per-utterance
                   lines (DETECTING_LANGUAGE, TRANSCRIBING, LANGUAGE:, SPEECH: ...) are held back
                   for speculative jobs and released, in order, on commit. Model lifecycle lines
                   (MODEL_LOADING:/MODEL_READY:/LANGUAGE_MODEL_*) always pass straight through.
* ``ActiveEngine`` - feeds audio to the segmenter and turns its events into jobs.
"""
from __future__ import annotations

import os
import queue
import sys
import threading
import traceback
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np

from config import EngineConfig
from segmenter import Segmenter, SegEvent

PASSTHROUGH_PREFIXES = ("LANGUAGE_MODEL_", "MODEL_")


class StdoutGate:
    """Drop-in for sys.stdout: thread-aware line capture, everything else goes straight through."""

    def __init__(self, real):
        self._real = real
        self._tls = threading.local()
        self._lock = threading.RLock()

    def begin_capture(self) -> None:
        self._tls.lines = []
        self._tls.partial = ""

    def end_capture(self) -> List[str]:
        lines = getattr(self._tls, "lines", None) or []
        partial = getattr(self._tls, "partial", "")
        if partial:
            lines.append(partial)
        self._tls.lines = None
        self._tls.partial = ""
        return lines

    def _detach_closed_stream(self) -> None:
        try:
            self._real.close()
        except Exception:
            pass
        self._real = open(os.devnull, "w", encoding="utf-8", errors="replace")

    def _safe_write(self, value: str) -> int:
        try:
            return self._real.write(value)
        except (BrokenPipeError, OSError, ValueError):
            self._detach_closed_stream()
            return self._real.write(value)

    def _safe_flush(self) -> None:
        try:
            self._real.flush()
        except (BrokenPipeError, OSError, ValueError):
            self._detach_closed_stream()

    def emit(self, lines: List[str]) -> None:
        with self._lock:
            for line in lines:
                self._safe_write(line + "\n")
            self._safe_flush()

    # -- file-like interface used by print()
    def write(self, s: str) -> int:
        cap = getattr(self._tls, "lines", None)
        if cap is None:
            with self._lock:
                return self._safe_write(s)
        buf = self._tls.partial + s
        *complete, self._tls.partial = buf.split("\n")
        for line in complete:
            line = line.rstrip("\r")
            if line.startswith(PASSTHROUGH_PREFIXES):
                self.emit([line])
            else:
                cap.append(line)
        return len(s)

    def flush(self) -> None:
        if getattr(self._tls, "lines", None) is None:
            with self._lock:
                self._safe_flush()

    def __getattr__(self, name):          # encoding, isatty, fileno, reconfigure, ...
        return getattr(self._real, name)


class DecodeJob:
    def __init__(self, utt_id: int, rev: Optional[int], clip: np.ndarray, committed: bool):
        self.utt_id = utt_id
        self.rev = rev
        self.clip = clip
        self.lock = threading.Lock()
        self.status = "committed" if committed else "pending"     # pending|committed|cancelled
        self.done = False
        self.lines: List[str] = []
        self.captured = False


class AsrWorker:
    def __init__(self, process_fn: Callable[[np.ndarray], None], gate: Optional[StdoutGate] = None):
        self._process = process_fn
        self._gate = gate
        self._queue: "queue.Queue[Optional[DecodeJob]]" = queue.Queue()
        self._busy = False
        self.stats = {"submitted": 0, "completed": 0, "skipped_cancelled": 0, "cancelled": 0,
                      "committed": 0, "errors": 0, "max_backlog": 0, "decode_s_total": 0.0}
        self._thread = threading.Thread(target=self._run, name="simmu-asr", daemon=True)
        self._thread.start()

    def submit(self, job: DecodeJob) -> None:
        self.stats["submitted"] += 1
        self._queue.put(job)
        self.stats["max_backlog"] = max(self.stats["max_backlog"], self.backlog())

    def backlog(self) -> int:
        return self._queue.qsize() + (1 if self._busy else 0)

    def commit(self, job: DecodeJob) -> bool:
        with job.lock:
            if job.status == "cancelled":
                return False
            job.status = "committed"
            self.stats["committed"] += 1
            if job.done and job.captured:
                self._release(job)
            return True

    def cancel(self, job: DecodeJob) -> None:
        with job.lock:
            if job.status != "committed":
                job.status = "cancelled"
                job.lines = []
                self.stats["cancelled"] += 1

    def _release(self, job: DecodeJob) -> None:
        lines, job.lines = job.lines, []
        if lines:
            if self._gate is not None:
                self._gate.emit(lines)
            else:
                for line in lines:
                    print(line, flush=True)

    def _run(self) -> None:
        import time
        while True:
            job = self._queue.get()
            if job is None:
                return
            with job.lock:
                if job.status == "cancelled":
                    self.stats["skipped_cancelled"] += 1
                    continue
                capture = job.status == "pending" and self._gate is not None
                job.captured = capture
            self._busy = True
            t0 = time.perf_counter()
            if capture:
                self._gate.begin_capture()
            try:
                self._process(job.clip)
            except Exception:                                   # never kill the worker thread
                self.stats["errors"] += 1
                traceback.print_exc(file=sys.__stderr__)
            finally:
                lines = self._gate.end_capture() if capture else []
                self.stats["decode_s_total"] += time.perf_counter() - t0
                self._busy = False
            with job.lock:
                job.done = True
                job.lines = lines
                self.stats["completed"] += 1
                if capture and job.status == "committed":
                    self._release(job)

    def stop(self, timeout: float = 5.0) -> None:
        self._queue.put(None)
        self._thread.join(timeout)


class ActiveEngine:
    """Segmenter + worker. ``feed`` is called from the audio-loop thread only."""

    def __init__(self, cfg: EngineConfig, segmenter: Segmenter, worker: AsrWorker,
                 on_event: Optional[Callable[[SegEvent], None]] = None):
        self.cfg = cfg
        self.segmenter = segmenter
        self.worker = worker
        self._on_event = on_event
        self._jobs: Dict[Tuple[int, int], DecodeJob] = {}

    def start_active(self, holdoff_ms: Optional[int] = None) -> None:
        self._jobs.clear()
        self.segmenter.start_active(holdoff_ms)

    def feed(self, samples: np.ndarray, gap_frames: int = 0) -> List[SegEvent]:
        events = self.segmenter.feed(samples, gap_frames)
        for ev in events:
            self._dispatch(ev)
        return events

    def flush(self) -> List[SegEvent]:
        events = self.segmenter.flush()
        for ev in events:
            self._dispatch(ev)
        return events

    def _dispatch(self, ev: SegEvent) -> None:
        if ev.kind == "speculate":
            job = DecodeJob(ev.utt_id, ev.rev, ev.clip, committed=False)
            self._jobs[(ev.utt_id, ev.rev)] = job
            self.worker.submit(job)
        elif ev.kind == "cancel":
            job = self._jobs.pop((ev.utt_id, ev.rev), None)
            if job is not None:
                self.worker.cancel(job)
        elif ev.kind == "final":
            spec = ev.info.get("spec_rev")
            job = self._jobs.pop((ev.utt_id, spec), None) if spec is not None else None
            for key in [k for k in self._jobs if k[0] == ev.utt_id]:   # stale speculation, if any
                self.worker.cancel(self._jobs.pop(key))
            if job is not None:
                self.worker.commit(job)
            else:
                self.worker.submit(DecodeJob(ev.utt_id, None, ev.clip, committed=True))
        if self._on_event is not None:
            self._on_event(ev)
