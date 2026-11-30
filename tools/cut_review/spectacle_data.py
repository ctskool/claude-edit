"""What the spectacle (spectacle.js) needs from a take's raw folder, for pages other than the cut review: the beats
player serves it at /spectacle/state, /spectacle/peaks and /spectacle/video/<k>.mp4. Same shapes as the cut review's
own /state, /peaks and /video/<k>, read from the files the cut review left behind (edl.json is the approved cut)."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import core  # noqa: E402

_peaks = {}


def raw_of(project):
    """work/<id>/v2/<look> -> work/<id>/raw"""
    return Path(project).resolve().parents[1] / "raw"


def state(raw):
    raw = str(raw); S = core.rawcut.load(raw, "session.json"); E = core.rawcut.load(raw, "edl.json")
    if not S or not E:
        raise FileNotFoundError(f"{raw}: no session.json or edl.json")
    words = core.rawcut.load(raw, "words.json", [])
    return {"id": Path(raw).resolve().parent.name, "fps": S["fps"], "frames": S["frames"],
            "files": [{"start_frame": f["start_frame"], "frames": f["frames"]} for f in S["files"]],
            "keeps": core.norm(E["keeps"], S), "words": [[w[0], w[1], w[2], 1] for w in words],
            "drops": core.rawcut.load(raw, "drops.json", {}),
            "video": [{"vid": v["vid"], "lag": v["lag"], "first": v["first"], "delay": v.get("delay", 0),
                       "ready": os.path.exists(core.video_path(raw, v["vid"]))} for v in core.video_sources(S)]}


def peaks(raw):
    raw = str(raw)
    if raw not in _peaks:
        _peaks[raw] = bytes(core.peaks(core.open_audio(raw)))
    return _peaks[raw]


def video(raw, k):
    p = core.video_path(str(raw), int(k))
    return p if os.path.exists(p) else None
