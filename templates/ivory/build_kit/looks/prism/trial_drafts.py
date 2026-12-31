"""Check finished Prism movies and write local Trial Reel drafts. No network or scheduling."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import editions as ed
import gallery as gv
import openings as op

LOOKS = "Trial-draft.json"
ACTIONS = "Trial-openings-draft.json"
LOG = "Checks.json"
COPY = "Draft-caption.txt"


def ensure(test, message):
    if not test:
        raise ValueError(message)


def checked_movie(folder, row, clock):
    """Both individual and combined galleries keep clips inside their own folder."""
    name = row["file"]
    ensure(isinstance(name, str) and re.fullmatch(
        r"(?:[A-Za-z0-9_-]+/)?[A-Za-z0-9][A-Za-z0-9_-]*\.mp4", name),
        "Use an individual MP4 from the local gallery")
    src = folder / name
    file = src.resolve(strict=True)
    ensure(file.is_relative_to(folder) and src == file and file.is_file(),
           "Keep every movie inside its checked gallery")
    frames, fps, _, audio = clock
    ensure(gv.inspect(file) == (1080, 1920, frames, f"{fps}/1"), f"Wrong size or duration for {name}")
    ensure(ed.sound(file, frames / fps) == audio, f"Different voice or mix for {name}")
    ensure(ed.sha(file) == row["sha256"], f"Movie changed after review, {name}")
    return str(file)


def signature(group):
    fps, duration = group["fps"], group["seconds"]
    ensure(fps in (30, 60) and duration > 0, "Use a 30 or 60 fps gallery")
    n = round(duration * fps)
    ensure(n > 0 and abs(n - duration * fps) < .001, "Duration falls between frames")
    for key in ("clock", "audio"):
        ensure(re.fullmatch("[0-9a-f]{64}", group[key]), f"Missing {key} hash")
    return n, fps, group["clock"], group["audio"]


def collect(looks, caption, openings=None, advance=()):
    """Return the control set plus optional alternate actions. Preserve caption text."""
    caption = caption.strip()
    ensure(caption and "\x00" not in caption, "Supply the proposed shared caption")
    root = Path(looks).resolve(strict=True)
    doc = ed.load(root / "gallery.json")
    ensure("opening" not in doc and "finishes" not in doc, "Start with the looks gallery")
    clock = signature(doc)
    names = [x[0] for x in ed.PALETTES.values()]
    controls, movies, checks = {}, {}, []
    def add(folder, track, finish, action, control=False):
        file = checked_movie(folder, track, clock)
        digest = track["sha256"]
        if control:
            ensure(digest == controls[finish], f"The {finish} control differs from the looks gallery")
            return
        ensure(digest not in movies.values(), "Two proposed entries have the same video")
        movies[finish, action] = digest
        checks.append(dict(finish=finish, action=action, sha256=digest, file=file))
    for row in doc["tracks"]:
        finish = row["label"]
        ensure(finish in names and finish not in controls, "Unknown or duplicate finish")
        add(root, row, finish, None)
        controls[finish] = row["sha256"]
    ensure(len(controls) >= 2, "Choose a checked looks comparison")
    selected = [s.strip().title() for s in advance]
    ensure(bool(openings) == bool(selected), "Use --openings and --advance together")
    ensure(len(set(selected)) == len(selected) and set(selected) <= set(controls),
           "Choose each advancing finish once from the control set")
    first = checks.copy()
    follow, join, action_names, keys = [], None, None, None
    if openings:
        src = Path(openings).resolve(strict=True)
        data = ed.load(src / "gallery.json")
        proof = ed.load(src / "opening-check.json")
        groups, reports = data.get("finishes", [data]), proof.get("finishes", [proof])
        if "finishes" in data:
            op.same_group(groups)
        ensure(len(groups) == len(reports), "Opening comparison has missing results")
        found = {}
        for group, report in zip(groups, reports):
            opt = group["opening"]
            finish = opt["finish"].title()
            ensure(finish in names and finish not in found, "Invalid finish in the opening comparison")
            found[finish] = (group, report)
        ensure(set(selected) <= set(found), "A selected finish is missing its opening test")
        for finish in selected:
            group, report = found[finish]
            opt = group["opening"]
            ensure(opt["study"] is False and not report.get("excerpts"), "Use full edits, not excerpts")
            ensure(signature(group) == clock, "The timebase, captions or audio changed")
            labels = [z["label"] for z in group["tracks"]]
            n = len(labels)
            ensure(n >= 2 and len({v.casefold() for v in labels}) == n, "Use distinct opening names")
            if action_names is None:
                join, action_names, keys = report["join"], labels, report["sets"]
            ensure((report["join"], labels, report["sets"]) == (join, action_names, keys)
                   and 0 < join < clock[0] and abs(opt["start"] * clock[1] - join) < .001,
                   "Opening names, sets or shared frames differ")
            hashes = [row["sha256"] for row in group["tracks"]]
            ensure((report["frames"], report["fps"]) == clock[:2] and report["finish"].title() == finish
                   and len(report["review"]) == n - 1 and len(keys) == n
                   and report["control"] == hashes[0] and report["movies"] == hashes,
                   "Opening check and movies disagree")
            for j, track in enumerate(group["tracks"]):
                add(src, track, finish, track["label"], control=j == 0)
        # Rotate the first action and reverse finish order on alternate passes.
        # No control runs twice. The draft order is adjustable for the actual test.
        possible = {(r["finish"], r["action"]): r for r in checks[len(first):]}
        alts = action_names[1:]
        for j in range(len(alts)):
            order = list(enumerate(selected))
            for i, name in (order[::-1] if j % 2 else order):
                follow.append(possible[name, alts[(1 + i + j) % len(alts)]])
    def draft(rows):
        return [dict(video=r["file"], caption=caption, trial="auto") for r in rows]
    result = {LOOKS: draft(first)}
    if follow:
        result[ACTIONS] = draft(follow)
    result[LOG] = dict(status="Local comparison only. No approvals, uploads or release.",
        caption_sha256=hashlib.sha256(caption.encode("utf8")).hexdigest(),
        looks=str(root), openings=str(src) if openings else None, advance=selected,
        frames=clock[0], fps=clock[1], clock=clock[2], audio=clock[3], join=join,
        control=action_names[0] if action_names else None, entries=first + follow)
    return result


def write_folder(target, results):
    target = Path(target)
    if target.exists() or target.is_symlink():
        raise FileExistsError(f"Keep previous drafts intact. Use a fresh folder for {target}")
    target.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=target.parent) as temp:
        path = Path(temp) / "review"
        path.mkdir()
        (path / COPY).write_text(results[LOOKS][0]["caption"] + "\n", encoding="utf8")
        for name, data in results.items():
            if name not in (LOG, LOOKS, ACTIONS):
                raise ValueError("Unexpected draft file")
            ed.write_json(path / name, data)
        path.rename(target)


def verify(folder):
    folder = Path(folder)
    log = ed.load(folder / LOG)
    text = (folder / COPY).read_text(encoding="utf-8-sig")
    data = collect(log["looks"], text, log["openings"], log["advance"])
    ensure((folder / ACTIONS).exists() == (ACTIONS in data), "Unexpected or missing action draft")
    for name, obj in data.items():
        ensure(obj == ed.load(folder / name), f"{name} differs from the checked movies or caption")
    return data


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("looks", nargs="?", type=Path)
    p.add_argument("--caption", type=Path, help="Proposed shared caption, UTF-8 text file")
    p.add_argument("--openings", type=Path, help="Full comparison from openings.py")
    p.add_argument("--advance", help="Chosen finishes, for example Paper,Dusk")
    p.add_argument("--out", type=Path, help="New local review folder")
    p.add_argument("--verify", type=Path, help="Check a previously written folder against its sources")
    args = p.parse_args()
    if args.verify:
        if any([args.looks, args.caption, args.out, args.openings, args.advance]):
            p.error("Use --verify with the review folder only")
        results = verify(args.verify)
    else:
        if not all([args.looks, args.caption, args.out]):
            p.error("Supply the looks gallery, --caption and --out")
        results = collect(args.looks, args.caption.read_text(encoding="utf-8-sig"), args.openings,
                          args.advance.split(",") if args.advance else [])
        write_folder(args.out, results)
    print(f"{len(results[LOOKS])} finishes, {len(results.get(ACTIONS, []))} follow-ups. Local drafts only.")


if __name__ == "__main__":
    main()
