#!/usr/bin/env python3
"""Check Charcoal joins against built scene starts, before rendering.

python -B templates/charcoal/build_kit/joins_check.py work/<id> [--partial | --writer A]

A BIG join needs a scene change within 0.3 s. A scene arriving 1 to 12 frames
late on any join can expose the new screen under the previous shot. Prefer at()
or joinNear(). Pass --partial for just the contiguous pilot that was built.
Pass --writer A for the selected sections in work/<id>/full-A. Only their
actual frames count. The complete assembly still checks all seams.
The cut and slices already use the current clock. Never apply pauses twice.
"""
import argparse
from fractions import Fraction
import math
from pathlib import Path
import re
import sys

from chapter_scope import is_selection, selection
from writers import CLOCK, compare_assignment

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools"))
from edit_evidence import object_at, read
from cut_binding import detail_id
from long_evidence import timeline


def writer_slices(home, writer):
    if not isinstance(writer, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", writer):
        raise ValueError("use the writer suffix, e.g. --writer A")
    project = home / f"full-{writer}"
    if project.resolve() != home.resolve() / project.name:
        raise ValueError("writer copy must be a project folder")
    data = selection(project)
    compare_assignment(project, data)
    for rel in CLOCK:
        left, right = project / rel, home / "full" / rel
        if left.is_file() != right.is_file() or (left.is_file() and read(left) != read(right)):
            raise ValueError(f"writer copy has different {rel}. Sync timing from full and rebuild --sections.")
    for rel in ("tools/local.mjs", "tools/kit.mjs", "tools/build.mjs"):
        left, right = project / rel, home / "full" / rel
        if left.is_file() != right.is_file() or (left.is_file() and left.read_bytes() != right.read_bytes()):
            raise ValueError(f"writer copy has different {rel}. Sync shared tools and rebuild --sections.")
    return data["slices"]


def check(home, partial=False, writer=None):
    home = Path(home)
    raw = home / "raw"
    edl = object_at(raw / "edl.json")
    cuts = read(raw / "cuts.json")
    words = read(raw / "cut_words.json")
    keeps = edl.get("keeps")
    if not isinstance(keeps, list) or not keeps:
        raise ValueError("missing cut ranges in raw/edl.json")
    if not isinstance(cuts, list) or len(cuts) != len(keeps) - 1:
        raise ValueError("raw/cuts.json must describe exactly one join between each pair of keeps")
    if not isinstance(words, list) or any(not isinstance(w, list) or len(w) < 3
            or not isinstance(w[0], str) or type(w[1]) not in (float, int) or not math.isfinite(w[1]) for w in words):
        raise ValueError("missing or invalid raw/cut_words.json")
    if "timings" in edl and edl["timings"] != detail_id(words, cuts):
        raise ValueError("word and join records differ from this cut. Reconcile the cut first.")
    fps = Fraction(str(edl.get("fps")))
    if fps <= 0:
        raise ValueError("invalid cut frame rate")
    scoped = writer is not None
    if scoped:
        if partial:
            raise ValueError("choose a pilot or a writer copy")
        slices = writer_slices(home, writer)
        if read(home / "full/assets/words.json") != words:
            raise ValueError("draft words differ from the current cut. Refresh the project before checking joins.")
    else:
        if is_selection(home / "full"):
            raise ValueError("selected sections cannot stand in for a pilot or full build. Rebuild from full/.")
        data = read(home / "full/tools/slices.json")
        slices = data.get("slices") if isinstance(data, dict) else data
    if not isinstance(slices, list) or not slices:
        raise ValueError("no slices. Run node tools/build.mjs from full/ first.")
    start, limit, windows = [], 0, []
    for scene in slices:
        if (not isinstance(scene, dict) or type(scene.get("frame0")) is not int or scene["frame0"] < limit
                or (not scoped and scene["frame0"] != limit)
                or type(scene.get("frames")) is not int or scene["frames"] < 1):
            if scoped:
                raise ValueError("invalid or overlapping chapter frames. Rebuild --sections.")
            raise ValueError("need contiguous slices starting at frame zero. Build the pilot or full timeline.")
        first = scene["frame0"]
        start.append(first)
        if not windows or first > limit:
            windows.append([first, first])
        limit = first + scene["frames"]
        windows[-1][1] = limit

    # A declared post-roll has its own boundary. The cut still owns every speech join.
    cfg = object_at(home / "full/tools/video.json")
    postroll = "dialogueEnd0" in cfg
    if postroll:
        if (cfg.get("fps", 30) != 30 or any(type(cfg.get(k)) not in (int, float)
                or not math.isfinite(cfg[k]) for k in ("dialogueEnd0", "end0"))
                or not 0 < cfg["dialogueEnd0"] < cfg["end0"]):
            raise ValueError("invalid post-roll clock")
        spoken, _ = timeline(home, "dialogueEnd0")
        whole, _ = timeline(home)
        if whole <= spoken or any(row["frame0"] < spoken < row["frame0"] + row["frames"] for row in slices):
            raise ValueError("a separate post-roll scene must start on the dialogue boundary")
        start = [frame for frame in start if frame < spoken]
    elapsed, last = 0, 0
    joins, big, bad, late = 0, 0, [], []
    for i, (a, b) in enumerate(keeps):
        if type(a) is not int or type(b) is not int or not last <= a < b:
            raise ValueError(f"invalid cut range {i + 1}")
        elapsed += b - a
        last = b
        if i == len(cuts):
            break
        t = elapsed / fps
        c = cuts[i]
        if (not isinstance(c, dict) or type(c.get("big")) is not bool
                or type(c.get("t")) not in (float, int) or not math.isfinite(c["t"])
                or abs(c["t"] - float(t)) > .000501):
            raise ValueError(f"raw/cuts.json join {i + 1} does not match the cut timeline")
        jf = math.ceil(t * 30)
        if partial and jf >= limit:
            continue
        if scoped and not any(a <= jf < b for a, b in windows):
            continue
        joins += 1
        if c["big"]:
            big += 1
            if not start:
                raise ValueError("speech join beyond the declared dialogue boundary")
            nearest = min(start, key=lambda f: abs(t * 30 - f))
            if abs(t * 30 - nearest) > 9:
                k = next((i for i, w in enumerate(words) if w[1] >= float(t) - .02), len(words))
                around = " ".join(w[0] for w in words[max(0, k - 3):k + 3])
                bad.append((float(t), around, nearest))
        nxt = next((g for g in start if 0 < g - jf <= 12), None)
        if jf not in start and nxt is not None:
            late.append((float(t), jf, nxt))
    total = math.floor(elapsed / fps * 30 + Fraction(1, 2))
    if postroll:
        if total != spoken or limit > whole or (not partial and not scoped and limit != whole):
            raise ValueError(f"cut has {total} frames, declared dialogue ends at {spoken}, "
                             f"built through {limit} of {whole} frames")
        total = whole
    if scoped:
        if limit > total + 1:
            raise ValueError(f"writer scenes extend beyond the {total}-frame cut")
        return dict(big=big, bad=bad, late=late, joins=joins, frames=sum(b - a for a, b in windows),
                    outside=len(cuts) - joins, windows=windows)
    if limit > total + 1 or not partial and limit < total - 1:
        raise ValueError(f"built {limit} frames for a {total}-frame cut. Check the build or use --partial for a pilot.")
    return dict(big=big, bad=bad, late=late, joins=joins, frames=limit, outside=len(cuts) - joins)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("home", type=Path)
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--partial", action="store_true", help="check only the built pilot frames")
    scope.add_argument("--writer", help="check active selections in full-X, e.g. --writer A")
    args = parser.parse_args(argv)
    try:
        r = check(args.home.resolve(), args.partial, args.writer)
    except (ValueError, TypeError, KeyError, OSError, ArithmeticError) as error:
        print(f"Cannot check joins. {error}", file=sys.stderr)
        return 2
    if args.writer:
        print(f"Writer {args.writer}, frames " + ", ".join(f"{a} to {b - 1}" for a, b in r["windows"]) +
              f". {r['outside']} joins outside these scenes. Check all joins again on assembly.")
    if args.partial:
        print(f"Pilot frames 0 to {r['frames'] - 1}. {r['outside']} joins outside the pilot.")
    print(f"{r['big']} BIG joins, {len(r['bad'])} not on a scene change")
    for t, text, nearest in r["bad"]:
        print(f"  {t:8.2f}  {text[:70]}   nearest scene change {nearest / 30:.2f}")
    print(f"{r['joins']} joins, {len(r['late'])} with a scene that starts a few frames late")
    for t, jf, g in r["late"]:
        print(f"  {t:8.2f}  join on frame {jf}, scene starts on frame {g} ({g - jf} frames late). Use at() or joinNear().")
    return 1 if r["bad"] or r["late"] else 0


if __name__ == "__main__":
    sys.exit(main())
