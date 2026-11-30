"""clap_sync.find_claps: three loud claps after record are found; speech-shaped onsets are not.

Run from the project root:  python -m pytest tools/tests/test_clap_sync.py -q
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import clap_sync  # noqa: E402

SR = clap_sync.SR
rng = np.random.default_rng(7)


def silence(secs):
    return rng.normal(0, 1e-4, int(secs * SR)).astype(np.float32)


def put(x, t, burst):
    i = int(t * SR)
    x[i:i + len(burst)] += burst


def gated_clap(peak_db=-2.0, ms=6):
    """A clap after noise suppression and a gate: low-pitched, a few ms, then nothing."""
    n = SR * ms // 1000
    tt = np.arange(n) / SR
    return (10 ** (peak_db / 20) * np.sin(2 * np.pi * 900 * tt) * np.hanning(n)).astype(np.float32)


def broadband_clap(ms=30):
    """A loud clap on a clean mic: white noise near clipping (about -5 dBFS over the first ms), decaying fast."""
    n = SR * ms // 1000
    env = np.exp(-np.arange(n) / (SR * 0.004))
    return np.clip(1.2 * rng.uniform(-1, 1, n) * env, -1, 1).astype(np.float32)


def word(peak_db=-16.0, ms=250, f=180):
    """A voiced word: a tone with a fast start and a slow end."""
    n = SR * ms // 1000
    tt = np.arange(n) / SR
    env = np.minimum(1, tt / 0.01) * np.exp(-tt / 0.15)
    return (10 ** (peak_db / 20) * np.sin(2 * np.pi * f * tt) * env).astype(np.float32)


def times(found):
    return [round(t, 2) for t, _ in found]


def test_gated_claps_found():
    x = silence(8)
    for t in (2.0, 2.9, 3.8):
        put(x, t, gated_clap())
    assert times(clap_sync.find_claps(x)) == [2.0, 2.9, 3.8]


def test_broadband_claps_found():
    x = silence(8)
    for t in (1.5, 2.4):
        put(x, t, broadband_clap())
    assert times(clap_sync.find_claps(x)) == [1.5, 2.4]


def test_quiet_gate_sharp_onsets_are_not_claps():
    # the same sharp shape as a gated clap, at speech level (-16 to -30 dBFS): a gated word start, not a clap
    x = silence(8)
    for t, db in ((2.0, -16), (2.7, -22), (3.5, -30)):
        put(x, t, gated_clap(db))
    assert clap_sync.find_claps(x) == []
    assert times(clap_sync.find_claps(x, floor=-35)) == [2.0, 2.7, 3.5]   # a quiet mic lowers the floor


def test_words_are_not_claps():
    x = silence(10)
    for k in range(12):
        put(x, 1 + 0.7 * k, word(-10 if k % 3 == 0 else -18))
    assert clap_sync.find_claps(x) == []


def test_lone_clap_is_not_a_group():
    x = silence(8)
    put(x, 3.0, gated_clap())
    assert clap_sync.find_claps(x) == []
