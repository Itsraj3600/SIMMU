"""Regenerate SHA256SUMS.txt (binary assets + preserved original). Maintainer tool; read-only otherwise."""
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
files = ["src/models/silero_vad.onnx", "src/models/LICENSE-silero-vad.txt", "tests/fixtures/jfk_11s.wav",
         "tests/fixtures/speech_long_26s.wav", "original/wake_listener.py"]
lines = [f"{hashlib.sha256((ROOT / f).read_bytes()).hexdigest()}  {f}" for f in files]
(ROOT / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
print("\n".join(lines))
