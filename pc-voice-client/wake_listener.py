import json, queue, re, sys, time
from pathlib import Path
import numpy as np
from scipy.signal import resample_poly

# ---- PHASE 1 (audio engine): --diagnose runs capture + segmentation only (no wake, no ASR, no audio saved)
if __name__ == "__main__" and "--diagnose" in sys.argv:
    from diagnose import main as _diagnose_main
    raise SystemExit(_diagnose_main([a for a in sys.argv[1:] if a != "--diagnose"]))

from vosk import Model, KaldiRecognizer
from audio_utils import condition_peak, condition_rms
from config import load_config
from pipeline import ActiveEngine, AsrWorker, StdoutGate
from ring_buffer import RingBuffer
from audio_capture import MicCapture
from segmenter import Segmenter
from silero_vad import SileroVAD

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

APP_DIR = Path(r"C:\Users\Kirat\AppData\Local\KIRXT\Simmu")
INDIC_DIR = APP_DIR / "indicconformer-test"
VOSK_DIR = APP_DIR / "models" / "vosk-model-small-en-us-0.15"
RATE_IN, RATE_ASR, DEVICE = 48000, 16000, 12
BLOCK = 4800
WAKE_PHRASES = {"hi simmu", "hey simmu", "simmu", "simu", "simi", "hey see moo", "see moo", "see mu", "sim moo", "hey simi", "hi see moo", "hi simi", "hey simu", "hi simu"}
mode = "wake"
wake_model = None
wake_rec = None
english_rec = None
language_detector = None
indic_recognizers = {}
GAIN_MODE = "capped"   # set from config at startup ("capped" or "legacy")


def make_wake_rec():
    global wake_model
    if wake_model is None:
        wake_model = Model(str(VOSK_DIR))
    rec = KaldiRecognizer(wake_model, RATE_ASR, json.dumps(sorted(WAKE_PHRASES | {"[unk]"})))
    rec.SetWords(True)
    return rec

def detect_language(samples):
    global language_detector
    from faster_whisper import WhisperModel
    if language_detector is None:
        print("LANGUAGE_MODEL_LOADING:offline-whisper-small", flush=True)
        language_detector = WhisperModel("small", device="cpu", compute_type="int8")
        print("LANGUAGE_MODEL_READY", flush=True)
    mono = np.mean(samples, axis=1).astype(np.float32)
    mono = resample_poly(mono, 1, 3).astype(np.float32)
    mono = condition_peak(mono, GAIN_MODE)  # PHASE 1: capped gain; gain.mode="legacy" restores the old 12x
    # Use Whisper's encoder-only language detector: no second transcription pass.
    probe = mono[:min(len(mono), RATE_ASR * 4)]
    detected, probability, candidates = language_detector.detect_language(
        audio=probe,
        language_detection_segments=1,
        language_detection_threshold=0.35
    )
    code = (detected or "").lower()
    mapped = {"pa": "punjabi", "hi": "hindi", "en": "english"}.get(code, "punjabi")
    print(f"LANGUAGE_DETECTED:{mapped}:{probability:.2f}", flush=True)
    return mapped, probability, candidates

def transcribe_mixed(samples):
    """Whisper fallback for short/uncertain speech; preserve original language."""
    mono = np.mean(samples, axis=1).astype(np.float32)
    mono = resample_poly(mono, 1, 3).astype(np.float32)
    mono = condition_peak(mono, GAIN_MODE)  # PHASE 1: capped gain; gain.mode="legacy" restores the old 12x
    segments, info = language_detector.transcribe(
        mono, language=None, task="transcribe", multilingual=True,
        beam_size=3, best_of=2, temperature=0.0, vad_filter=False,
        condition_on_previous_text=False,
        initial_prompt="Transcribe verbatim. Preserve every spoken language, code-switching, and original script. Do not translate or paraphrase."
    )
    return " ".join(seg.text.strip() for seg in segments if seg.text.strip()).strip()

def transcribe_code_switched(samples):
    """Detect and transcribe short consecutive language sections independently."""
    mono = np.mean(samples, axis=1).astype(np.float32)
    mono = resample_poly(mono, 1, 3).astype(np.float32)
    chunk_size = int(RATE_ASR * 2.4)
    min_tail = int(RATE_ASR * 0.85)
    if len(mono) <= chunk_size + min_tail:
        return transcribe_mixed(samples)
    chunks = [mono[i:i + chunk_size] for i in range(0, len(mono), chunk_size)]
    if len(chunks) > 1 and len(chunks[-1]) < min_tail:
        chunks[-2] = np.concatenate((chunks[-2], chunks[-1]))
        chunks.pop()
    outputs = []
    for index, chunk in enumerate(chunks):
        pcm = np.clip(chunk, -32768, 32767).astype(np.int16)
        chunk_samples = np.column_stack((pcm, pcm))
        try:
            lang, confidence, candidates = detect_language(chunk_samples)
            supported = {c for c, score in (candidates or []) if c in {"pa", "hi", "en"} and score >= 0.10}
            if confidence < 0.48 or (len(supported) >= 2 and confidence < 0.72):
                piece = transcribe_mixed(chunk_samples)
                print(f"MIXED_CHUNK:{index}:whisper", flush=True)
            else:
                piece = transcribe(chunk_samples, lang)
                print(f"MIXED_CHUNK:{index}:{lang}", flush=True)
        except Exception as exc:
            print("MIXED_CHUNK_ERROR:" + type(exc).__name__, flush=True)
            piece = transcribe_mixed(chunk_samples)
        if piece:
            words = piece.split()
            if outputs and words:
                prev = outputs[-1].split()
                overlap = 0
                for n in range(min(4, len(prev), len(words)), 0, -1):
                    if [x.casefold() for x in prev[-n:]] == [x.casefold() for x in words[:n]]:
                        overlap = n
                        break
                piece = " ".join(words[overlap:])
            if piece:
                outputs.append(piece)
    return " ".join(outputs).strip()

def get_indic(language):
    import sherpa_onnx
    key = "pa" if language == "punjabi" else "hi"
    if key not in indic_recognizers:
        print("MODEL_LOADING:" + language, flush=True)
        indic_recognizers[key] = sherpa_onnx.OfflineRecognizer.from_nemo_ctc(
            model=str(INDIC_DIR / f"{key}-model.int8.onnx"),
            tokens=str(INDIC_DIR / "tokens.txt"),
            num_threads=6,
            decoding_method="greedy_search"
        )
        print("MODEL_READY:" + language, flush=True)
    return indic_recognizers[key]

def transcribe(samples, language):
    mono = np.mean(samples, axis=1).astype(np.float32)
    mono = resample_poly(mono, 1, 3).astype(np.float32)
    rms = float(np.sqrt(np.mean(mono * mono))) if mono.size else 0.0
    if rms < 1:
        return ""
    normalized = condition_rms(mono, rms, GAIN_MODE)  # PHASE 1: capped gain; legacy mode = old 12x
    if language == "english":
        global english_rec
        if english_rec is None:
            english_rec = KaldiRecognizer(wake_model, RATE_ASR)
            english_rec.SetWords(True)
        pcm = np.clip(normalized * 32768.0, -32768, 32767).astype(np.int16).tobytes()
        english_rec.Reset()
        english_rec.AcceptWaveform(pcm)
        return json.loads(english_rec.FinalResult()).get("text", "").strip()
    recognizer = get_indic(language)
    stream = recognizer.create_stream()
    stream.accept_waveform(RATE_ASR, normalized)
    recognizer.decode_stream(stream)
    return stream.result.text.strip()

def is_wake(text):
    clean = re.sub(r"[^a-z ]", "", text.lower())
    clean = " ".join(clean.split())
    return clean in WAKE_PHRASES or clean in {"simmu", "simu", "simi", "see moo", "see mu", "sim moo"}


def process_clip(clip):
    """Language detection + transcription of one finished utterance.

    The body below is the original active-mode branch, moved verbatim into a function so it can
    run on the ASR worker thread (the audio loop no longer blocks while it runs).
    """
    if len(clip) < int(0.35 * RATE_IN):
        return
    print("DETECTING_LANGUAGE:offline", flush=True)
    try:
        language, lang_probability, lang_candidates = detect_language(clip)
    except Exception as exc:
        print("LANGUAGE_DETECTION_ERROR:" + type(exc).__name__ + ":" + str(exc)[:120], flush=True)
        language, lang_probability, lang_candidates = "punjabi", 0.0, []
    try:
        candidate_codes = {code for code, score in (lang_candidates or []) if code in {"pa", "hi", "en"} and score >= 0.12}
    except Exception:
        candidate_codes = set()
    use_mixed = len(candidate_codes) >= 2 and lang_probability < 0.82
    if use_mixed:
        print("MIXED_LANGUAGE_FALLBACK:whisper", flush=True)
    print("TRANSCRIBING:" + ("mixed" if use_mixed else language), flush=True)
    try:
        phrase = transcribe_mixed(clip) if use_mixed else transcribe(clip, language)
        if phrase:
            print("LANGUAGE:" + ("mixed" if use_mixed else language), flush=True)
            print("SPEECH:" + phrase, flush=True)
    except Exception as exc:
        print("ASR_ERROR:" + type(exc).__name__ + ":" + str(exc)[:180], flush=True)


def run_loop(ring, engine, cfg, should_stop=lambda: False):
    """Audio loop. Wake-word handling is byte-for-byte the original logic; active mode now feeds
    the segmenter instead of the old RMS gate."""
    global mode, wake_rec
    block = cfg.capture.block_frames
    while not should_stop():
        got = ring.read(block, timeout=cfg.capture.read_timeout_s)
        if got is None:
            continue
        samples, gap = got
        if mode == "wake":
            mono = np.mean(samples.astype(np.float32), axis=1)
            pcm = resample_poly(mono, 1, 3).astype(np.int16).tobytes()
            if wake_rec.AcceptWaveform(pcm):
                phrase = json.loads(wake_rec.Result()).get("text", "").strip()
                if is_wake(phrase):
                    mode = "active"
                    print("WAKE", flush=True)
                    wake_rec = None
                    engine.start_active()      # PHASE 1: ~600 ms holdoff, then segmentation begins
            continue
        engine.feed(samples, gap)


def parse_args(argv=None):
    import argparse
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--config", default=None)
    parser.add_argument("--active", action="store_true")
    args, _unknown = parser.parse_known_args(argv)
    return args


def main(argv=None):
    global GAIN_MODE, wake_rec, mode
    args = parse_args(argv)
    cfg = load_config(args.config, app_dir=APP_DIR)
    GAIN_MODE = cfg.gain.mode
    gate = StdoutGate(sys.stdout)
    sys.stdout = gate

    print("SIMMU_LOCAL_WAKE_LOADING", flush=True)
    wake_rec = make_wake_rec()
    try:
        vad = SileroVAD(cfg.vad.model_path, cfg.vad.onnx_threads)
    except Exception as exc:                            # fail fast, details on stderr only
        print("SIMMU_VAD_UNAVAILABLE: " + str(exc), file=sys.stderr, flush=True)
        raise SystemExit(2)
    print("SIMMU_READY · LOCAL WAKE · LOCAL INDICCONFORMER PA/HI · LOCAL ENGLISH", flush=True)

    ring = RingBuffer(int(cfg.capture.ring_seconds * cfg.capture.sample_rate), cfg.capture.channels)
    worker = AsrWorker(process_clip, gate)
    engine = ActiveEngine(cfg, Segmenter(cfg, vad), worker)
    mode = "active" if args.active else "wake"
    if args.active:
        engine.start_active()
        print("SIMMU_ACTIVE_READY", flush=True)
    capture = MicCapture(cfg.capture, ring)
    try:
        with capture:
            print("MIC_READY:WASAPI", flush=True)
            run_loop(ring, engine, cfg)
    except KeyboardInterrupt:
        pass
    finally:
        worker.stop()


if __name__ == "__main__":
    main()
