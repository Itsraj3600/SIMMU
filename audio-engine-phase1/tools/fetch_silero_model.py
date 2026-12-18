"""Fallback: (re)install the Silero VAD model if src/models/silero_vad.onnx is missing or damaged.

    python tools/fetch_silero_model.py [--dest src/models]

Downloads the official silero-vad 6.2.3 wheel from PyPI (HTTPS, hash-verified against PyPI's published
SHA-256), extracts ONLY data/silero_vad.onnx, verifies the model's own pinned SHA-256, and writes it.
This is the only network access in the whole package; it is a one-time model download and never
involves microphone audio. Standard library only.

Offline alternative: on any machine with internet run
    pip download silero-vad==6.2.3 --no-deps
then open the .whl as a zip file and copy  silero_vad/data/silero_vad.onnx  to  src/models/.
"""
import argparse
import hashlib
import io
import json
import sys
import urllib.request
import zipfile
from pathlib import Path

VERSION = "6.2.3"
MODEL_SHA256 = "1a153a22f4509e292a94e67d6f9b85e8deb25b4988682b7e174c65279d8788e3"
ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dest", default=str(ROOT / "src" / "models"))
    args = ap.parse_args()
    dest = Path(args.dest) / "silero_vad.onnx"
    if dest.is_file() and hashlib.sha256(dest.read_bytes()).hexdigest() == MODEL_SHA256:
        print(f"OK: {dest} already present and verified.")
        return 0
    meta = json.load(urllib.request.urlopen(f"https://pypi.org/pypi/silero-vad/{VERSION}/json", timeout=60))
    wheel = next(u for u in meta["urls"] if u["filename"].endswith("-py3-none-any.whl"))
    print(f"Downloading {wheel['filename']} ({wheel['size']} bytes) ...")
    blob = urllib.request.urlopen(wheel["url"], timeout=120).read()
    if hashlib.sha256(blob).hexdigest() != wheel["digests"]["sha256"]:
        print("ERROR: wheel checksum does not match PyPI's published value; aborting.")
        return 1
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        data = z.read("silero_vad/data/silero_vad.onnx")
    if hashlib.sha256(data).hexdigest() != MODEL_SHA256:
        print("ERROR: extracted model does not match the pinned checksum; aborting.")
        return 1
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    print(f"Installed {dest} (sha256 verified).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
