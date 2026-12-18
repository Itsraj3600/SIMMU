import threading
import time

import numpy as np

from ring_buffer import RingBuffer


def frames(start, n):
    a = (np.arange(start, start + n) % 30000).astype(np.int16)
    return np.column_stack((a, a))


def test_basic_roundtrip_and_wraparound():
    rb = RingBuffer(1000)
    seq = 0
    for _ in range(30):                          # many wraps of the 1000-frame ring
        rb.write(frames(seq, 300))
        blk, gap = rb.read(300, timeout=1)
        assert gap == 0 and np.array_equal(blk, frames(seq, 300))
        seq += 300
    s = rb.stats()
    assert s.dropped_frames == 0 and s.frames_written == s.frames_read == 9000


def test_read_timeout_and_close_unblocks():
    rb = RingBuffer(1000)
    t0 = time.time()
    assert rb.read(100, timeout=0.1) is None and time.time() - t0 < 1.0
    res = []
    th = threading.Thread(target=lambda: res.append(rb.read(100, timeout=5)))
    th.start()
    time.sleep(0.1)
    rb.close()
    th.join(2)
    assert res == [None]


def test_overflow_drops_oldest_counts_and_flags_gap():
    rb = RingBuffer(1000)
    for i in range(30):                          # 3000 frames into a 1000-frame ring, nobody reading
        rb.write(frames(i * 100, 100))
    s = rb.stats()
    assert s.dropped_frames == 2000 and s.overflow_events >= 1 and s.fill_frames == 1000
    blk, gap = rb.read(1000, timeout=1)
    assert gap == 2000                           # discontinuity reported before this block
    assert np.array_equal(blk, frames(2000, 1000))   # newest audio survived, oldest was dropped
    blk2, gap2 = (rb.write(frames(3000, 100)), rb.read(100, timeout=1))[1]
    assert gap2 == 0 and np.array_equal(blk2, frames(3000, 100))   # recovered: clean continuation


def test_single_write_larger_than_ring():
    rb = RingBuffer(500)
    lost = rb.write(frames(0, 1200))
    assert lost == 700
    blk, gap = rb.read(500, timeout=1)
    assert gap == 700 and np.array_equal(blk, frames(700, 500))


def test_threaded_producer_consumer_no_loss_no_reorder():
    rb = RingBuffer(48000 * 5)
    total_blocks = 400

    def producer():
        for i in range(total_blocks):
            rb.write(frames(i * 480, 480))
            if i % 20 == 0:
                time.sleep(0.001)

    th = threading.Thread(target=producer)
    th.start()
    got = []
    while len(got) < total_blocks:
        r = rb.read(480, timeout=2)
        assert r is not None
        blk, gap = r
        assert gap == 0
        got.append(blk)
    th.join()
    out = np.concatenate(got)
    assert np.array_equal(out, frames(0, total_blocks * 480))
    assert rb.stats().dropped_frames == 0
