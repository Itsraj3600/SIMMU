import json, queue, re, sys, time
from pathlib import Path
import numpy as np
import sounddevice as sd
from scipy.signal import resample_poly
from vosk import Model, KaldiRecognizer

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
audio = queue.Queue(maxsize=80)
mode = "wake"
wake_model = None
wake_rec = None
english_rec = None
language_detector = None
indic_recognizers = {}

def callback(indata, frames, time_info, status):
    try:
        audio.put_nowait(bytes(indata))
    except queue.Full:
        pass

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
    peak = float(np.max(np.abs(mono))) if mono.size else 0.0
    if peak > 0:
        mono = np.clip(mono * min(12.0, 12000.0 / max(peak, 1.0)) / 32768.0, -1.0, 1.0)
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
    peak = float(np.max(np.abs(mono))) if mono.size else 0.0
    if peak > 0:
        mono = np.clip(mono * min(12.0, 12000.0 / max(peak, 1.0)) / 32768.0, -1.0, 1.0)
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
    gain = min(12.0, 3000.0 / rms)
    normalized = np.clip(mono * gain / 32768.0, -1.0, 1.0).astype(np.float32)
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

print("SIMMU_LOCAL_WAKE_LOADING", flush=True)
wake_rec = make_wake_rec()
print("SIMMU_READY · LOCAL WAKE · LOCAL INDICCONFORMER PA/HI · LOCAL ENGLISH", flush=True)

with sd.RawInputStream(samplerate=RATE_IN, blocksize=BLOCK, device=DEVICE,
                       dtype="int16", channels=2, callback=callback):
    print("MIC_READY:WASAPI", flush=True)
    active_chunks = []
    speaking = False
    silence_blocks = 0
    speech_blocks = 0
    while True:
        raw = audio.get()
        samples = np.frombuffer(raw, dtype=np.int16).reshape(-1, 2)
        if mode == "wake":
            mono = np.mean(samples.astype(np.float32), axis=1)
            pcm = resample_poly(mono, 1, 3).astype(np.int16).tobytes()
            if wake_rec.AcceptWaveform(pcm):
                phrase = json.loads(wake_rec.Result()).get("text", "").strip()
                if is_wake(phrase):
                    mode = "active"
                    print("WAKE", flush=True)
                    wake_rec = None
            continue

        rms = float(np.sqrt(np.mean(samples.astype(np.float32) ** 2)))
        if rms >= 150:
            speaking = True
            silence_blocks = 0
            speech_blocks += 1
            active_chunks.append(samples.copy())
        elif speaking:
            active_chunks.append(samples.copy())
            silence_blocks += 1

        if speaking and (silence_blocks >= 9 or speech_blocks >= 150):
            clip = np.concatenate(active_chunks, axis=0)
            speaking = False
            active_chunks = []
            silence_blocks = 0
            speech_blocks = 0
            if len(clip) < int(0.35 * RATE_IN):
                continue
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



