import numpy as np
import pytest

from config import FRAME_MS, EngineConfig, load_config, ms_to_frames
from conftest import RATE, _RNG, kinds, make_cfg, run_segmenter, seg16, silence16, to48


# ---------------------------------------------------------------- helpers
def compose(*parts):
    return np.concatenate(parts).astype(np.float32)


def speech_ms(events):
    return sum(e.info["speech_ms"] for e in kinds(events, "final"))


# ---------------------------------------------------------------- short / long speech
def test_short_speech_one_utterance_with_preroll_and_postroll(jfk):
    a = compose(silence16(0.5), seg16(jfk, 0.3, 2.3), silence16(2.5))
    ev, _ = run_segmenter(to48(a))
    finals = kinds(ev, "final")
    assert len(finals) == 1 and finals[0].info["reason"] == "endpoint"
    info = finals[0].info
    assert 1500 <= info["speech_ms"] <= 2100
    clip = finals[0].clip
    assert clip.dtype == np.int16 and clip.ndim == 2 and clip.shape[1] == 2
    dur = clip.shape[0] / RATE * 1000
    assert info["speech_ms"] + 200 <= dur <= info["speech_ms"] + 300 + 200 + 400   # + pre/post roll
    start = kinds(ev, "speech_start")[0]
    assert 250 <= start.info["preroll_ms"] <= 350                                   # ~300 ms pre-roll


def test_full_sentence_with_natural_pauses_stays_one_utterance(jfk):
    ev, _ = run_segmenter(to48(compose(silence16(0.3), jfk, silence16(2.5))))
    finals = kinds(ev, "final")
    assert len(finals) == 1                       # JFK clip has ~1 s internal pauses (< 1.3 s hard endpoint)
    assert finals[0].info["speech_ms"] >= 7000
    assert finals[0].clip.shape[0] / RATE >= 10.5


def test_min_speech_burst_is_dropped(jfk):
    burst = seg16(jfk, 0.9, 1.04)                 # ~140 ms of voiced audio
    ev, _ = run_segmenter(to48(compose(silence16(1.0), burst, silence16(2.0))))
    assert kinds(ev, "final") == []


def test_long_speech_is_split_at_internal_pause_and_loses_nothing(long_speech):
    audio = to48(compose(silence16(0.3), long_speech, silence16(2.5)))
    ev, _ = run_segmenter(audio)
    finals = kinds(ev, "final")
    assert len(finals) >= 2
    assert finals[0].info["reason"] == "max_length_pause"
    for f in finals:
        assert f.clip.shape[0] / RATE <= 20.0 + 0.5            # never beyond max (+ one frame of slack)
    # reference: same audio with the length cap lifted -> identical amount of detected speech
    ref_cfg = make_cfg(segmenter__max_utterance_ms=120000)
    ref_ev, _ = run_segmenter(audio, ref_cfg)
    assert len(kinds(ref_ev, "final")) == 1
    assert abs(speech_ms(ev) - speech_ms(ref_ev)) <= 0.04 * speech_ms(ref_ev)


# ---------------------------------------------------------------- quiet speech and noise
@pytest.mark.parametrize("scale", [0.3, 0.05, 0.02, 0.01, 0.005])
def test_quiet_speech_detected_and_gain_capped(jfk, scale):
    loud, _ = run_segmenter(to48(compose(silence16(0.3), jfk, silence16(2.5))))
    ev, _ = run_segmenter(to48(compose(silence16(0.3, 2.0), jfk, silence16(2.5, 2.0)), scale=scale))
    finals = kinds(ev, "final")
    assert len(finals) == 1
    assert speech_ms(ev) >= 0.8 * speech_ms(loud)
    g = finals[0].info["gain"]
    assert 1.0 <= g <= 4.0
    if scale <= 0.05:
        assert g == pytest.approx(4.0, abs=1e-6)               # quiet -> amplified, but never above 4x


def test_loud_speech_not_amplified_and_never_clips(jfk):
    ev, _ = run_segmenter(to48(compose(silence16(0.3), jfk, silence16(2.5)), scale=1.0))
    f = kinds(ev, "final")[0]
    assert f.info["gain"] == 1.0
    assert int(np.abs(f.clip.astype(np.int32)).max()) <= 32767


def test_capped_gain_matches_clip_levels(jfk):
    base = to48(compose(silence16(0.3), jfk, silence16(2.5)), scale=0.1)
    capped, _ = run_segmenter(base)
    legacy, _ = run_segmenter(base, make_cfg(gain__mode="legacy"))
    c, l = kinds(capped, "final")[0], kinds(legacy, "final")[0]
    assert l.info["gain"] == 1.0                                # legacy: segmenter leaves audio untouched
    n = min(len(c.clip), len(l.clip))
    ratio = np.sqrt(np.mean(c.clip[:n].astype(float) ** 2) / np.mean(l.clip[:n].astype(float) ** 2))
    assert ratio == pytest.approx(c.info["gain"], rel=0.02) and ratio <= 4.0 + 1e-6


def _noise(kind, seconds=30):
    n = 16000 * seconds
    t = np.arange(n) / 16000
    if kind == "white_rms300":
        return _RNG.standard_normal(n) * 300 / 32768
    if kind == "white_rms1500":
        return _RNG.standard_normal(n) * 1500 / 32768
    if kind == "white_rms30":
        return _RNG.standard_normal(n) * 30 / 32768
    if kind == "hum":
        return 0.05 * np.sin(2 * np.pi * 120 * t) + 0.03 * np.sin(2 * np.pi * 240 * t)
    if kind == "tone":
        return 0.1 * np.sin(2 * np.pi * 440 * t)
    if kind == "clicks":
        x = _RNG.standard_normal(n) * 100 / 32768
        for k in range(0, n, int(16000 * 0.7)):
            x[k:k + 40] += _RNG.standard_normal(40) * 0.3
        return x
    raise KeyError(kind)


@pytest.mark.parametrize("kind", ["white_rms30", "white_rms300", "white_rms1500", "hum", "tone", "clicks"])
def test_background_noise_alone_produces_no_utterance(kind):
    ev, seg = run_segmenter(to48(_noise(kind).astype(np.float32)))
    assert kinds(ev, "speech_start") == [] and kinds(ev, "final") == []


@pytest.mark.parametrize("snr_db", [20, 10, 5])
def test_speech_in_white_noise_is_detected(jfk, snr_db):
    sp = compose(silence16(1.0, 0), jfk, silence16(2.5, 0))
    srms = np.sqrt(np.mean(jfk ** 2))
    noisy = sp + (_RNG.standard_normal(len(sp)) * srms / 10 ** (snr_db / 20)).astype(np.float32)
    ev, _ = run_segmenter(to48(noisy))
    finals = kinds(ev, "final")
    assert len(finals) == 1 and finals[0].info["speech_ms"] >= 6000


# ---------------------------------------------------------------- pauses and resumed speech
def two_part(jfk, gap_s):
    a, b = seg16(jfk, 0.3, 2.25), seg16(jfk, 5.4, 7.65)
    return compose(silence16(0.4), a, silence16(gap_s), b, silence16(2.5)), len(a) / 16000 + gap_s + len(b) / 16000


def test_pause_shorter_than_soft_endpoint_is_invisible(jfk):
    audio, span = two_part(jfk, 0.40)
    ev, _ = run_segmenter(to48(audio))
    assert len(kinds(ev, "final")) == 1
    # only the single end-of-utterance speculation; nothing was started or cancelled inside the pause
    assert len(kinds(ev, "speculate")) == 1 and kinds(ev, "cancel") == []


def test_speech_resuming_after_soft_endpoint_cancels_and_merges(jfk):
    audio, span = two_part(jfk, 0.90)
    ev, _ = run_segmenter(to48(audio))
    spec, canc, fin = kinds(ev, "speculate"), kinds(ev, "cancel"), kinds(ev, "final")
    assert len(spec) == 2 and len(canc) == 1 and len(fin) == 1          # 1st speculation cancelled
    assert canc[0].rev == spec[0].rev
    assert fin[0].info["spec_rev"] == spec[1].rev                       # final commits the NEW speculation
    assert fin[0].clip.shape[0] / RATE >= 0.97 * span                   # complete merged utterance
    assert fin[0].info["speech_ms"] >= 3500


def test_pause_longer_than_hard_endpoint_makes_two_utterances(jfk):
    audio, _ = two_part(jfk, 1.80)
    ev, _ = run_segmenter(to48(audio))
    fin = kinds(ev, "final")
    assert len(fin) == 2 and all(f.info["reason"] == "endpoint" for f in fin)
    assert fin[0].info["spec_rev"] is not None                          # decode already under way


def test_speculation_can_be_disabled(jfk):
    audio, _ = two_part(jfk, 1.80)
    ev, _ = run_segmenter(to48(audio), make_cfg(segmenter__speculative_decode=False))
    assert kinds(ev, "speculate") == [] and len(kinds(ev, "final")) == 2
    assert all(f.info["spec_rev"] is None for f in kinds(ev, "final"))


def test_chunk_size_independence(jfk):
    audio = to48(compose(silence16(0.3), jfk, silence16(2.5)))
    ref, _ = run_segmenter(audio, chunk=4800)
    for chunk in (480, 1000, 1536, 7777):
        ev, _ = run_segmenter(audio, chunk=chunk)
        assert [e.kind for e in ev] == [e.kind for e in ref]
        assert kinds(ev, "final")[0].clip.shape == kinds(ref, "final")[0].clip.shape


# ---------------------------------------------------------------- wake holdoff
def test_post_wake_holdoff_discards_wake_phrase_tail(jfk):
    leak = seg16(jfk, 0.35, 0.85)                                       # 0.5 s of speech inside the holdoff
    audio = to48(compose(silence16(0.05), leak, silence16(2.5)))
    ev_no, _ = run_segmenter(audio, holdoff_ms=0)
    assert len(kinds(ev_no, "final")) == 1                              # control: it WOULD be transcribed
    ev, seg = run_segmenter(audio, holdoff_ms=600)
    assert kinds(ev, "final") == [] and kinds(ev, "speech_start") == []
    assert seg.stats["holdoff_frames_dropped"] == ms_to_frames(600)


def test_holdoff_does_not_leak_into_preroll_and_speech_after_it_is_kept(jfk):
    # wake tail 0.05-0.55 s, command speech starts at 0.80 s (after the 600 ms holdoff)
    audio = to48(compose(silence16(0.05), seg16(jfk, 0.35, 0.85), silence16(0.30),
                         seg16(jfk, 5.4, 7.65), silence16(2.5)))
    ev, _ = run_segmenter(audio, holdoff_ms=600)
    end = kinds(ev, "holdoff_end")[0]
    fin = kinds(ev, "final")
    assert len(fin) == 1 and fin[0].info["speech_ms"] >= 1800
    start = kinds(ev, "speech_start")[0]
    assert start.t_ms - start.info["preroll_ms"] >= end.t_ms - FRAME_MS - 1     # pre-roll stops at holdoff end
    assert start.info["preroll_ms"] <= 330


# ---------------------------------------------------------------- audio loss inside the segmenter
def test_gap_mid_utterance_finalizes_and_recovers(jfk):
    from segmenter import Segmenter
    from silero_vad import SileroVAD
    cfg = make_cfg()
    seg = Segmenter(cfg, SileroVAD(cfg.vad.model_path))
    seg.start_active(0)
    a = to48(compose(silence16(0.3), seg16(jfk, 0.3, 2.25)))
    ev = []
    for i in range(0, len(a), 4800):
        ev += seg.feed(a[i:i + 4800])
    assert kinds(ev, "speech_start") and not kinds(ev, "final")         # utterance in progress
    b = to48(compose(silence16(2.0), seg16(jfk, 5.4, 7.65), silence16(2.5)))
    ev2 = seg.feed(b[:4800], gap_frames=96000)                          # 2 s of audio was lost
    for i in range(4800, len(b), 4800):
        ev2 += seg.feed(b[i:i + 4800])
    ev2 += seg.flush()
    assert [e.kind for e in ev2][:2] == ["gap", "final"]
    assert kinds(ev2, "final")[0].info["reason"] == "gap"
    later = kinds(ev2, "final")[1:]
    assert len(later) == 1 and later[0].info["speech_ms"] >= 1800       # next utterance is clean


def test_segmenter_ignores_audio_until_activated(jfk):
    from segmenter import Segmenter
    from silero_vad import SileroVAD
    cfg = make_cfg()
    seg = Segmenter(cfg, SileroVAD(cfg.vad.model_path))
    assert seg.feed(to48(jfk[:16000])) == [] and seg.stats["frames"] == 0   # wake mode: nothing processed


# ---------------------------------------------------------------- config validation
def test_default_config_matches_requested_parameters():
    c = make_cfg()
    assert (c.vad.start_threshold, c.vad.stop_threshold) == (0.5, 0.35)
    s = c.segmenter
    assert (s.preroll_ms, s.min_speech_ms, s.soft_endpoint_ms, s.hard_endpoint_ms,
            s.max_utterance_ms, s.post_wake_holdoff_ms) == (300, 300, 600, 1300, 20000, 600)
    assert c.gain.max_gain == 4.0 and c.capture.sample_rate == 48000


@pytest.mark.parametrize("bad", [
    {"gain": {"max_gain": 5.0}}, {"gain": {"mode": "turbo"}},
    {"segmenter": {"soft_endpoint_ms": 1500}}, {"vad": {"start_threshold": 0.3}},
    {"capture": {"sample_rate": 44100}}, {"segmenter": {"nonsense": 1}}, {"nothing": {}},
    {"segmenter": {"min_speech_ms": "300"}}])
def test_invalid_config_is_rejected(tmp_path, bad):
    import json
    p = tmp_path / "c.json"
    p.write_text(json.dumps(bad))
    with pytest.raises(ValueError):
        load_config(str(p), app_dir=tmp_path)


def test_config_overrides_are_applied(tmp_path):
    import json
    p = tmp_path / "c.json"
    p.write_text(json.dumps({"segmenter": {"hard_endpoint_ms": 1800}, "vad": {"model_path": "x.onnx"}}))
    c = load_config(str(p), app_dir=tmp_path)
    assert c.segmenter.hard_endpoint_ms == 1800 and c.vad.model_path == "x.onnx"
    assert load_config(app_dir=tmp_path).vad.model_path.endswith("models" + __import__("os").sep + "silero_vad.onnx")
