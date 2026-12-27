#!/usr/bin/env python3
"""Stray frames beside every cut of the clips a scene shows, read from the clips themselves.

  python -B templates/charcoal/build_kit/edge_check.py work/<id>/full-A [scene ...]      nothing is drawn, no approval is needed

A recording often changes (a click, a page load, a scroll) one to four frames beside a cut. Then the picture opens or ends on a
few frames of something else, which reads as a flash. This looks at the first and last frames of every stretch a viewer sees:
his recording, any other clip (assets/media), each part of a split picture, and the places inside a scene where one clip takes
over from another or a held picture covers it. It names a change that is large against the frames next to it.
A stretch that simply carries its neighbour on, in the same crop, has no edge there, and frames that already look like the
picture on the other side of the cut are no flash. His camera is not looked at: nothing flashes in it. Both sides of one cut
make one line. What was looked at once is remembered in work/<id>/checks/, so a second run costs nothing.
Exit 0 when it looked, 1 when it could not. --json FILE keeps the lines for preflight.py, which asks the writer for an answer
to each (answers.py). picture_check.py still sees every frame of the render.
"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from html.parser import HTMLParser
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import time

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.append(str(Path(__file__).resolve().parents[3] / "tools"))      # last: tools/footage.py is not the kit's footage.py
from chapter_scope import is_selection, selection  # noqa: E402
from long_clips import into_place  # noqa: E402

FPS, LOOK, REACH, W, H = 30, 10, 5, 160, 90
LOUD, AGAINST = 5.0, 4.0
SAME = .25          # frames this near to the other side of the cut, measured against the change, are that picture already
HARD = .07          # seconds: a fade this short is a cut
HW = ["-hwaccel", "cuda"]
RAW = {"screen": "raw/cut.mp4", "cam": "raw/cam_cut.mp4"}
VOID = {"img", "br", "hr", "input", "source", "meta", "link", "wbr"}
FADE = re.compile(r'tl\.(?:fromTo\("([^"]+)",\s*\{([^{}]*)\},\s*\{([^{}]*)\}|set\("([^"]+)",\s*\{([^{}]*)\}),\s*(-?[\d.]+)\)')
OPACITY = re.compile(r'\b(?:opacity|autoAlpha)"?\s*:\s*([\d.]+)')
MOVES = re.compile(r'tl\.(?:fromTo|to|from|set)\("([^"]+)",[^\n]*?\b(?:x|y|scale|left|top|xPercent|yPercent)"?\s*:')


@dataclass(frozen=True)
class Show:
    """A stretch of one clip as the viewer sees it: `n` frames from frame `a` of the video, from frame `first` of `src` on."""
    scene: str
    src: str
    crop: tuple | None
    first: int
    a: int
    n: int
    box: tuple = (0, 0, 1920, 1080)

    @property
    def end(self):
        return self.a + self.n


def at(seconds):
    """The first frame at or after this moment: what the clip cutter and slices.json take."""
    return math.ceil(seconds * FPS - 0.005)


class Page(HTMLParser):
    """The built page as a list of elements, each with its parent and the styles that place it."""
    def __init__(self, html):
        super().__init__()
        self.nodes, self.open, self.rules = [], [], {}
        head, _, rest = html.partition("</style>")
        for names, body in re.findall(r"([^{}]+)\{([^{}]*)\}", head.split("<style>")[-1]):
            for name in names.split(","):
                self.rules.setdefault(name.split()[-1] if name.split() else "", {}).update(self.styles(body))
        body, _, self.script = rest.partition("<script>")
        self.feed(body)

    @staticmethod
    def styles(text):
        return {k.strip(): v.strip() for k, _, v in (part.partition(":") for part in text.split(";")) if v}

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        style = {}
        for name in ["." + c for c in a.get("class", "").split()] + ["#" + a.get("id", "")]:
            style |= self.rules.get(name, {})
        self.nodes.append({"tag": tag, "a": a, "style": style | self.styles(a.get("style", "")), "up": self.open[-1] if self.open else None})
        if tag not in VOID:
            self.open.append(len(self.nodes) - 1)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.open.pop()

    def handle_endtag(self, tag):
        for i in range(len(self.open) - 1, -1, -1):
            if self.nodes[self.open[i]]["tag"] == tag:
                del self.open[i:]
                break

    def line(self, i):
        """The element and everything around it."""
        while i is not None:
            yield i
            i = self.nodes[i]["up"]

    def is_one(self, i, selector):
        a = self.nodes[i]["a"]
        return any(s.strip() == "#" + a.get("id", " ") or s.strip().split(" ")[-1] in ["." + c for c in a.get("class", "").split()]
                   for s in selector.split(","))

    def box(self, i):
        """Where it stands on the 1920 x 1080 page as far as the styles say it, cut off by what is around it."""
        px = lambda style, name: float(m[1]) if (m := re.fullmatch(r"(-?[\d.]+)(?:px)?", style.get(name, ""))) else None
        chain, x, y, out = list(self.line(i))[::-1], 0.0, 0.0, (0.0, 0.0, 1920.0, 1080.0)
        for k in chain:
            style = self.nodes[k]["style"]
            x, y = x + (px(style, "left") or 0), y + (px(style, "top") or 0)
            w, h = px(style, "width"), px(style, "height")
            if w and h:
                out = (max(out[0], x), max(out[1], y), min(out[2], x + w), min(out[3], y + h))
        return out if out[2] > out[0] and out[3] > out[1] else (0.0, 0.0, 1920.0, 1080.0)


def area(b):
    return max(0, b[2] - b[0]) * max(0, b[3] - b[1])


def over(b, c):
    """The share of box b that c lies on."""
    return area((max(b[0], c[0]), max(b[1], c[1]), min(b[2], c[2]), min(b[3], c[3]))) / max(1, area(b))


def seen(page, i, frames, switches):
    """[from, to) in frames of the scene in which this element is on, by the hard switches of its opacity and of those around it."""
    spans = [(0, frames)]
    for k in page.line(i):
        events = sorted((at(t), on, before) for selector, t, on, before in switches if page.is_one(k, selector))
        if not events:
            continue
        on, since, parts = events[0][2], 0, []
        for f, now, _ in events:
            if on and not now:
                parts.append((since, f))
            elif now and not on:
                since = f
            on = now
        parts += [(since, frames)] if on else []
        spans = [(max(a, c), min(b, d)) for a, b in spans for c, d in parts if min(b, d) > max(a, c)]
    return spans


def on_page(row, html, clips):
    """Every stretch of a clip that one built scene shows, without what a held picture or a later clip covers."""
    page, frames, switches = Page(html), row["frames"], []
    for m in FADE.finditer(page.script):
        selector, start, end, alone, value, t = m.groups()
        got = OPACITY.search(end or value or "")
        if not got:
            continue
        if alone:
            switches.append((alone, float(t), float(got[1]) > .5, float(got[1]) <= .5))
        elif (long := float((re.search(r"duration:\s*([\d.]+)", end) or [0, 1])[1])) <= HARD:
            before, t = OPACITY.search(start), float(t) + long / 2      # on its first moment a fade still shows the old value
            switches.append((selector, t, float(got[1]) > .5, float(before[1]) > .5 if before else float(got[1]) <= .5))
    moved = MOVES.findall(page.script)
    still = lambda i: not any(page.is_one(k, s) for k in page.line(i) for s in moved)
    number = lambda a, name: float(a.get(name) or 0)
    videos, covers = [], []
    for i, node in enumerate(page.nodes):
        a = node["a"]
        if node["tag"] == "video" and a.get("src"):
            begin = at(number(a, "data-start"))
            stop = min(frames, begin + at(number(a, "data-duration") or 1e6))
            spans = [(max(x, begin), min(y, stop)) for x, y in seen(page, i, frames, switches) if min(y, stop) > max(x, begin)]
            videos.append((i, a, begin, spans))
            if begin or spans and spans[0][0]:
                covers += [(i, x, y) for x, y in spans]
        elif node["tag"] == "img":                     # a held picture: what is switched on is the picture or the box around it
            k = next((k for k in page.line(i) if any(page.is_one(k, s[0]) for s in switches)), None)
            covers += [(k, x, y) for x, y in seen(page, i, frames, switches) if x] if k is not None else []
    covers = [(i, x, y, page.box(i)) for i, x, y in covers if still(i)]
    out = []
    for i, a, begin, spans in videos:
        clip, box = clips.get(a.get("id")), page.box(i)
        if clip and clip.get("src") in RAW:
            src, crop, first = RAW[clip["src"]], clip.get("crop"), at(clip["start"])
        elif not a["src"].startswith(("assets/clips/", "writer-clips/")):
            src, crop, first = a["src"].split("?")[0], None, 0
        else:
            continue                 # cut by a tool of its own: it is not known from where
        for j, x, y, cover in covers:
            if j > i and over(box, cover) > .9:
                spans = [s for p, q in spans for s in ((p, min(q, x)), (max(p, y), q)) if s[1] > s[0]]
        first += at(number(a, "data-media-start"))
        out += [Show(row["id"], src, tuple(crop) if crop else None, first + x - begin, row["frame0"] + x, y - x, box) for x, y in spans]
    return out


def shows(project):
    """Every stretch of footage in the built scenes, in the order of the video."""
    if is_selection(project) or (project / ".writer.json").is_file():      # a chapter copy keeps both in one map
        data = selection(project)
        rows, clips = data["slices"], data.get("clips") or []
    else:
        rows = json.loads((project / "tools/slices.json").read_text("utf8"))
        clips = json.loads((project / "tools/clips.json").read_text("utf8"))
    by_id = {c["id"]: c for c in clips}
    ids = sorted((r["id"] for r in rows), key=len, reverse=True)
    out = []
    for r in rows:
        ff, path = r.get("ff"), project / "compositions" / f"{r['id']}.html"
        if ff and ff.get("src") in RAW:
            card = ff.get("card") or {}
            box = (card["x"], card["y"], card["x"] + card["w"], card["y"] + card["h"]) if "w" in card else (0, 0, 1920, 1080)
            out.append(Show(r["id"], RAW[ff["src"]], tuple(ff["crop"]) if ff.get("crop") else None, at(ff.get("t0", r["start"])), r["frame0"], r["frames"], box))
        elif path.is_file():
            out += on_page(r, path.read_text("utf8"), by_id)
        else:
            for c in clips:          # no page to read: take its clips as whole stretches
                if not c.get("footage") and c.get("src") in RAW and next((i for i in ids if c["id"] == i or c["id"].startswith(i + "-")), None) == r["id"]:
                    out.append(Show(r["id"], RAW[c["src"]], tuple(c["crop"]) if c.get("crop") else None, at(c["start"]), r["frame0"], at(c["end"]) - at(c["start"])))
    return sorted((s for s in out if s.n > 0), key=lambda s: s.a)


def file_of(project, src):
    return (project.parent if src.startswith("raw/") else project) / src


def frames(path, first, count, crop, size=(W, H), pix="gray"):
    """`count` frames from frame `first` on, at 30 a second as the renderer takes them."""
    raw = path.parent.name == "raw"
    vf = ("" if raw else f"fps={FPS},") + (f"crop={crop[2]}:{crop[3]}:{crop[0]}:{crop[1]}," if crop else "") + f"scale={size[0]}:{size[1]}:flags=area,format={pix}"
    for hw in (HW, []) if raw else ([],):         # the graphics card can be busy or refuse: then the processor reads these few frames
        p = subprocess.run(["ffmpeg", "-v", "error", *hw, "-ss", f"{max(0, first / FPS - 0.004):.4f}", "-i", str(path), "-frames:v", str(count),
                            "-vf", vf, "-f", "rawvideo", "-"], capture_output=True)
        if not p.returncode and p.stdout:
            break
    p.check_returncode()
    pic = np.frombuffer(p.stdout, np.uint8)
    return pic.reshape(-1, size[1], size[0]).astype(np.int16) if pix == "gray" else pic.reshape(-1, size[1], size[0], 3)


def judge(pic, at_end):
    """Number of stray frames and size of the change, or None. `pic` runs in time; at_end looks from the last frame back."""
    if at_end:
        pic = pic[::-1]
    step = np.abs(np.diff(pic, axis=0)).mean((1, 2))
    if len(step) < REACH + 2:
        return None
    n = int(step[:REACH].argmax())
    calm = float(np.median(step[n + 1:])) if len(step) > n + 1 else 0
    return (n + 1, float(step[n]), calm) if step[n] >= LOUD and step[n] >= AGAINST * max(calm, 0.5) else None


def look(job):
    """What one edge of a stretch shows: [frames, change, around], or nothing. `other` is the stretch on the far side of the cut."""
    project, s, end, other = job
    n = min(LOOK, s.n)
    pic = frames(file_of(project, s.src), s.first + s.n - n if end else s.first, n, s.crop)
    if len(pic) < n:
        if s.src.startswith("raw/") and not end:
            raise ValueError(f"{s.src} gave {len(pic)} of {n} frames at {s.first / FPS:.3f} s")
        if end or len(pic) < 2:
            return None              # a clip that runs out is scene_times.py's to say
    hit = judge(pic, end)
    if hit and other:
        far = frames(file_of(project, other.src), other.first if end else other.first + other.n - 1, 1, other.crop)
        stray = pic[-hit[0]:] if end else pic[:hit[0]]
        if len(far) and max(np.abs(p - far[0]).mean() for p in stray) < SAME * hit[1]:
            return None
    return [hit[0], round(hit[1], 1), round(hit[2], 1)] if hit else None


def across(all_shows, s, end):
    """(what stands there on the other side of the cut, does it carry this stretch on)."""
    edge = s.end if end else s.a
    near = [t for t in all_shows if t is not s and abs((t.a if end else t.end) - edge) <= 1]
    for t in near:
        if (t.src, t.crop) == (s.src, s.crop) and abs((t.first - s.first - s.n) if end else (s.first - t.first - t.n)) <= 1:
            return t, True
    near = [t for t in near if over(s.box, t.box) > .5]
    return max(near, key=lambda t: over(s.box, t.box) * over(t.box, s.box), default=None), False


def remembered(project, stamp):
    known = {}
    for file in (project.parent / "checks").glob(".edges-*.json"):      # the chapters looked at these before they were joined
        try:
            old = json.loads(file.read_text("utf8"))
            if old["stamp"] == stamp:
                known |= old["seen"]
        except (OSError, ValueError, KeyError, TypeError):
            pass
    return known


def check(project, want=()):
    """(findings, stretches, looked at now). A finding is one cut: its text, its moment and the stretches on both sides."""
    every = shows(project)
    rows = [s for s in every if s.src != RAW["cam"] and (not want or s.scene in want) and (s.src.startswith("raw/") or file_of(project, s.src).is_file())]
    if not rows:
        return [], 0, 0
    stats = {src: (st.st_size, st.st_mtime_ns if src.startswith("raw/") else 0) for src in {s.src for s in every if file_of(project, s.src).is_file()}
             for st in [file_of(project, src).stat()]}
    stamp = [2, FPS, LOOK, REACH, LOUD, AGAINST, SAME]
    known, jobs, edges = remembered(project, stamp), {}, []
    for s in rows:
        for end in (False, True):
            other, carried = across(every, s, end)
            if carried:
                continue
            if other and other.src not in stats:
                other = None
            key = json.dumps([[t.src, stats[t.src], t.crop, t.first, t.n] if t else None for t in (s, other)] + [end])
            jobs[key] = (project, s, end, other)
            edges.append((s, end, other, key))
    new = [k for k in jobs if k not in known]
    with ThreadPoolExecutor(4) as pool:
        fresh = dict(zip(new, pool.map(look, [jobs[k] for k in new])))
    if new:
        memory = project.parent / "checks" / f".edges-{project.name}.json"
        memory.parent.mkdir(exist_ok=True)
        part = memory.with_name(f"{memory.name}.{os.getpid()}")
        part.write_text(json.dumps({"stamp": stamp, "seen": {k: v for k, v in (known | fresh).items() if want or k in jobs}}), encoding="utf8")     # a look at one scene forgets nothing
        into_place(part, memory)                               # another preflight may be reading it
    known |= fresh
    cuts = {}
    for s, end, other, key in edges:
        if known[key]:
            cuts.setdefault(s.end if end else s.a, {})[(s, end)] = (other, *known[key])
    found = {}
    for frame, hits in sorted(cuts.items()):
        s, end = next(iter(hits))                                      # one clip that ends on the same strange frames in five scenes is one line
        same = (s.src, end, s.first + (s.n if end else 0), hits[s, end][1]) if len(hits) == 1 else frame
        if same in found:
            found[same]["also"] += finding(frame, hits)["pairs"]
            found[same]["also_in"].append(s.scene)
        else:
            found[same] = finding(frame, hits)
    for f in found.values():
        if f["also"]:
            f["text"] += ". The same frames of this clip also stand at a cut of " + ", ".join(dict.fromkeys(f["also_in"]))
        del f["also_in"]
    return list(found.values()), len(rows), len(new)


def finding(frame, hits):
    """One cut: what the writer reads, and the pairs of stretches (before, after) that stand on its two sides."""
    text, pairs = [], []
    for (s, end), (other, k, size, calm) in hits.items():
        when = (s.first + s.n - k if end else s.first) / FPS
        side, do, way = ("last", "end", "earlier") if end else ("first", "begin", "later")
        source = "recording" if s.src.startswith("raw/") else Path(s.src).name
        many = "" if k == 1 else "s"
        text.append(f"{s.scene}: its {side} {k} frame{many} may show another picture ({source} {when:.3f} s, change {size}, {calm} around). "
                    f"Look at them; if it flashes, {do} there {k} frame{many} {way}")
        pair = (s, other) if end else (other, s)
        if not any(set(pair) - {None} <= set(p) for p in pairs):
            pairs = [p for p in pairs if not set(p) - {None} <= set(pair)] + [pair]
    first = next(iter(hits))[0]
    strays = [[side, max(ks)] for side, last in (("before", True), ("after", False)) if (ks := [hit[1] for (_, end), hit in hits.items() if end == last])]
    return {"rule": "edge", "scene": first.scene, "t": round(frame / FPS, 3), "frame": frame, "text": "; ".join(dict.fromkeys(text)), "strays": strays, "pairs": pairs, "also": [], "also_in": []}


def project_of(argv, about):
    """The copy named on the command line, or the help or one plain line."""
    if not argv or {"-h", "--help"} & set(argv):
        print(about)
        sys.exit(0 if argv else 2)
    project = Path(argv[0]).resolve()
    if not is_selection(project) and not any((project / name).is_file() for name in ("tools/slices.json", ".writer.json")):
        sys.exit(f"no built scenes in {project}: name a built copy, work/<id>/full-A")
    return project


def main(argv):
    start, out = time.time(), None
    if "--json" in argv:
        i = argv.index("--json")
        out, argv = Path(argv[i + 1]), argv[:i] + argv[i + 2:]
    found, total, now = check(project_of(argv, __doc__), set(argv[1:]))
    for f in found:
        print("look " + f["text"])
    if out:
        plain = lambda s: s and {k: getattr(s, k) for k in s.__dataclass_fields__}
        out.write_text(json.dumps([f | {k: [[plain(s) for s in p] for p in f[k]] for k in ("pairs", "also")} for f in found]), encoding="utf8")
    print(f"edges: {len(found)} to look at in {total} stretches of footage, {now} looked at now, {time.time() - start:.1f} s")


if __name__ == "__main__":
    main(sys.argv[1:])
