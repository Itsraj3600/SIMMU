"""Package preflight (standard library only until the dependency checks).

    python tools/verify_package.py            # check files, checksums, packages, model loading

Used automatically by tests/conftest.py so a broken install fails ONCE with a clear message
instead of dozens of confusing test errors. Read-only: touches nothing, uses no network.
"""
import hashlib
import importlib
import importlib.metadata as md
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIRED_MODULES = {"numpy": "numpy", "scipy": "scipy", "onnxruntime": "onnxruntime",
                    "soundfile": "soundfile", "pytest": "pytest"}      # import name -> distribution
FIX_DEPS = "Install the pinned packages into the Python you run the tests with:\n" \
           "      python -m pip install -r requirements-dev.txt\n" \
           "    (or let tools/run_clean_tests.py create an isolated environment for you)"
REQUIRED_FILES = ["src/wake_listener.py", "src/config.py", "src/ring_buffer.py", "src/audio_capture.py",
                  "src/resampler.py", "src/audio_utils.py", "src/silero_vad.py", "src/segmenter.py",
                  "src/pipeline.py", "src/diagnose.py", "original/wake_listener.py",
                  "src/models/silero_vad.onnx", "tests/fixtures/jfk_11s.wav", "tests/fixtures/speech_long_26s.wav",
                  "requirements-phase1.txt", "requirements-dev.txt"]
FIX_MODEL = "Restore the model: re-extract the ZIP, or run  python tools/fetch_silero_model.py"


def read_sums(root: Path):
    sums = root / "SHA256SUMS.txt"
    if not sums.is_file():
        return None
    out = {}
    for line in sums.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^([0-9a-f]{64})\s+\*?(.+)$", line.strip())
        if m:
            out[m.group(2)] = m.group(1)
    return out


def pins(root: Path):
    out = {}
    for name in ("requirements-phase1.txt", "requirements-dev.txt"):
        p = root / name
        if p.is_file():
            for line in p.read_text(encoding="utf-8").splitlines():
                m = re.match(r"^([A-Za-z0-9_.-]+)==([\w.]+)\s*$", line.strip())
                if m:
                    out[m.group(1).lower()] = m.group(2)
    return out


def check_all(root: Path = ROOT, load_model: bool = True):
    errors, warnings = [], []
    if sys.version_info < (3, 10):
        errors.append(f"Python {sys.version.split()[0]} is too old (need 3.10+; target is 3.14).")

    # 1. files + checksums (checksums cover the binary assets and the preserved original only,
    #    so you can still tune/edit the .py files without the preflight complaining)
    for rel in REQUIRED_FILES:
        if not (root / rel).is_file():
            hint = FIX_MODEL if rel.endswith("silero_vad.onnx") else "Re-extract the ZIP completely."
            errors.append(f"MISSING FILE: {rel}\n    {hint}")
    sums = read_sums(root)
    if sums is None:
        errors.append("SHA256SUMS.txt is missing - the package is incomplete. Re-extract the ZIP.")
    else:
        for rel, digest in sorted(sums.items()):
            f = root / rel
            if not f.is_file():
                if rel not in REQUIRED_FILES:
                    errors.append(f"MISSING FILE: {rel}\n    Re-extract the ZIP completely.")
            elif hashlib.sha256(f.read_bytes()).hexdigest() != digest:
                errors.append(f"CHECKSUM MISMATCH: {rel} (file damaged or modified). Re-extract the ZIP.")

    # 2. packages
    missing = []
    for mod, dist in REQUIRED_MODULES.items():
        try:
            importlib.import_module(mod)
        except Exception as exc:
            missing.append(f"{mod} ({type(exc).__name__}: {exc})")
    if missing:
        errors.append("PACKAGES NOT IMPORTABLE: " + "; ".join(missing) + "\n    " + FIX_DEPS)
    wanted = pins(root)
    for name, ver in wanted.items():
        try:
            have = md.version(name)
            if have != ver:
                warnings.append(f"{name} {have} installed, tested with {ver} (pinned). Usually fine, but unverified.")
        except md.PackageNotFoundError:
            if name in {d for d in REQUIRED_MODULES.values()}:
                pass                                   # already reported above
    # 3. model actually loads
    model = root / "src" / "models" / "silero_vad.onnx"
    if load_model and model.is_file() and not missing:
        try:
            sys.path.insert(0, str(root / "src"))
            import numpy as np
            from silero_vad import SileroVAD
            p = SileroVAD(str(model))(np.zeros(512, dtype=np.float32))
            if not (0.0 <= p <= 1.0):
                errors.append(f"Silero model returned an invalid probability: {p}")
        except Exception as exc:
            errors.append(f"SILERO MODEL FAILED TO LOAD ({type(exc).__name__}: {exc})\n"
                          "    Check the onnxruntime version (tested: 1.31.0) with tools/check_env.py.")
    return errors, warnings


def main() -> int:
    errors, warnings = check_all()
    print(f"Python {sys.version.split()[0]}  |  package root: {ROOT}")
    for w in warnings:
        print("WARNING:", w)
    for e in errors:
        print("ERROR:  ", e)
    print("PREFLIGHT:", "FAILED" if errors else "OK")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
