"""The places a director should look at before the first render, from the build alone. Nothing is rendered. About a second.

  python -B templates/charcoal/build_kit/episode_list.py work/<id>              the whole video
  python -B templates/charcoal/build_kit/episode_list.py work/<id> --writer A   one chapter copy (or give work/<id>/full-A)
  add --all for every finding, --json FILE to keep them

STOP (exit 1): his face window goes off in the middle of a scene. Move it to the scene's start, or say why in the
section: face(t, "off", 0, { why: "the chart needs the corner" }).
The list (exit 0) is at most 12 lines, most important first. Fix a line or leave it: nothing in it is a failure.
  FACE    his camera alone for over 8.5 s, too long without a picture
  DEMO    his camera between two shots of his own recording: the demo stays the picture
  CENTER  a page where his camera is larger than the film it is about: the film belongs in the middle
  WINDOW  his window leaves in mid-sentence while the same graphic stays: it looks like a mistake
  TWICE   the same seconds of the same file in two chapters (one line for all of them)
  LATE    something appears under 0.8 s before its scene ends, and is gone in the next (one line for all of them)
  MOVES   the window changes corner again within 8 s
The closing opinion and the Chase AI+ read may stay on his face, so they are not listed. A first chapter titled Chase AI+ makes
the whole video a pitch: FACE, CENTER and DEMO are then off, and the list says so. Chase AI+ is the author's own product: put
yours in PLUS below.
"""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import sys

KIT = Path(__file__).resolve().parent
sys.path.insert(0, str(KIT))
from chapter_scope import current_slices, is_selection, selection

FPS = 30
LONG = 8.5        # he found 9.6 s too long and approved 8.2 s
DEMO = 4.0        # a chapter's shots of his face between shots of his recording, added up
EDGE = 0.1        # a change of the window this close to a scene's edge belongs to the edge
FADE = 0.3        # a fade out (0.25 s) that ends on the edge does too
REVEAL = 0.8
AGAIN = 8.0
LINES = 12
SAME = 0.9        # two pages with this share of their markup in common are one graphic
VIDEO = re.compile(r"<video\b[^>]*>")
SIZE = re.compile(r"width:\s*([\d.]+)px;\s*height:\s*([\d.]+)px")
TWEEN = re.compile(r'tl\.fromTo\("([^"]+)",\s*\{([^{}]*)\},\s*\{([^{}]*)\},\s*(-?[\d.]+)\)')
HIDDEN, SHOWN = (re.compile(r'"?opacity"?\s*:\s*%s(?![\d.])' % v) for v in "01")
WORD = re.compile(r"^\s*(\d+\.\d+)\s+(\d+\.\d+)\s+(\S+)\s*$", re.M)
PLUS = re.compile(r"chase ?ai,? ?(\+|plus\b)", re.I)   # his own product: "plus" on its own in a title is not it
# A scene that shows a piece of a longer timeline plays it with one of these: from second A of it to second B, over D seconds.
PIECE = re.compile(r'fromTo\(\w+,\s*\{\s*(?:time|t):\s*([\d.]+)\s*\},\s*\{\s*(?:time|t):\s*([\d.]+),\s*duration:\s*([\d.]+)[^{}]*\},\s*(-?[\d.]+)\)')
DARK = 40         # no channel above this: the frame's own near-black


def clock(t):
    t = round(t, 1)
    return f"{int(t // 60)}:{t % 60:04.1f}"


def attr(tag, name):
    found = re.search(r'\b' + name + r'="([^"]*)"', tag)
    return found[1] if found else ""


def number(tag, name):
    try:
        return float(attr(tag, name))
    except ValueError:
        return 0.0


def window(page, places):
    """The face window's changes as the built page has them: [{t, place, fade}]. A chapter copy has no faces.json."""
    first = re.search(r'gsap\.set\("#facewin", \{([^}]*)\}', page)
    if not first:
        return []

    def named(text):
        got = tuple(float(v) for v in re.findall(r"\b(?:x|y|scale):\s*(-?[\d.]+)", text))
        return places.get(got[-3:], str(got[-3:])) if len(got) >= 3 else None

    place = named(first[1])
    on = not re.search(r"opacity:\s*0", first[1])
    out = [{"t": 0.0, "place": place if on else "off", "fade": False}]
    for line in re.findall(r'^\s*(tl\.(?:set|fromTo)\("#facewin",.*\));\s*$', page, re.M):
        t = float(re.search(r",\s*(-?[\d.]+)\)$", line)[1])
        fade = "fromTo" in line
        if "opacity" in line:
            on = re.findall(r"opacity:\s*([01])", line)[-1] == "1"
        else:
            place = named(line)
            if not on:
                continue   # placed while hidden: the next line shows it
        if out[-1]["place"] != (place if on else "off"):
            out.append({"t": t, "place": place if on else "off", "fade": fade})
    return out


def load(project):
    """Everything the list needs. Times are seconds of today's cut."""
    rows, tools = current_slices(project), project / "tools"
    chapter = is_selection(project)
    if chapter:
        built = selection(project)
        sections, clips = built["sections"], built.get("clips") or []
    else:
        sections = json.loads((tools / "sections.json").read_text("utf8"))["sections"]
        clips = json.loads((tools / "clips.json").read_text("utf8")) if (tools / "clips.json").is_file() else []
        built = {}
    raw = json.loads((tools / "slices.json").read_text("utf8")) if not chapter else built["slices"]
    clips = {c["id"]: c for c in clips}
    words = [(float(a), float(b), w) for a, b, w in
             WORD.findall((project.parent / "raw/edit.txt").read_text("utf8"))]
    if not words:
        raise ValueError(f"no word times in {project.parent / 'raw/edit.txt'}")
    page = (project / "index.html").read_text("utf8")
    table = re.search(r"const PLACE = \{(.*)\};", (tools / "build.mjs").read_text("utf8"))
    places = {(float(x), float(y), float(s)): n for n, x, y, s in re.findall(
        r'(\w+): "\{ x: ([\d.]+), y: ([\d.]+), scale: ([\d.]+) \}"', table[1] if table else "")}
    drawn = window(page, places)
    if chapter:
        # faces.json in a chapter copy is the lead's old one. Only what this build drew counts.
        faces = built.get("faces") or drawn
    else:
        faces = json.loads((project / "faces.json").read_text("utf8"))
    fades = {round(f["t"], 2) for f in drawn if f["fade"]}
    scenes, missing = [], 0
    for row, first in zip(rows, raw):
        film = row.get("ff") or {}
        place = (film or row.get("pg") or {}).get("place")
        s = {"id": row["id"], "a": row["start"], "b": row["end"], "place": place, "html": "", "cam": 0.0, "film": 0.0,
             "screen": film.get("src") == "screen", "videos": [], "pictures": False,
             "part": next((i for i, q in enumerate(sections) if q["start"] - .01 <= first["start"] < q["end"] - .01), None)}
        path = project / "compositions" / (row["id"] + ".html")
        if path.is_file():
            s["html"] = path.read_text("utf8")
        else:
            missing += 1
        for tag in VIDEO.findall(s["html"]):
            clip, size = clips.get(attr(tag, "id")), SIZE.search(tag)
            area = float(size[1]) * float(size[2]) / (1920 * 1080) if size else 0.0
            if clip and clip["src"] == "cam":
                s["cam"] = max(s["cam"], area)
                continue
            s["film"] = max(s["film"], area)
            s["pictures"] = True
            if clip:
                s["screen"] = s["screen"] or area >= .4
                s["videos"].append(("raw/cut.mp4", clip["start"], clip["end"]))
            else:
                a = number(tag, "data-media-start")
                s["videos"].append((attr(tag, "src").rsplit("/", 1)[-1], a, a + number(tag, "data-duration")))
        s["pictures"] = s["pictures"] or "<img" in s["html"]
        s["face"] = (film.get("src") == "cam" and not film.get("card")) or s["cam"] > .95
        s["screen"] = s["screen"] and not s["face"]
        s["large"] = not s["face"] and s["pictures"] and s["cam"] > max(.2, s["film"])
        scenes.append(s)
    return {"scenes": scenes, "sections": sections, "faces": faces, "fades": fades, "words": words,
            "missing": missing, "end": words[-1][1]}


def body(scene):
    """A page's pieces with the scene's own name taken out, so two scenes of one graphic compare equal."""
    html = scene["html"].split("<script>")[0].split("</style>")[-1].replace(scene["id"], "@")
    return Counter(re.findall(r"<[^>]+>|[^<>\s][^<>]*", html))


def alike(a, b):
    p, q = body(a), body(b)
    return sum((p & q).values()) / max(1, max(sum(p.values()), sum(q.values())))


def clocks(html):
    """Where an inner timeline starts and ends in the page, and how its seconds become the scene's: [(from, to, seconds -> seconds)]."""
    out = []
    for m in PIECE.finditer(html):
        opened = max(html.rfind("const inner =", 0, m.start()), html.rfind("const main = tl", 0, m.start()))
        if opened < 0:
            continue
        a, b, length, at = (float(v) for v in m.groups())
        speed = (b - a) / length if length and b > a else 1.0
        out.append((opened, m.start(), lambda t, a=a, speed=speed, at=at: at + (t - a) / speed))
    return out


def element(html, name):
    """The tag with this id and what is inside it, or ("", "")."""
    tag = re.search(r'<(\w+)\b[^>]*\bid="%s"[^>]*>' % re.escape(name), html)
    if not tag:
        return "", ""
    depth = 1
    for m in re.finditer(r"<(/?)%s\b[^>]*>" % tag[1], html[tag.end():]):
        depth += -1 if m[1] else 1
        if not depth:
            return tag[0], html[tag.end():tag.end() + m.start()]
    return tag[0], ""


def unseen(scene, name, t):
    """Nobody sees these arrive: a near-black cover with nothing in it, and a film's last frame held where the film ends."""
    html = scene["html"].split("<script>")[0]
    tag, inside = element(html, name)
    if not tag:
        return False
    if not inside.strip():
        names = [f".{c}" for c in attr(tag, "class").split()] + ["#" + name]
        rules = [m[1] for n in names for m in re.finditer(re.escape(n) + r"\s*\{([^}]*)\}", html)] + [attr(tag, "style")]
        fills = re.findall(r"background(?:-color)?:\s*([^;]+)", ";".join(rules))
        fill = re.fullmatch(r"#([0-9a-f]{3}|[0-9a-f]{6})", fills[-1].strip(), re.I) if fills else None
        if fill:
            digits = fill[1] if len(fill[1]) == 6 else "".join(c * 2 for c in fill[1])
            return max(bytes.fromhex(digits)) <= DARK
        return bool(fills) and fills[-1].strip() == "black"
    still = re.fullmatch(r"\s*(<img\b[^>]*>)\s*", inside)
    ends = [number(v, "data-start") + number(v, "data-duration") for v in VIDEO.findall(html)
            if still and SIZE.search(v) and SIZE.search(still[1]) and SIZE.search(v).groups() == SIZE.search(still[1]).groups()]
    return any(abs(t - end) < .1 for end in ends)


def runs(scenes, name):
    out = []
    for i, s in enumerate(scenes):
        if s[name]:
            if out and out[-1][1] == i and abs(scenes[i - 1]["b"] - s["a"]) < .05:
                out[-1][1] = i + 1
            else:
                out.append([i, i + 1])
    return out


def whole_pitch(data):
    """The video opens on a chapter about Chase AI+: all of it is, and his face may stay. A chapter copy that starts at the read is not that."""
    return data["scenes"][0]["part"] == 0 and data["scenes"][0]["a"] < .1 and bool(PLUS.search(data["sections"][0]["title"]))


def look(data):
    scenes, words, sections = data["scenes"], data["words"], data["sections"]

    def said(a, b, most=12):
        # Whole words only: one that is mostly outside belongs to the neighbour.
        got = [w for x, y, w in words if a - .02 <= (x + y) / 2 < b]
        return '"' + " ".join(got[:most]) + (" ..." if len(got) > most else "") + '"' if got else "(nothing said)"

    pitch = whole_pitch(data)

    def part(i):
        return sections[i]["title"] if i is not None else "?"

    def free(a, b, i):
        """May stay on his face: a pitch or the Chase AI+ read, and the closing words of the whole video."""
        name = f"{sections[i]['file']} {sections[i]['title']}" if i is not None else ""
        last = i == len(sections) - 1 and scenes[-1]["b"] > data["end"] - 2
        text = " ".join(w for x, y, w in words if x < b and y > a)
        return bool(pitch or PLUS.search(name.replace("-", " ")) or re.search(r"chase ai,? plus", text, re.I)
                    or (last and a > .85 * data["end"]))

    def more(rows, n):
        return f" and {len(rows) - n} more" if len(rows) > n else ""

    stops, found = [], []
    add = lambda kind, t, text: found.append({"kind": kind, "t": round(t, 2), "text": text})
    edges = sorted({s["a"] for s in scenes} | {s["b"] for s in scenes})
    for f in data["faces"]:
        if f["place"] != "off" or f.get("why") or not scenes[0]["a"] < f["t"] < scenes[-1]["b"]:
            continue
        ahead = min((e - f["t"] for e in edges if e >= f["t"]), default=9)
        near = min(abs(e - f["t"]) for e in edges)
        if near > EDGE and not (ahead <= FADE and round(f["t"], 2) in data["fades"]):
            s = next((s for s in scenes if s["a"] <= f["t"] < s["b"]), None)
            if not s:
                continue   # between two sections of a chapter copy: another writer's scene
            stops.append({"kind": "STOP", "t": round(f["t"], 2), "text": f"his window goes off {f['t'] - s['a']:.1f} s into {s['id']}, "
                          f"{s['b'] - f['t']:.1f} s before it ends. {said(f['t'] - 1.5, f['t'] + 1.5)}"})

    demos, small = defaultdict(list), defaultdict(list)
    for i, j in runs(scenes, "face"):
        a, b, at = scenes[i]["a"], scenes[j - 1]["b"], scenes[i]["part"]
        if free(a, b, at):
            continue
        if b - a > LONG:
            add("FACE", a, f"his face alone for {b - a:.1f} s. {said(a, b)}")
        if i and j < len(scenes) and scenes[i - 1]["screen"] and scenes[j]["screen"]:
            demos[at].append((a, b))
    for i, j in runs(scenes, "large"):
        a, b, at = scenes[i]["a"], scenes[j - 1]["b"], scenes[i]["part"]
        if not free(a, b, at):
            small[at].append((a, b))

    def places(spots):
        some = sorted(sorted(spots, key=lambda s: s[0] - s[1])[:4])
        return ", ".join(f"{clock(a)} ({b - a:.0f} s)" for a, b in some) + more(spots, 4)

    for at, spots in small.items():
        total, big = sum(b - a for a, b in spots), max(spots, key=lambda s: s[1] - s[0])
        add("CENTER", spots[0][0], f"{part(at)}: his camera is larger than the picture he talks about, {total:.0f} s in all: {places(spots)}. {said(*big, 8)}")
    for at, spots in demos.items():
        total, big = sum(b - a for a, b in spots), max(spots, key=lambda s: s[1] - s[0])
        if total > DEMO:
            add("DEMO", spots[0][0], f"{part(at)}: {len(spots)} cut{'s' * (len(spots) > 1)} to his face inside his recording, {total:.0f} s: {places(spots)}. {said(*big, 8)}")

    for p, q in zip(scenes, scenes[1:]):
        if p["place"] in (None, "off") or q["place"] != "off" or p["face"] or q["face"] or not (p["html"] and q["html"]):
            continue
        before = [w for w in words if w[0] < q["a"] - .06]
        if before and not re.search(r"[.?!]$", before[-1][2]) and q["a"] - before[-1][1] < .5 and alike(p, q) >= SAME:
            add("WINDOW", q["a"], f"his window leaves in mid-sentence and the graphic may stay ({p['id']} to {q['id']}). {said(q['a'] - 2, q['a'] + 1.5)}")

    uses, twice = defaultdict(list), defaultdict(lambda: [0.0, None, None])
    for s in scenes:
        for file, a, b in s["videos"]:
            uses[file].append((a, b, s))
    for file, rows in uses.items():
        for i, (a, b, s) in enumerate(rows):
            for c, d, t in rows[i + 1:]:
                both = min(b, d) - max(a, c)
                if s["part"] != t["part"] and both > 1:
                    pair = twice[(file, s["part"], t["part"])]
                    pair[0] += both
                    pair[1:] = pair[1] or s, pair[2] or t
    again = sorted(((total, file, s, t) for (file, _, _), (total, s, t) in twice.items()), key=lambda x: -x[0])
    if again:
        total, file, s, t = again[0]
        some = "; ".join(f"{total:.1f} s of {file} at {clock(s['a'])} and {clock(t['a'])}" for total, file, s, t in again[:3])
        add("TWICE", t["a"], f"the same footage in two chapters: {some}{more(again, 3)}. {said(t['a'], t['b'], 8)}")

    gone = []
    for i, s in enumerate(scenes):
        length, late = s["b"] - s["a"], []
        inner = clocks(s["html"])
        after = scenes[i + 1] if i + 1 < len(scenes) else None
        for m in TWEEN.finditer(s["html"]):
            (sel, start, end, t), t = m.groups(), float(m[4])
            for a, b, real in inner:
                if a <= m.start() < b:
                    t = real(t)
            if not (HIDDEN.search(start) and SHOWN.search(end) and 0 <= t < length and length - t < REVEAL):
                continue
            if unseen(s, sel.lstrip("#"), t):
                continue
            name = sel.replace("#" + s["id"], "").lstrip("-")
            stem = re.sub(r"-\d+$", "", s["id"])
            carried = after and (alike(s, after) >= SAME or after["id"].startswith(stem) or
                                 (name and f'id="{after["id"]}-{name}"' in after["html"]))
            if not carried:
                late.append((length - t, name or sel))
        if late and length > 1.5:
            left, name = min(late)
            text = re.search(r'id="(?:%s-)?%s"[^>]*>(?:\s*<(?!/)[^>]+>)*\s*([^<>]{2,40})' % (re.escape(s["id"]), re.escape(name.lstrip("#"))), s["html"].split("<script>")[0])
            gone.append((left, s, f"{s['id']} " + (f"'{text[1].strip()}'" if text and text[1].strip() else name)))
    if gone:
        gone.sort(key=lambda g: g[0])
        some = "; ".join(f"{clock(s['b'] - left)} {name}, {left:.1f} s" for left, s, name in gone[:4])
        s = gone[0][1]
        add("LATE", s["b"] - gone[0][0], f"on screen for under {REVEAL} s, then gone: {some}{more(gone, 4)}. {said(s['b'] - 2, s['b'], 8)}")

    seen = [f for f in data["faces"] if scenes[0]["a"] - .5 <= f["t"] < scenes[-1]["b"]]
    quick = [(q["t"] - p["t"], q["t"], p["place"], q["place"]) for p, q in zip(seen, seen[1:])
             if "off" not in (p["place"], q["place"]) and p["place"] != q["place"] and q["t"] - p["t"] < AGAIN]
    if quick:
        some = ", ".join(f"{clock(t)} {a} to {b} after {d:.1f} s" for d, t, a, b in sorted(quick)[:3])
        add("MOVES", min(quick)[1], f"his window changes place within {AGAIN:.0f} s of the last change, {len(quick)} time{'s' * (len(quick) > 1)}. Quickest: {some}")
    order = ["FACE", "CENTER", "DEMO", "WINDOW", "TWICE", "LATE", "MOVES"]
    found.sort(key=lambda f: (order.index(f["kind"]), f["t"]))
    return stops, found


def short(found, most=LINES):
    """At most `most` lines. Every kind keeps its place: the longest kinds give way first."""
    keep, left = Counter(f["kind"] for f in found), Counter()
    while sum(keep.values()) > most:
        keep[max(keep, key=lambda k: (keep[k], [f["kind"] for f in found].index(k)))] -= 1
    out = []
    for f in found:
        if left[f["kind"]] < keep[f["kind"]]:
            left[f["kind"]] += 1
            out.append(f)
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("home", type=Path, help="work/<id>, or a built folder in it (work/<id>/full-A)")
    parser.add_argument("--writer", help="chapter copy suffix")
    parser.add_argument("--partial", action="store_true", help="a pilot (same as the plain call: the built part is read)")
    parser.add_argument("--all", action="store_true", help="every finding, not the first 12 lines")
    parser.add_argument("--json", type=Path)
    args = parser.parse_args(argv)
    home = args.home.resolve()
    if args.writer is not None and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", args.writer):
        parser.error("expected a writer suffix, e.g. --writer A")
    built = (home / "tools/build.mjs").is_file()
    if built and args.writer:
        parser.error("give work/<id> with --writer, or the chapter folder alone")
    project = home if built else home / ("full-" + args.writer if args.writer else "full")
    try:
        data = load(project)
    except (OSError, ValueError, KeyError) as error:
        print(f"episode list: could not read {project}: {error}")
        return 4
    stops, found = look(data)
    shown = found if args.all else short(found)
    scenes = data["scenes"]
    print(f"Look here before the render: {project.parent.name}/{project.name}, {clock(scenes[0]['a'])} to {clock(scenes[-1]['b'])}, {len(scenes)} scenes")
    if data["missing"]:
        print(f"  {data['missing']} scene pages are not on disk (a slice build is open?). Only DEMO, FACE and STOP are complete. Run the full build and repeat.")
    if whole_pitch(data):
        print(f"  The first chapter is \"{data['sections'][0]['title']}\", so the whole video counts as a pitch: FACE, CENTER and DEMO are not checked.")
    if not data["faces"]:
        print("  No place for his window in this build: STOP and MOVES are not checked.")
    for f in stops:
        print(f"  STOP {clock(f['t']):>7}  {f['text']}")
    for f in shown:
        print(f"  {f['kind']:<6} {clock(f['t']):>7}  {f['text']}")
    if len(found) > len(shown):
        print(f"  {len(found) - len(shown)} more with --all")
    if not stops and not found:
        print("  nothing to look at")
    if stops:
        print('Move each STOP to its scene\'s start, or give the reason: face(t, "off", 0, { why: "..." }).')
    if args.json:
        args.json.write_text(json.dumps({"project": str(project), "stops": stops, "list": found, "missing": data["missing"]}, indent=1), "utf8")
    return 1 if stops else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
