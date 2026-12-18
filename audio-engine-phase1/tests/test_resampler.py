import numpy as np
from scipy.signal import resample_poly

from resampler import StatefulDecimator


def tone(freq, seconds=1.0, rate=48000, amp=10000.0):
    t = np.arange(int(rate * seconds)) / rate
    return amp * np.sin(2 * np.pi * freq * t)


def test_chunked_equals_one_shot_for_awkward_chunk_sizes():
    rng = np.random.default_rng(1)
    x = rng.standard_normal(48000 * 3) * 3000
    ref = StatefulDecimator().process(x)
    for sizes in ([4800], [1536], [1, 2, 3, 7, 1000], [4799, 4801, 17]):
        d = StatefulDecimator()
        out, i, k = [], 0, 0
        while i < len(x):
            n = sizes[k % len(sizes)]
            out.append(d.process(x[i:i + n]))
            i += n
            k += 1
        out = np.concatenate(out)
        assert out.shape == ref.shape
        assert np.max(np.abs(out - ref)) < 1e-2      # float32 rounding only (signal is ~3000 rms)


def test_output_length_and_continuity_no_block_edge_clicks():
    d = StatefulDecimator()
    x = tone(1000, 2.0)
    out = np.concatenate([d.process(x[i:i + 4800]) for i in range(0, len(x), 4800)])
    assert len(out) == len(x) // 3
    # a clean tone has bounded sample-to-sample steps; a discontinuity at block edges would spike
    step = np.abs(np.diff(out[300:]))
    assert step.max() < 2 * np.sin(np.pi * 1000 / 16000) * 10000 * 1.05
    # and every 100 ms block edge (1600 output samples) is as smooth as the rest
    edges = [step[k - 300 - 1] for k in range(1600, len(out), 1600)]
    assert max(edges) <= step.max()


def test_frequency_response_passband_and_alias_rejection():
    def gain_db(freq):
        d = StatefulDecimator()
        y = d.process(tone(freq, 1.0))[1000:-1000]
        return 20 * np.log10(np.sqrt(np.mean(y ** 2)) / (10000 / np.sqrt(2)))
    for f in (300, 1000, 4000, 6000):
        assert abs(gain_db(f)) < 0.5, f
    for f in (9000, 12000, 20000):                   # above the 8 kHz output Nyquist -> must be gone
        assert gain_db(f) < -40, f


def test_matches_scipy_resample_poly_on_speech(jfk):
    x48 = resample_poly(jfk, 3, 1) * 32767
    ours = StatefulDecimator().process(x48)
    ref = resample_poly(x48, 1, 3)
    delay = (241 - 1) // 2 // 3                       # 40 output samples of FIR group delay
    a, b = ours[delay + 1000:len(ours) - 1000], ref[1000:len(ref) - delay - 1000]
    n = min(len(a), len(b))
    corr = np.corrcoef(a[:n], b[:n])[0, 1]
    assert corr > 0.999
