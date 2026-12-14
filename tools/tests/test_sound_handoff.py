"""Synthetic local examples only. No production files in this test."""

import json
from pathlib import Path
import subprocess
import sys
import wave

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import sound_handoff as h


def write(file, data, rate=h.SR):
    with wave.open(str(file), "wb") as out:
        out.setparams((1 if data.ndim == 1 else data.shape[1], 2, rate, 0, "NONE", "not compressed"))
        out.writeframes(np.rint(data * 32768).astype("<i2").tobytes())
    return file


@pytest.fixture
def phrase():
    rng = np.random.default_rng(63)
    v = rng.normal(0, 0.08, h.SR)
    effect = rng.normal(0, 0.008, h.SR)
    return v, effect


@pytest.mark.parametrize("samples", [-1600, 0, 3200])
def test_delayed_layer_does_not_move_the_voice(phrase, samples):
    voice, effect = phrase
    ref = voice + effect
    printed = 0.6 * (voice + np.roll(effect, samples))
    whole = h.compare(ref, printed)
    assert whole["similarity"] > 0.98 and whole["lag_samples"] == 0
    part = h.underneath(ref, printed, voice)
    assert part["lag_samples"] == samples
    assert ("note" in part) == bool(samples)
    assert ("relative_db" in part) == (not samples)


def test_balance_follows_the_voice_not_master_gain(phrase):
    v, e = phrase
    for gain in [0.5, 1.8]:
        row = h.underneath(v + e, gain * (v + e / 2), v)
        assert row["relative_db"] == pytest.approx(-6.02, abs=0.05)
        assert row["similarity"] > 0.999
        assert "balance" in row["note"]
        assert abs(h.underneath(v + e, gain * (v + e), v)["relative_db"]) < 0.01


def test_no_timing_claim_for_quiet_replaced_or_absent_sound(phrase):
    v, e = phrase
    for row in (
        h.underneath(v + e, v, v),
        h.underneath(v + e, v + e[::-1], v),
        h.underneath(v + e, v + e, v[::-1]),
        h.underneath(v + e, v + e, v * 0),
        h.underneath(v, v + e, v),
        h.underneath(v + e, 0 * v, v),
        h.compare(v * 0, e),
        h.compare(v, e[::-1]),
        h.compare(e, e * 1e-4),
    ):
        assert "note" in row and "lag_samples" not in row and "relative_db" not in row
        json.dumps(row, allow_nan=False)


def test_nearly_matching_voice_can_leave_a_false_layer(phrase):
    v, e = phrase
    speech = np.convolve(v, np.hanning(18) / 6, "same")
    other = np.roll(speech, 1)
    assert np.corrcoef(other, speech)[0, 1] > 0.95
    row = h.underneath(speech + e / 10, speech, other)
    assert "cannot verify" in row["note"] and "lag_samples" not in row


def test_sign(phrase):
    v, e = phrase
    for row in (h.compare(v, -v), h.underneath(v + e, v - e, v)):
        assert row["similarity"] < -0.99 and "polarity" in row["note"]


def test_wrong_side_and_gap_survive_aac(tmp_path, phrase):
    v, e = phrase
    # Limit speech and the quieter signal to a plausible range. A wide
    # band of noise is itself substantially changed by perceptual coding.
    v = np.tile(np.convolve(v, np.hanning(24) / 4, "same"), 3)
    fx = np.tile(np.convolve(e, np.hanning(12) / 2, "same"), 3)
    intended = np.column_stack([v + fx, v + fx])
    actual = intended.copy()
    actual[h.SR : 2 * h.SR, 1] = v[h.SR : 2 * h.SR]
    r = write(tmp_path / "prepared mix.wav", intended)
    speech = write(tmp_path / "clean voice.wav", v)
    printed = write(tmp_path / "cut.wav", np.pad(actual, ((121 * h.FRAME, 0), (0, 0))))
    out = tmp_path / "review.m4a"
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-n",
            "-i",
            printed,
            "-c:a",
            "aac",
            "-b:a",
            "256k",
            "-movie_timescale",
            "48000",
            out,
        ],
        check=True,
    )
    rows = h.inspect(r, out, 121, 90, 0, speech)
    assert [x["frame"] for x in rows] == [121, 121, 151, 151, 181, 181]
    assert all(x["mix"]["lag_samples"] == 0 for x in rows)
    assert [(x["frame"], x["channel"]) for x in rows if "lag_samples" not in x["under_voice"]] == [(151, "R")]
    assert all(x["under_voice"]["lag_samples"] == 0 for x in rows if x is not rows[3])


def test_json_read_only_and_partial_second(tmp_path, phrase):
    v, e = phrase
    r = write(tmp_path / "raw.wav", np.pad(e, (0, 2 * h.FRAME)))
    printed = write(tmp_path / "review.wav", np.pad(e, (74 * h.FRAME, 2 * h.FRAME)))
    files = {p: p.read_bytes() for p in tmp_path.iterdir()}
    run = subprocess.run(
        [sys.executable, "-B", h.__file__, r, printed, "74", "32", "--source-frame", "0", "--json"],
        capture_output=True,
        check=True,
    )
    assert files == {p: p.read_bytes() for p in tmp_path.iterdir()}
    a, b = json.loads(run.stdout)
    assert a["channel"] == "mono" and a["mix"]["similarity"] == 1
    assert b["frame"] == 104 and b["frames"] == 2 and "quiet" in b["mix"]["note"]


@pytest.mark.parametrize(
    "first,count,source", [(0, 0, None), (-1, 1, None), (0, 30, -1), (1, 30, 0), (0, 30, 1)]
)
def test_interval_must_exist(tmp_path, phrase, first, count, source):
    r = write(tmp_path / "mix.wav", phrase[0])
    with pytest.raises(ValueError):
        h.inspect(r, r, first, count, source)


def test_refuse_wrong_rate_track_count_and_layout(tmp_path, phrase):
    r = write(tmp_path / "voice.wav", phrase[0])
    low = write(tmp_path / "other.wav", phrase[1], 44100)
    stereo = write(tmp_path / "both.wav", np.column_stack(phrase))
    tracks = tmp_path / "tracks.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-n",
            "-i",
            r,
            "-map",
            "0:a",
            "-map",
            "0:a",
            "-c:a",
            "aac",
            tracks,
        ],
        check=True,
    )
    for bad, why in ((low, "48 kHz"), (stereo, "channel"), (tracks, "one audio")):
        with pytest.raises(ValueError, match=why):
            h.inspect(r, bad, 0, 1)


def test_block_boundary_and_file_change(tmp_path, phrase, monkeypatch):
    a = write(tmp_path / "reference.wav", np.pad(phrase[0], (30 * h.SR, 0)))
    b = write(tmp_path / "out.wav", np.pad(phrase[0], (30 * h.SR, 0)))
    rows = h.inspect(a, b, 0, 930)
    assert rows[-1]["frame"] == 900 and rows[-1]["mix"]["similarity"] == 1
    original = h.excerpt

    def swap(*args):
        data = original(*args)
        if args[0] == b:
            write(b, phrase[1])
        return data

    monkeypatch.setattr(h, "excerpt", swap)
    with pytest.raises(ValueError, match="media changed"):
        h.inspect(a, b, 900, 30)
