"""One command, isolated environment: create .venv-test INSIDE this package folder, install the pinned
requirements, run the preflight, then the full test suite.

    python tools/run_clean_tests.py            (extra arguments are passed to pytest, e.g. -k segmenter)

It does not touch your existing Python environment or your Simmu installation. It needs internet access
only to download the pinned packages from PyPI (once). Delete the .venv-test folder to remove everything.
"""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(cmd, **kw):
    print("+", " ".join(str(c) for c in cmd), flush=True)
    return subprocess.run([str(c) for c in cmd], cwd=ROOT, **kw)


def main() -> int:
    venv = ROOT / ".venv-test"
    py = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not py.is_file():
        if run([sys.executable, "-m", "venv", venv]).returncode:
            return 1
    if run([py, "-m", "pip", "install", "--disable-pip-version-check", "-r", "requirements-dev.txt"]).returncode:
        print("\nPinned packages could not be installed for this Python "
              f"({sys.version.split()[0]}). See requirements-phase1.txt notes.")
        return 1
    if run([py, "tools/verify_package.py"]).returncode:
        return 1
    return run([py, "-m", "pytest", "tests", "-v", *sys.argv[1:]]).returncode


if __name__ == "__main__":
    sys.exit(main())
