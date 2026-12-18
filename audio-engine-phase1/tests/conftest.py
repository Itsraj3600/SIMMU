import sys
from pathlib import Path

# --- preflight: fail ONCE with a clear message if the package is incomplete or packages are missing ---
_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_ROOT / "tools"))
import verify_package  # noqa: E402  (standard library only)

_errors, _warnings = verify_package.check_all(_ROOT)
if _errors:
    import pytest
    pytest.exit("\n\nPACKAGE PREFLIGHT FAILED - tests were not run.\n  " + "\n  ".join(_errors) +
                "\n\nSee README.md > Tests, or run: python tools/run_clean_tests.py", returncode=3)
for _w in _warnings:
    print("preflight warning:", _w)

import numpy as np
import pytest
import soundfile as sf
from scipy.signal import resample_poly

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
FIX = Path(__file__).resolve().parent / "fixtures"
sys.path.insert(0, str(SRC))

from config import load_config            # noqa: E402
from segmenter import Segmenter           # noqa: E402
from silero_vad import SileroVAD          # noqa: E402

RATE = 48000
_RNG = np.random.default_rng(20261114)


def make_cfg(**overrides):
    cfg = load_config(app_dir=ROOT)       # no simmu_audio.json in tests dir; defaults
    cfg.vad.model_path = str(SRC / "models" / "silero_vad.onnx")
    for dotted, value in overrides.items():
        section, key = dotted.split("__")
        setattr(getattr(cfg, section), key, value)
    return cfg.validate()


def to48(x16k, scale=1.0):
    """16 kHz float mono [-1,1] -> 48 kHz stereo int16 (what the microphone path delivers)."""
    y = np.clip(np.rint(resample_poly(x16k, 3, 1) * scale * 32767), -32768, 32767).astype(np.int16)
    return np.column_stack((y, y))


def silence16(seconds, noise_rms=20.0):
    """Digital 'room' silence with a realistic low noise floor (int16-units rms)."""
    n = int(seconds * 16000)
    return (_RNG.standard_normal(n) * noise_rms / 32768.0).astype(np.float32)


def run_segmenter(audio48, cfg=None, chunk=4800, holdoff_ms=0, flush=True):
    cfg = cfg or make_cfg()
    seg = Segmenter(cfg, SileroVAD(cfg.vad.model_path))
    seg.start_active(holdoff_ms)
    events = []
    for i in range(0, len(audio48), chunk):
        events += seg.feed(audio48[i:i + chunk])
    if flush:
        events += seg.flush()
    return events, seg


def kinds(events, kind):
    return [e for e in events if e.kind == kind]


@pytest.fixture(scope="session")
def jfk():
    x, sr = sf.read(FIX / "jfk_11s.wav", dtype="float32")
    assert sr == 16000
    return x


@pytest.fixture(scope="session")
def long_speech():
    x, sr = sf.read(FIX / "speech_long_26s.wav", dtype="float32")
    assert sr == 16000
    return x


@pytest.fixture
def cfg():
    return make_cfg()


def seg16(x, a, b):
    return x[int(a * 16000):int(b * 16000)]
