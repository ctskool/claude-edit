"""Read camera joins from the output-to-source frame map. No transition choices."""

import itertools
import json
import math
from bisect import bisect_left


def inspect(home, edges=None):
    raw = home / "raw"
    cuts = json.loads((raw / "cuts.json").read_bytes())
    edl = json.loads((raw / "edl.json").read_bytes())
    face = json.loads((home / "face_map.json").read_bytes())
    mapping = face["map"]
    if (
        not mapping
        or len(mapping) != face["ticks"]
        or face["fps"] != 30
        or any(type(v) is not int or not 0 <= v < face["src_frames"] for v in mapping)
        or any(a > b for a, b in itertools.pairwise(mapping))
    ):
        raise ValueError("invalid face_map, check the prepared camera")
    keeps = edl["keeps"]
    fps = edl["fps"]
    if (
        len(cuts) != len(keeps) - 1
        or abs(len(mapping) - sum(b - a for a, b in keeps) * 30 / fps) > 1
        or not math.isclose(face["src_fps"], fps, abs_tol=0.001)
    ):
        raise ValueError("cut and face_map clocks disagree, refresh the camera")
    rows, total = [], 0
    for cut, (a, b) in zip(cuts, keeps):
        total += b - a
        if abs(cut["t"] * fps - total) > 0.1:
            raise ValueError("cuts.json no longer matches the EDL")
        frame = bisect_left(mapping, total)
        if not 0 < frame < len(mapping):
            raise ValueError(f"join {total} has no retained camera frame")
        nearest = min(edges, key=lambda x: abs(x - frame)) if edges else None
        rows.append(
            {
                "source_cut_frame": total,
                "frame": frame,
                "seconds": round(frame / 30, 6),
                "big": bool(cut["big"]),
                "nearest_edge": nearest,
                "offset": nearest - frame if nearest is not None else None,
            }
        )
    return rows


def check(home, plan, covered, exceptions):
    """Only stop a new helper scene on a near-miss. Other composition choices stay with review."""
    if not all((home / f).is_file() for f in ("face_map.json", "raw/cuts.json", "raw/edl.json")):
        print("UNVERIFIED camera joins: need face_map.json, raw/cuts.json and raw/edl.json")
        return
    from beat_render.common import frame_of

    edges = [frame_of(b["start"], 30) for b in plan["beats"][1:]]
    active = {frame_of(b[k], 30) for b in plan["beats"] if b["id"] in covered for k in ("start", "end")}
    for row in inspect(home, edges):
        if not row["big"] or row["offset"] == 0:
            continue
        frame, edge = row["frame"], row["nearest_edge"]
        message = f"BIG camera join at frame {frame}, nearest authored edge {edge}"
        if edge in active and abs(row["offset"]) == 1 and not exceptions.get(frame):
            raise ValueError(f"{message}. Check both frames and the face map before building")
        print(f"CHECK {message}. {exceptions.get(frame, 'Inspect in motion.')}")
