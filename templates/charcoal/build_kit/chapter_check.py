#!/usr/bin/env python3
"""The picture check for one chapter that is already drawn, while the others are still being written or drawn.

  python -B templates/charcoal/build_kit/chapter_check.py work/<id> A        looks at every frame of chapter A that is drawn

`render_slices.py work/<id> --warm --watch` draws finished chapters ahead. This joins what it drew for one chapter, without
drawing or encoding anything, and gives it to picture_check.py: the same rules, with the times of the whole video. The sheet is
work/<id>/review/A/picture-A.jpg, the joined file lies beside it (no sound, no approval in it: it is for looking, never to be shown).
Fix what it finds in the chapter copy now. The check of the whole render still runs: it sees the cuts between chapters, the
scenes named here as not drawn yet, and everything that changed since.

It leaves with 0 when it looked at something, 75 when nothing of this chapter is drawn yet (ask again later, wait for nothing),
1 when it could not work. It never stops anything. It needs his approved cut: before that no finished picture exists.
Without an NVIDIA card nothing is drawn ahead: the check of the whole render is the one that sees the chapter then.
"""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

KIT = Path(__file__).resolve().parent
ROOT = KIT.parents[2]
sys.path[:0] = [str(KIT), str(ROOT / "tools")]


def private(home, name, folder):
    """The chapter to build in, in `folder`. That stands beside full/, so ../facts.json, ../evidence/ and ../raw/ are the project's
    own files, as for every other build. The folders a project added to its chapter are linked: read there, never copied."""
    import long_build
    import long_warm as warm
    warm.workspace(home / name, folder)
    for path in (home / name).iterdir():
        if path.is_dir() and not path.name.startswith(".") and path.name != "__pycache__" and not (folder / path.name).exists():
            long_build.link(path, folder / path.name)


def clear(folder):
    """Take the links out of a private copy, so its removal never reaches the project. Also of an older one, with full/ inside it."""
    import long_build
    for place in (folder, folder / "assets", folder / "full/assets"):
        long_build.unlink(place)


def drawn(home, name, folder):
    """Rows of the chapter as built now, each with the finished slice of exactly that scene, or None. Builds in `folder`."""
    import long_warm as warm
    from edit_files import media_revision
    from edit_evidence import sha
    from long_cache import SliceCache
    from long_clips import known_hash
    import render_slices as r
    project = home / name
    private(home, name, folder)
    art = warm.artwork(home, project, home / "slices/_warm")
    raw = {}
    for source, file in warm.RAW.items():
        path = home / "raw" / file
        if path.is_file():
            raw[source] = known_hash(path, media_revision(path)) or sha(path)
    rows, waits, _ = warm.plan(home, project, folder, {f"{name}/{rel}": row["sha256"] for rel, row in art.items()}, raw, True)
    store = home / "slices/nv-1080"
    cache = SliceCache(store, 1, 30, r.frames)
    out = []
    for s in rows:
        file = store / (s["key"] + ".mp4") if s["id"] not in waits and s.get("key") else None
        out.append((s, file if file and cache.hit(file, s["frames"]) else None))
    return out


def join(files, out):
    from long_clips import into_place
    listing = out.with_name(f".{out.stem}.{os.getpid()}.txt")
    listing.write_text("".join(f"file '{f.as_posix()}'\n" for f in files), encoding="utf8")
    part = out.with_name(f".{out.stem}.{os.getpid()}{out.suffix}")
    try:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(listing), "-map", "0:v:0", "-c", "copy", "-an", str(part)], check=True)
        into_place(part, out)
    finally:
        listing.unlink(missing_ok=True)
        part.unlink(missing_ok=True)


def look(home, name, out, gpu=True, find=drawn):
    """(picture_check's record or None, rows, ids without a picture)."""
    import long_build
    import picture_check
    from edit_files import exclusive, write_json
    project = home / name
    for left in home.glob(".worker-look-*"):              # of a check that was killed; links first, never what they point to
        if time.time() - left.stat().st_mtime > 3600:
            clear(left)
            shutil.rmtree(left, ignore_errors=True)
    with (exclusive(home / "slices/_warm" / f"{out.stem}.lock", timeout=600),            # a second check of this chapter waits
          tempfile.TemporaryDirectory(prefix=".worker-look-", dir=home, ignore_cleanup_errors=True) as build,
          tempfile.TemporaryDirectory(prefix=".worker-look-", dir=home, ignore_cleanup_errors=True) as tmp):
        w, view = Path(build), Path(tmp)                  # the chapter, built beside full/; and the little video made of it
        try:
            rows = find(home, name, w)
            have = [(s, f) for s, f in rows if f]
            waits = [s["id"] for s, f in rows if not f]
            if not have:
                return None, rows, waits
            out.parent.mkdir(parents=True, exist_ok=True)
            join([f for _, f in have], out)
            # The chapter as its own little video: each scene at its place in the joined file, with its place in the whole one.
            at, scenes = 0, []
            for s, _ in have:
                scenes.append({**s, "frame0": at, "at": s["frame0"], "mp4": None})
                at += s["frames"]
            (w / "tools").mkdir(exist_ok=True)
            write_json(w / "tools/slices.json", scenes)
            clips = w / "assets/clips"                    # his clips as this chapter cut them, to see one that ends early
            if (project / "assets/clips").is_dir() and clips.is_dir() and not any(clips.iterdir()):
                clips.rmdir()
                long_build.link(project / "assets/clips", clips)
            if (project / "faces.json").is_file() and not (w / "faces.json").exists():
                (w / "faces.json").write_bytes((project / "faces.json").read_bytes())
            long_build.link(w, view / "full")
            words = home / "raw/cut_words.json"
            if words.is_file():
                (view / "raw").mkdir()
                (view / "raw/cut_words.json").write_bytes(words.read_bytes())
            record = picture_check.check(out, view, gpu=gpu, out=out.with_suffix(".jpg"))
            # Where a scene is missing, two pictures meet that never meet in the video.
            gaps = {s["frame0"] for a, s in zip(scenes, scenes[1:]) if a["at"] + a["frames"] != s["at"]}
            record["false_cuts"] = sorted(gaps)
            return record, rows, waits
        finally:
            clear(view)
            clear(w)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run")
    ap.add_argument("chapter")
    ap.add_argument("--cpu", action="store_true", help="no GPU decode")
    a = ap.parse_args(argv)
    import long_evidence as evidence
    import long_warm as warm
    t0 = time.time()
    letter = a.chapter.removeprefix("full-")
    try:
        home = evidence.run_dir(Path(a.run).resolve())
        name = warm.targets(home, [letter])[0]
        if not warm.approved(home):
            print("NOT YET: his cut is not approved, so no finished picture of a chapter exists. Nothing to wait for here.")
            return 75
        out = home / "review" / letter / f"picture-{letter}.mp4"
        record, rows, waits = look(home, name, out, not a.cpu)
    except (ValueError, OSError, KeyError, subprocess.SubprocessError) as error:
        print(f"no picture check of {letter}: {error}. The check of the whole render sees it later.", file=sys.stderr)
        return 1
    if not record:
        import render_slices
        if not render_slices.nvidia():
            print(f"NOT YET: none of the {len(rows)} scenes of {letter} is drawn, and without an NVIDIA card nothing is drawn ahead. Do not ask again: the check of the whole render sees every frame.")
            return 75
        print(f"NOT YET: none of the {len(rows)} scenes of {letter} is drawn in its present state. Ask again when it is, wait for nothing.")
        return 75
    print(f"picture check of {letter}: {len(rows) - len(waits)} of {len(rows)} scenes, {record['looked_at']} frames, {time.time() - t0:.0f} s")
    for i, f in enumerate((f for f in record["findings"] if f["pictured"]), 1):
        import picture_check
        meet = any(f["first"] - 1 <= g <= f["last"] + 1 for g in record["false_cuts"])
        print(f"  {i:2}. {f['time']:>8}  {f['scene'] or '-':20} {picture_check.TITLE[f['rule']]:16} {f['note']}" + ("   (beside a scene that is not drawn yet: may be nothing)" if meet else ""))
    if waits:
        print("  not drawn yet, so not looked at: " + ", ".join(waits))
    print("  " + ("nothing found" if not record["findings"] else "look at") + ": " + "  ".join(record["sheets"]))
    return 0


if __name__ == "__main__":
    import timesheet
    timesheet.start()
    sys.exit(main())
