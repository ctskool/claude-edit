"""Replay hints for a recorded demonstration or screening carried into a cut.

Read-only for V3 media. No source separation or approval. See docs/v3/sound-study.md.
"""

import argparse
import json
import math
from pathlib import Path
import subprocess
import sys

import numpy as np
from scipy.signal import correlate

sys.path.insert(0, str(Path(__file__).resolve().parent))
import finish

SR = 48000
FRAME = SR // 30
LOCAL = ["-v", "error", "-protocol_whitelist", "file", "-format_whitelist", "wav,mov"]


def stamp(file):
    info = file.stat()
    if not file.is_file():
        raise ValueError(f"expected a local media file: {file}")
    return info.st_ino, info.st_size, info.st_mtime_ns


def probe(file):
    fields = (
        "stream=codec_name,time_base,start_pts,duration_ts,channels,sample_rate:format=format_name,start_time"
    )
    result = subprocess.run(
        ["ffprobe", *LOCAL, "-select_streams", "a", "-show_entries", fields, "-of", "json", file],
        capture_output=True,
        check=True,
    )
    data = json.loads(result.stdout)
    if len(data.get("streams", [])) != 1:
        raise ValueError(f"{file.name} must have exactly one audio track")
    audio = data["streams"][0]
    length = audio.get("duration_ts", 0)
    if (
        audio.get("channels") not in (1, 2)
        or audio.get("sample_rate") != str(SR)
        or audio.get("time_base") != "1/48000"
        or audio.get("start_pts", 0) != 0
        or float(data["format"].get("start_time", 0)) != 0
        or not length
    ):
        raise ValueError(f"{file.name} needs a known 48 kHz mono or stereo clock starting at zero")
    if data["format"]["format_name"] == "wav":
        if not audio["codec_name"].startswith("pcm_"):
            raise ValueError("use a PCM WAV")
    else:
        timing = finish.check_timing(file)
        if timing["start_samples"] != 0 or timing["end_samples"] != length:
            raise ValueError(f"{file.name} has inconsistent AAC timestamps")
    return length, audio["channels"]


def excerpt(file, first, count, channels):
    # Warm up the AAC decoder. atrim counts samples relative to the integer seek.
    seek = max(0, first // 30 - 2)
    start = first * FRAME - seek * SR
    trim = f"atrim=start_sample={start}:end_sample={start + count * FRAME}"
    result = subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            *LOCAL,
            "-ss",
            str(seek),
            "-i",
            file,
            "-map",
            "0:a:0",
            "-af",
            trim,
            "-f",
            "f32le",
            "-",
        ],
        capture_output=True,
        check=True,
    )
    raw = np.frombuffer(result.stdout, "<f4")
    if len(raw) != count * FRAME * channels or not np.isfinite(raw).all():
        raise ValueError(f"{file.name} cannot supply the exact requested audio")
    return raw.reshape(-1, channels).astype(float)


def energy(x):
    return np.sum(x * x)


def quiet(x):
    return energy(x) < len(x) * 10 ** (-65 / 10)


def compare(a, b):
    """Best signed similarity within a quarter second, with full window energies."""
    if quiet(a):
        return {"note": "reference too quiet"}
    if quiet(b):
        return {"note": "output too quiet"}
    radius = min(SR // 4, len(a) // 2)
    c = correlate(b, a, mode="full", method="fft")[len(a) - 1 - radius : len(a) + radius]
    i = int(np.argmax(abs(c)))
    rho = float(c[i] / math.sqrt(energy(a) * energy(b)))
    if abs(rho) < 0.65:
        return {"similarity": round(rho, 4), "note": "weak match, timing uncertain"}
    lag = i - radius
    row = {
        "similarity": round(rho, 4),
        "lag_samples": lag,
        "gain_db": round(10 * math.log10(energy(b) / energy(a)), 2),
    }
    if rho < 0:
        row["note"] = "check polarity"
    elif abs(lag) > 2:
        row["note"] = "check timing"
    elif rho < 0.85:
        row["note"] = "check changed sound"
    return row


def remainder(x, v):
    """Remove the part explained by the same clean narration, allowing gain changes per frame."""
    a, b = x.reshape(-1, FRAME), v.reshape(-1, FRAME)
    scale = (a * b).sum(axis=1, keepdims=True) / np.maximum((b * b).sum(axis=1, keepdims=True), 1e-18)
    return (a - scale * b).ravel()


def underneath(a, b, voice):
    if quiet(voice):
        return {"note": "clean voice too quiet, use mix only"}
    ref = np.sum(voice * a)
    out = np.sum(voice * b)
    # A shifted clean track can leave two nearly identical copies of speech
    # in the remainders, lending false confidence to a missing demonstration.
    if any(
        value <= 0
        or value < 0.85 * math.sqrt(energy(voice) * energy(x))
        or value < max(np.sum(voice[1:] * x[:-1]), np.sum(voice[:-1] * x[1:]))
        for x, value in ((a, ref), (b, out))
    ):
        return {"note": "cannot verify the clean narration in both mixes"}
    x, y = remainder(a, voice), remainder(b, voice)
    if quiet(x) or energy(x) < energy(a) * 0.0001:
        return {"note": "no clear layer in reference"}
    row = compare(x, y)
    if abs(row.get("lag_samples", SR)) <= 2 and row["similarity"] > 0:
        # Only the aligned, shared part counts toward the level estimate.
        db = row["gain_db"] + 20 * math.log10(row["similarity"] * ref / out)
        row["relative_db"] = round(db, 2)
        if abs(db) >= 3:
            row["note"] = "check balance against the voice"
    return row


def inspect(reference, printed, first, frames, source=None, voice=None):
    source = first if source is None else source
    if min(first, source) < 0 or frames <= 0:
        raise ValueError("use nonnegative starts and a positive frame count")
    files = [reference, printed] + ([voice] if voice is not None else [])
    paths = [Path(p).resolve(strict=True) for p in files]
    starts = [source, first, source][: len(paths)]
    before = [stamp(f) for f in paths]
    sizes = [probe(f) for f in paths]
    for f, t, (length, _) in zip(paths, starts, sizes, strict=True):
        if (t + frames) * FRAME > length:
            raise ValueError(f"requested frames extend past {f.name}")
    channels = sizes[0][1]
    if channels != sizes[1][1] or sizes[-1][1] > channels:
        raise ValueError("compare like channel layouts. The clean narration may be mono")
    rows = []
    for base in range(0, frames, 900):
        n = min(900, frames - base)
        samples = [excerpt(f, t + base, n, c) for f, t, (_, c) in zip(paths, starts, sizes, strict=True)]
        for offset in range(0, n, 30):
            for ch, label in enumerate(["L", "R"] if channels == 2 else ["mono"]):
                a, b, *v = [x[offset * FRAME : (offset + 30) * FRAME, min(ch, x.shape[1] - 1)] for x in samples]
                row = dict(
                    frame=first + base + offset, frames=len(a) // FRAME, channel=label, mix=compare(a, b)
                )
                if v:
                    row["under_voice"] = underneath(a, b, v[0])
                rows.append(row)
    if before != [stamp(f) for f in paths] or [Path(p).resolve(strict=True) for p in files] != paths:
        raise ValueError("media changed during the check")
    return rows


def describe(row):
    values = []
    for field, fmt in (
        ("similarity", "{:.3f}"),
        ("lag_samples", "{:+} samples"),
        ("gain_db", "{:+.1f} dB"),
        ("relative_db", "{:+.1f} dB vs voice"),
    ):
        if field in row:
            values.append(fmt.format(row[field]))
    return " ".join(values + [row.get("note", "")]).strip()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("reference", help="prepared mix, or the original standalone recording")
    ap.add_argument("printed", help="review or final with the same audio")
    ap.add_argument("first", type=int, help="first printed frame at 30 fps, zero based")
    ap.add_argument("frames", type=int, help="length in frames")
    ap.add_argument("--source-frame", type=int, help="first reference frame, default same as printed")
    ap.add_argument("--voice", help="clean narration on the reference timeline")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    try:
        rows = inspect(args.reference, args.printed, args.first, args.frames, args.source_frame, args.voice)
    except (OSError, ValueError, subprocess.CalledProcessError) as e:
        ap.error(str(e))
    if args.json:
        print(json.dumps(rows, allow_nan=False))
        return
    print("Replay hints only. Similarity, delay (+ is later), level change. Listen to both channels.")
    if args.voice is None:
        print("Whole mix only. This can miss a quiet sound under speech. Use --voice for a layered mix.")
    for r in rows:
        s = f"{r['frame'] / 30:8.3f}s {r['channel']}: mix {describe(r['mix'])}"
        if "under_voice" in r:
            s += " | under voice " + describe(r["under_voice"])
        print(s)


if __name__ == "__main__":
    main()
