"""Moves and clips that cannot work as written, read from the built pages. No browser, no render.

  python -B templates/charcoal/build_kit/scene_times.py work/<id>/full-X [--scenes a,b]

before  a move placed before second 0. A cue that finds an earlier use of a word gives one, and GSAP then shifts the
        whole scene, so it can stand empty while every check is green (2026-12-23).
never   a move placed after the scene has ended.
short   a clip whose file ends before the page stops showing it: its last frame stands still.
held    a clip that was moving and then repeats one frame until the scene ends, because it was padded.
frozen  his face on screen while the camera itself froze. Only preflight.py asks this one.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import subprocess
import sys

KIT = Path(__file__).resolve().parent
if str(KIT) not in sys.path:
    sys.path.insert(0, str(KIT))

MOVE = re.compile(r"\btl\s*\.\s*(?:set|to|from|fromTo|call|add)\(.*,\s*(-?(?:\d+\.?\d*|\.\d+)(?:e-?\d+)?)\s*\)\s*;?\s*$")
WHAT = re.compile(r"\(\s*[\"'`]([^\"'`]*)")
FROZEN = .3                       # seconds of a frozen camera with his face on screen that stop the check
HELD = .3                         # seconds a moving clip may stand still before its scene ends
SLACK = .1                        # seconds: a clip that ends a frame or two early is not seen


def moves(page, length):
    """[(rule, what moves, at)] for one built page."""
    out = []
    for line in page.splitlines():
        found = MOVE.search(line)
        if not found:
            continue
        at = float(found[1])
        rule = "before" if at < -.0005 else "never" if at >= length else ""
        if rule:
            name = WHAT.search(line)
            out.append((rule, name[1] if name else line.strip()[:40], at))
    return out


def shown(project, page, length):
    """[(file, first second of it on screen, last second of it on screen)] for the clips of one built page."""
    out = []
    for tag in re.findall(r"<video\b[^>]*>", page):
        a = dict(re.findall(r'([\w-]+)="([^"]*)"', tag))
        try:
            start, asked, begin = float(a.get("data-start", 0)), float(a["data-duration"]), float(a.get("data-media-start", 0))
            out.append((project / a["src"].split("?")[0], begin, begin + min(asked, length - start)))
        except (KeyError, ValueError):
            continue
    return out


def still_parts(path):
    """[(from, to)] where the picture of a clip does not change; to is None when that lasts until its end."""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-an", "-vf", f"scale=320:-2,freezedetect=n=0.0003:d={HELD - .05:g}", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    parts = []
    for what, at in re.findall(r"freeze_(start|end): ([\d.]+)", r.stderr):
        if what == "start":
            parts.append([float(at), None])
        elif parts:
            parts[-1][1] = float(at)
    return parts


def stills_of(project, files):
    """still_parts of each file, remembered by name, size and time: a page check runs many times on the same clips."""
    note, known = project / ".hyperframes/held.json", {}
    for old in [*(project.parent.glob("full*/.hyperframes/held.json") if project.name.startswith("full") else []), note]:
        try:                                              # the chapters measured these clips before they were joined
            known.update(json.loads(old.read_text(encoding="utf8")))
        except (OSError, ValueError):
            pass
    keys = {f: f"{f.name}:{f.stat().st_size}:{f.stat().st_mtime_ns}" for f in files if f.is_file()}
    new = [f for f, k in keys.items() if k not in known]
    if new:
        with ThreadPoolExecutor(4) as pool:
            known.update(zip((keys[f] for f in new), pool.map(still_parts, new)))
        try:
            note.parent.mkdir(exist_ok=True)
            spare = note.with_suffix(f".{os.getpid()}")
            spare.write_text(json.dumps(known), encoding="utf8")
            os.replace(spare, note)
        except OSError:
            pass
    return {f: known[k] for f, k in keys.items()}


def held(project, pages):
    """One line for each clip that moves all the time and then stands still until its scene ends. A page he scrolls and stops at is not one."""
    uses = [(name, *use) for name, page, length in pages for use in shown(project, page, length) if use[0].parent.name == "media"]
    parts, out = stills_of(project, list(dict.fromkeys(u[1] for u in uses))), []
    for name, path, begin, end in uses:
        on = [(max(a, begin), min(b if b is not None else end, end)) for a, b in parts.get(path, []) if a < end and (b is None or b > begin)]
        if len(on) == 1 and end - on[0][1] < .05 and on[0][1] - on[0][0] >= HELD and on[0][0] - begin >= .5:
            out.append(f"{name}: {path.name} moves, then stands still for the last {on[0][1] - on[0][0]:.1f} s of the scene: use real frames to its end, or say it is meant")
    return out


def clips(project, page, length, known):
    """[(file, seconds standing still)] for clips that run out while the scene still shows them."""
    from picture_check import seconds
    out = []
    for tag in re.findall(r"<video\b[^>]*>", page):
        a = dict(re.findall(r'([\w-]+)="([^"]*)"', tag))
        try:
            path = project / a["src"].split("?")[0]
            start, asked, begin = float(a.get("data-start", 0)), float(a["data-duration"]), float(a.get("data-media-start", 0))
        except (KeyError, ValueError):
            continue
        if path not in known:
            known[path] = seconds(path) if path.is_file() else None
        if known[path] is not None:
            still = min(start + asked, length) - (start + known[path] - begin)
            if still > SLACK:
                out.append((path.name, still))
    return out


def check(project, rows, scenes=()):
    """(faults, notes), one line each. A fault is a move before second 0; the rest is for a look."""
    faults, notes, known, pages = [], [], {}, []
    for s in rows:
        path = Path(project) / "compositions" / f"{s['id']}.html"
        if (scenes and s["id"] not in scenes) or not path.is_file():
            continue
        page, length = path.read_text("utf8"), s["frames"] / 30
        pages.append((s["id"], page, length))
        for rule, what, at in moves(page, length):
            if rule == "before":
                faults.append(f"{s['id']}: {what} moves at {at:g} s, before the scene starts. The whole scene shifts: check which word its cue() found")
            else:
                notes.append(f"{s['id']}: {what} moves at {at:g} s, after the scene's end at {length:.2f} s: never seen")
        notes += [f"{s['id']}: {name} runs out {still:.1f} s before its end: its last frame stands still"
                  for name, still in clips(Path(project), page, length, known)]
    return faults, notes + held(Path(project), pages)


def shows_face(s):
    """Is his camera in the picture somewhere in this scene: as a window, or as the whole frame?"""
    ff, pg = s.get("ff") or {}, s.get("pg") or {}
    return bool(ff.get("src") == "cam" or ff.get("win") or pg.get("win") or pg.get("moves"))


def frozen_face(home, rows, scenes=()):
    """(faults, notes): his face on screen while the camera itself froze (raw/camera-drops.json, from camera_check.py).
    Dropped frames are in the recording, so every edit of the same take shows them again."""
    file = Path(home) / "raw/camera-drops.json"
    if not file.is_file():
        return [], ["the camera was not scanned for dropped frames: python -B templates/charcoal/build_kit/camera_check.py work/<id>"]
    faults, notes = [], []
    for d in json.loads(file.read_text(encoding="utf8")).get("frozen", []):
        on = [s["id"] for s in rows if (not scenes or s["id"] in scenes) and s["start"] < d["end"] and s["end"] > d["start"] and shows_face(s)]
        if on:
            long = d["end"] - d["start"] >= FROZEN
            (faults if long else notes).append(f"{', '.join(on)}: his camera froze from {d['start']:.2f} to {d['end']:.2f} s (\"{d.get('words', '')}\") and his face is on screen. "
                                               'Turn it off there, face(t, "off", 0, { why: "camera froze" }), or give the stretch to a full picture')
    return faults, notes


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("project", type=Path)
    parser.add_argument("--scenes", default="")
    args = parser.parse_args(argv)
    sys.path.insert(0, str(KIT.parents[2] / "tools"))
    from chapter_scope import current_slices
    faults, notes = check(args.project.resolve(), current_slices(args.project.resolve()), set(filter(None, args.scenes.split(","))))
    print("\n".join(["FIX  " + f for f in faults] + ["look " + n for n in notes]) or "every move and clip fits its scene")
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())
