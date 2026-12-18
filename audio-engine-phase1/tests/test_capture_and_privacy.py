import ast
import time
from pathlib import Path

import numpy as np

from audio_capture import MicCapture
from config import CaptureConfig
from ring_buffer import RingBuffer

SRC = Path(__file__).resolve().parents[1] / "src"
INFERENCE = {"onnxruntime", "faster_whisper", "vosk", "sherpa_onnx", "ctranslate2", "torch", "silero_vad",
             "segmenter", "pipeline", "wake_listener"}
NETWORK = {"socket", "ssl", "http", "urllib", "urllib3", "requests", "httpx", "ftplib", "smtplib",
           "websocket", "websockets", "aiohttp", "paramiko", "telnetlib", "xmlrpc", "asyncio"}


def imports(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            out |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module:
            out.add(n.module.split(".")[0])
    return out


class FakeStream:
    def __init__(self, **kw):
        self.kw, self.started, self.closed = kw, False, False

    def start(self): self.started = True
    def stop(self): self.started = False
    def close(self): self.closed = True


class FakeSD:
    def __init__(self): self.stream = None

    def RawInputStream(self, **kw):
        self.stream = FakeStream(**kw)
        return self.stream


class Status:
    input_overflow = True


def test_capture_uses_original_stream_parameters_and_callback_only_copies():
    sd, ring = FakeSD(), RingBuffer(48000 * 5)
    cap = MicCapture(CaptureConfig(), ring, sd_module=sd)
    cap.start()
    kw = sd.stream.kw
    assert (kw["samplerate"], kw["blocksize"], kw["device"], kw["dtype"], kw["channels"]) == (48000, 4800, 12, "int16", 2)
    block = (np.arange(9600) % 3000).astype(np.int16).reshape(-1, 2)
    kw["callback"](block.tobytes(), 4800, None, None)
    kw["callback"](block.tobytes(), 4800, None, Status())
    got, gap = ring.read(4800, timeout=1)
    assert np.array_equal(got, block) and gap == 0
    assert cap.stats()["portaudio_input_overflows"] == 1
    cap.stop()
    assert sd.stream.closed


def test_audio_callback_is_fast_enough_for_realtime():
    ring = RingBuffer(48000 * 30)
    cap = MicCapture(CaptureConfig(), ring, sd_module=FakeSD())
    cap.start()
    raw = np.zeros((4800, 2), dtype=np.int16).tobytes()
    for _ in range(2000):
        cap._callback(raw, 4800, None, None)
        ring.read(4800, timeout=0.1)
    st = cap.stats()
    print("callback timing (us):", st)
    assert st["callback_us_avg"] < 1000       # a 100 ms block must be handled in well under 1 ms on average


def test_capture_modules_import_no_inference_and_no_network():
    for name in ("audio_capture.py", "ring_buffer.py", "resampler.py", "audio_utils.py"):
        found = imports(SRC / name)
        assert not (found & INFERENCE), (name, found & INFERENCE)
        assert not (found & NETWORK), (name, found & NETWORK)


def test_no_module_uses_network_libraries():
    for path in SRC.glob("*.py"):
        assert not (imports(path) & NETWORK), (path.name, imports(path) & NETWORK)


def test_no_module_writes_audio_or_files():
    forbidden_attrs = {"write_bytes", "write_text", "tofile", "save", "savez", "savetxt", "writeframes",
                       "writeframesraw", "setnframes"}
    for path in SRC.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for n in ast.walk(tree):
            if isinstance(n, ast.Call):
                f = n.func
                if isinstance(f, ast.Name) and f.id == "open":
                    mode = n.args[1].value if len(n.args) > 1 and isinstance(n.args[1], ast.Constant) else "r"
                    assert not set(str(mode)) & set("wax+"), (path.name, "open() for writing")
                if isinstance(f, ast.Attribute):
                    assert f.attr not in forbidden_attrs, (path.name, f.attr)
                    if f.attr == "open" and isinstance(f.value, ast.Name) and f.value.id == "wave":
                        mode = n.args[1].value if len(n.args) > 1 and isinstance(n.args[1], ast.Constant) else "rb"
                        assert "w" not in str(mode), (path.name, "wave.open for writing")


def test_no_credentials_or_hosts_in_new_sources():
    for path in SRC.glob("*.py"):
        # "tokens=" / "tokens.txt" are the pre-existing IndicConformer vocabulary arguments, not credentials
        text = path.read_text(encoding="utf-8").lower().replace("tokens.txt", "").replace("tokens=", "")
        for word in ("token", "api_key", "apikey", "password", "secret", "bearer", "homelab", "http://", "https://"):
            assert word not in text, (path.name, word)
