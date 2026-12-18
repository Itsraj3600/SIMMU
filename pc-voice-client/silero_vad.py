"""Thin Silero VAD wrapper around onnxruntime (no torch needed).

Mirrors the reference OnnxWrapper from the silero-vad package for the 16 kHz model:
each call takes 512 new samples, prepends a 64-sample context and carries the recurrent state.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

SR = 16000
FRAME = 512
CONTEXT = 64


class SileroVAD:
    def __init__(self, model_path: str, threads: int = 1):
        path = Path(model_path)
        if not path.is_file():
            raise FileNotFoundError(
                f"Silero VAD model not found: {path}\n"
                "Copy src/models/silero_vad.onnx from the phase-1 package to that location "
                "(or set vad.model_path in simmu_audio.json).")
        import onnxruntime as ort   # imported lazily so unrelated tooling can import this module
        opts = ort.SessionOptions()
        opts.inter_op_num_threads = 1
        opts.intra_op_num_threads = int(threads)
        opts.log_severity_level = 3
        self._session = ort.InferenceSession(str(path), sess_options=opts,
                                             providers=["CPUExecutionProvider"])
        names = {i.name for i in self._session.get_inputs()}
        if names != {"input", "state", "sr"}:
            raise RuntimeError(f"Unexpected Silero model inputs {sorted(names)}; expected "
                               "['input', 'sr', 'state'] (silero-vad v5/v6 ONNX).")
        self._sr = np.array(SR, dtype=np.int64)
        self.reset()

    def reset(self) -> None:
        self._state = np.zeros((2, 1, 128), dtype=np.float32)
        self._context = np.zeros((1, CONTEXT), dtype=np.float32)

    def __call__(self, frame: np.ndarray) -> float:
        """``frame``: float32, shape (512,), scaled to [-1, 1]. Returns speech probability."""
        if frame.shape[-1] != FRAME:
            raise ValueError(f"Silero VAD needs {FRAME} samples per call, got {frame.shape[-1]}")
        x = np.concatenate((self._context, frame.reshape(1, FRAME).astype(np.float32, copy=False)), axis=1)
        out, state = self._session.run(None, {"input": x, "state": self._state, "sr": self._sr})
        self._state = state
        self._context = x[:, -CONTEXT:]
        return float(out[0, 0])
