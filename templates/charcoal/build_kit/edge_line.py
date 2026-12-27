#!/usr/bin/env python3
"""A thin bright line at the edge of a recording's crop: the browser's white scrollbar, seen as a stripe down the whole picture.

  python -B templates/charcoal/build_kit/edge_line.py work/<id>/full-A [scene ...]      nothing is drawn, no approval is needed

The recording's right edge is read once for the whole video (its key frames, about 6 s for 20 minutes) and kept in work/<id>/checks/
for every chapter; each scene is then looked up in it. Clips in assets/ are read at the start, at the end and between. A line is a few source pixels along the whole edge, one even bright tone, and the page beside it
is darker. One `look` line per scene, with the pixel to end the crop at. An edge that the scene cuts away itself is not looked at.
It cannot see a cover drawn over the edge: such a line is answered, not repaired. What was looked at once is remembered in
work/<id>/checks/. Exit 0 when it looked, 1 when it could not.
"""
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import time
from zipfile import BadZipFile

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from edge_check import FPS, HW, RAW, Page, file_of, into_place, project_of, shows  # noqa: E402

WIDEST = .012        # of the crop's width: a wider strip is part of the picture, not a line
BAR = .008           # of the recording's width: a whole scrollbar (28 of 3840 px), also in a narrow crop, where it is a wider strip
BRIGHT, STEP = 180, 24                # of 255: how light the line is, and how much lighter than the page beside it
EVEN, LONG = 12, .9                   # one tone (5 to 95 percent of its length), along this share of the edge
SIDES = ("right", "left", "top", "bottom")


def turned(pic, side):
    """The picture with this edge as its last columns."""
    return {"right": pic, "left": pic[:, ::-1], "bottom": pic.T, "top": pic[::-1].T}[side]


def line(pic, side, scrollbar=0):
    """Width in source pixels of a thin bright line along this edge, or 0. On the right it may be `scrollbar` wide."""
    p = turned(pic, side)
    p = p[:, -min(p.shape[1], max(scrollbar if side == "right" else 0, round(pic.shape[1] * WIDEST)) + 6):].astype(np.int16)
    found = 0
    for w in range(1, p.shape[1] - 5):
        bar = p[:, -w:][:, :4]                             # its own edge: further out a scrollbar has a grey thumb
        beside = p[:, -w - 5:-w - 1].max(1)                # one column between them may be a mix of both, so the widest fit is the line
        low = bar.min(1)
        if (low >= BRIGHT).mean() >= LONG and np.ptp(np.percentile(bar.mean(1), (5, 95))) <= EVEN and (low - beside >= STEP).mean() >= LONG:
            found = w
        elif found:
            break
    return found


@lru_cache(None)
def size_of(path):
    p = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True, check=True)
    return tuple(int(x) for x in p.stdout.strip().split(",")[:2])


def pictures(path, frame, seconds, crop, extra=()):
    """The frame at `frame`, or with `extra` the clip's own whole frames in these seconds: this crop, its own pixels, brightness only."""
    x, y, w, h = crop
    vf = ("" if extra else f"fps={FPS},") + f"crop={w}:{h}:{x}:{y},format=gray"
    p = subprocess.run(["ffmpeg", "-v", "error", *extra, "-ss", f"{max(0, frame / FPS - 0.004):.4f}", "-i", str(path), "-t", f"{seconds:.4f}", "-vf", vf,
                        "-fps_mode", "passthrough", "-frames:v", "12" if extra else "1", "-f", "rawvideo", "-"], capture_output=True)
    p.check_returncode()
    return list(np.frombuffer(p.stdout, np.uint8).reshape(-1, h, w))


def whole(path, crop):
    """The crop as the clip cutter's crop filter takes it: even pixels."""
    return tuple(v // 2 * 2 for v in crop or (0, 0, *size_of(path)))


def reaches(path, crop):
    """The scrollbar stands at the recording's right edge. A crop that ends well before it cannot show it, and is not read."""
    return crop[0] + crop[2] > size_of(path)[0] * (1 - 2 * BAR)


STRIP = 128          # columns kept of the recording's right edge


def right_edge(project, path):
    """(times, pictures) of the recording's right edge on its key frames: one at every large change and at least one in about eight seconds."""
    st, width = path.stat(), size_of(path)[0]
    keep = min(STRIP, width // 2 * 2)
    memory = project.parent / "checks" / f".right-edge-{path.stem}.npz"
    stamp = [1, st.st_size, st.st_mtime_ns, keep]
    try:
        with np.load(memory) as old:
            if old["stamp"].tolist() == stamp:
                return old["times"], old["pics"]
    except (OSError, ValueError, KeyError, EOFError, BadZipFile):
        pass
    height = size_of(path)[1]
    for hw in (HW, []):                                    # the graphics card can be busy or refuse
        p = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", *hw, "-skip_frame", "nokey", "-i", str(path), "-vf",
                            f"crop={keep}:{height}:{width - keep}:0,format=gray,showinfo", "-fps_mode", "passthrough", "-f", "rawvideo", "-"], capture_output=True)
        times = [float(v) for v in re.findall(rb"pts_time:\s*([\d.]+)", p.stderr)]
        if not p.returncode and times and len(p.stdout) == len(times) * keep * height:
            break
    else:
        raise ValueError(f"{path.name}: its right edge could not be read")
    pics = np.frombuffer(p.stdout, np.uint8).reshape(-1, height, keep)
    memory.parent.mkdir(exist_ok=True)
    part = memory.with_name(f"{memory.stem}.{os.getpid()}.npz")
    np.savez(part, stamp=np.array(stamp), times=np.array(times), pics=pics)
    into_place(part, memory)
    return np.array(times), pics


def scrollbar(project, path, first, n, crop):
    """{side: width} for a stretch of the recording: looked up in its right edge, from the last key frame at its start to its end."""
    x, y, w, h = whole(path, crop)
    width = size_of(path)[0]
    times, pics = right_edge(project, path)
    a = max(0, np.searchsorted(times, first / FPS + .004, "right") - 1)
    b = np.searchsorted(times, (first + n - 1) / FPS + .004, "right")
    cols = slice(max(0, x - (width - pics.shape[2])), x + w - (width - pics.shape[2]))
    limit = max(round(width * BAR), round(w * WIDEST))
    found = max((line(pic[y:y + h, cols], "right", limit) for pic in pics[a:max(b, a + 1)]), default=0)
    return {"right": found} if found else {}


def look(job):
    """{side: width} of the lines in one stretch, the widest seen: on its first and last frame and on the clip's key frames between
    them (one at every large change and at least one in about eight seconds; they cost next to nothing to read)."""
    path, first, n, crop, raw = job[:5]
    if raw:
        return scrollbar(job[5], path, first, n, crop)
    crop = whole(path, crop)
    pics = pictures(path, first, 1, crop)
    if n > 1:
        pics += pictures(path, first + n - 1, 1, crop) + pictures(path, first, n / FPS, crop, ("-skip_frame", "nokey"))
    found = {}
    for pic in pics:
        for side in SIDES:
            if width := line(pic, side):
                found[side] = max(width, found.get(side, 0))
    return found


def cut_away(project, s):
    """The sides of this stretch that end outside what the page shows of it: nobody sees that edge."""
    path = project / "compositions" / f"{s.scene}.html"
    if not path.is_file():
        return set()
    page, px, out = Page(path.read_text("utf8")), lambda v: float(v.removesuffix("px")) if v.removesuffix("px").replace(".", "", 1).lstrip("-").isdigit() else 0.0, None
    for i, node in enumerate(page.nodes):
        if node["tag"] != "video" or page.box(i) != s.box:
            continue
        x = sum(px(page.nodes[k]["style"].get("left", "")) for k in page.line(i))
        y = sum(px(page.nodes[k]["style"].get("top", "")) for k in page.line(i))
        w, h = px(node["style"].get("width", "")), px(node["style"].get("height", ""))
        if not w or not h:
            return set()
        gone = {side for side, off in (("left", s.box[0] - x), ("top", s.box[1] - y), ("right", x + w - s.box[2]), ("bottom", y + h - s.box[3])) if off > 1}
        out = gone if out is None else out & gone
    return out or set()


def check(project, want=()):
    """(lines, stretches looked at, read now). A line is "scene: what to look at", as scene_times.py writes its notes."""
    rows = [s for s in shows(project) if s.src != RAW["cam"] and (not want or s.scene in want) and (s.src.startswith("raw/") or file_of(project, s.src).is_file())]
    rows = [s for s in rows if not s.crop or not s.src.startswith("raw/") or reaches(file_of(project, s.src), s.crop)]
    if not rows:
        return [], 0, 0
    stamp, known = [3, WIDEST, BAR, BRIGHT, STEP, EVEN, LONG], {}
    for file in (project.parent / "checks").glob(".lines-*.json"):         # the chapters looked at these before they were joined
        try:
            old = json.loads(file.read_text("utf8"))
            known |= old["seen"] if old["stamp"] == stamp else {}
        except (OSError, ValueError, KeyError, TypeError):
            pass
    jobs, keys = {}, []
    for s in rows:
        path, raw = file_of(project, s.src), s.src.startswith("raw/")
        st = path.stat()
        key = json.dumps([s.src, st.st_size, st.st_mtime_ns if raw else 0, s.crop, s.first, s.n])
        jobs[key] = (path, s.first, s.n, s.crop, raw, project)
        keys.append((s, key))
    new = [k for k in jobs if k not in known]
    for path in {jobs[k][0] for k in new if jobs[k][4]}:
        right_edge(project, path)                          # once, before the lookups share it
    with ThreadPoolExecutor(4) as pool:
        fresh = dict(zip(new, pool.map(look, [jobs[k] for k in new])))
    known |= fresh
    if new:
        memory = project.parent / "checks" / f".lines-{project.name}.json"
        memory.parent.mkdir(exist_ok=True)
        part = memory.with_name(f"{memory.name}.{os.getpid()}")
        part.write_text(json.dumps({"stamp": stamp, "seen": known if want else {k: known[k] for k in jobs}}), encoding="utf8")
        into_place(part, memory)
    out = {}
    for s, key in keys:
        hidden = cut_away(project, s) if known[key] else ()
        for side, width in known[key].items():
            if side in hidden:
                continue
            x, y, w, h = whole(file_of(project, s.src), s.crop)
            end = {"right": ("end", "x", x + w - width - 2), "left": ("begin", "x", x + width + 2),
                   "bottom": ("end", "y", y + h - width - 2), "top": ("begin", "y", y + width + 2)}[side]
            name = "the recording" if s.src.startswith("raw/") else Path(s.src).name
            out.setdefault(s.scene, []).append(f"a bright line {width} px wide in {name} along the {side} edge; {end[0]} the crop at {end[1]} {end[2]}")
    return [f"{scene}: " + "; ".join(dict.fromkeys(found)) for scene, found in out.items()], len(rows), len(new)


def main(argv):
    start = time.time()
    found, total, now = check(project_of(argv, __doc__), set(argv[1:]))
    for text in found:
        print("look " + text)
    print(f"edge lines: {len(found)} to look at in {total} stretches of footage, {now} looked at now, {time.time() - start:.1f} s")


if __name__ == "__main__":
    main(sys.argv[1:])
