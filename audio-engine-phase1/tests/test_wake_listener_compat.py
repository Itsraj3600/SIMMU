"""Compatibility checks between the new wake_listener.py and the ORIGINAL in ../original/.

Heavy third-party engines (vosk) are replaced by stubs; nothing here needs a microphone or the ASR models.
"""
import ast
import io
import json
import sys
import textwrap
import time
import types
from pathlib import Path

import numpy as np
import pytest
from scipy.signal import resample_poly

from conftest import ROOT, SRC, make_cfg, seg16, silence16, to48

ORIG_PATH = ROOT / "original" / "wake_listener.py"
NEW_PATH = SRC / "wake_listener.py"


@pytest.fixture(scope="module")
def wl():
    stub = types.ModuleType("vosk")
    stub.Model = lambda *a, **k: object()
    stub.KaldiRecognizer = lambda *a, **k: object()
    sys.modules["vosk"] = stub
    sys.modules.pop("wake_listener", None)
    import wake_listener
    return wake_listener


def tree(path):
    text = path.read_text(encoding="utf-8")
    return text, ast.parse(text)


def func_source(text, mod, name):
    for n in mod.body:
        if isinstance(n, ast.FunctionDef) and n.name == name:
            return n, ast.get_source_segment(text, n)
    raise KeyError(name)


def assign_dump(mod, name):
    for n in mod.body:
        if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in n.targets):
            return ast.dump(n)
    raise KeyError(name)


# --------------------------------------------------------------- source-level parity with the original
def test_wake_and_untouched_functions_are_ast_identical_to_original():
    ot, om = tree(ORIG_PATH)
    nt, nm = tree(NEW_PATH)
    for name in ("make_wake_rec", "is_wake", "get_indic", "transcribe_code_switched"):
        assert ast.dump(func_source(ot, om, name)[0]) == ast.dump(func_source(nt, nm, name)[0]), name
    for const in ("WAKE_PHRASES", "APP_DIR", "INDIC_DIR", "VOSK_DIR", "BLOCK"):
        assert assign_dump(om, const) == assign_dump(nm, const), const


def test_edited_functions_differ_only_by_the_documented_gain_lines():
    ot, om = tree(ORIG_PATH)
    nt, nm = tree(NEW_PATH)
    peak_old = ("    peak = float(np.max(np.abs(mono))) if mono.size else 0.0\n    if peak > 0:\n"
                "        mono = np.clip(mono * min(12.0, 12000.0 / max(peak, 1.0)) / 32768.0, -1.0, 1.0)")
    peak_new = "    mono = condition_peak(mono, GAIN_MODE)"
    rms_old = ("    gain = min(12.0, 3000.0 / rms)\n"
               "    normalized = np.clip(mono * gain / 32768.0, -1.0, 1.0).astype(np.float32)")
    rms_new = "    normalized = condition_rms(mono, rms, GAIN_MODE)"
    for name, old, new in (("detect_language", peak_old, peak_new), ("transcribe_mixed", peak_old, peak_new),
                           ("transcribe", rms_old, rms_new)):
        src = func_source(ot, om, name)[1].replace("\r\n", "\n")
        assert src.count(old) == 1, name
        expected = ast.parse(src.replace(old, new)).body[0]
        assert ast.dump(expected) == ast.dump(func_source(nt, nm, name)[0]), name


def test_process_clip_body_is_the_original_active_branch_moved_verbatim():
    lines = ORIG_PATH.read_text(encoding="utf-8").replace("\r\n", "\n").split("\n")
    start = next(i for i, l in enumerate(lines) if l.strip().startswith("if len(clip) < int(0.35"))
    end = next(i for i, l in enumerate(lines) if "ASR_ERROR:" in l)
    branch = textwrap.dedent("\n".join(lines[start:end + 1])).replace("    continue", "    return", 1)
    expected = ast.parse("def process_clip(clip):\n" + textwrap.indent(branch, "    ")).body[0]
    nt, nm = tree(NEW_PATH)
    got = func_source(nt, nm, "process_clip")[0]
    body = got.body[1:] if isinstance(got.body[0], ast.Expr) and isinstance(getattr(got.body[0], "value", None), ast.Constant) else got.body
    assert [ast.dump(n) for n in body] == [ast.dump(n) for n in expected.body]


def test_protocol_strings_unchanged():
    orig = ORIG_PATH.read_text(encoding="utf-8")
    new = NEW_PATH.read_text(encoding="utf-8")
    for s in ('"SIMMU_LOCAL_WAKE_LOADING"', '"MIC_READY:WASAPI"', '"WAKE"', '"DETECTING_LANGUAGE:offline"',
              '"MIXED_LANGUAGE_FALLBACK:whisper"', '"LANGUAGE:"', '"SPEECH:"', '"TRANSCRIBING:"',
              "SIMMU_READY \u00b7 LOCAL WAKE \u00b7 LOCAL INDICCONFORMER PA/HI \u00b7 LOCAL ENGLISH"):
        assert s in orig and s in new, s


# --------------------------------------------------------------- gain: legacy mode == original maths
def test_legacy_gain_conditioning_reproduces_original_expressions():
    from audio_utils import condition_peak, condition_rms
    rng = np.random.default_rng(7)
    for scale in (3.0, 300.0, 3000.0, 20000.0):
        mono = (rng.standard_normal(48000) * scale).astype(np.float32)
        peak = float(np.max(np.abs(mono)))
        want = np.clip(mono * min(12.0, 12000.0 / max(peak, 1.0)) / 32768.0, -1.0, 1.0)
        assert np.array_equal(condition_peak(mono, "legacy"), want)
        rms = float(np.sqrt(np.mean(mono * mono)))
        want2 = np.clip(mono * min(12.0, 3000.0 / rms) / 32768.0, -1.0, 1.0).astype(np.float32)
        assert np.array_equal(condition_rms(mono, rms, "legacy"), want2)
    z = np.zeros(100, dtype=np.float32)
    assert np.array_equal(condition_peak(z, "legacy"), z)             # original left silent clips untouched


def test_capped_mode_adds_no_second_gain_stage():
    from audio_utils import condition_peak, condition_rms
    mono = (np.random.default_rng(3).standard_normal(4800) * 500).astype(np.float32)
    out = condition_peak(mono, "capped")
    assert np.allclose(out, mono / 32768.0) and out.dtype == np.float32
    assert np.allclose(condition_rms(mono, 500.0, "capped"), mono / 32768.0)


# --------------------------------------------------------------- stdout protocol of the per-clip function
def run_clip(wl, monkeypatch, clip, **fakes):
    out = io.StringIO()
    monkeypatch.setattr(sys, "stdout", out)
    for k, v in fakes.items():
        monkeypatch.setattr(wl, k, v)
    wl.process_clip(clip)
    return out.getvalue().splitlines()


def test_process_clip_protocol_for_single_language_route(wl, monkeypatch):
    clip = np.zeros((48000, 2), dtype=np.int16)
    lines = run_clip(wl, monkeypatch, clip,
                     detect_language=lambda c: ("punjabi", 0.9, [("pa", 0.9)]),
                     transcribe=lambda c, lang: "ਸਤ ਸ੍ਰੀ ਅਕਾਲ")
    assert lines == ["DETECTING_LANGUAGE:offline", "TRANSCRIBING:punjabi", "LANGUAGE:punjabi", "SPEECH:ਸਤ ਸ੍ਰੀ ਅਕਾਲ"]


def test_process_clip_protocol_for_mixed_route_and_errors(wl, monkeypatch):
    clip = np.zeros((48000, 2), dtype=np.int16)
    lines = run_clip(wl, monkeypatch, clip,
                     detect_language=lambda c: ("hindi", 0.5, [("hi", 0.5), ("en", 0.4)]),
                     transcribe_mixed=lambda c: "mixed text")
    assert lines == ["DETECTING_LANGUAGE:offline", "MIXED_LANGUAGE_FALLBACK:whisper", "TRANSCRIBING:mixed",
                     "LANGUAGE:mixed", "SPEECH:mixed text"]

    def boom(c, lang):
        raise RuntimeError("model missing")
    lines = run_clip(wl, monkeypatch, clip, detect_language=lambda c: ("hindi", 0.9, [("hi", 0.9)]), transcribe=boom)
    assert lines[-1].startswith("ASR_ERROR:RuntimeError:model missing")
    assert run_clip(wl, monkeypatch, np.zeros((1000, 2), dtype=np.int16)) == []   # < 0.35 s: silent, as before


# --------------------------------------------------------------- wake path unchanged
class FakeRing:
    def __init__(self, blocks):
        self.blocks = list(blocks)

    def read(self, n, timeout=None):
        return (self.blocks.pop(0), 0) if self.blocks else None


class FakeEngine:
    def __init__(self):
        self.fed, self.started = [], 0

    def start_active(self, holdoff_ms=None): self.started += 1
    def feed(self, samples, gap=0): self.fed.append(samples)


class FakeRec:
    def __init__(self, wake_at, text="hey simmu"):
        self.pcm, self.wake_at, self.text = [], wake_at, text

    def AcceptWaveform(self, pcm):
        self.pcm.append(pcm)
        return len(self.pcm) == self.wake_at

    def Result(self):
        return json.dumps({"text": self.text})


def test_wake_path_feeds_vosk_exactly_as_before_then_hands_over(wl, monkeypatch, capsys):
    rng = np.random.default_rng(11)
    blocks = [(rng.standard_normal((4800, 2)) * 800).astype(np.int16) for _ in range(8)]
    rec, eng = FakeRec(wake_at=3), FakeEngine()
    monkeypatch.setattr(wl, "mode", "wake")
    monkeypatch.setattr(wl, "wake_rec", rec)
    ring = FakeRing(blocks)
    wl.run_loop(ring, eng, make_cfg(), should_stop=lambda: not ring.blocks)
    for got, blk in zip(rec.pcm, blocks):        # the ORIGINAL expression, applied to the same blocks
        want = resample_poly(np.mean(blk.astype(np.float32), axis=1), 1, 3).astype(np.int16).tobytes()
        assert got == want
    assert len(rec.pcm) == 3                     # after WAKE the wake recognizer receives no more audio
    assert capsys.readouterr().out.splitlines() == ["WAKE"]
    assert wl.mode == "active" and wl.wake_rec is None and eng.started == 1
    assert len(eng.fed) == 5 and np.array_equal(eng.fed[0], blocks[3])   # remaining blocks go to the segmenter


def test_non_wake_phrase_keeps_listening_for_wake(wl, monkeypatch, capsys):
    blocks = [np.zeros((4800, 2), dtype=np.int16)] * 4
    rec, eng = FakeRec(wake_at=2, text="good morning"), FakeEngine()
    monkeypatch.setattr(wl, "mode", "wake")
    monkeypatch.setattr(wl, "wake_rec", rec)
    ring = FakeRing(blocks)
    wl.run_loop(ring, eng, make_cfg(), should_stop=lambda: not ring.blocks)
    assert wl.mode == "wake" and eng.started == 0 and eng.fed == [] and capsys.readouterr().out == ""
    assert len(rec.pcm) == 4


# --------------------------------------------------------------- whole new pipeline, real segmenter + worker
def test_end_to_end_wake_holdoff_and_exact_protocol(wl, monkeypatch, jfk):
    from pipeline import ActiveEngine, AsrWorker, StdoutGate
    from ring_buffer import RingBuffer
    from segmenter import Segmenter
    from silero_vad import SileroVAD
    cfg = make_cfg()
    real = io.StringIO()
    gate = StdoutGate(real)
    monkeypatch.setattr(sys, "stdout", gate)
    monkeypatch.setattr(wl, "detect_language", lambda c: ("hindi", 0.95, [("hi", 0.95)]))
    monkeypatch.setattr(wl, "transcribe", lambda c, lang: f"clip {c.shape[0]}")
    worker = AsrWorker(wl.process_clip, gate)
    engine = ActiveEngine(cfg, Segmenter(cfg, SileroVAD(cfg.vad.model_path)), worker)
    # 0.3 s lead-in | wake tail speech 0.5 s (inside holdoff) | pause | the real command | silence
    cmd = seg16(jfk, 5.4, 7.65)
    x = np.concatenate([silence16(0.3), seg16(jfk, 0.35, 0.85), silence16(0.35), cmd, silence16(2.5)])
    audio = to48(x)
    audio = audio[:len(audio) // 4800 * 4800]
    ring = RingBuffer(48000 * 40, 2)
    for i in range(0, len(audio), 4800):
        ring.write(audio[i:i + 4800])
    monkeypatch.setattr(wl, "mode", "wake")
    monkeypatch.setattr(wl, "wake_rec", FakeRec(wake_at=3))        # wake fires at the end of block 3 (0.3 s)
    wl.run_loop(ring, engine, cfg, should_stop=lambda: ring.stats().fill_frames < 4800)
    engine.flush()
    t0 = time.time()
    while time.time() - t0 < 8 and "SPEECH:" not in real.getvalue():
        time.sleep(0.02)
    time.sleep(0.3)
    worker.stop()
    lines = real.getvalue().splitlines()
    assert lines[0] == "WAKE"
    assert lines[1:4] == ["DETECTING_LANGUAGE:offline", "TRANSCRIBING:hindi", "LANGUAGE:hindi"]
    assert lines[4].startswith("SPEECH:clip ") and len(lines) == 5          # exactly one utterance: the command
    n = int(lines[4].split()[-1])
    assert 2.2 <= n / 48000 <= 3.5                                          # the command, not the wake-phrase tail
