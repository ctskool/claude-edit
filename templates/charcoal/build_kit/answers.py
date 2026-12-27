#!/usr/bin/env python3
"""Every line of a preflight that may be a fault gets an answer from the chapter's writer, who has looked at its frames.

  python -B templates/charcoal/build_kit/answers.py work/<id> --writer A             what is still open. Exit 1 while a line is
  python -B templates/charcoal/build_kit/answers.py work/<id> --writer A --review    for the reviewer: every line answered "fine", the frames beside the reason

preflight.py gives each such line a short name and a picture (work/<id>/checks/look/<name>.jpg): stray frames beside a cut, his
window changing place, clips that stand still. A line that was fixed goes away by itself. One that is right as it is gets one
line in work/<id>/full-A/answers.txt:

  3f9a1c fine: the page is already scrolling before the cut and goes on after it

Only his window on one side for a moment (HOLD) is never fine: it is repaired.

The name stays while that place stays as it is, also in the joined video, and changes when the picture there changes: then the
old answer no longer counts. tools/chapter_done.py refuses a chapter with an open line. An answer is the writer's word, not an
approval: the reviewer looks at the same frames.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

KIT = Path(__file__).resolve().parent
FPS, FILE = 30, "answers.txt"
CELL = (640, 360)
LINE = re.compile(r"^[\s*`-]*([0-9a-f]{6})\b[`:\s-]*fine\b[\s:,.-]*(.*)$", re.I)
WORDS = 3                        # "fine: ok" says nothing about the frames
REPAIR = {"HOLD"}                # never right as it is, whatever is written


def name_of(*what):
    return hashlib.sha256(json.dumps(what, sort_keys=True, default=str).encode()).hexdigest()[:6]


def given(project):
    """{name: reason}. The joined video knows what its chapters answered."""
    files = [*sorted(p for p in project.parent.glob("full-*/" + FILE) if not p.parent.name.startswith("full-note")), project / FILE] if project.name == "full" else [project / FILE]
    out = {}
    for path in files:
        if path.is_file():
            for line in path.read_text("utf-8-sig", errors="replace").splitlines():
                if found := LINE.match(line):
                    out[found[1].lower()] = found[2].strip()
    return out


def answered(said, item):
    """Is there a reason that says what was seen? The example copied as it stands (<what you saw ...>) is none."""
    reason = said.get(item["id"], "")
    return item.get("rule") not in REPAIR and len(reason.split()) >= WORDS and not reason.startswith("<")


def still_open(project, items):
    said = given(project)
    return [i for i in items if not answered(said, i)]


# ---- the lines of one preflight ----
def pages(project, rows):
    """What each scene shows, as one short name: its page, its footage, the clips it cuts. The clip folder's name is not part of it."""
    from chapter_scope import is_selection, selection
    tools = project / "tools/clips.json"
    clips = (selection(project).get("clips") or []) if is_selection(project) else json.loads(tools.read_text("utf8")) if tools.is_file() else []
    clips = {c["id"]: [c.get(k) for k in ("src", "crop", "start", "end")] for c in clips}
    out = {}
    for r in rows:
        path = project / "compositions" / f"{r['id']}.html"
        html = path.read_text("utf8").replace("writer-clips/", "assets/clips/") if path.is_file() else ""
        ff = r.get("ff") or {}
        out[r["id"]] = name_of(html, [clips[i] for i in re.findall(r'<video id="([^"]+)"', html) if i in clips], [ff.get(k) for k in ("src", "crop", "t0")])
    return out


def file_name(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16] if path.is_file() else "gone"


def edge_items(project, found, rows, shown):
    """A cut is known by the frames that meet there: which clip, which part of it, which frame, on both sides."""
    media, out = {}, []

    def side(s, end):
        if not s:
            return None
        if not s["src"].startswith("raw/") and s["src"] not in media:
            media[s["src"]] = file_name(project / s["src"])
        return [s["scene"], media.get(s["src"], s["src"]), s["crop"], s["box"], s["first"] + (s["n"] if end else 0)]
    for f in found:
        at = lambda frame: next((r["id"] for r in rows if r["frame0"] <= frame < r["frame0"] + r["frames"]), None)
        bare = [shown.get(at(f["frame"] + d)) for pair in f["pairs"] for s, d in zip(pair, (-1, 0)) if not s]
        out.append({"id": name_of("edge", [[side(a, True), side(b, False)] for a, b in f["pairs"] + f.get("also", [])], bare), **f})
    return out


def note_items(project, notes, rows):
    """scene_times.py's notes: a clip that stands still, a move nobody sees, his camera frozen for a moment."""
    out, by_id, late = [], {r["id"]: r for r in rows}, {}
    for text in notes:
        if text.endswith("never seen"):
            late.setdefault(text.split(":")[0], []).append(text)
    # One cause (a page built longer than its scene) can give hundreds of moves: one line a scene.
    notes = [t for t in notes if not t.endswith("never seen")] + [
        ts[0] if len(ts) == 1 else f"{ts[0].removesuffix(': never seen')}, and {len(ts) - 1} more: never seen" for ts in late.values()]
    for text in notes:
        r = by_id.get(re.split(r"[:,]", text)[0])
        if not r:
            continue                 # about the project, not about a place in it
        first, last = r["frame0"], r["frame0"] + r["frames"] - 1
        clip = re.search(r": (\S+\.(?:mp4|webm|mov)) ", text)
        still = re.search(r"(?:last|runs out) ([\d.]+) s", text)
        frozen = re.search(r"froze from ([\d.]+) to ([\d.]+) s", text)
        begin = round(float(frozen[1]) * FPS) if frozen else last - round(float(still[1]) * FPS) if still else last - 2
        end = round(float(frozen[2]) * FPS) if frozen else last
        want = [begin - 6, begin - 3, begin, (begin + end) // 2, end] if still or frozen else [begin, begin + 1, last]
        path = next(iter(project.glob("assets/*/" + clip[1])), None) if clip else None
        out.append({"id": name_of("note", text, file_name(path) if path else None), "rule": "clip" if clip else "note", "scene": r["id"],
                    "t": round(first / FPS, 3), "text": text, "frames": sorted({min(max(f, first), last) for f in want})})
    return out


def window_items(asks, shown):
    """episode_list.py's lines about his window: known by the places, how long, and what the scenes there show."""
    return [{"id": name_of("window", a["rule"], a["key"], [shown.get(s) for s in a["scenes"]]), "rule": a["rule"], "scene": a["scenes"][0], "t": a["t"],
             "text": f"{a['rule']} {a['text']}", "frames": a["frames"]} for a in asks]


def collect(project, rows, folder, notes):
    """All lines of this preflight that need an answer, in the order of the video."""
    load = lambda name: json.loads((folder / name).read_text("utf8")) if (folder / name).is_file() else None
    edges, asks = load("edges.json") or [], (load("list.json") or {}).get("ask") or []
    if not (edges or asks or notes):
        return []
    shown = pages(project, rows)
    items = edge_items(project, edges, rows, shown) + window_items(asks, shown) + note_items(project, notes, rows)
    return sorted({i["id"]: i for i in items}.values(), key=lambda i: i["t"])


# ---- the picture that shows it ----
def picture(home, item):
    return home / "checks/look" / f"{item['id']}.jpg"


def unfinished(home, item):
    """Stands beside a picture with a frame that could not be drawn: the next draw() tries it again."""
    return picture(home, item).with_suffix(".unfinished")


def cells(item):
    """Rows of (frame of the video, the stretch it comes from or None for the whole page, is it one of the strange ones)."""
    if "pairs" not in item:
        return [[(f, None, False) for f in item["frames"]]]
    cut, strays = item["frame"], {side: k for side, k in item.get("strays", [])}
    before, after = (max(3, strays.get(side, 0) + 1) for side in ("before", "after"))
    out = []
    for a, b in item["pairs"]:
        for s, side in ((a, "before"), (b, "after")):
            reach = range(max(cut - before, s["a"] if s else 0), cut) if side == "before" else range(cut, min(cut + after, s["a"] + s["n"]) if s else cut + after)
            out.append([(f, s, (cut - f <= strays.get(side, 0)) if side == "before" else (f - cut < strays.get(side, 0))) for f in reach])
    return [row for i, row in enumerate(out) if row and row not in out[:i]]


def clip_cells(project, row):
    """The frames of one row, read from the clip in one go, or None."""
    s, first = row[0][1], row[0][0]
    path = (project.parent if s["src"].startswith("raw/") else project) / s["src"]
    start, w, h = s["first"] + first - s["a"], *CELL
    if start < 0 or not path.is_file():
        return None
    vf = ("" if s["src"].startswith("raw/") else f"fps={FPS},") + (f"crop={s['crop'][2]}:{s['crop'][3]}:{s['crop'][0]}:{s['crop'][1]}," if s["crop"] else "")
    p = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0, start / FPS - 0.004):.4f}", "-i", str(path), "-frames:v", str(len(row)), "-vf",
                        vf + f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:-1:-1,format=rgb24", "-f", "rawvideo", "-"], capture_output=True)
    from PIL import Image
    size = w * h * 3
    got = [Image.frombytes("RGB", CELL, p.stdout[i:i + size]) for i in range(0, len(p.stdout) - size + 1, size)]
    return got + [None] * (len(row) - len(got)) if got else None


def page_cells(project, wanted):
    """{frame: picture} of the whole page, all in one call of the stills tool: only for what no clip can show."""
    from PIL import Image
    out = {}
    if not wanted:
        return out
    with tempfile.TemporaryDirectory(prefix="look-") as tmp:
        at = ",".join(f"{f / FPS:.6f}" for f in sorted(wanted))
        try:
            subprocess.run([sys.executable, "-B", str(KIT / "stills.py"), str(project), "--at", at, "--out", tmp], capture_output=True, timeout=max(300, 10 * len(wanted)))
        except subprocess.TimeoutExpired:
            pass                     # what is there is used; the rest says so in the picture
        for f in wanted:
            second = f"{f / FPS:.3f}".rstrip("0").rstrip(".")
            for path in Path(tmp).glob(f"*at-{second}s.png"):
                with Image.open(path) as im:
                    out[f] = im.convert("RGB").resize(CELL)
    return out


def text_on(draw, xy, text, size=20, fill="white", wide=0):
    from PIL import ImageFont
    font = ImageFont.load_default(size)
    lines, line = [], ""
    for word in text.split():
        if wide and draw.textlength(f"{line} {word}", font=font) > wide:
            lines, line = [*lines, line], word
        else:
            line = f"{line} {word}".strip()
    draw.multiline_text(xy, "\n".join([*lines, line]), font=font, fill=fill, spacing=4)
    return (len(lines) + 1) * (size + 6)


def sheet(rows, got, title, path):
    """True when every frame is on it."""
    from PIL import Image, ImageDraw
    w, h, cols = *CELL, 3
    lines = [row[i:i + cols] for row in rows for i in range(0, len(row), cols)]
    page = Image.new("RGB", (cols * (w + 8), len(lines) * (h + 34) + 90), "#181818")
    draw = ImageDraw.Draw(page)
    text_on(draw, (8, 6), title, wide=page.width - 16)
    for y, line in enumerate(lines):
        for x, (frame, s, strange) in enumerate(line):
            left, top = x * (w + 8) + 4, 90 + y * (h + 34)
            im, m = got.get((frame, id(s))), frame / FPS
            label = f"{s['scene'] if s else 'page'}  {int(m // 60)}:{m % 60:05.2f}" + ("  <- strange?" if strange else "")
            text_on(draw, (left, top), label, 18, "#ff8a5c" if strange else "#cccccc")
            if im:
                page.paste(im, (left, top + 24))
            else:
                text_on(draw, (left + 20, top + 100), f"not drawn: stills.py --at {m:.3f}")
            if strange:
                draw.rectangle((left, top + 24, left + w - 1, top + 23 + h), outline="#ff6a3d", width=3)
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(f".{os.getpid()}.jpg")
    page.save(part, quality=88)
    part.replace(path)
    return all(got.get((f, id(s))) for row in rows for f, s, _ in row)


def draw(project, items):
    """A picture for each line that has none yet, or only an unfinished one: his clips directly, whole pages with one call of stills.py."""
    home = project.parent
    todo = [(i, cells(i)) for i in items if not picture(home, i).is_file() or unfinished(home, i).is_file()]
    if not todo:
        return
    page = {f for _, rows in todo for row in rows for f, s, _ in row if not s}
    with ThreadPoolExecutor(5) as pool:
        whole = pool.submit(page_cells, project, page)
        jobs = [(row, pool.submit(clip_cells, project, row)) for _, rows in todo for row in rows if row[0][1]]
        got = {(f, id(s)): im for row, job in jobs for (f, s, _), im in zip(row, job.result() or [])}
        got |= {(f, id(None)): im for f, im in whole.result().items()}
    short = []
    for item, rows in todo:
        note = unfinished(home, item)
        note.parent.mkdir(parents=True, exist_ok=True)
        note.touch()
        if sheet(rows, got, f"{item['id']}  {item['text']}", picture(home, item)):
            note.unlink()
        else:
            short.append(item["id"])
    if short:
        print(f"{len(short)} picture{'s' * (len(short) != 1)} with a frame that could not be drawn, tried again next time: {', '.join(short)}")


# ---- what the writer and the reviewer read ----
def clock(t):
    return f"{int(t // 60)}:{t % 60:05.2f}"


def report(project, items):
    """The last lines of a preflight: only what is open, each with its picture, and how to answer."""
    left = still_open(project, items)
    if not left:
        return [f"{len(items)} line{'s' * (len(items) != 1)} that may be a fault, all answered"] if items else []
    where, said = f"work/{project.parent.name}", given(project)
    out = [f"No answer yet for {len(left)} of {len(items)} line{'s' * (len(items) != 1)} that may be a fault. Look at the picture of each (the last frames before, the first after):"]
    for i in left:
        out += [f"  {i['id']}  {clock(i['t'])}  {i['text']}" + ("  [repair this one, an answer does not count]" if i.get("rule") in REPAIR else "  [your answer does not say what you saw]" if i["id"] in said else ""),
                f"          {where}/checks/look/{i['id']}.jpg"]
    example = next((i["id"] for i in left if i.get("rule") not in REPAIR), None)
    how = [f"If it is right as it is, write one line for it in {where}/{project.name}/{FILE}:", f"  {example} fine: <what you saw on the frames>"] if example else []
    return out + ["Fix it, and the line goes away by itself.", *how, "This does not stop your work. The chapter cannot be called done while a line is open."]


def review(project, items):
    """Lines and sheets for the reviewer: the frames first, the writer's reason beside them."""
    from PIL import Image, ImageDraw
    said, home, out = given(project), project.parent, []
    fine = [i for i in items if answered(said, i)]
    draw(project, fine)
    folder = home / "checks/look"
    for old in folder.glob(f"{project.name}-fine-*.jpg"):
        old.unlink()
    for n in range(0, len(fine), 3):
        parts = []
        for i in fine[n:n + 3]:
            with Image.open(picture(home, i)) as im:
                parts.append((i, im.convert("RGB").resize((1280, im.height * 1280 // im.width))))
        page = Image.new("RGB", (1800, sum(max(im.height, 300) + 20 for _, im in parts)), "#181818")
        pen, y = ImageDraw.Draw(page), 0
        for i, im in parts:
            page.paste(im, (0, y))
            high = text_on(pen, (1296, y + 8), f"{i['id']}  {i['scene']}  {clock(i['t'])}", 24, "#ff8a5c", 490)
            text_on(pen, (1296, y + 16 + high), "The writer: " + said[i["id"]], 24, wide=490)
            y += max(im.height, 300) + 20
        page.save(folder / f"{project.name}-fine-{n // 3 + 1}.jpg", quality=88)
        out.append(f"sheet work/{home.name}/checks/look/{project.name}-fine-{n // 3 + 1}.jpg")
    head = [f"{len(fine)} line{'s' * (len(fine) != 1)} answered \"fine\" in {project.name}. Judge the frames, not the reason: is a frame strange that he would see?"]
    return head + out + [f"  {i['id']}  {i['scene']}  {clock(i['t'])}  {i['text']}\n          the writer: {said[i['id']]}\n          work/{home.name}/checks/look/{i['id']}.jpg" for i in fine]


def last_lines(project):
    """The lines of the last preflight of the whole chapter."""
    sys.path.insert(0, str(KIT.parents[2] / "tools"))
    import chapter_done
    last = chapter_done.newest(project.parent, project.name)
    if not last or "answer" not in last[2]:
        raise ValueError(f"no preflight of the whole of {project.name} yet: run it first")
    return last[2]["answer"]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("home", type=Path)
    parser.add_argument("--writer", help="chapter copy suffix")
    parser.add_argument("--review", action="store_true", help='the lines answered "fine", with their pictures')
    args = parser.parse_args(argv)
    if args.writer is not None and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", args.writer):
        parser.error("expected a writer suffix, e.g. --writer A")
    project = args.home.resolve() / ("full-" + args.writer if args.writer else "full")
    try:
        items = last_lines(project)
    except ValueError as why:
        print(why)
        return 4
    left = still_open(project, items)
    if args.review:
        print("\n".join(review(project, items)))
        if left:
            print(f"{len(left)} more have no answer: " + ", ".join(i["id"] for i in left))
        return 0
    print("\n".join(report(project, items)) or "no line that may be a fault")
    return 1 if left else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
