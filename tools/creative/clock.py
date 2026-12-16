"""Translate half-open frame intervals through a rawcut session, including moved takes."""

import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path


def key(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, allow_nan=False).encode()).hexdigest()


def whole(v):
    return type(v) is int and v >= 0


@dataclass(frozen=True)
class Span:
    source: int
    end: int
    cut: int
    take: int
    local: int

    def locate(self, frame):
        return self.local + frame - self.source


class Clock:
    def __init__(self, session, edl=None):
        self.fps = session["fps"]
        self.files = session["files"]
        self.media_stamps = session.get("media_stamps")
        self.inputs = edl.get("inputs") if edl else None
        if (
            type(self.fps) not in (int, float)
            or not math.isfinite(self.fps)
            or self.fps <= 0
            or not self.files
        ):
            raise ValueError("expected a session frame rate and takes")
        count = 0
        for take in self.files:
            n, first = take["frames"], take.get("first", 0)
            if (
                not whole(n)
                or not n
                or not whole(first)
                or take["start_frame"] != count
                or first + n > take.get("file_frames", n)
                or not take["path"]
            ):
                raise ValueError("invalid take span")
            count += n
        if session["frames"] != count:
            raise ValueError("session length disagrees with its takes")
        self.total = count
        self.has_cut = edl is not None
        if self.has_cut and (edl["fps"] != self.fps or not edl["keeps"]):
            raise ValueError("cut does not match session clock")
        self.spans = []
        last = self.duration = 0
        for a, b in edl["keeps"] if self.has_cut else [[0, count]]:
            if not whole(a) or not whole(b) or not last <= a < b <= count:
                raise ValueError("invalid or overlapping keeps")
            last = b
            for i, take in enumerate(self.files):
                start = take["start_frame"]
                x, y = max(a, start), min(b, start + take["frames"])
                if x < y:
                    self.spans.append(Span(x, y, self.duration, i, take.get("first", 0) + x - start))
                    self.duration += y - x
        self.revision = key([session, edl])

    def validate_take(self, path):
        if self.media_stamps is None:
            return
        from edit_files import media_revision

        expected = self.media_stamps.get(str(path))
        if not expected:
            expected = next((v for k, v in self.media_stamps.items() if Path(k) == path), None)
        if not expected or len(expected) not in (2, 3) or media_revision(path)[: len(expected)] != expected:
            raise ValueError(f"recording changed since session preparation: {path}")

    def source_at(self, cut_frame):
        for s in self.spans:
            if s.cut <= cut_frame < s.cut + s.end - s.source:
                return s, s.source + cut_frame - s.cut
        raise ValueError("frame outside cut")

    def seek(self, span, frame):
        if not span.source <= frame < span.end:
            raise ValueError("seek outside retained span")
        f = self.files[span.take]
        local = span.locate(frame)
        delay = f.get("pic_delay", 0)
        video = local / self.fps + delay
        return {
            "take": span.take,
            "source_frame": frame,
            "take_frame": local,
            "cut_frame": span.cut + frame - span.source if self.has_cut else None,
            "video_s": round(video, 6),
            "seek_s": round(video + f.get("seek_off", 0), 6),
            "path": f["path"],
        }

    def interval(self, span, a, b):
        if not span.source <= a < b <= span.end:
            raise ValueError("interval crosses a trim or take")
        start = self.seek(span, a)
        start.update(frames=b - a, seconds=round((b - a) / self.fps, 6))
        return start


def remap(old, new, start, end):
    """Propose a translation only when every frame maps to a single retained interval."""
    if not (old.has_cut and new.has_cut and old.fps == new.fps and old.files == new.files):
        raise ValueError("need the same verified source session and two cuts")
    if not old.inputs or old.inputs != new.inputs:
        raise ValueError("no matching cut input identity, verify the original takes manually")
    if not whole(start) or not whole(end) or start >= end:
        raise ValueError("expected [start,end) cut frames")
    span, a = old.source_at(start)
    b = a + end - start
    if b > span.end:
        raise ValueError("selection crosses a join, inspect both sides")
    hits = [s for s in new.spans if s.take == span.take and s.source <= a < b <= s.end]
    if len(hits) != 1:
        raise ValueError("section changed or disappeared, recheck the idea")
    dest = hits[0].cut + a - hits[0].source
    return [dest, dest + end - start]


def load(home, uncut=False):
    raw = Path(home) / "raw"
    session = json.loads((raw / "session.json").read_bytes())
    path = raw / "edl.json"
    edl = None if uncut or not path.exists() else json.loads(path.read_bytes())
    if edl and edl.get("inputs"):
        import cut_binding

        if cut_binding.inputs(raw) != edl["inputs"]:
            raise ValueError(
                "cut inputs changed. Check the current cut or search the raw session with --uncut"
            )
    return Clock(session, edl)
