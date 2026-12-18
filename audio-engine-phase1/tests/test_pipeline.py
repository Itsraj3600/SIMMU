import io
import threading
import time

import numpy as np

from conftest import RATE, kinds, make_cfg, seg16, silence16, to48
from pipeline import ActiveEngine, AsrWorker, DecodeJob, StdoutGate
from ring_buffer import RingBuffer
from segmenter import Segmenter
from silero_vad import SileroVAD


def compose(*p):
    return np.concatenate(p).astype(np.float32)


def wait_for(cond, timeout=5.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if cond():
            return True
        time.sleep(0.01)
    return False


# ------------------------------------------------------------------ StdoutGate
def test_gate_passthrough_and_capture_and_lifecycle_lines():
    real = io.StringIO()
    gate = StdoutGate(real)
    print("WAKE", file=gate, flush=True)
    gate.begin_capture()
    print("MODEL_LOADING:indic-pa", file=gate, flush=True)          # lifecycle: straight through
    print("DETECTING_LANGUAGE:offline", file=gate, flush=True)      # utterance line: held
    print("SPEECH:abc", file=gate, end="")                          # partial line without newline
    assert real.getvalue() == "WAKE\nMODEL_LOADING:indic-pa\n"
    lines = gate.end_capture()
    assert lines == ["DETECTING_LANGUAGE:offline", "SPEECH:abc"]
    gate.emit(lines)
    assert real.getvalue().endswith("DETECTING_LANGUAGE:offline\nSPEECH:abc\n")


def test_gate_capture_is_per_thread():
    real = io.StringIO()
    gate = StdoutGate(real)
    gate.begin_capture()
    t = threading.Thread(target=lambda: print("OTHER-THREAD", file=gate, flush=True))
    t.start(); t.join()
    print("MINE", file=gate, flush=True)
    assert real.getvalue() == "OTHER-THREAD\n" and gate.end_capture() == ["MINE"]


# ------------------------------------------------------------------ AsrWorker / DecodeJob
def make_worker(delay=0.0):
    real = io.StringIO()
    gate = StdoutGate(real)
    seen = []

    def process(clip):
        seen.append(len(clip))
        if delay:
            time.sleep(delay)
        print("DETECTING_LANGUAGE:offline", file=gate, flush=True)
        print(f"SPEECH:{len(clip)}", file=gate, flush=True)

    return AsrWorker(process, gate), real, seen


def clip(n):
    return np.zeros((n, 2), dtype=np.int16)


def test_cancelled_speculative_job_prints_nothing_committed_prints_once_in_order():
    # Mirrors the real event order: utterance 1 is committed at its hard endpoint BEFORE utterance 2 exists.
    w, real, seen = make_worker(delay=0.15)
    a, b = DecodeJob(1, 1, clip(1), False), DecodeJob(1, 2, clip(2), False)
    w.submit(a)
    w.submit(b)
    w.cancel(a)                                  # speech resumed -> first speculation obsolete
    assert wait_for(lambda: w.stats["completed"] >= 1)       # b decoded while still pending...
    assert "SPEECH:2" not in real.getvalue()                 # ...and its lines are held back
    w.commit(b)                                              # hard endpoint reached after decode finished
    assert wait_for(lambda: "SPEECH:2" in real.getvalue())
    c = DecodeJob(2, None, clip(3), True)                    # next utterance, no speculation: prints live
    w.submit(c)
    assert wait_for(lambda: "SPEECH:3" in real.getvalue())
    out = real.getvalue().splitlines()
    assert out == ["DETECTING_LANGUAGE:offline", "SPEECH:2", "DETECTING_LANGUAGE:offline", "SPEECH:3"]
    assert 1 not in seen                                     # the cancelled job was never even decoded
    w.stop()


def test_commit_before_decode_finishes_releases_on_completion():
    w, real, _ = make_worker(delay=0.3)
    j = DecodeJob(1, 1, clip(5), False)
    w.submit(j)
    time.sleep(0.05)
    w.commit(j)                                  # committed mid-decode
    assert real.getvalue() == ""
    assert wait_for(lambda: real.getvalue().count("SPEECH:5") == 1)
    w.stop()


def test_worker_survives_exceptions():
    real = io.StringIO()
    gate = StdoutGate(real)
    calls = []

    def process(c):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("boom")
        print("SPEECH:ok", file=gate, flush=True)

    w = AsrWorker(process, gate)
    w.submit(DecodeJob(1, None, clip(1), True))
    w.submit(DecodeJob(2, None, clip(1), True))
    assert wait_for(lambda: "SPEECH:ok" in real.getvalue())
    assert w.stats["errors"] == 1
    w.stop()


# ------------------------------------------------------------------ engine end-to-end
def build_engine(process, cfg=None):
    cfg = cfg or make_cfg()
    real = io.StringIO()
    gate = StdoutGate(real)
    worker = AsrWorker(lambda clip_: process(clip_, gate), gate)
    engine = ActiveEngine(cfg, Segmenter(cfg, SileroVAD(cfg.vad.model_path)), worker)
    engine.start_active(0)
    return engine, worker, real


def test_engine_with_resume_prints_exactly_one_result_per_utterance(jfk):
    def process(c, gate):
        print("DETECTING_LANGUAGE:offline", file=gate, flush=True)
        print(f"SPEECH:{c.shape[0]}", file=gate, flush=True)
    engine, worker, real = build_engine(process)
    audio = to48(compose(silence16(0.3), jfk, silence16(2.5)))     # JFK has two >600 ms pauses
    for i in range(0, len(audio), 4800):
        engine.feed(audio[i:i + 4800])
    engine.flush()
    assert wait_for(lambda: "SPEECH:" in real.getvalue())
    time.sleep(0.3)
    lines = real.getvalue().splitlines()
    assert lines.count("DETECTING_LANGUAGE:offline") == 1 and sum(l.startswith("SPEECH:") for l in lines) == 1
    assert worker.stats["cancelled"] + worker.stats["skipped_cancelled"] >= 2   # speculations were discarded
    worker.stop()


def test_no_audio_loss_while_recognition_is_busy(jfk):
    """The audio loop keeps draining the ring while a (slow) decode runs on the worker thread."""
    cfg = make_cfg()
    decode_started, decode_finished = threading.Event(), threading.Event()
    results = []

    def process(c, gate):
        decode_started.set()
        time.sleep(1.5)                                             # slow ASR
        results.append(c.shape[0] / RATE)
        if len(results) == 1:
            decode_finished.set()

    engine, worker, real = build_engine(process, cfg)
    ring = RingBuffer(int(cfg.capture.ring_seconds * RATE), 2)
    utt = compose(silence16(0.3), seg16(jfk, 0.3, 2.25), silence16(2.2), seg16(jfk, 5.4, 7.65), silence16(2.5))
    audio = to48(utt)
    consumed_before_first_decode_done = []

    def producer():
        for i in range(0, len(audio), 4800):
            ring.write(audio[i:i + 4800])
            time.sleep(0.002)                                       # ~50x faster than real time

    th = threading.Thread(target=producer); th.start()
    frames_read = 0
    deadline = time.time() + 20
    while frames_read < len(audio) // 4800 * 4800 and time.time() < deadline:
        r = ring.read(4800, timeout=0.5)
        if r is None:
            continue
        blk, gap = r
        assert gap == 0
        engine.feed(blk, gap)
        frames_read += len(blk)
        if not decode_finished.is_set():
            consumed_before_first_decode_done.append(frames_read)
    th.join()
    engine.flush()
    assert ring.stats().dropped_frames == 0 and ring.stats().overflow_events == 0
    assert decode_started.is_set()
    # the whole recording was read while the first slow decode was still running
    assert consumed_before_first_decode_done and consumed_before_first_decode_done[-1] >= len(audio) // 4800 * 4800
    assert wait_for(lambda: len(results) == 2, timeout=10)         # both utterances were decoded, in order
    assert results[0] < results[1] + 3 and worker.stats["errors"] == 0
    worker.stop()


def test_consumer_stall_overflow_then_recovery(jfk):
    """Consumer stops draining -> ring overflows (oldest dropped, counted) -> segmenter resets -> next speech OK."""
    cfg = make_cfg()
    ring = RingBuffer(RATE * 2, 2)                                  # deliberately tiny: 2 s
    seg = Segmenter(cfg, SileroVAD(cfg.vad.model_path))
    seg.start_active(0)
    stall = to48(compose(silence16(0.3), seg16(jfk, 0.3, 2.25), silence16(1.0), seg16(jfk, 5.4, 7.65)))
    for i in range(0, len(stall), 4800):
        ring.write(stall[i:i + 4800])                               # nobody reads: ~5.2 s into a 2 s ring
    assert ring.stats().dropped_frames > 0
    events = []
    while True:                                                     # consumer wakes up and drains
        r = ring.read(4800, timeout=0.05)
        if r is None:
            break
        events += seg.feed(r[0], r[1])
    after = to48(compose(silence16(2.0), seg16(jfk, 5.4, 7.65), silence16(2.5)))
    for i in range(0, len(after), 4800):
        ring.write(after[i:i + 4800])
        while True:                                                 # normal operation again: drain as we go
            r = ring.read(4800, timeout=0.01)
            if r is None:
                break
            events += seg.feed(r[0], r[1])
    events += seg.flush()
    assert kinds(events, "gap"), "segmenter must be told about the discontinuity"
    finals = kinds(events, "final")
    assert finals and finals[-1].info["speech_ms"] >= 1800         # recovered: later speech is clean
