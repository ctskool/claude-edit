"""Audio equivalence on the first edit. No GPU, recordings or model downloads required."""
from pathlib import Path
import sys

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import rawcut as rc

SR = rc.SR


def reference_mix(a, b, lag):
    """The original rectangular filter over every overlapping sample."""
    lo = max(0, -lag)
    hi = min(len(a), len(b) - lag)
    out = a.astype(np.float32)
    seg = b[lo + lag:hi + lag].astype(np.float32)
    ref = a[lo:hi].mean(1).astype(np.float32)
    sm = seg.mean(1)
    gain = float((ref * sm).sum() / ((sm * sm).sum() + 1e-9))
    seg *= gain
    n = (hi - lo) // SR

    def energy(x):
        return np.sqrt((x[:n * SR].reshape(n, SR) ** 2).mean(1)) + 1.0

    use_own = np.repeat(energy(sm * gain) > 2.0 * energy(ref), SR)
    pad = np.r_[use_own, np.zeros(hi - lo - n * SR)].astype(np.float32)
    weights = np.convolve(pad, np.ones(960) / 960, "same")[:, None]
    out[lo:hi] = seg * (1 - weights) + out[lo:hi] * weights
    return (np.clip(np.round(out), -32768, 32767).astype("<i2").tobytes(),
            gain, int(weights.sum() / SR))


@pytest.mark.parametrize("lag,tail,own", [
    (0, 0, ()), (-101, 237, (0,)), (613, 0, (1,)), (0, 1201, (1, 2)),
    (231, 0, (0, 3)), (0, 479, (3,)), (-53, 480, (3,)), (1, 481, (3,))
])
def test_level_match_desktop_audio_and_crossfades(lag, tail, own):
    rng = np.random.default_rng(466)
    a = rng.integers(-32768, 32768, (4 * SR + tail + abs(lag), 2), dtype=np.int16)
    main = np.roll(a, lag, axis=0)
    for sec in own:
        start = max(0, -lag) + sec * SR
        a[start:start + SR] //= 30
    a.setflags(write=False)
    main.setflags(write=False)
    assert rc.mix_track(a, main, lag) == reference_mix(a, main, lag)


def test_stereo_means_and_decimation():
    rng = np.random.default_rng(441)
    signed = rng.integers(-32768, 32768, (3 * SR + 7, 2), dtype=np.int16)
    signed[:4] = [[-32768, -32768], [32767, 32767], [-32768, 32767], [32767, -32768]]
    np.testing.assert_array_equal(rc.stereo_mean(signed, np.float64), signed.mean(1))
    for src in [signed.astype(np.float32) / 32768, signed.astype(np.float64) / 32768,
                signed[:, :1].astype(np.float32) / 32768]:
        assert rc.guide_mono(src).tobytes() == src.mean(1)[::3].tobytes()


def test_guide_matches_the_original_bits_at_faded_joins():
    # Fading two negative channels produces -0.0 at each endpoint.
    part = np.full((1600, 2), -0.25, np.float32)
    rc.fade_join(part)
    assert np.signbit(part[[0, -1]]).all() and not part[[0, -1]].any()
    edited = np.concatenate([part, part, part])
    assert rc.guide_mono(edited).tobytes() == edited.mean(1)[::3].tobytes()


@pytest.mark.parametrize("channels", [1, 2])
def test_all_cut_energy_values_and_tail(tmp_path, channels):
    rng = np.random.default_rng(977)
    x = rng.normal(0, .04, (480 * 12003 + 211, channels)).astype(np.float32)
    path = str(tmp_path / "a48.wav")
    rc.write_wav(path, x, SR)
    orig = rc.read_wav(path)[0].mean(1)
    frames = orig[:len(orig) // 480 * 480].reshape(-1, 480)
    db = 20 * np.log10(np.sqrt((frames ** 2).mean(1)) + 1e-9)
    secs, levels = rc.cut_energy(tmp_path)
    assert secs == len(orig) / SR
    assert levels.tobytes() == np.convolve(db, np.ones(3) / 3, "same").tobytes()


def retained_breaths(q, keeps, minimum):
    """An eligible run after the stock guards, before any word can shorten it."""
    result = []
    for lo, hi in keeps:
        start = int(lo * 100)
        top = min(len(q), int(hi * 100))
        active = np.r_[False, q[start:top], False]
        for a, b in np.flatnonzero(np.diff(active)).reshape(-1, 2):
            u, v = (a + start) / 100, (b + start) / 100
            if b - a >= 18 and u > lo + .05 and v < hi - .05 and v - .04 - (u + .05) >= minimum:
                result.append((u + .05, v - .04))
    return result


@pytest.mark.parametrize("minimum", [.06, .09, .15, .30, .46])
def test_short_quiet_runs_and_voiced_gaps(tmp_path, minimum):
    rng = np.random.default_rng(763)
    audio = rng.normal(0, .002, 9 * 16000 + 418).astype(np.float32)
    # A quiet but voiced interval must still split the candidate breath.
    audio[36000:39500] = .008 * np.sin(np.arange(3500) * 2 * np.pi / 100)
    path = str(tmp_path / "a16.wav")
    rc.write_wav(path, audio, 16000)
    x = rc.read_wav(path)[0][:, 0]
    n = (len(x) - 640) // 160
    rms = np.full(n, -16.0)
    for i, length in enumerate((16, 17, 18, 19, 37, 38, 39, 40, 65, 71)):
        rms[i * 84 + 12:i * 84 + 12 + length] = -52.0
    rms[197:291] = -52.0
    keeps = [(0, 3.22), (3.23, 4.12), (4.39, 9.02)]
    frames = np.lib.stride_tricks.sliding_window_view(x, 640)[np.arange(n) * 160]
    spectrum = np.fft.rfft(frames - frames.mean(1, keepdims=True), n=1280, axis=1)
    ac = np.fft.irfft(np.abs(spectrum) ** 2, axis=1)[:, :640]
    vo = (ac / (ac[:, :1] + 1e-9))[:, 53:229].max(1).astype(np.float32)
    expect = (vo < .45) & (rms < -30)
    observed = rc.quiet_breaths(tmp_path, rms, keeps, minimum)
    eligible = rc.quiet_windows(rms, keeps, n, minimum)
    assert 0 < eligible.sum() < len(eligible)
    np.testing.assert_array_equal(observed[eligible], expect[eligible])
    assert retained_breaths(observed, keeps, minimum) == retained_breaths(expect, keeps, minimum)


def test_mutation_during_concurrent_verification_aborts(monkeypatch, tmp_path):
    from types import SimpleNamespace

    revisions = iter(["before", "after"])
    monkeypatch.setattr(rc.cut_binding, "v3", lambda d: True)
    monkeypatch.setattr(rc.cut_binding, "media_revision", lambda path: next(revisions))
    monkeypatch.setattr(rc.cut_binding, "inputs", lambda d, verify: {"checked": verify})
    monkeypatch.setattr(rc, "cut_energy", lambda d: (2.0, np.ones(200)))
    with pytest.raises(ValueError, match="changed during analysis"):
        rc._cut(SimpleNamespace(dir=str(tmp_path)))
    assert not (tmp_path / "edl.json").exists()


def test_binding_error_remains_fatal(monkeypatch, tmp_path):
    from types import SimpleNamespace

    def check(d, verify):
        assert verify is True
        raise ValueError("invalid audio hash")

    monkeypatch.setattr(rc.cut_binding, "v3", lambda d: True)
    monkeypatch.setattr(rc.cut_binding, "media_revision", lambda path: "fixed")
    monkeypatch.setattr(rc.cut_binding, "inputs", check)
    monkeypatch.setattr(rc, "cut_energy", lambda d: (2.0, np.ones(200)))
    with pytest.raises(ValueError, match="invalid audio hash"):
        rc._cut(SimpleNamespace(dir=str(tmp_path)))
    assert not (tmp_path / "edl.json").exists()


def test_nonstandard_guide_falls_back_to_first_channel(tmp_path):
    rng = np.random.default_rng(42)
    stereo = rng.normal(0, 0.002, (32000, 2)).astype(np.float32)
    stereo[:, 1] = 0.4 * np.sin(np.arange(len(stereo)) * 2 * np.pi / 120)
    path = str(tmp_path / "a16.wav")
    rc.write_wav(path, stereo, 16000)
    levels = np.full(200, -51.0)
    baseline = rc.quiet_breaths(tmp_path, levels, [(0, 2)], .30)
    rc.write_wav(path, stereo[:, :1], 16000)
    assert baseline.any()
    np.testing.assert_array_equal(baseline, rc.quiet_breaths(tmp_path, levels, [(0, 2)], .30))


@pytest.mark.parametrize("channels", [1, 2, 4])
def test_waveform_exact_peaks_and_trailing_samples(channels):
    from cut_review import core

    rng = np.random.default_rng(156)
    h = SR // 100
    for count in (0, 1, h - 1, h, h + 1, h * 347 + 121):
        x = rng.integers(-32768, 32768, size=(count, channels), dtype=np.int16)
        if count:
            x[::2001, -1] = -32768
            x[33::1821, 0] = 32767
        if count > 7 * h:
            x[h:4 * h] = 0
            x[4 * h:7 * h] = -156
        x.setflags(write=False)
        groups = count // h
        v = np.abs(x.astype(np.int32)).max(1)[:groups * h].reshape(groups, h).max(1)
        expected = (np.sqrt(np.minimum(v, 32767) / 32767) * 255).astype(np.uint8)
        assert core.peaks(x) == expected.tobytes()
