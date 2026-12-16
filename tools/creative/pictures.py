"""Screen-only sampling and retrieval features. None of these are factual verification."""

import json
import math
import subprocess
from functools import lru_cache
from pathlib import Path

import numpy as np

from .cache import product, run_ffmpeg, stamp

HZ, WIDTH, HEIGHT = 2, 128, 72
BYTES = WIDTH * HEIGHT * 3
SCALE = f"scale={WIDTH}:{HEIGHT}:flags=area,format=rgb24"


@lru_cache(maxsize=1)
def version():
    return subprocess.check_output(["ffmpeg", "-version"]).decode(errors="replace").splitlines()[0]


def scan(path, dest, seek=None, count=None):
    run_ffmpeg(
        [
            *(["-ss", f"{seek:.7f}"] if seek is not None else []),
            "-i",
            str(path),
            "-map",
            "0:v:0",
            "-an",
            *(["-frames:v", str(count)] if count is not None else []),
            "-vf",
            f"setpts=PTS-STARTPTS,fps={HZ}:round=up,{SCALE}",
            "-f",
            "rawvideo",
            "-",
        ],
        dest,
    )
    if dest.stat().st_size % BYTES:
        raise ValueError("partial screen sample")


def index(cache, path, source, state):
    recipe = {"kind": "screens-1", "source": source, "engine": version(), "scale": SCALE, "hz": HZ}
    result = product(cache, recipe, ".rgb", lambda file: scan(path, file), path, state)
    pixels = Path(result["file"])

    def summarize(dest):
        change, focus, _ = features(samples(pixels))
        dest.write_bytes(json.dumps([change.tolist(), focus], allow_nan=False).encode())

    # Changes belong to the picture, independent of any cut, phrase or reference.
    summary = {"kind": "changes-1", "pixels": result["sha256"], "grid": [WIDTH, HEIGHT]}
    result["changes"] = product(cache, summary, ".changes", summarize, pixels, stamp(pixels))
    return result


def passage(cache, path, source, state, first, end, seek_off):
    seek = first / HZ + seek_off
    if not math.isfinite(seek) or seek < 0 or first >= end:
        raise ValueError("invalid passage on the recording clock")
    recipe = {
        "kind": "passage-1",
        "source": source,
        "engine": version(),
        "scale": SCALE,
        "hz": HZ,
        "seek": seek,
        "count": end - first,
    }
    return product(cache, recipe, ".rgb", lambda file: scan(path, file, seek, end - first), path, state)


def samples(file):
    size = Path(file).stat().st_size
    if not size or size % BYTES:
        raise ValueError("invalid screen cache")
    return np.memmap(file, dtype="uint8", mode="r", shape=(size // BYTES, HEIGHT, WIDTH, 3))


def features(frames, ref=None):
    """Measure global redraws and local UI changes. Keep actual color for reference lookup."""
    change, focus, similarity = [], [], []
    for begin in range(0, len(frames), 128):
        end = min(len(frames), begin + 128)
        block = frames[begin:end].astype(np.float32)
        last = frames[max(0, begin - 1) : end - 1]
        if not begin:
            last = np.concatenate((frames[:1], last))
        delta = np.abs(block - last).mean(axis=3) / 255
        tile = delta.reshape(len(block), 9, 8, 16, 8).mean(axis=(2, 4))
        peak = tile.reshape(len(block), -1).argmax(axis=1)
        focus.extend([(int(x % 16), int(x // 16)) for x in peak])
        change.extend((0.55 * delta.mean(axis=(1, 2)) + 0.45 * tile.max(axis=(1, 2))).tolist())
        if ref is not None:
            similarity.extend((1 - np.abs(block - ref).mean(axis=(1, 2, 3)) / 255).tolist())
    return np.asarray(change), focus, np.asarray(similarity)


def indexed_features(record, frames, ref=None):
    """Load a verified change index. Compare this query's reference only when supplied."""
    change, focus = json.loads(Path(record["changes"]["file"]).read_bytes())
    if len(change) != len(frames) or len(focus) != len(frames):
        raise ValueError("change index disagrees with screen samples")
    similarity = []
    if ref is not None:
        for start in range(0, len(frames), 128):
            block = frames[start : start + 128].astype(np.float32)
            similarity.extend((1 - np.abs(block - ref).mean(axis=(1, 2, 3)) / 255).tolist())
    return np.asarray(change), list(map(tuple, focus)), np.asarray(similarity)


def extract(path, dest, when, crop=None):
    if not math.isfinite(when) or when < 0:
        raise ValueError("invalid source seek")
    filters = []
    if crop is not None:
        x, y, w, h = crop
        if any(type(v) is not int or v < 0 for v in crop) or not w or not h:
            raise ValueError("crop needs x,y,width,height in source pixels")
        filters = ["-vf", f"crop={w}:{h}:{x}:{y}:exact=1"]
    run_ffmpeg(
        [
            "-ss",
            f"{when:.7f}",
            "-i",
            str(path),
            "-map",
            "0:v:0",
            "-an",
            *filters,
            "-frames:v",
            "1",
            "-c:v",
            "png",
            "-threads",
            "1",
            "-f",
            "image2pipe",
            "-",
        ],
        dest,
    )
