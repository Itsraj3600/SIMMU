from pathlib import Path
from datetime import datetime
p=Path(r"C:\Users\Kirat\AppData\Local\KIRXT\Simmu\wake_listener.py")
s=p.read_text(encoding="utf-8-sig")
old='''def transcribe_mixed(samples):
    """Multilingual fallback, invoked only when the language detector is uncertain."""
    mono = np.mean(samples, axis=1).astype(np.float32)
    mono = resample_poly(mono, 1, 3).astype(np.float32)
    peak = float(np.max(np.abs(mono))) if mono.size else 0.0
    if peak > 0:
        mono = np.clip(mono * min(12.0, 12000.0 / max(peak, 1.0)) / 32768.0, -1.0, 1.0)
    segments, info = language_detector.transcribe(
        mono, language=None, task="transcribe", multilingual=True,
        beam_size=1, best_of=1, temperature=0.0, vad_filter=False,
        condition_on_previous_text=False
    )
    return " ".join(seg.text.strip() for seg in segments if seg.text.strip()).strip()
'''
new='''def transcribe_mixed(samples):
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
'''
if old not in s: raise SystemExit("Could not locate transcribe_mixed block; no changes made")
s=s.replace(old,new)
old2='''            use_mixed = len(candidate_codes) >= 2 and lang_probability < 0.82
            if use_mixed:
                print("MIXED_LANGUAGE_FALLBACK:whisper", flush=True)
            print("TRANSCRIBING:" + ("mixed" if use_mixed else language), flush=True)
            try:
                phrase = transcribe_mixed(clip) if use_mixed else transcribe(clip, language)
                if phrase:
                    print("LANGUAGE:" + ("mixed" if use_mixed else language), flush=True)
                    print("SPEECH:" + phrase, flush=True)
'''
new2='''            duration = len(clip) / RATE_IN
            use_mixed = duration > 2.8 or (len(candidate_codes) >= 2 and lang_probability < 0.90)
            if use_mixed:
                print("MIXED_LANGUAGE_MODE:chunked", flush=True)
            print("TRANSCRIBING:" + ("mixed" if use_mixed else language), flush=True)
            try:
                phrase = transcribe_code_switched(clip) if use_mixed else transcribe(clip, language)
                if phrase:
                    print("LANGUAGE:" + ("mixed" if use_mixed else language), flush=True)
                    print("SPEECH:" + phrase, flush=True)
'''
if old2 not in s: raise SystemExit("Could not locate routing block; no changes made")
backup=p.with_name("wake_listener.py.pre-chunked-"+datetime.now().strftime("%Y%m%d-%H%M%S")+".bak")
backup.write_text(s,encoding="utf-8")
p.write_text(s,encoding="utf-8")
compile(s,str(p),"exec")
print("BACKUP="+str(backup))
print("UPDATED_AND_COMPILED")
