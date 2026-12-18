"""Measure segmentation cost on THIS machine (no microphone, no models other than Silero VAD).

    python tools/bench.py [--seconds 60]

Reports milliseconds of CPU per second of audio for the whole capture-side pipeline
(stateful 48k->16k decimation + Silero VAD + segmentation) and per-frame worst case.
Uses the bundled speech fixture, replayed from memory; nothing is recorded or saved.
"""
import argparse
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from config import load_config          # noqa: E402
from segmenter import Segmenter         # noqa: E402
from silero_vad import SileroVAD        # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=float, default=60.0)
    ap.add_argument("--config", default=None)
    args = ap.parse_args()
    import soundfile as sf              # dev-only dependency (see requirements-dev.txt)
    from scipy.signal import resample_poly
    cfg = load_config(args.config, app_dir=ROOT / "src")
    x, _ = sf.read(ROOT / "tests" / "fixtures" / "jfk_11s.wav", dtype="float32")
    y = np.clip(np.rint(resample_poly(x, 3, 1) * 32767), -32768, 32767).astype(np.int16)
    one = np.column_stack((y, y))
    reps = int(np.ceil(args.seconds * 48000 / len(one)))
    audio = np.concatenate([one, np.zeros((48000 * 2, 2), np.int16)] * reps)[: int(args.seconds * 48000)]
    seg = Segmenter(cfg, SileroVAD(cfg.vad.model_path, cfg.vad.onnx_threads))
    seg.start_active(0)
    t0 = time.perf_counter()
    for i in range(0, len(audio), cfg.capture.block_frames):
        seg.feed(audio[i:i + cfg.capture.block_frames])
    wall = time.perf_counter() - t0
    audio_s = len(audio) / 48000
    st = seg.stats
    print(f"audio {audio_s:.1f} s processed in {wall:.2f} s  ->  {wall / audio_s * 1000:.1f} ms CPU per second of audio "
          f"({wall / audio_s * 100:.2f}% of one core)")
    print(f"per 32 ms frame: avg {st['proc_s_total'] / st['frames'] * 1000:.3f} ms, worst {st['proc_s_max'] * 1000:.3f} ms")
    print(f"utterances finalized {st['finals']}, speculations {st['speculations']}, cancels {st['cancels']}")


if __name__ == "__main__":
    main()
