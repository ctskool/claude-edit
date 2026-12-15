"""Definitions every beat tool shares. CONTRACT.md section 0: these live here and nowhere else."""
import hashlib, json, math


def canon(x):
    """Same form as sound_mix.py's plan hash."""
    return json.dumps(x, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha(x):
    """x is a str or a JSON value."""
    return hashlib.sha256((x if isinstance(x, str) else canon(x)).encode("utf8")).hexdigest()


def frame_of(t, fps):
    """First frame on which a change at t shows: timeline.js's A(t) on the frame grid. Never use round() for a frame."""
    return 0 if t <= 0 else math.ceil((t - 0.004) * fps - 1e-6)


def total_frames(duration, fps):
    """Frames in a picture of this duration. plan.json stores N/fps rounded to 6 decimals (40.466667 for 1214 frames at 30), which lands a hair past frame N;
    a plain ceil then adds a blank frame N+1. Rounding error is under 1e-4 of a frame at any rate we use, so a 1e-3 frame tolerance absorbs it."""
    return math.ceil(fps * duration - 1e-3)


def source_frame_time(t, source_fps=30):
    """Beat cuts stay on the source grid at every output rate. At source fps this is exactly frame_of(t)."""
    return frame_of(t, source_fps) / source_fps


def overlaps(frames, beat):
    """True if any half-open interval in frames meets the beat's own half-open range."""
    return any(a < beat["end_frame"] and beat["start_frame"] < b for a, b in frames)


def expected_cuts(lock, m):
    """Every planned switch and card swap, as frame times, so a planned cut never reads as a flash."""
    fps = lock["fps"]
    frames = {b["start_frame"] for a, b in zip(lock["beats"], lock["beats"][1:]) if a["layout"] != b["layout"]}
    frames |= {frame_of(t, fps) for _, a, b in m["shared"]["timing"]["windows"] for t in (a, b)}
    return sorted(frames)
