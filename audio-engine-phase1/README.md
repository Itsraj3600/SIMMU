# Simmu audio engine - phase 1 (capture + segmentation)

**Status: delivered for review. Nothing has been deployed or run on your PC / homelab.**
This package is a separate implementation folder; your working install and `original/wake_listener.py` are untouched.

## What it does

```
mic (WASAPI 48 kHz stereo)
  -> PortAudio callback: ONLY copies into a RAM ring buffer (30 s)          audio_capture.py / ring_buffer.py
  -> audio loop (main thread)
       wake mode  : unchanged Vosk wake path, byte-for-byte                 wake_listener.py
       active mode: stateful 48k->16k decimator -> Silero VAD -> segmenter  resampler.py / silero_vad.py / segmenter.py
  -> utterance clips (48k stereo int16, capped gain <=4x)
  -> ASR worker thread runs the EXISTING process_clip() (language detection + transcription, unchanged)   pipeline.py
```

* The audio callback never runs inference; ASR runs on its own thread, so audio keeps flowing while Whisper/Conformer work.
* Silero VAD: start 0.5 / stop 0.35, 300 ms pre-roll, 300 ms minimum speech, soft endpoint 600 ms, hard endpoint 1300 ms,
  max utterance 20 s (split at the longest internal pause), 200 ms post-roll. Times are quantised to 32 ms VAD frames.
* **Soft endpoint** (600 ms of silence): a speculative decode starts. If speech resumes before the **hard endpoint**
  (1300 ms), the speculation is cancelled and the *complete merged utterance* is decoded instead. Output of a speculative
  decode is only released when the utterance is committed, so each utterance prints exactly one result.
* **Post-wake holdoff**: the first ~600 ms of audio after `WAKE` is discarded; VAD state and pre-roll are reset when it ends.
* VAD gets a slow, capped (<=4x) level lift on its own input so very quiet microphones still trigger; emitted clips get a
  separate capped (<=4x, never clipping, never attenuating) gain. The old 12x gain is gone (`gain.mode="legacy"` restores it).
* Stdout protocol unchanged: `WAKE`, `DETECTING_LANGUAGE:`, `TRANSCRIBING:`, `LANGUAGE:`, `SPEECH:`, `MIC_READY:WASAPI`, etc.

All parameters live in `src/config.py` and can be overridden with a JSON file (`src/simmu_audio.json.example` lists every
default). Invalid values (e.g. `max_gain` > 4, hard endpoint <= soft endpoint) are rejected at startup.

## Privacy and safety properties (checked by tests)

* Audio exists only in RAM (ring buffer, current utterance). No module writes files or audio; none imports a network library
  (`test_no_module_uses_network_libraries`, `test_no_module_writes_audio_or_files`). No credentials/tokens/hosts appear in the sources.
* The capture modules import no inference or network code. The segmenter does not process audio at all until `WAKE` (wake-mode
  audio only reaches the unchanged Vosk path).
* `--diagnose` prints metadata only and never loads wake/ASR models.

## Install / deploy (for YOU to run - I did not)

1. **Back up**: copy your current `wake_listener.py` to `wake_listener.py.bak` (same folder).
2. Unzip this package somewhere separate, e.g. `C:\Simmu\phase1-review\`.
3. In that folder: `python tools\run_clean_tests.py` (isolated test run), then `python tools\check_env.py --app-dir "C:\Users\Kirat\AppData\Local\KIRXT\Simmu"`
   (read-only: versions, model checksum, imports `onnxruntime` together with vosk/ctranslate2/sherpa-onnx, lists device 12).
   It must print `RESULT: READY`.
4. Install only what is missing: `pip install --dry-run -r requirements-phase1.txt`, then without `--dry-run`.
   **Do not downgrade packages that already work with faster-whisper / sherpa-onnx / vosk.**
5. Copy `src\models\silero_vad.onnx` to `C:\Users\Kirat\AppData\Local\KIRXT\Simmu\models\` (or set `vad.model_path`).
6. Run tests (section below) and the live diagnostic: `python src\wake_listener.py --diagnose --seconds 30`, speak with pauses,
   watch `DIAG:` lines (`dropped_frames` must stay 0, `ring_high_water_pct` small, `callback_us_max` far below 100000).
7. Only then copy `src\*.py` next to your `wake_listener.py` (overwriting it - that's what the backup is for), close the host
   app, start it again, and check the host still shows `SIMMU_READY`, `MIC_READY:WASAPI`, `WAKE`, `LANGUAGE:`, `SPEECH:`.

**Rollback**: close the host app, restore `wake_listener.py.bak` as `wake_listener.py`. The new modules/model are inert without
it (delete them if you like). To roll back only the gain change: set `"gain": {"mode": "legacy"}` in `simmu_audio.json`.
To restore live status lines (see "Behaviour changes") set `"segmenter": {"speculative_decode": false}`.

## Tests

**Recommended (one command, isolated, does not touch your existing Python or Simmu install):**

```
python tools/run_clean_tests.py
```
It creates `.venv-test` inside this folder, installs the pinned `requirements-dev.txt`, runs the package preflight, then all
73 tests. Needs internet only to download the pinned packages from PyPI. Delete `.venv-test` to remove everything.

**Or manually, in an environment of your choice:**
```
python -m pip install -r requirements-dev.txt     # numpy, scipy, onnxruntime, sounddevice, pytest, soundfile (pinned)
python tools/verify_package.py                    # checks files, SHA-256 of model/fixtures, packages, model loads
python -m pytest tests -v
```

If something is missing the suite now stops ONCE, before running any test, with a message naming the problem:

* `MISSING FILE: src/models/silero_vad.onnx` -> re-extract the ZIP, or `python tools/fetch_silero_model.py` (downloads the
  official silero-vad 6.2.3 wheel from PyPI, checks PyPI's SHA-256 and the model's pinned SHA-256, extracts only the model).
  Fully offline alternative: `pip download silero-vad==6.2.3 --no-deps` elsewhere, open the `.whl` as a zip and copy
  `silero_vad/data/silero_vad.onnx` to `src/models/`.
* `PACKAGES NOT IMPORTABLE: onnxruntime ...` -> `python -m pip install -r requirements-dev.txt` in the same Python you run pytest with.
* `CHECKSUM MISMATCH` -> a file was damaged or edited; re-extract.

(Earlier versions of this package had no preflight; with `onnxruntime` or the model missing, exactly 33 of 73 tests failed
and 40 passed, which looks like a broken package but is only the missing dependency.)

What the 73 tests cover: short / long / quiet speech, background noise (white noise at three levels, 120 Hz hum, 440 Hz tone,
click trains), speech in noise, pauses inside a sentence, speech resuming after a short pause, merge + cancel + re-decode,
wake-word holdoff, buffer overflow and recovery, "no audio loss while recognition is busy", resampling continuity, config
validation, privacy/static checks, AST-level proof that the wake path and ASR functions are unchanged, and an end-to-end run of the
new loop with a simulated wake. Speech fixtures: `tests/fixtures/README.txt`. Results of the final run: `TEST_RESULTS.txt`.

Performance: `python tools\bench.py` (VAD + segmentation CPU cost on your machine; my sandbox number is in `TEST_RESULTS.txt`).

## Behaviour changes you should know about (decisions for you)

1. **Status-line timing.** With `speculative_decode: true`, utterance lines (`DETECTING_LANGUAGE:`, `TRANSCRIBING:`, `LANGUAGE:`,
   `SPEECH:`) are held back until the utterance is committed, then printed in order as a burst. Content and format are identical,
   but a UI that shows "detecting language..." live during decode will see it later. `MODEL_*`/`LANGUAGE_MODEL_*` lines still pass
   through immediately. Set `speculative_decode: false` for the old live timing (you then lose the early-decode latency benefit).
2. **Latency (arithmetic, not measured on your PC).** With decode time *d*: old = 0.9 s + d; new = max(1.3 s, 0.6 s + d). New is
   faster whenever d > 0.4 s, slightly slower (up to 0.4 s) for near-instant decodes.
3. **Holdoff trade-off.** Speech that starts within 600 ms of the wake phrase's end is cut (that is the point); tune
   `post_wake_holdoff_ms`.
4. **Missing VAD model** -> message on stderr (`SIMMU_VAD_UNAVAILABLE: ...`) and exit code 2 instead of silently degrading.
5. `import sounddevice` moved from module top into `MicCapture.start()`; `--diagnose` runs without vosk.

## Known limitations / not verified (please read)

* **Not run with real hardware or real models.** I ran everything on a Linux sandbox (Python 3.12, 1 CPU core). NOT exercised:
  real WASAPI capture, Python 3.14, Windows, your Vosk / faster-whisper / IndicConformer models, `main()` end to end. The loop,
  wake path, segmenter, worker and protocol were tested with stubs and recorded speech fixtures only.
* **onnxruntime next to sherpa-onnx on Windows.** Both ship an `onnxruntime.dll`; coexisting in one process can fail depending on
  versions/import order. Your current script likely never imports PyPI `onnxruntime` (VAD was off). `tools\check_env.py` tests the
  combination before you deploy. If it fails, tell me - the fallback is a numpy-only Silero implementation (not built; extra work).
* Tested noise is synthetic (white, hum, tone, clicks). Real TV/music/crowd chatter and keyboard sounds can still trigger Silero.
* Quiet speech: tested down to about -48 dBFS peak (fixture scaled); below ~-52 dBFS it fragmented in my probes.
* The wake path still resamples each 100 ms block independently (original behaviour, deliberately left alone as requested).
* The original code never returns to wake mode after `WAKE` (host presumably restarts the process). Left unchanged; it also means
  that after a wake the microphone stays in segmentation mode until restart. Worth a look in a later phase.
* Speculation can waste one decode when speech resumes (cancelled jobs that already started cannot be aborted mid-decode).
* ASR backlog is unbounded; if decodes are much slower than speech, utterances queue (visible as `max_backlog` in worker stats).
* Language routing (Punjabi/Hindi/English problems 1-3, 5) is **not** addressed in this phase, by design.
