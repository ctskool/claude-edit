#!/usr/bin/env python3
"""Look at every frame of a finished render for faults no still can show. It reports and never stops anything (exit 0).

  python -B templates/charcoal/build_kit/picture_check.py work/<id>/out/<id>-v1.mp4 --project work/<id>
  ... --scenes hk-open,hk-chart  only these scenes and the cut on each side of them: a note round, a few seconds. It writes
                             picture-<mp4 name>-scenes.jpg and .json: the report of the whole film stays as it is
  ... --out FILE.jpg             where the sheet goes (default work/<id>/review/picture-<mp4 name>.jpg, and .json beside it)
  ... --cpu                      no GPU decode    --parts 4    pieces decoded side by side

One decode serves every rule. d = how much the small grey picture (160x90, 0 to 255) changed since the frame before.
  stray   1 to 3 wrong frames between two hard changes, calm on both sides: at the edge of a scene or clip, or in the
          middle of a scene when the picture before comes back after them
  black   1 to 3 frames of sudden black between two pictures
  clip    a clip (or its file) stops before its scene does, and the picture shows it
Only if you have time, at the end of the sheet in grey, because most of these are meant or come from the recording:
  dip     4 to 6 black frames (a film that opens on black, or a beat inside it)
  edge    the first or last one or two frames of a scene do not match the rest of it
  steps   motion that sticks: 9 or more doubled frames within a second
  double  two hard changes within 3 frames that lead somewhere new (a jerky scroll, two cards changing a frame apart)
  hold    a designed scene where nothing moves for over 5 s, with the words he says over it. Most are cards he talks over,
          and a video can have dozens: the 3 longest get a row, the others one line of text each under the last row

Read the sheet from the top: one row per finding, frames before, during (orange edge) and after.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import subprocess
import sys
import time

import numpy as np

W, H = 160, 90                          # what comes out of the decoder
HARD = 8.0                              # d of a hard change
HOLD_SECONDS, HOLD_AREA, HOLD_LEVEL, HOLD_STEP = 5.0, 0.0008, 5, 6
FACE = (480, 600)                       # the face window at scale 1 (build.mjs)
PLACES = {"stag": (1400, 372, .9833), "pipT": (1512, 48, .75), "pip": (1512, 582, .75), "pipL": (48, 582, .75),
          "inset": (1424, 500, .8333), "cell": (1428, 411, .925), "mid": (1428, 305, .925), "right": (1344, 206, 1),
          "corner": (1566, 538, .5375), "cornerUp": (1566, 488, .5375), "left": (96, 206, 1)}
HOLD_ROWS = 3                           # still scenes shown with pictures, longest first
BOTTOM = 860                            # the moving ground starts below this line
RULES = ("stray", "black", "clip", "dip", "edge", "steps", "double", "hold")
LATER = RULES[3:]                       # more false alarms than faults on the videos this was tuned on: last, in grey
TITLE = {"stray": "WRONG PICTURE", "black": "SUDDEN BLACK", "dip": "BLACK MOMENT", "edge": "SCENE EDGE", "clip": "CLIP STOPS EARLY",
         "steps": "MOTION STICKS", "double": "TWO JUMPS", "hold": "NOTHING MOVES"}


# ---- the file and its scenes ----
def probe(mp4):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height,r_frame_rate,nb_frames,duration", "-of", "json", str(mp4)], capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"cannot read {mp4}: {r.stderr.strip()[-200:]}")
    s = next(iter(json.loads(r.stdout).get("streams", [])), None)
    if not s:
        sys.exit(f"cannot read {mp4}: there is no picture in it")
    a, b = s["r_frame_rate"].split("/")
    fps = int(a) / int(b)
    if str(s.get("nb_frames", "")).isdigit():
        return int(s["nb_frames"]), fps
    if "duration" not in s:
        sys.exit(f"cannot read {mp4}: it does not say how many frames it has (an mkv?), give the mp4")
    return round(float(s["duration"]) * fps), fps


def read_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf8"))
    except (OSError, ValueError):
        return default


def scenes_of(project, n, mp4=None):
    """The built scenes that lie in this file, and a remark when they do not seem to be this file's."""
    if not project:
        return [], "no project given: only the picture rules ran"
    data = read_json(Path(project) / "full/tools/slices.json", [])
    rows = data.get("slices", []) if isinstance(data, dict) else data
    rows = [s for s in rows if s["frame0"] + s["frames"] <= n]
    if not rows:
        return [], "no full/tools/slices.json for this file: scene edges, clips and holds were not checked"
    end = rows[-1]["frame0"] + rows[-1]["frames"]
    record = read_json(Path(mp4).with_name(Path(mp4).stem + "-render.json"), {}) if mp4 else {}
    if end != n and record.get("scope") != "pilot":
        return rows, f"the scene list ends at frame {end}, the file at {n}: scene names may belong to another build"
    return rows, ""


def face_boxes(project, scene):
    """Where the face window is during a scene, in 1920x1080, with room for its edge and shadow."""
    pg, out = scene.get("pg") or {}, []
    if pg.get("win"):
        w = pg["win"]
        out.append((w["x"], w["y"], w["scale"]))
    if pg.get("moves"):
        rows = sorted(project["faces"], key=lambda f: f["t"])
        a, b = scene["start"], scene["end"]
        during = [f["place"] for i, f in enumerate(rows) if f["t"] < b and (i + 1 == len(rows) or rows[i + 1]["t"] > a - .6)]
        out += [project["places"][p] for p in during if p in project["places"]]
    return [(x, y, FACE[0] * s, FACE[1] * s) for x, y, s in out]


def hold_masks(home, scenes):
    known = dict(PLACES)
    for s in scenes:
        w = (s.get("pg") or s.get("ff") or {}).get("win")
        if w:
            known[(s.get("pg") or s.get("ff"))["place"]] = (w["x"], w["y"], w["scale"])
    project = {"faces": read_json(Path(home) / "full/faces.json", []) if home else [], "places": known}
    out = {}
    for i, s in enumerate(scenes):
        if not s.get("pg"):
            continue
        m = np.ones((H, W), bool)
        m[BOTTOM * H // 1080:] = False
        for x, y, w, h in face_boxes(project, s):
            m[max(0, int(y * H / 1080) - 2):int((y + h) * H / 1080) + 3, max(0, int(x * W / 1920) - 2):int((x + w) * W / 1920) + 3] = False
        out[i] = m
    return out


# ---- the one decode ----
GPU = ["-hwaccel", "cuda", "-hwaccel_output_format", "cuda", "-threads", "1"]


def command(mp4, first, count, fps, gpu, size=(W, H), pix="gray"):
    w, h = size
    # Steps of two and three on the card average neighbouring pixels; one big step would skip most of them.
    down = [f"scale_cuda={w * m}:{h * m}:interp_algo=bilinear" for m in ((4, 2, 1) if w < 300 else (2, 1))]
    vf = (",".join(down) + f",hwdownload,format=nv12,format={pix}"
          if gpu else f"scale={w}:{h}:flags=area,format={pix}")
    seek = ["-ss", f"{(first - .5) / fps:.6f}"] if first else []
    return ["ffmpeg", "-v", "error", "-nostdin", *(GPU if gpu else ["-threads", "1"]), *seek, "-i", str(mp4), "-map", "0:v:0",
            "-frames:v", str(count), "-fps_mode", "passthrough", "-vf", vf, "-f", "rawvideo", "-"]


class Signals:
    def __init__(self, n, fps):
        self.n, self.fps = n, fps
        self.d = np.full(n, np.nan, np.float32)
        self.mean = np.full(n, np.nan, np.float32)
        self.over = np.full((5, n), np.nan, np.float32)      # over[k][i] = the change since k frames before, k = 2 to 4
        self.same = np.full(n, -1, np.int8)      # sampled: 1 = the same picture as a second ago, 0 = something moved
        self.route = "gpu"


def take(sig, pics, base, lo, scene_at, masks):
    """Measure frames lo.. of a run of small pictures whose first one is frame `base`."""
    back, hi = round(sig.fps), base + len(pics)
    if lo >= hi:
        return
    sig.mean[lo:hi] = pics[lo - base:].mean((1, 2))
    for g in (1, 2, 3, 4):
        x = max(lo, base + g) - base
        if x < len(pics):
            (sig.d if g == 1 else sig.over[g])[base + x:hi] = np.abs(pics[x:] - pics[x - g:len(pics) - g]).mean((1, 2))
    for i in range(-(-max(lo, base + back) // HOLD_STEP) * HOLD_STEP, hi, HOLD_STEP):
        s = scene_at[i]
        if s in masks and scene_at[i - back] == s:
            moved = np.abs(pics[i - base] - pics[i - base - back]) > HOLD_LEVEL
            sig.same[i] = (moved & masks[s]).sum() < HOLD_AREA * masks[s].sum()


def measure(sig, mp4, first, last, scene_at, masks, gpu):
    """Frames first..last-1 into the signals. Reads a second earlier for the hold rule. False when the decode fell short."""
    back = round(sig.fps)
    a = max(0, first - back)
    size, got, old = W * H, a, np.zeros((0, H, W), np.int16)
    p = subprocess.Popen(command(mp4, a, last - a, sig.fps, gpu), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        while got < last:
            raw = p.stdout.read(size * min(128, last - got))
            k = len(raw) // size
            if not k:
                break
            pics = np.concatenate([old, np.frombuffer(raw, np.uint8, k * size).reshape(k, H, W)], dtype=np.int16)
            take(sig, pics, got - len(old), max(got, first), scene_at, masks)
            old = pics[-back:]
            got += k
    finally:
        p.stdout.close()
        if p.poll() is None and got < last:
            p.kill()
        p.wait()
    return got >= last


def scene_map(n, scenes):
    at = np.full(n, -1, np.int32)
    for i, s in enumerate(scenes):
        at[s["frame0"]:s["frame0"] + s["frames"]] = i
    return at


def scan(mp4, n, fps, ranges=None, scenes=(), masks=None, parts=4, gpu=True):
    sig = Signals(n, fps)
    scene_at = scene_map(n, scenes)
    if ranges is None:
        step = n // parts + 1
        jobs = [(a, min(n, a + step)) for a in range(0, n, step)]
    else:
        jobs = [(max(0, a), min(n, b)) for a, b in ranges]

    def one(job):
        if gpu and measure(sig, mp4, *job, scene_at, masks or {}, True):
            return "gpu"
        if not measure(sig, mp4, *job, scene_at, masks or {}, False):
            raise ValueError(f"the file could not be decoded to frame {job[1]}")
        return "cpu"
    with ThreadPoolExecutor(parts) as ex:
        used = list(ex.map(one, jobs))
    sig.route = "gpu" if set(used) == {"gpu"} else "cpu" if not gpu else f"{used.count('cpu')} of {len(used)} parts without the GPU"
    return sig


# ---- the rules ----
def peak(d, a, b):
    x = d[max(0, a):b]
    x = x[~np.isnan(x)]
    return float(x.max()) if len(x) else 0.0


def stray(sig, seams=()):
    """seams: frames on which a scene or a clip starts. Without them only pictures that come back are wrong pictures."""
    d, out, seams = sig.d, [], set(seams)
    for i in np.flatnonzero(np.nan_to_num(d) >= HARD):
        i = int(i)
        for g in (1, 2, 3):
            j = i + g
            if i < 6 or j >= sig.n - 5 or np.isnan(d[i - 5:j + 6]).any():
                break
            if d[j] >= HARD and (g == 1 or d[i + 1:j].max() < HARD):
                least, around = min(d[i], d[j]), max(peak(d, i - 5, i), peak(d, j + 1, j + 6))
                returns = float(sig.over[g + 1][j]) < .5 * least          # the picture after is the one before
                seam = any(x in seams for x in range(i, j + 1))
                if least >= 4 * around or (returns and least >= 2 * around):
                    out.append(dict(rule="stray" if seam or returns else "double", first=i, last=j - 1,
                                    note=f"{g} frame{'s' * (g > 1)}, change {d[i]:.0f} in and {d[j]:.0f} out, {around:.1f} around"))
                break
    return out


def black(sig):
    m, out, i = np.nan_to_num(sig.mean, nan=99.), [], 1
    dark = m < 4
    while i < sig.n:
        if dark[i] and not dark[i - 1]:
            j = i
            while j < sig.n and dark[j]:
                j += 1
            if j - i <= 6 and j < sig.n and m[i - 1] > 6 and m[j] > 6:
                out.append(dict(rule="dip" if j - i > 3 else "black", first=i, last=j - 1, note=f"{j - i} black frame{'s' * (j - i > 1)}"))
            i = j
        i += 1
    return out


def edges(sig, scenes):
    """One or two frames at the edge of a scene that match neither the scene nor what lies on the other side of the cut."""
    d, out = sig.d, []
    for s in scenes:
        a, e = s["frame0"], s["frame0"] + s["frames"] - 1
        if s["frames"] < 8 or e >= sig.n:
            continue
        # the jump inside the scene, the calm that follows it, the cut itself, the frames in question
        for what, x, calm, cut, bad in (("first", a + 1, (a + 2, a + 5), a, (a, a)), ("second", a + 2, (a + 3, a + 6), a, (a, a + 1)),
                                        ("last", e, (e - 3, e), e + 1, (e, e)), ("second last", e - 1, (e - 4, e - 1), e + 1, (e - 1, e))):
            y = peak(d, *calm)
            if d[x] > 6 and d[x] > 3 * y + 3 and 0 < cut < sig.n and d[cut] > 4:
                out.append(dict(rule="edge", scene=s["id"], first=bad[0], last=bad[1], note=f"{what} frame against its scene: {d[x]:.0f}, then {y:.1f}"))
                break
    return out


def steps(sig):
    d, n = np.nan_to_num(sig.d), sig.n
    if n < 40:
        return []
    side = lambda k: np.max([d[k + j:n - 6 + k + j] for j in range(3)], axis=0)
    left, right, mid = side(0), side(4), d[3:n - 3]
    hi, lo = np.maximum(left, right), np.minimum(left, right)
    stuck = np.zeros(n, int)
    stuck[3:n - 3] = (lo >= 1) & (hi <= 3 * lo) & (mid <= .2 * hi)
    hits, spans = np.flatnonzero(np.convolve(stuck, np.ones(30, int), "valid") >= 9), []
    for h in map(int, hits):
        if spans and h <= spans[-1][1] + 30:
            spans[-1][1] = h
        else:
            spans.append([h, h])
    out = []
    for a, b in spans:
        k = np.flatnonzero(stuck[a:b + 30]) + a
        out.append(dict(rule="steps", first=int(k[0]), last=int(k[-1]), note=f"{len(k)} doubled frames in {(k[-1] - k[0] + 1) / sig.fps:.1f} s"))
    return out


def holds(sig, scenes):
    out, back = [], round(sig.fps)
    for s in scenes:
        a, b = s["frame0"], s["frame0"] + s["frames"]
        at = [i for i in range(-(-a // HOLD_STEP) * HOLD_STEP, min(b, sig.n), HOLD_STEP) if sig.same[i] >= 0]
        run, best = [], []
        for i in at + [None]:
            if i is not None and sig.same[i] == 1:
                run.append(i)
                continue
            if len(run) > len(best):
                best = run
            run = []
        if best and (best[-1] - best[0] + back) / sig.fps > HOLD_SECONDS:
            out.append(dict(rule="hold", scene=s["id"], first=best[0] - back, last=best[-1], note=f"nothing moves for {(best[-1] - best[0] + back) / sig.fps:.1f} s"))
    return out


def boxes(f, end):
    while f.tell() + 8 <= end:
        at = f.tell()
        size, kind = int.from_bytes(f.read(4), "big"), f.read(4)
        if size == 1:
            size = int.from_bytes(f.read(8), "big")
        elif size == 0:
            size = end - at
        if size < 8:
            return
        yield kind, at + size
        f.seek(at + size)


def picture_seconds(path):
    """Length of the picture track of an mp4, read from its header."""
    with open(path, "rb") as f:
        for kind, end in boxes(f, Path(path).stat().st_size):
            if kind != b"moov":
                continue
            film = 0                                                 # the film's ticks a second
            for kind, end in boxes(f, end):
                if kind == b"mvhd":
                    f.read(16 if f.read(4)[0] == 1 else 8)
                    film = int.from_bytes(f.read(4), "big")
                if kind != b"trak":
                    continue
                length = handler = None
                shown = 0                                            # the edit list: what a player shows, without frames kept back for reordering
                for kind, end in boxes(f, end):
                    if kind == b"edts":
                        for kind, _ in boxes(f, end):
                            if kind == b"elst":
                                w = 8 if f.read(4)[0] == 1 else 4
                                for _ in range(int.from_bytes(f.read(4), "big")):
                                    span, first = int.from_bytes(f.read(w), "big"), int.from_bytes(f.read(w), "big", signed=True)
                                    shown += span if first >= 0 else 0
                                    f.read(4)
                    if kind != b"mdia":
                        continue
                    for kind, _ in boxes(f, end):
                        if kind == b"mdhd":
                            wide = f.read(4)[0] == 1
                            f.read(16 if wide else 8)
                            rate = int.from_bytes(f.read(4), "big")
                            length = int.from_bytes(f.read(8 if wide else 4), "big") / rate
                        elif kind == b"hdlr":
                            handler = f.read(12)[8:12]
                if handler == b"vide" and length:
                    return shown / film if shown and film else length
    raise ValueError("no picture track")


def seconds(path):
    try:
        return picture_seconds(path)
    except (OSError, ValueError, ZeroDivisionError, IndexError):
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)], capture_output=True, text=True)
        try:
            return float(r.stdout)
        except ValueError:
            return None


def page_clips(home, scenes):
    """[(scene, file, start, length asked for, first second of the file)] for every clip on the built pages."""
    out = []
    for s in scenes:
        page = Path(home) / "full/compositions" / f"{s['id']}.html"
        if not s.get("pg") or not page.exists():
            continue
        for tag in re.findall(r"<video\b[^>]*>", page.read_text(encoding="utf8")):
            a = dict(re.findall(r'([\w-]+)="([^"]*)"', tag))
            try:
                out.append((s, Path(home) / "full" / a["src"].split("?")[0], float(a.get("data-start", 0)), float(a["data-duration"]), float(a.get("data-media-start", 0))))
            except (KeyError, ValueError):
                pass
    return out


def clips(sig, rows):
    """Clips that end before their scene with nothing taking over, listed only when the picture jumps there or goes dead."""
    out, known = [], {}
    for s, f, start, asked, begin in rows:
        length = s["frames"] / sig.fps
        if f not in known:
            known[f] = seconds(f)
        have = known[f]
        ends = [(start + asked, "is set to stop")] + ([(start + have - begin, "runs out of file")] if have else [])
        at, why = min(ends)
        frame, last = s["frame0"] + int(np.ceil(at * sig.fps - 1e-3)), s["frame0"] + s["frames"] - 1   # the first frame without it
        if at >= length - .02 or frame > last or frame < s["frame0"] + 2:
            continue
        if any(o is s and at - .5 <= o_start <= at + .1 for o, _, o_start, _, _ in rows):
            continue                                                 # the next clip takes over
        jump, calm = peak(sig.d, frame - 1, min(frame + 2, last + 1)), peak(sig.d, frame - 6, frame - 1)
        shows = jump > 2 and jump > 3 * calm + 1
        dead = why == "runs out of file" and last - frame >= 8 and calm > .5 and peak(sig.d, frame + 1, last + 1) < .1 * calm
        if shows or dead:
            out.append(dict(rule="clip", scene=s["id"], first=frame, last=last, note=f"{f.name} {why} {length - at:.2f} s before its scene ends"
                            + ("" if shows else ", the picture stands still")))
    return out


def merge(found):
    """One finding per place: the first rule in RULES names it, the others are mentioned."""
    out, alone = [], ("steps", "double", "hold")
    for f in sorted(found, key=lambda f: (RULES.index(f["rule"]), f["first"])):
        for o in out:
            if f["rule"] not in alone and o["rule"] not in alone and f["first"] <= o["last"] + 1 and f["last"] >= o["first"] - 1:
                if f["rule"] != o["rule"]:
                    o["note"] += f"; also {TITLE[f['rule']].lower()}"
                break
        else:
            out.append(f)
    return out


def share(found):
    """(findings that get a row with pictures, still scenes that get a line of text): only the longest still scenes get a row."""
    still = sorted((f for f in found if f["rule"] == "hold"), key=lambda f: (f["first"] - f["last"], f["first"]))
    return [f for f in found if f["rule"] != "hold"] + still[:HOLD_ROWS], sorted(still[HOLD_ROWS:], key=lambda f: f["first"])


# ---- the sheet ----
def clock(frame, fps):
    t = frame / fps
    return f"{int(t // 60)}:{t % 60:05.2f}"


def words_between(words, a, b, most=24):
    said = [w[0] for w in words if w[2] > a and w[1] < b]
    return " ".join(said[:most]) + (" ..." if len(said) > most else "")


def in_video(scenes):
    """Frame of the file -> frame of the video. They differ only in the joined scenes of one chapter (chapter_check.py)."""
    shift = [(s["frame0"], s["frame0"] + s["frames"], s["at"] - s["frame0"]) for s in scenes if "at" in s]
    return lambda x: next((x + d for a, b, d in shift if a <= x < b), x)


def six(f, n):
    """Six frames to show and which of them are the fault."""
    a, b = f["first"], f["last"]
    if f["rule"] == "hold":
        lead = [a + round((b - a) * k / 5) for k in range(6)]
    elif f["rule"] == "steps":
        lead = list(range(a - 1, a + 5))
    elif b - a >= 4:
        lead = [a - 1, a, a + 1, b - 1, b, b + 1]
    else:
        room = 6 - (b - a + 1)
        lead = list(range(a - (room + 1) // 2, a - (room + 1) // 2 + 6))
    lead = [min(n - 1, max(0, x)) for x in lead]
    return lead, [a <= x <= b and f["rule"] != "hold" for x in lead]


def grab(mp4, frames, fps, gpu, size):
    """These frames in colour. A short run is one decode, scattered frames are one small decode each."""
    w, h = size
    runs = []
    for x in sorted(set(frames)):
        if runs and x - runs[-1][-1] <= 12:
            runs[-1].append(x)
        else:
            runs.append([x])
    got = {}
    for run in runs:
        count = run[-1] - run[0] + 1
        for g in ([True, False] if gpu else [False]):
            raw = subprocess.run(command(mp4, run[0], count, fps, g, size, "rgb24"), capture_output=True).stdout
            if len(raw) == count * w * h * 3:
                break
        a = np.frombuffer(raw, np.uint8)[:len(raw) // (w * h * 3) * w * h * 3].reshape(-1, h, w, 3)
        for x in run:
            if x - run[0] < len(a):
                got[x] = a[x - run[0]]
    return got


def font(size):
    from PIL import ImageFont
    for name in ("arial.ttf", "DejaVuSans.ttf", "Helvetica.ttc"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default(size)


def sheet(mp4, sig, found, out, heading, gpu=True, cell=(384, 216), rows=10, text=(), at=lambda x: x):
    """text: findings without pictures, one line each under the last row."""
    from PIL import Image, ImageDraw
    w, h = cell
    pad, bar, top = 6, 52, 40
    big, small = font(20), font(16)
    with ThreadPoolExecutor(4) as ex:
        pictures = list(ex.map(lambda f: grab(mp4, six(f, sig.n)[0], sig.fps, gpu, cell), found))
    files = []
    for page in range(0, max(1, len(found)), rows):
        part = found[page:page + rows]
        end = top + max(1, len(part)) * (h + bar + 24)
        below = text if page + rows >= len(found) else ()
        im = Image.new("RGB", (6 * (w + pad) + pad, end + (34 + 22 * len(below) if below else 0)), "#17160f")
        dr = ImageDraw.Draw(im)
        dr.text((pad, 8), heading + (f"   sheet {page // rows + 1}" if len(found) > rows else ""), "#f4efe4", big)
        if not part:
            dr.text((pad, top + 20), "Nothing found.", "#f4efe4", big)
        for r, f in enumerate(part):
            y = top + r * (h + bar + 24)
            faint = f["rule"] in LATER
            line = f"{page + r + 1}.  {f['time']}   {f.get('scene') or '-'}   {TITLE[f['rule']]}{'  (if you have time)' if faint else ''}   {f['note']}"
            dr.text((pad, y + 2), line, "#b9b2a3" if faint else "#ff9b52", big)
            dr.text((pad, y + 28), f"says: {f['words'] or '(nothing)'}"[:230], "#d8d2c4", small)
            for k, (x, bad) in enumerate(zip(*six(f, sig.n))):
                left = pad + k * (w + pad)
                if x in pictures[page + r]:
                    im.paste(Image.fromarray(pictures[page + r][x]), (left, y + bar))
                if bad:
                    dr.rectangle((left - 1, y + bar - 1, left + w, y + bar + h), outline="#8f897c" if faint else "#ff7a1a", width=5)
                dr.text((left + 2, y + bar + h + 1), f"{clock(at(x), sig.fps)}  frame {at(x)}", "#ff9b52" if bad else "#8f897c", small)
        if below:
            dr.text((pad, end + 4), f"{len(below)} more scenes where nothing moves, none for longer (if you have time)", "#b9b2a3", big)
        for k, f in enumerate(below):
            dr.text((pad, end + 32 + 22 * k), f"{len(found) + k + 1}.  {f['time']}   {f.get('scene') or '-'}   {f['note']}   says: {f['words']}"[:230], "#8f897c", small)
        name = out if not page else out.with_name(f"{out.stem}-{page // rows + 1}{out.suffix}")
        im.save(name, quality=86)
        files.append(name)
    return files


# ---- all of it ----
def check(mp4, project=None, only=None, parts=4, gpu=True, out=None):
    t0 = time.time()
    mp4 = Path(mp4)
    n, fps = probe(mp4)
    scenes, remark = scenes_of(project, n, mp4)
    ranges = None
    if only:
        lost = set(only) - {s["id"] for s in scenes}
        if lost:
            sys.exit("not in this file: " + ", ".join(sorted(lost)))
        picked = [s for s in scenes if s["id"] in only]
        ranges = []
        for s in picked:
            a, b = s["frame0"] - 15, s["frame0"] + s["frames"] + 15
            if ranges and a <= ranges[-1][1]:
                ranges[-1][1] = b
            else:
                ranges.append([a, b])
    looked, at = picked if only else scenes, in_video(scenes)
    masks = {i: m for i, m in hold_masks(project, scenes).items() if not only or scenes[i]["id"] in only}
    sig = scan(mp4, n, fps, ranges, scenes, masks, parts, gpu)
    t1 = time.time()
    media = page_clips(project, scenes) if project else []
    seams = [s["frame0"] for s in scenes] + [s["frame0"] + int(np.ceil(start * fps - 1e-3)) for s, _, start, _, _ in media if start]
    names = {s["id"] for s in looked}
    found = stray(sig, seams) + black(sig) + edges(sig, looked) + steps(sig) + holds(sig, looked)
    found = merge(found + clips(sig, [row for row in media if row[0]["id"] in names]))
    words = read_json(Path(project) / "raw/cut_words.json", []) if project else []
    for f in found:
        here = next((s for s in scenes if s["frame0"] <= f["first"] < s["frame0"] + s["frames"]), None)
        f.setdefault("scene", here["id"] if here else None)
        f["time"] = clock(at(f["first"]), fps)
        wide = 0 if f["rule"] in ("hold", "steps") else 1.5
        f["words"] = words_between(words, at(f["first"]) / fps - wide, at(f["last"]) / fps + wide)
    # A look at a few scenes has its own name: final_set.py and changed.py take picture-<film>.json for the whole film.
    out = Path(out) if out else Path(project or mp4.parent) / ("review" if project else "") / f"picture-{mp4.stem}{'-scenes' if only else ''}.jpg"
    out.parent.mkdir(parents=True, exist_ok=True)
    count = {r: sum(f["rule"] == r for f in found) for r in RULES}
    head = f"{mp4.name}   {len(looked)} scenes, {clock(n, fps)}" if not only else f"{mp4.name}   only {', '.join(only)}"
    rows, text = share(found)
    found = rows + text
    for f in found:
        f["pictured"] = f not in text
    for old in read_json(out.with_suffix(".json"), {}).get("sheets", [])[1:]:          # further pages of the sheet before this one
        (out.parent / Path(old).name).unlink(missing_ok=True)
    files = sheet(mp4, sig, rows, out, head, gpu, text=text, at=at)
    seen = int((~np.isnan(sig.mean)).sum())
    spent = {"scan": round(t1 - t0, 1), "all": round(time.time() - t0, 1)}
    record = dict(file=str(mp4), frames=n, looked_at=seen, remark=remark, decode=sig.route, seconds=spent, count=count, findings=found, sheets=[str(f) for f in files])
    out.with_suffix(".json").write_text(json.dumps(record, indent=1), encoding="utf8")
    return record


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mp4")
    ap.add_argument("--project")
    ap.add_argument("--scenes", help="comma separated scene ids")
    ap.add_argument("--out")
    ap.add_argument("--parts", type=int, default=4)
    ap.add_argument("--cpu", action="store_true")
    a = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")           # an odd character in his words must not end a check that is done
    only = [s for s in (a.scenes or "").split(",") if s] or None
    r = check(a.mp4, a.project, only, max(1, a.parts), not a.cpu, a.out)
    print(f"picture check: {r['looked_at']} of {r['frames']} frames in {r['seconds']['all']} s (decode {r['seconds']['scan']} s, {r['decode']})"
          + (f"\n  note: {r['remark']}" if r["remark"] else ""))
    if only:
        print(f"  only these scenes, written to {Path(r['sheets'][0]).with_suffix('.json')}")
    text = [f for f in r["findings"] if not f["pictured"]]
    for i, f in enumerate((f for f in r["findings"] if f["pictured"]), 1):
        print(f"  {i:2}. {f['time']:>8}  {f['scene'] or '-':20} {TITLE[f['rule']]:16} {f['note']}   \"{f['words'][:90]}\"")
    if text:
        print(f"  {len(text)} more scenes where nothing moves, as text on the sheet: " + ", ".join(f"{f['time'].split('.')[0]} {f['scene']}" for f in text))
    print("  " + ("nothing found" if not r["findings"] else "look at") + ": " + "  ".join(r["sheets"]))


if __name__ == "__main__":
    main()
