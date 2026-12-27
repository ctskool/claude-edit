#!/usr/bin/env python3
"""What a repair changed, found by program and shown before and after.

Two versions of the finished film, for the checker who looks at a repair:

  python -B templates/charcoal/build_kit/changed.py work/<id> v1 v2        (or two mp4 files instead of v1 and v2)

  -> work/<id>/review/changed-v1-v2/   changed-01.jpg ...   every scene whose picture changed, BEFORE beside AFTER, with his words
                                       cuts-01.jpg ...      the cuts on both sides of it: last 2 and first 2 frames, before and after
                                       motion-01.jpg ...    every changed scene as it runs now, 6 to 18 even frames, and what the picture check named in it
                                       changed.json         the same as data

The renderer copies a scene that it did not draw again byte for byte. So the bytes say which scenes are surely the same, and
only the others are decoded and compared, frame by frame at 960x540, until the change is certain. A scene that was drawn
again and looks the same is named too, with the largest difference found in it.

review_set.py uses the first half of this file for a chapter: what a built scene is made from, and what differs since the last set.
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import sys
import time

import numpy as np

import picture_check as pc
import stills as st

FPS = st.FPS
LOUD = 20                       # 3x3 pixels in one frame at 960x540. Two renders of the same picture: up to 14.3 (moving edges)
LASTS = 6                       # the same, signed and averaged over half a second. Two renders of the same picture: up to 4.2
STILL = 4                       # 3x3 pixels of a full-size still. The same page drawn twice is the same to the last pixel
SURE = 15                       # frames read after the first changed one: the clearest of them is shown
CELL, CUT_CELL, RUN_CELL = 1100, 640, 400


# ---- what a scene is made from ----
def content(path, known=None):
    """[size, time, hash]. `known` is the same of an earlier set: an untouched file is not read again."""
    now = st.stamp(path)
    if now is None:
        return None
    if known and known[:2] == now:
        return known
    h, size = hashlib.sha256(), now[0]
    with open(path, "rb") as f:
        if size <= 64 << 20:
            h.update(f.read())
        else:                                             # his face for the whole video: 64 samples
            for k in range(64):
                f.seek(k * (size - 65536) // 63)
                h.update(f.read(65536))
    return [*now, h.hexdigest()[:16]]


def short(text):
    return hashlib.sha256(text.encode("utf8")).hexdigest()[:12]


def window(page, rows):
    """{scene: the face window's place when it begins, and its steps during it}. "off" when it never shows."""
    his = lambda found: [x for x in found if "#facewin" in x[:2] and "transformOrigin" not in x]
    return {i: "off" if off else [[[name, value] for _, name, value in his(place)], [[round(t, 2), text.split(" ", 1)[1]] for t, _, text in his(during)]]
            for i, (place, during, off) in st.places_over(st.window_steps(page)[0], rows).items()}


def inputs(project, page, hosts, rows, known=None):
    """{"stage": what every scene stands on, "files": {name: content}, "scenes": {scene: its own page, files, crop, length, words, window}}"""
    files, old = {}, (known or {}).get("files", {})

    def names(text):
        found = [n for n in st.named(text) if not n.endswith((".m4a", ".mp3", ".wav"))]
        for n in found:
            if n not in files:
                files[n] = content(project / st.unquote(n), old.get(n))
        return found
    shared = re.sub(r'<pre id="ground">.*?</pre>', "", st.HOST.sub("", page), flags=re.S)
    shared = re.sub(r"^\s*(//|tl\.|main\.).*$", "", re.sub(r"<!--.*?-->", "", shared, flags=re.S), flags=re.M)
    shared = re.sub(r"\s+", " ", re.sub(r'data-(duration|media-start)="[\d.]+"', "", shared))
    data = {"stage": [short(shared), names(shared)], "files": files, "scenes": {}}
    said, place, footage = st.Words(project).rows, window(page, hosts), {r["id"]: r for r in rows}
    for h in hosts:
        i, a, b = h["id"], h["start"], h["end"]
        text = re.sub(rf"(?<![\w-]){re.escape(i)}(?!\w)", "§", (project / "compositions" / f"{i}.html").read_text(encoding="utf8"))
        ff = footage.get(i, {}).get("ff")
        data["scenes"][i] = {"page": [short(x.strip()) for x in text.splitlines() if x.strip()], "files": names(text.replace("§", i)), "crop": ff,
                             "frames": st.scene_frames(footage.get(i, h))[1], "window": place[i],
                             "said": [[w, round(s - a, 2)] for w, s, _ in said if a <= s < b]}
    return json.loads(json.dumps(data))                   # as it comes back from the manifest


def compare(old, new):
    """({scene: [what differs]}, {scenes that differ only in what (nearly) all of them share}). A new scene has the reason "new"."""
    was, now = old["scenes"], new["scenes"]
    both = [i for i in now if i in was]
    lines = {i: (Counter(was[i]["page"]) - Counter(now[i]["page"]), Counter(now[i]["page"]) - Counter(was[i]["page"])) for i in both}
    everywhere = [Counter(x for i in both for x in lines[i][k]) for k in (0, 1)]
    common = [{x for x, n in c.items() if n >= max(3, len(both) / 2)} for c in everywhere]
    turned = {i for i in both if not any(lines[i]) and was[i]["page"] != now[i]["page"]}      # the same lines in another order: what lies on top
    file = lambda data, names: {n: (data["files"].get(n) or [0, 0, None])[2] for n in names}
    stage = old["stage"][0] != new["stage"][0] or file(old, old["stage"][1]) != file(new, new["stage"][1])
    out, shared = {i: ["new"] for i in now if i not in was}, set()
    for i in both:
        a, b, why = was[i], now[i], []
        if any(set(x) - c for x, c in zip(lines[i], common)) or (i in turned and len(turned) < max(3, len(both) / 2)):
            why.append("page")
        if file(old, a["files"]) != file(new, b["files"]):
            why.append("pictures or clips")
        if a["crop"] != b["crop"]:
            why.append("footage or crop")
        if a["frames"] != b["frames"]:
            why.append("length")
        if [w for w, _ in a["said"]] != [w for w, _ in b["said"]] or any(abs(x[1] - y[1]) > .05 for x, y in zip(a["said"], b["said"])):
            why.append("words under it")
        if a["window"] != b["window"]:
            why.append("his window")
        if why:
            out[i] = why
        elif stage or any(lines[i]) or i in turned:
            shared.add(i)
    return {i: out[i] for i in now if i in out}, shared


def after_a_repair(film):
    """What the picture check of this film says beside a changed scene. None when it has not looked at the whole of this film yet."""
    file = film.parent.parent / "review" / f"picture-{film.stem}.json"
    data = pc.read_json(file, {}) if file.is_file() and file.stat().st_mtime >= film.stat().st_mtime else {}
    part = "looked_at" in data and data["looked_at"] < data.get("frames", 0)      # only some scenes: "nothing found" would be said of all
    return [f for f in data["findings"] if f["rule"] != "hold"] if "findings" in data and not part else None


def around(order, changed, before=()):
    """The cuts to look at: beside a changed scene, and where two scenes meet that did not meet before."""
    met = set(zip(before, before[1:]))
    return [(a, b) for a, b in zip(order, order[1:]) if a in changed or b in changed or (met and (a, b) not in met)]


# ---- two pictures ----
def smooth(d):
    """Mean of every 3x3 pixels."""
    d = d.astype(np.float32)
    d = d[:-2] + d[1:-1] + d[2:]
    return (d[:, :-2] + d[:, 1:-1] + d[:, 2:]) / 9


def loud(d, least):
    """The strongest mean of 3x3 pixels. Worked out only where a pixel is above `least`: nowhere else can the mean be."""
    a = np.abs(d)
    y, x = divmod(int(a.argmax()), a.shape[1])
    here = float(abs(d[max(0, y - 1):y + 2, max(0, x - 1):x + 2].mean()))
    if a[y, x] <= least:
        return here
    over = a > least
    y, x = np.flatnonzero(over.any(1)), np.flatnonzero(over.any(0))
    part = d[max(0, y[0] - 2):y[-1] + 3, max(0, x[0] - 2):x[-1] + 3]
    return max(here, float(np.abs(smooth(part)).max())) if min(part.shape) > 2 else here


def gap(old, new):
    """The strongest difference between two picture files, 0 when they are the same."""
    from PIL import Image
    if old.stat().st_size == new.stat().st_size and (old.samefile(new) or old.read_bytes() == new.read_bytes()):
        return 0.
    with Image.open(old) as a, Image.open(new) as b:
        if a.size != b.size:
            return 255.
        a, b = (np.asarray(x.convert("RGB"), np.int16) for x in (a, b))
    return max(loud(a[..., k] - b[..., k], STILL) for k in range(3))      # a label can change its colour and keep its grey


def marked(old, new, least=STILL):
    """The new picture with a line round what changed, when that is a small part of it."""
    from PIL import ImageDraw
    new = new.copy()
    if old.size == new.size:
        d = np.abs(np.asarray(old, np.int16) - np.asarray(new, np.int16)).max(2)
        y, x = np.nonzero(smooth(d) > least)
        if len(x) and (x.max() - x.min()) * (y.max() - y.min()) < .5 * new.width * new.height:
            box = max(1, x.min() - 8), max(1, y.min() - 8), min(new.width - 2, x.max() + 10), min(new.height - 2, y.max() + 10)
            ImageDraw.Draw(new).rectangle(box, outline="#ff7a1a", width=3)
    return new


def sheets(folder, kind, items, cols, cell, per):
    """items: {"title", "said", "picture"}. Pictures are functions, so that a long list is never in memory at once."""
    names = []
    with ThreadPoolExecutor(8) as pool:
        for n, k in enumerate(range(0, len(items), per)):
            part = [{**s, "name": j} for j, s in enumerate(items[k:k + per])]
            name = f"{kind}-{n + 1:02d}.jpg"
            tmp = folder / f".{name}"
            st.sheet(part, {s["name"]: pool.submit(s["picture"]) for s in part}, cols, cell, tmp)
            tmp.replace(folder / name)
            names.append(name)
    for old in folder.glob(f"{kind}-*.jpg"):
        if old.name not in names:
            old.unlink()
    return names


# ---- two films: which frames are the same bytes ----
def atoms(b, a, end):
    while a + 8 <= end:
        n, kind = struct.unpack_from(">I4s", b, a)
        head = 8
        if n == 1:
            n, head = struct.unpack_from(">Q", b, a + 8)[0], 16
        elif n == 0:
            n = end - a
        if n < head:
            return
        yield kind, a + head, a + n
        a += n


class Film:
    """Where every frame of an mp4 lies in the file."""

    def __init__(self, path):
        self.path = Path(path)
        moov = b""
        with open(path, "rb") as f:
            end, a = f.seek(0, 2), 0
            while a + 8 <= end:
                f.seek(a)
                head = f.read(16)
                n, kind = struct.unpack_from(">I4s", head)
                n = struct.unpack_from(">Q", head, 8)[0] if n == 1 else n or end - a
                if kind == b"moov":
                    f.seek(a)
                    moov = f.read(n)
                    break
                a += max(n, 8)
        box = next((b for b in map(lambda t: self.track(moov, *t[1:]), (t for t in atoms(moov, 8, len(moov)) if t[0] == b"trak")) if b[b"hdlr"][8:12] == b"vide"), None)
        if not box:
            sys.exit(f"cannot read {path}: no picture track")
        u = lambda b, kind=">u4": np.frombuffer(b, kind).astype(np.int64)
        one, n = u(box[b"stsz"][4:12])
        self.size = np.full(n, one) if one else u(box[b"stsz"][12:12 + 4 * n])
        chunk = u(box[b"stco"][8:]) if b"stco" in box else u(box[b"co64"][8:], ">u8")
        runs = u(box[b"stsc"][8:]).reshape(-1, 3)
        per = np.repeat(runs[:, 1], np.diff(np.append(runs[:, 0], len(chunk) + 1)))
        first, before = np.repeat(np.cumsum(per) - per, per), np.cumsum(self.size) - self.size
        self.at = np.repeat(chunk, per) + before - before[first]
        self.keys = u(box[b"stss"][8:]) - 1 if b"stss" in box else np.arange(n)
        self.n = int(n)
        self.plain = b"ctts" not in box                   # frames lie in the order they are shown
        coded = box[b"stsd"]
        k = max(coded.find(b"avcC"), coded.find(b"hvcC"))
        self.head = coded[k:k + struct.unpack_from(">I", coded, k - 4)[0] - 4] if k > 3 else coded

    def track(self, b, a, end):
        out = {}
        for kind, x, y in atoms(b, a, end):
            out.update(self.track(b, x, y) if kind in (b"mdia", b"minf", b"stbl") else {kind: b[x:y]})
        return out


def line_up(old, new):
    """(the old frame shown at every new frame, True where that is only a guess: a stretch that got longer or shorter)."""
    if old.n == new.n:
        return np.arange(new.n), np.zeros(new.n, bool)
    from difflib import SequenceMatcher
    group = lambda f: [tuple(x) for x in np.split(f.size, f.keys[1:])]
    a, b = group(old), group(new)
    x, y = np.append(old.keys, old.n), np.append(new.keys, new.n)
    was, guess = np.zeros(new.n, np.int64), np.zeros(new.n, bool)
    for _, i, j, k, m in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        i, j, k, m = x[i], x[j], y[k], y[m]
        if m > k:
            was[k:m] = np.arange(i, j) if j - i == m - k else np.minimum(old.n - 1, i + np.arange(m - k) * max(1, j - i) // (m - k))
            guess[k:m] = j - i != m - k
    return was, guess


def same_bytes(old, new, was):
    """True for every new frame that is a copy of its old one, and so are all frames it is decoded from."""
    out = np.zeros(new.n, bool)
    if old.head != new.head or not (old.plain and new.plain):
        return out
    ask = np.flatnonzero(old.size[was] == new.size)

    def part(frames):
        with open(old.path, "rb") as f, open(new.path, "rb") as g:
            for i in frames:
                f.seek(old.at[was[i]])
                g.seek(new.at[i])
                out[i] = f.read(int(new.size[i])) == g.read(int(new.size[i]))
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(part, np.array_split(ask, 64)))
    keys = new.keys[np.isin(was[new.keys], old.keys)]
    for i in np.flatnonzero(~out):                        # up to the next key frame a copy may stand on a changed picture
        if i and not out[i - 1] and i not in keys:
            continue
        k = np.searchsorted(keys, i, "right")
        out[i:keys[k] if k < len(keys) else new.n] = False
    return out


# ---- two films: does the picture differ ----
def read(path, first, count, gpu):
    """Small pictures, one array each: the grey picture and below it the two of its colours. yuvj: 0 to 255, as the limits were measured."""
    w, h = 960, 810
    p = subprocess.Popen(pc.command(path, first, count, FPS, gpu, (960, 540), "yuvj420p"), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=w * h)
    try:
        for _ in range(count):
            raw = p.stdout.read(w * h)
            if len(raw) < w * h:
                raise EOFError
            yield np.frombuffer(raw, np.uint8).reshape(h, w).astype(np.int16)
    finally:
        p.stdout.close()
        p.kill()
        p.wait()


def differs(old, new, a, b, count, gpu=True):
    """(first changed frame counted from the start or None, the clearest one, how strong). Stops soon after a change is certain."""
    first, best, top, blocks, total = None, 0, 0., [], None
    x, y = read(old, a, count, gpu), read(new, b, count, gpu)
    try:
        for k, (p, q) in enumerate(zip(x, y)):
            d = q - p
            now, weight = loud(d, LOUD), LOUD
            total = d if total is None else total + d
            if k % 5 == 4:                                # half a second in three blocks: noise cancels out, a thin line stays
                blocks, total = [*blocks[-2:], total], None
                lasting = loud(blocks[0] + blocks[1] + blocks[2], LASTS * 15) / 15 if len(blocks) == 3 else 0
                if lasting / LASTS > now / LOUD:
                    now, weight = lasting, LASTS
            if now / weight > top:
                top, best = now / weight, k
            if first is None and now > weight:
                first = max(0, k - 14) if weight == LASTS else k
                last = k + SURE
            if first is not None and k >= last:
                break
    except EOFError:
        if gpu:
            return differs(old, new, a, b, count, False)
        raise ValueError(f"cannot decode frames {b} to {b + count} of {Path(new).name}, or {a} to {a + count} of {Path(old).name}") from None
    finally:
        x.close()
        y.close()
    return first, best, round(top, 2)


def scenes(home, new, same, was):
    """The scenes of the new film. Without a list that fits, the stretches that were drawn again stand for them."""
    rows, note = pc.scenes_of(home, new.n, new.path) if home else ([], "no project")
    if rows and rows[-1]["frame0"] + rows[-1]["frames"] == new.n:
        return rows, note
    parts = []
    for a, b in zip(new.keys, [*new.keys[1:], new.n]):
        whole = bool(same[a:b].all())
        if parts and parts[-1][2] == whole and was[a] - was[a - 1] == 1:
            parts[-1][1] = int(b)
        else:
            parts.append([int(a), int(b), whole])
    return [{"id": f"from {pc.clock(a, FPS)}", "frame0": a, "frames": b - a} for a, b, _ in parts], "no scene list fits this film: stretches instead of scenes"


def films(old_path, new_path, home, out, gpu=True, parts=6):
    began = time.time()
    old, new = Film(old_path), Film(new_path)
    was, guess = line_up(old, new)
    same = same_bytes(old, new, was)
    rows, note = scenes(home, new, same, was)
    if home and (home / "full/tools/slices.json").is_file() and (home / "full/tools/slices.json").stat().st_mtime > new.path.stat().st_mtime:
        note = note or "the project was built again after this film: a scene name may be off by one, the times are right"
    bytes_done = time.time()

    def look(r):
        a, n = r["frame0"], r["frames"]
        if same[a:a + n].all():
            return None
        if guess[a:a + n].any() or was[a + n - 1] - was[a] != n - 1:
            return {"first": 0, "clearest": n // 2, "strength": None, "why": "new, or another length"}
        k = int(np.flatnonzero(~same[a:a + n])[0])
        first, best, top = differs(old.path, new.path, int(was[a + k]), a + k, n - k, gpu)
        return {"first": None if first is None else first + k, "clearest": best + k, "strength": top, "why": "picture"}
    with ThreadPoolExecutor(parts) as ex:
        found = {r["id"]: f for r, f in zip(rows, ex.map(look, rows)) if f}
    scanned = time.time()
    by, order = {r["id"]: r for r in rows}, [r["id"] for r in rows]
    changed = [i for i in order if i in found and found[i]["first"] is not None]
    first = lambda i: by[i]["frame0"]                     # where something was taken out two scenes meet that are both old
    cuts = [(a, b) for a, b in zip(order, order[1:]) if a in changed or b in changed or was[first(b)] - was[first(b) - 1] != 1]
    out.mkdir(parents=True, exist_ok=True)
    words = pc.read_json(Path(home) / "raw/cut_words.json", []) if home else []
    near = [i for i in order if i not in changed and any(i in c for c in cuts)]
    machine = after_a_repair(new.path)
    beside = [f for f in machine or [] if any(first(i) <= f["last"] and f["first"] < first(i) + by[i]["frames"] for i in changed + near)]
    names = film_sheets(old, new, was, by, found, changed, cuts, words, out, gpu) | {"motion": motion(new, by, changed, beside, words, out, gpu)}
    length = lambda ids: round(sum(by[i]["frames"] for i in ids) / FPS, 1)
    data = {"before": str(old.path), "after": str(new.path), "remark": note, "changed": {i: {**found[i], "frame0": by[i]["frame0"], "frames": by[i]["frames"]} for i in changed},
            "neighbours": near, "same_again": {i: found[i]["strength"] for i in found if i not in changed}, "cuts": cuts, "sheets": names, "picture_check": None if machine is None else beside,
            "film_seconds": {"changed": length(changed), "with_neighbours": length(changed + near), "before": round(old.n / FPS, 1), "all": round(new.n / FPS, 1)},
            "seconds": {"bytes": round(bytes_done - began, 1), "compare": round(scanned - bytes_done, 1), "sheets": round(time.time() - scanned, 1)}}
    (out / "changed.json").write_text(json.dumps(data, indent=1), encoding="utf8")
    return data


def pick(path, frames, size, gpu):
    """{frame: its picture in colour}. One decode for frames that lie near each other: starting a decoder is what costs."""
    w, h = size
    for g in ([True, False] if gpu else [False]):
        cmd = pc.command(path, frames[0], len(frames), FPS, g, size, "rgb24")
        k = cmd.index("-vf") + 1
        cmd[k] = "select='" + "+".join(f"eq(n,{x - frames[0]})" for x in frames) + "'," + cmd[k]
        raw = subprocess.run(cmd, capture_output=True).stdout
        if len(raw) == len(frames) * w * h * 3:
            return dict(zip(frames, np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3)))
    return {}


def film_sheets(old, new, was, by, found, changed, cuts, words, out, gpu):
    from PIL import Image
    show, ends = {}, {}
    for i in changed:                                     # the clearest moment and one far from it
        a, n = by[i]["frame0"], by[i]["frames"]
        best = found[i]["clearest"]
        far = max((int(n * p / 100) for p in st.PLACES), key=lambda k: abs(k - best))
        show[i] = [a + k for k in sorted({best, min(n - 1, far)})]
    for i in {x for c in cuts for x in c}:
        a, n = by[i]["frame0"], by[i]["frames"]
        ends[i] = [a, min(a + 1, a + n - 1), max(a, a + n - 2), a + n - 1]
    big, small = (1088, 612), (CUT_CELL, CUT_CELL * 9 // 16)
    shown = sorted({x for v in show.values() for x in v} | {x for a, b in cuts for x in (*ends[a][2:], *ends[b][:2])})
    got, jobs = {}, []
    for path, frames in ((new.path, shown), (old.path, sorted({int(was[x]) for x in shown}))):
        for x in frames:
            if jobs and jobs[-1][0] == path and x - jobs[-1][1][0] < 600:
                jobs[-1][1].append(x)
            else:
                jobs.append((path, [x]))
    with ThreadPoolExecutor(6) as ex:
        for path, pictures in ex.map(lambda j: (j[0], pick(*j, big, gpu)), jobs):
            got.update({(path, x): a for x, a in pictures.items()})

    def picture(path, size, x):
        if (path, int(x)) not in got:
            return Image.new("RGB", size, "#7a1f1f")
        im = Image.fromarray(got[path, int(x)])
        return im if size == big else im.resize(size, Image.LANCZOS)

    def pair(size, x, title):
        before, after = lambda: picture(old.path, size, was[x]), lambda: picture(new.path, size, x)
        said = pc.words_between(words, x / FPS - 1.5, x / FPS + 1.5)
        return ({"title": f"BEFORE  {title}", "said": said, "picture": before}, {"title": f"AFTER  {title}", "said": said, "picture": lambda: marked(before(), after(), LOUD)})
    where = lambda i, x: f"{i}  {pc.clock(x, FPS)}  {(x - by[i]['frame0']) / FPS:.2f} s in"
    stills = [s for i in changed for x in show[i] for s in pair(big, x, where(i, x))]
    rows = []
    for a, b in cuts:
        four = [pair(small, x, f"{i} {pc.clock(x, FPS)} {what}") for i, x, what in zip((a, a, b, b), (*ends[a][2:], *ends[b][:2]), ("last but one", "last", "first", "second"))]
        rows += [p for p, _ in four] + [q for _, q in four]
    return {"changed": sheets(out, "changed", stills, 2, big[0], 4), "cuts": sheets(out, "cuts", rows, 4, small[0], 16)}


def motion(new, by, changed, findings, words, out, gpu):
    """Every changed scene as it runs now: a repair often leaves its new fault between two stills."""
    from PIL import Image
    want = []
    for i in changed:
        a, n = by[i]["frame0"], by[i]["frames"]
        k = min(n, 6 if n < 4 * FPS else 12 if n < 8 * FPS else 18)
        frames = {a + round(j * (n - 1) / max(1, k - 1)): "" for j in range(k)}
        for f in findings:                                # the frame before, the wrong ones, the frame after
            if f["last"] - f["first"] < 5:
                for x in range(max(a, f["first"] - 1), min(a + n, f["last"] + 2)):
                    frames[x] = pc.TITLE[f["rule"]].lower() if f["first"] <= x <= f["last"] else frames.get(x, "")
        want.append((i, sorted(frames.items())))
    size, got = (480, 270), {}
    with ThreadPoolExecutor(6) as ex:
        for part in ex.map(lambda w: pick(new.path, [x for x, _ in w[1]], size, gpu), want):
            got.update(part)

    def item(i, x, what):
        picture = lambda: Image.fromarray(got[x]).resize((RUN_CELL, RUN_CELL * 9 // 16), Image.LANCZOS) if x in got else Image.new("RGB", (RUN_CELL, RUN_CELL * 9 // 16), "#7a1f1f")
        return {"title": f"{what.upper() + '  ' if what else ''}{i}  {pc.clock(x, FPS)}", "said": pc.words_between(words, x / FPS - .7, x / FPS + .7), "picture": picture}
    return sheets(out, "motion", [item(i, x, what) for i, frames in want for x, what in frames], 6, RUN_CELL, 36)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run", help="work/<id>")
    ap.add_argument("before", help="v1, or an mp4")
    ap.add_argument("after", help="v2, or an mp4")
    ap.add_argument("--out", help="another folder for the sheets")
    ap.add_argument("--cpu", action="store_true")
    a = ap.parse_args(argv)
    home = Path(a.run) if Path(a.run).is_dir() else st.ROOT / a.run
    home = home.resolve()
    mp4 = lambda v: Path(v) if v.endswith(".mp4") else home / "out" / f"{home.name}-{v}.mp4"
    for v in (a.before, a.after):
        if not mp4(v).is_file():
            sys.exit(f"no film {mp4(v)}")
    tag = lambda v: Path(v).stem.removeprefix(home.name + "-")
    out = Path(a.out) if a.out else home / "review" / f"changed-{tag(a.before)}-{tag(a.after)}"
    r = films(mp4(a.before), mp4(a.after), home, out, not a.cpu)
    s, t = r["film_seconds"], r["seconds"]
    span = lambda x: f"{int(x // 60)}:{x % 60:04.1f}"
    print(f"{len(r['changed'])} scenes changed, {span(s['changed'])} of {span(s['all'])}; with their neighbours {span(s['with_neighbours'])}   "
          f"(bytes {t['bytes']} s, comparing {t['compare']} s, sheets {t['sheets']} s)" + (f"\n  note: {r['remark']}" if r["remark"] else ""))
    for i, f in r["changed"].items():
        print(f"  {pc.clock(f['frame0'], FPS):>8} to {pc.clock(f['frame0'] + f['frames'], FPS):>8}  {i:20} "
              + (f["why"] if f["strength"] is None else f"differs from {f['first'] / FPS:.2f} s in, clearest at {pc.clock(f['frame0'] + f['clearest'], FPS)}"))
    if r["same_again"]:
        print("  drawn again, same picture (1 = the least that counts as changed): " + ", ".join(f"{i} {v:.2f}" for i, v in r["same_again"].items()))
    if s["before"] != s["all"]:
        print(f"  the film was {span(s['before'])}, now {span(s['all'])}: a cut where something was taken out is on the sheets too")
    for f in r["picture_check"] or []:
        print(f"  picture check there: {f['time']}  {f.get('scene') or '-'}  {pc.TITLE[f['rule']].lower()}  {f['note']}")
    if r["picture_check"] is None and r["cuts"]:
        print("  the picture check has not looked at the whole of this film yet: a single wrong frame inside a scene may be missing here. Run this again after it")
    if r["cuts"]:
        n = {k: len(v) for k, v in r["sheets"].items()}
        print(f"  neighbours: {', '.join(r['neighbours']) or 'none'}\n  look at: {out / 'changed-*.jpg'} ({n['changed']}), cuts-*.jpg ({n['cuts']}, {len(r['cuts'])} cuts) and motion-*.jpg ({n['motion']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
