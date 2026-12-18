# CHANGES - Simmu audio engine, phase 1

Nothing here has been deployed. `original/wake_listener.py` is your untouched file
(sha256 `fe9529f98f9df2f2cac0a65c64cf2866e4f6d88f8c68b17359998586b0b0a9bc`, identical to the one in your ZIP).

## Changed files (1)
| File | What changed |
|---|---|
| `src/wake_listener.py` | Mic callback + queue + RMS gate replaced by ring buffer + Silero segmenter + ASR worker thread. All other functions copied unchanged (verified by AST comparison in the tests), except 3 one-line gain edits (see below). |

## New files
| File | Purpose |
|---|---|
| `src/config.py` | Every tunable (VAD thresholds, endpoints, pre-roll, holdoff, gain cap, ring size) + validation; optional JSON override |
| `src/ring_buffer.py` | Thread-safe RAM ring buffer; drops OLDEST audio on overflow, counts it, reports the gap |
| `src/audio_capture.py` | PortAudio callback that only copies into the ring buffer (same stream parameters as before) |
| `src/resampler.py` | Stateful 48k->16k decimator (no block-edge artefacts) |
| `src/audio_utils.py` | Capped gain (<=4x) and the legacy-gain replicas |
| `src/silero_vad.py` | Silero VAD via onnxruntime (no torch) |
| `src/segmenter.py` | Hysteresis VAD, pre-roll, min speech, soft/hard endpoints, merge on resume, max-length split, wake holdoff |
| `src/pipeline.py` | ASR worker thread, speculative decode jobs, thread-aware stdout gate |
| `src/diagnose.py` | `--diagnose` mode (metadata only, nothing recorded) |
| `src/models/silero_vad.onnx` + `LICENSE-silero-vad.txt` | Silero VAD 6.2.3 model (MIT), sha256 `1a153a22...88e3` |
| `src/simmu_audio.json.example` | All defaults as a JSON template |
| `tools/check_env.py`, `tools/bench.py` | Read-only environment check / CPU benchmark |
| `tests/*`, `pytest.ini`, `requirements-*.txt` | 73 tests, pinned requirements |
| `SHA256SUMS.txt` | Checksums of the model, fixtures, license and preserved original (verified by the preflight) |
| `tools/verify_package.py` | Preflight: required files, checksums, importable packages, model loads (stdlib-only until the package checks) |
| `tools/run_clean_tests.py` | One-command isolated test run (`.venv-test` + pinned requirements + preflight + pytest) |
| `tools/fetch_silero_model.py` | Hash-verified model re-install fallback (PyPI wheel) |
| `tools/make_checksums.py` | Maintainer tool that regenerates `SHA256SUMS.txt` |

### Fix release (`_fixed`)
Packaging only; `src/*.py` runtime code is unchanged from the first delivery. Added the preflight, checksums, model fetch
fallback and clean-test runner, and made `tests/conftest.py` run the preflight first.

## Not touched / not included
Host launcher, UI, Vosk wake recognition logic, `detect_language`/`transcribe*` routing and decision logic, `get_indic`,
models, stdout protocol strings. No file in your install is overwritten by this package.

## The one place where "do not modify language routing" and "replace the gain" overlap
The 12x gain lived INSIDE `detect_language()`, `transcribe_mixed()` and `transcribe()`. To remove it, exactly three
statements changed (marked `PHASE 1` in the code); routing decisions, thresholds, models and prompts are untouched.
`gain.mode = "legacy"` in the config reproduces the old maths bit-for-bit (tested), so you can A/B or roll back
that part without touching code.

## Exact diff of wake_listener.py (original -> new)
```diff
--- original/wake_listener.py	2026-11-14 04:39:05.202595664 +0000
+++ src/wake_listener.py	2026-11-14 04:42:46.386739333 +0000
@@ -1,9 +1,21 @@
 import json, queue, re, sys, time
 from pathlib import Path
 import numpy as np
-import sounddevice as sd
 from scipy.signal import resample_poly
+
+# ---- PHASE 1 (audio engine): --diagnose runs capture + segmentation only (no wake, no ASR, no audio saved)
+if __name__ == "__main__" and "--diagnose" in sys.argv:
+    from diagnose import main as _diagnose_main
+    raise SystemExit(_diagnose_main([a for a in sys.argv[1:] if a != "--diagnose"]))
+
 from vosk import Model, KaldiRecognizer
+from audio_utils import condition_peak, condition_rms
+from config import load_config
+from pipeline import ActiveEngine, AsrWorker, StdoutGate
+from ring_buffer import RingBuffer
+from audio_capture import MicCapture
+from segmenter import Segmenter
+from silero_vad import SileroVAD
 
 try:
     sys.stdout.reconfigure(encoding="utf-8", errors="replace")
@@ -16,19 +28,14 @@
 RATE_IN, RATE_ASR, DEVICE = 48000, 16000, 12
 BLOCK = 4800
 WAKE_PHRASES = {"hi simmu", "hey simmu", "simmu", "simu", "simi", "hey see moo", "see moo", "see mu", "sim moo", "hey simi", "hi see moo", "hi simi", "hey simu", "hi simu"}
-audio = queue.Queue(maxsize=80)
 mode = "wake"
 wake_model = None
 wake_rec = None
 english_rec = None
 language_detector = None
 indic_recognizers = {}
+GAIN_MODE = "capped"   # set from config at startup ("capped" or "legacy")
 
-def callback(indata, frames, time_info, status):
-    try:
-        audio.put_nowait(bytes(indata))
-    except queue.Full:
-        pass
 
 def make_wake_rec():
     global wake_model
@@ -47,9 +54,7 @@
         print("LANGUAGE_MODEL_READY", flush=True)
     mono = np.mean(samples, axis=1).astype(np.float32)
     mono = resample_poly(mono, 1, 3).astype(np.float32)
-    peak = float(np.max(np.abs(mono))) if mono.size else 0.0
-    if peak > 0:
-        mono = np.clip(mono * min(12.0, 12000.0 / max(peak, 1.0)) / 32768.0, -1.0, 1.0)
+    mono = condition_peak(mono, GAIN_MODE)  # PHASE 1: capped gain; gain.mode="legacy" restores the old 12x
     # Use Whisper's encoder-only language detector: no second transcription pass.
     probe = mono[:min(len(mono), RATE_ASR * 4)]
     detected, probability, candidates = language_detector.detect_language(
@@ -66,9 +71,7 @@
     """Whisper fallback for short/uncertain speech; preserve original language."""
     mono = np.mean(samples, axis=1).astype(np.float32)
     mono = resample_poly(mono, 1, 3).astype(np.float32)
-    peak = float(np.max(np.abs(mono))) if mono.size else 0.0
-    if peak > 0:
-        mono = np.clip(mono * min(12.0, 12000.0 / max(peak, 1.0)) / 32768.0, -1.0, 1.0)
+    mono = condition_peak(mono, GAIN_MODE)  # PHASE 1: capped gain; gain.mode="legacy" restores the old 12x
     segments, info = language_detector.transcribe(
         mono, language=None, task="transcribe", multilingual=True,
         beam_size=3, best_of=2, temperature=0.0, vad_filter=False,
@@ -139,8 +142,7 @@
     rms = float(np.sqrt(np.mean(mono * mono))) if mono.size else 0.0
     if rms < 1:
         return ""
-    gain = min(12.0, 3000.0 / rms)
-    normalized = np.clip(mono * gain / 32768.0, -1.0, 1.0).astype(np.float32)
+    normalized = condition_rms(mono, rms, GAIN_MODE)  # PHASE 1: capped gain; legacy mode = old 12x
     if language == "english":
         global english_rec
         if english_rec is None:
@@ -161,20 +163,48 @@
     clean = " ".join(clean.split())
     return clean in WAKE_PHRASES or clean in {"simmu", "simu", "simi", "see moo", "see mu", "sim moo"}
 
-print("SIMMU_LOCAL_WAKE_LOADING", flush=True)
-wake_rec = make_wake_rec()
-print("SIMMU_READY · LOCAL WAKE · LOCAL INDICCONFORMER PA/HI · LOCAL ENGLISH", flush=True)
-
-with sd.RawInputStream(samplerate=RATE_IN, blocksize=BLOCK, device=DEVICE,
-                       dtype="int16", channels=2, callback=callback):
-    print("MIC_READY:WASAPI", flush=True)
-    active_chunks = []
-    speaking = False
-    silence_blocks = 0
-    speech_blocks = 0
-    while True:
-        raw = audio.get()
-        samples = np.frombuffer(raw, dtype=np.int16).reshape(-1, 2)
+
+def process_clip(clip):
+    """Language detection + transcription of one finished utterance.
+
+    The body below is the original active-mode branch, moved verbatim into a function so it can
+    run on the ASR worker thread (the audio loop no longer blocks while it runs).
+    """
+    if len(clip) < int(0.35 * RATE_IN):
+        return
+    print("DETECTING_LANGUAGE:offline", flush=True)
+    try:
+        language, lang_probability, lang_candidates = detect_language(clip)
+    except Exception as exc:
+        print("LANGUAGE_DETECTION_ERROR:" + type(exc).__name__ + ":" + str(exc)[:120], flush=True)
+        language, lang_probability, lang_candidates = "punjabi", 0.0, []
+    try:
+        candidate_codes = {code for code, score in (lang_candidates or []) if code in {"pa", "hi", "en"} and score >= 0.12}
+    except Exception:
+        candidate_codes = set()
+    use_mixed = len(candidate_codes) >= 2 and lang_probability < 0.82
+    if use_mixed:
+        print("MIXED_LANGUAGE_FALLBACK:whisper", flush=True)
+    print("TRANSCRIBING:" + ("mixed" if use_mixed else language), flush=True)
+    try:
+        phrase = transcribe_mixed(clip) if use_mixed else transcribe(clip, language)
+        if phrase:
+            print("LANGUAGE:" + ("mixed" if use_mixed else language), flush=True)
+            print("SPEECH:" + phrase, flush=True)
+    except Exception as exc:
+        print("ASR_ERROR:" + type(exc).__name__ + ":" + str(exc)[:180], flush=True)
+
+
+def run_loop(ring, engine, cfg, should_stop=lambda: False):
+    """Audio loop. Wake-word handling is byte-for-byte the original logic; active mode now feeds
+    the segmenter instead of the old RMS gate."""
+    global mode, wake_rec
+    block = cfg.capture.block_frames
+    while not should_stop():
+        got = ring.read(block, timeout=cfg.capture.read_timeout_s)
+        if got is None:
+            continue
+        samples, gap = got
         if mode == "wake":
             mono = np.mean(samples.astype(np.float32), axis=1)
             pcm = resample_poly(mono, 1, 3).astype(np.int16).tobytes()
@@ -184,47 +214,44 @@
                     mode = "active"
                     print("WAKE", flush=True)
                     wake_rec = None
+                    engine.start_active()      # PHASE 1: ~600 ms holdoff, then segmentation begins
             continue
+        engine.feed(samples, gap)
+
 
-        rms = float(np.sqrt(np.mean(samples.astype(np.float32) ** 2)))
-        if rms >= 150:
-            speaking = True
-            silence_blocks = 0
-            speech_blocks += 1
-            active_chunks.append(samples.copy())
-        elif speaking:
-            active_chunks.append(samples.copy())
-            silence_blocks += 1
-
-        if speaking and (silence_blocks >= 9 or speech_blocks >= 150):
-            clip = np.concatenate(active_chunks, axis=0)
-            speaking = False
-            active_chunks = []
-            silence_blocks = 0
-            speech_blocks = 0
-            if len(clip) < int(0.35 * RATE_IN):
-                continue
-            print("DETECTING_LANGUAGE:offline", flush=True)
-            try:
-                language, lang_probability, lang_candidates = detect_language(clip)
-            except Exception as exc:
-                print("LANGUAGE_DETECTION_ERROR:" + type(exc).__name__ + ":" + str(exc)[:120], flush=True)
-                language, lang_probability, lang_candidates = "punjabi", 0.0, []
-            try:
-                candidate_codes = {code for code, score in (lang_candidates or []) if code in {"pa", "hi", "en"} and score >= 0.12}
-            except Exception:
-                candidate_codes = set()
-            use_mixed = len(candidate_codes) >= 2 and lang_probability < 0.82
-            if use_mixed:
-                print("MIXED_LANGUAGE_FALLBACK:whisper", flush=True)
-            print("TRANSCRIBING:" + ("mixed" if use_mixed else language), flush=True)
-            try:
-                phrase = transcribe_mixed(clip) if use_mixed else transcribe(clip, language)
-                if phrase:
-                    print("LANGUAGE:" + ("mixed" if use_mixed else language), flush=True)
-                    print("SPEECH:" + phrase, flush=True)
-            except Exception as exc:
-                print("ASR_ERROR:" + type(exc).__name__ + ":" + str(exc)[:180], flush=True)
+def main(argv=None):
+    global GAIN_MODE, wake_rec
+    import argparse
+    parser = argparse.ArgumentParser(add_help=False)
+    parser.add_argument("--config", default=None)
+    args, _unknown = parser.parse_known_args(argv)     # unknown host arguments are ignored, as before
+    cfg = load_config(args.config, app_dir=APP_DIR)
+    GAIN_MODE = cfg.gain.mode
+    gate = StdoutGate(sys.stdout)
+    sys.stdout = gate
 
+    print("SIMMU_LOCAL_WAKE_LOADING", flush=True)
+    wake_rec = make_wake_rec()
+    try:
+        vad = SileroVAD(cfg.vad.model_path, cfg.vad.onnx_threads)
+    except Exception as exc:                            # fail fast, details on stderr only
+        print("SIMMU_VAD_UNAVAILABLE: " + str(exc), file=sys.stderr, flush=True)
+        raise SystemExit(2)
+    print("SIMMU_READY · LOCAL WAKE · LOCAL INDICCONFORMER PA/HI · LOCAL ENGLISH", flush=True)
+
+    ring = RingBuffer(int(cfg.capture.ring_seconds * cfg.capture.sample_rate), cfg.capture.channels)
+    worker = AsrWorker(process_clip, gate)
+    engine = ActiveEngine(cfg, Segmenter(cfg, vad), worker)
+    capture = MicCapture(cfg.capture, ring)
+    try:
+        with capture:
+            print("MIC_READY:WASAPI", flush=True)
+            run_loop(ring, engine, cfg)
+    except KeyboardInterrupt:
+        pass
+    finally:
+        worker.stop()
 
 
+if __name__ == "__main__":
+    main()
```
