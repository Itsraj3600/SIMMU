"""Read-only environment check for the Simmu phase-1 audio engine. Run on the PC BEFORE deploying.

    python tools/check_env.py [--app-dir "C:\\Users\\Kirat\\AppData\\Local\\KIRXT\\Simmu"]

It does NOT open the microphone, record audio, load ASR models, touch the network, or modify files.
It reports package versions, verifies the Silero model checksum, imports onnxruntime together with
the engines wake_listener.py already uses (to catch DLL conflicts early) and lists input devices.
"""
import argparse
import hashlib
import importlib
import importlib.metadata as md
import platform
import sys
from pathlib import Path

SILERO_SHA256 = "1a153a22f4509e292a94e67d6f9b85e8deb25b4988682b7e174c65279d8788e3"
PACKAGES = ["numpy", "scipy", "onnxruntime", "sounddevice", "faster-whisper", "ctranslate2", "sherpa-onnx", "vosk"]


def ver(name):
    try:
        return md.version(name)
    except md.PackageNotFoundError:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app-dir", default=r"C:\Users\Kirat\AppData\Local\KIRXT\Simmu")
    ap.add_argument("--model", default=None, help="path to silero_vad.onnx (default: <app-dir>/models/...)")
    args = ap.parse_args()
    ok = True
    print(f"Python {sys.version.split()[0]} on {platform.platform()}")
    for p in PACKAGES:
        v = ver(p)
        print(f"  {p:16s} {v or 'NOT INSTALLED'}")
        if v is None and p in ("numpy", "scipy", "onnxruntime", "sounddevice"):
            ok = False

    model = Path(args.model) if args.model else Path(args.app_dir) / "models" / "silero_vad.onnx"
    if model.is_file():
        digest = hashlib.sha256(model.read_bytes()).hexdigest()
        match = digest == SILERO_SHA256
        print(f"Silero model: {model}  sha256 {'OK' if match else 'MISMATCH ' + digest}")
        ok &= match
    else:
        print(f"Silero model: NOT FOUND at {model}")
        ok = False

    # import order used at runtime: vosk, then onnxruntime (VAD), later sherpa_onnx / faster_whisper
    for mod in ("vosk", "onnxruntime", "ctranslate2", "faster_whisper", "sherpa_onnx"):
        try:
            importlib.import_module(mod)
            print(f"  import {mod:15s} ok")
        except Exception as exc:
            print(f"  import {mod:15s} FAILED: {type(exc).__name__}: {exc}")
            if mod == "onnxruntime":
                ok = False
    if model.is_file():
        try:
            sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
            from silero_vad import SileroVAD
            import numpy as np
            vad = SileroVAD(str(model))
            p = vad(np.zeros(512, dtype=np.float32))
            print(f"  Silero session created with all engines imported; silence probability {p:.3f} (expect ~0)")
        except Exception as exc:
            print(f"  Silero session FAILED: {type(exc).__name__}: {exc}")
            ok = False

    try:
        import sounddevice as sd
        devs = sd.query_devices()
        d12 = devs[12] if len(devs) > 12 else None
        print(f"Input devices listed: {sum(1 for d in devs if d['max_input_channels'] > 0)}")
        if d12 is None or d12["max_input_channels"] < 2:
            print("  device 12 (used by wake_listener.py) is missing or has < 2 input channels")
            ok = False
        else:
            print(f"  device 12: {d12['name']} | inputs {d12['max_input_channels']} | default rate {d12['default_samplerate']}")
    except Exception as exc:
        print(f"sounddevice query failed: {type(exc).__name__}: {exc}")
        ok = False
    print("RESULT:", "READY" if ok else "NOT READY - fix the items above first")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
