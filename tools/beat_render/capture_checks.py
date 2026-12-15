"""Read completed review segments while the other workers finish.

The capture job renames segment.mp4.json only after its encoder has exited.
A preliminary inspection never publishes a segment, decides a waiver or
replaces the check of the assembled picture.
"""
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from threading import Event
import time

import numpy as np

import flash_scan
import sound_mix
from common import expected_cuts


def stamp(video):
    return sound_mix.file_hash(video), Path(str(video) + ".json").read_bytes()


def edges(video, n, size):
    width, height = flash_scan.thumb_size(*size)
    count = flash_scan.WINDOW + 16
    head, tail = [], deque(maxlen=count)
    seen = 0
    for thumb in flash_scan._thumbs(video, width, height, "gray"):
        frame = thumb[..., 0].copy()
        if seen < count:
            head.append(frame)
        tail.append(frame)
        seen += 1
    if seen != n:
        raise ValueError("incomplete join preview")
    return head, list(tail)


def warnings(left, right, at, cuts):
    """Use the same flash thresholds and expected switches as the final scan."""
    first = at - len(left)
    d, m, c, cm = flash_scan.diffs(f.astype(np.int16) for group in (left, right) for f in group)
    expected = [f - first for f in cuts if first <= f < first + len(d)]
    found = flash_scan.scan(d, m, expected, c, cm)
    for kind in ("doubles", "flashes"):
        for item in found[kind]:
            frames = [f + first for f in item["frames"]]
            if abs(frames[0] - at) <= 3:
                yield {"type": kind, "frames": frames}


class CaptureChecks:
    def __init__(self, run, folders):
        self.run, self.folders = run, folders
        self.ready, self.ends = {}, {}
        self.joins = 0
        self.alerts = []
        self.stop = Event()

    def inspect(self, key):
        # A file can change between the early read and the end of the round.
        # Only the exact same video and capture receipt may use the result.
        video = self.folders[key] / "segment.mp4"
        if key in self.ready:
            signature, seen = self.ready.pop(key)
            try:
                if signature == stamp(video):
                    return seen
            except OSError:
                pass
        return self.run.inspect(self.run.beats[key], self.folders[key])

    def read_one(self, key, neighbors, cuts):
        beat = self.run.beats[key]
        folder = self.folders[key]
        video = folder / "segment.mp4"
        signature = stamp(video)
        seen = self.run.inspect(beat, folder)
        if seen["problem"] or signature != stamp(video):
            return
        seen["inspected_sha256"] = signature[0]
        self.ready[key] = signature, seen
        if self.stop.is_set():
            return
        self.ends[key] = edges(video, beat["end_frame"] - beat["start_frame"], self.run.frame_size)
        for a, b in neighbors:
            if key not in (a, b) or a not in self.ends or b not in self.ends:
                continue
            start = self.run.beats[b]["start_frame"]
            for alert in warnings(self.ends[a][1], self.ends[b][0], start, cuts):
                alert.update(beats=[a, b], elapsed_s=round(time.monotonic() - self.start, 2))
                self.alerts.append(alert)
                print(f"EARLY JOIN advisory {a}/{b} {alert['type']} at frames {alert['frames']}. "
                      "Confirm on the complete stitched review.", flush=True)
            self.joins += 1

    def watch(self):
        pending = dict(self.folders)
        order = [b["beat_id"] for b in self.run.lock["beats"]]
        neighbors = [(a, b) for a, b in zip(order, order[1:]) if a in pending and b in pending]
        cuts = expected_cuts(self.run.lock, self.run.map)
        while pending and not self.stop.is_set():
            for key, folder in list(pending.items()):
                if self.stop.is_set():
                    return
                if (folder / "segment.mp4.json").is_file():
                    del pending[key]
                    try:
                        self.read_one(key, neighbors, cuts)
                    except Exception as exc:
                        print(f"Early inspection unavailable for {key} ({exc}). Full checks still required.", flush=True)
            if pending:
                self.stop.wait(.12)

    @contextmanager
    def during(self, enabled):
        if not enabled:
            yield
            return
        self.start = time.monotonic()
        with ThreadPoolExecutor(1) as pool:
            task = pool.submit(self.watch)
            try:
                yield
            finally:
                self.stop.set()
                try:
                    task.result()
                except Exception as exc:
                    print(f"Early checks unavailable ({exc}). Continuing with the normal checks.", flush=True)
                self.ends.clear()
