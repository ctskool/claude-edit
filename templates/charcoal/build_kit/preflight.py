"""After a Charcoal build, prepare local previews beside cue and join checks.

  python -B templates/charcoal/build_kit/preflight.py work/<id> [--writer A | --partial]
  Add --scenes intro,title for early layout feedback. Always check the complete build too.
"""
import argparse
import filecmp
from pathlib import Path
import re
import sys

KIT = Path(__file__).resolve().parent
ROOT = KIT.parents[2]
sys.path.insert(0, str(ROOT / "tools"))

from chapter_scope import current_slices
from layout_gate import MEDIA
import chapter_done
import edit_checks
from edit_checks import Check
from edit_evidence import read, sha
from edit_files import media_revision
from long_clips import builder


def inputs(home, project):
    """Layout can hard-link assets. Its temporary links must not look like picture edits."""
    files = [project / name for name in ("index.html", ".writer.json", "hyperframes.json", "package.json")]
    for name in ("tools", "compositions", "assets", "cards"):
        files.extend(path for path in (project / name).rglob("*")
                     if not path.is_relative_to(project / "assets/clips") and "__pycache__" not in path.parts)
    files.extend(home / "raw" / name for name in ("cut.mp4", "cam_cut.mp4", "cut_words.json", "cuts.json", "edl.json"))
    snapshot = {}
    for path in files:
        if path.is_file():
            if path.parent == home / "raw":
                stamp = media_revision(path)
            elif path.suffix.lower() in (".mp4", ".webm", ".mov", ".m4a", ".wav"):
                stat = path.stat()
                stamp = (stat.st_size, stat.st_mtime_ns, stat.st_ino)
            else:
                stamp = sha(path)
            snapshot[path] = stamp
    return snapshot


def clip_command(project, scenes):
    tool = builder(project)
    cmd = [sys.executable, "-B", tool, "--all"]
    if scenes and tool == KIT / "tools/make_clips.py":
        # Use the same media selection as layout_gate.preview_copy. Leave custom tools alone.
        pages = [project / "index.html", *(project / "compositions" / (s + ".html") for s in scenes)]
        if any(path.resolve() != path for path in pages):
            raise ValueError("redirected page in this preview")
        needed = {match[2] for path in pages for match in MEDIA.finditer(path.read_text("utf8"))
                  if match[2].startswith(("assets/clips/", "writer-clips/"))}
        cmd.extend(["--preview-files", *sorted(needed)])
    return cmd


def renamed(home, project):
    """A clip or picture cut again under a name the joined video already has. The join keeps what it has and stops there,
    so the writer hears it now. Only files the chapter's built pages load, compared byte for byte."""
    pages, found = [project / "index.html", *(project / "compositions").glob("*.html")], set()
    for page in pages:
        if page.is_file():
            found |= set(re.findall(r"assets/(?:media|stills)/[\w./-]+\.\w+", page.read_text("utf8", errors="replace")))
    out = []
    for rel in sorted(found):
        mine, joined = project / rel, home / "full" / rel
        if mine.is_file() and joined.is_file() and not mine.samefile(joined) and not filecmp.cmp(mine, joined, shallow=False):
            out.append(rel)
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("home", type=Path)
    coverage = parser.add_mutually_exclusive_group()
    coverage.add_argument("--writer", help="chapter copy suffix")
    coverage.add_argument("--partial", action="store_true", help="contiguous pilot")
    parser.add_argument("--scenes", help="early feedback for these scene IDs only")
    parser.add_argument("--serial", action="store_true")
    args = parser.parse_args(argv)
    home = args.home.resolve()
    if args.writer is not None and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", args.writer):
        parser.error("expected a writer suffix, e.g. --writer A")
    project = home / ("full-" + args.writer if args.writer else "full")
    if project.resolve() != project or bool(args.writer) != (project / ".writer.json").is_file():
        raise ValueError("expected a local built project or a prepared writer folder")
    scenes = {name.strip() for name in args.scenes.split(",")} if args.scenes is not None else set()
    if any(not re.fullmatch(r"[\w-][\w.-]*", name) for name in scenes):
        raise ValueError("expected comma-separated scene IDs from this build")
    before = inputs(home, project)
    rows = current_slices(project)
    if scenes - {s["id"] for s in rows}:
        raise ValueError("unknown scene in this build")
    folder = edit_checks.output_dir(home / "checks")
    py = [sys.executable, "-B"]
    scope = ["--writer", args.writer] if args.writer else ["--partial"] if args.partial else []
    layout = ["--preview-scenes", ",".join(sorted(scenes))] if scenes else []
    jobs = [Check("cues", ["node", "tools/cuecheck.mjs"], project),
            Check("joins", [*py, KIT / "joins_check.py", home, *scope], ROOT),
            Check("clips", clip_command(project, scenes), project),
            Check("layout", [*py, KIT / "layout_gate.py", project, *layout,
                             "--json", folder / "layout.json"], ROOT, after="clips")]
    from creative.watch import enabled
    active = [s["id"] for s in rows if not scenes or s["id"] in scenes]
    watched = [name for name in active if re.fullmatch(r"[\w-][\w.-]*", name)
               and enabled([project / "compositions" / (name + ".html")])]
    if not scenes:   # what a director should look at: exit 1 only when his window goes off inside a scene
        jobs.append(Check("list", [*py, KIT / "episode_list.py", home, *scope, "--json", folder / "list.json"], ROOT))
    jobs.append(Check("edges", [*py, KIT / "edge_check.py", project, "--json", folder / "edges.json", *sorted(scenes)], ROOT))   # stray frames beside a cut
    jobs.append(Check("lines", [*py, KIT / "edge_line.py", project, *sorted(scenes)], ROOT))      # a browser's scrollbar at the edge of a crop
    if watched:
        jobs.append(Check("motion", [*py, ROOT / "tools/creative/watch.py", project,
                                     "--scenes", ",".join(watched)], ROOT, after="clips"))
    report = edit_checks.run(jobs, folder, args.serial)
    report.update(project=str(project), partial=args.partial, scenes=sorted(scenes))
    report["inputs"] = chapter_done.stamp(project, before)      # what chapter_done.py holds a finished chapter to
    codes = {name: row["exit"] for name, row in report["checks"].items()}
    missing = re.findall(r"^.*\.mjs MISSING .*", (folder / "cues.log").read_text("utf8"), re.M)
    report["missing_cues"] = missing
    if before != inputs(home, project):
        print("The build changed while checking. Rebuild and check the current scope.")
        report["changed"] = True
        code = 4
    elif codes.get("motion", 0) not in (0, 1) or codes.get("list", 0) not in (0, 1) or codes["clips"] or codes["cues"] or codes["joins"] not in (0, 1) or codes["layout"] not in (0, 1):
        code = 4
    else:
        audit = read(folder / "layout.json", {})
        if not audit.get("samples") or audit.get("missing_media") or "rows" not in audit:
            print("Incomplete layout measurement. Check the media and rerun the assembled layout gate.")
            code = 4
        else:
            code = 1 if missing or any(codes.values()) else 0
    # Arithmetic, no render: does every card and window have footage on its first frame, and can the player name its beats?
    from long_evidence import empty_starts, segments_ready
    empty = report["empty_first_frames"] = empty_starts(home, rows)
    if empty:
        print("No footage on the first frame of: " + ", ".join(empty) + ". The renderer will refuse these.")
        code = 4
    # Read from the pages: a move before second 0 (a cue on the wrong word shifts the whole scene), clips that run out.
    import scene_times
    faults, notes = scene_times.check(project, rows, scenes)
    frozen, unsure = scene_times.frozen_face(home, rows, scenes)
    lines = (folder / "lines.log").read_text("utf8", errors="replace").splitlines()
    faults, notes = faults + frozen, notes + unsure + [line.removeprefix("look ") for line in lines if line.startswith("look ")]
    if args.writer:
        again = report["renamed"] = renamed(home, project)
        faults = faults + [f"{rel} differs from the one in the joined video, which keeps what it has: give yours a new name" for rel in again]
    report["scene_times"] = {"fix": faults, "look": notes}
    for line in ["FIX  " + f for f in faults]:
        print(line)
    edges = (folder / "edges.log").read_text("utf8", errors="replace").splitlines()
    report["edges"] = [line for line in edges if line.startswith("look ")]
    if codes["edges"]:
        print("The first and last frames of the clips were not looked at: " + " ".join(edges[-1:]))
    if codes["lines"]:
        print("The edges of the crops were not looked at: " + " ".join(lines[-1:]))
    if faults:
        code = max(code, 1)
    if not scope and not scenes:
        try:
            segments_ready(home)
        except ValueError as exc:
            print(f"Before the full review render: {exc}")
    if scenes or scope:
        print("Limited scope. Repeat on the complete assembly before full review.")
    print("Read cue warnings and check every designed scene visually before sharing.")
    # What may be a fault waits for an answer: it changes no exit code here, chapter_done.py holds the chapter to it.
    import answers
    items = report["answer"] = answers.collect(project, rows, folder, notes)
    for line in [n for n in notes if not any(i["text"] == n for i in items)]:
        print("look " + line)
    try:
        answers.draw(project, answers.still_open(project, items))
    except (OSError, ValueError, ImportError) as error:
        print(f"The pictures of the open lines are not all made: {error}")
    print("\n".join(answers.report(project, items)))
    return edit_checks.finish(folder, report, code)


if __name__ == "__main__":
    import timesheet
    timesheet.start()
    sys.exit(edit_checks.cli(main))
