"""After a Charcoal build, prepare local previews beside cue and join checks.

  python -B templates/charcoal/build_kit/preflight.py work/<id> [--writer A | --partial]
  Add --scenes intro,title for early layout feedback. Always check the complete build too.
"""
import argparse
from pathlib import Path
import re
import sys

KIT = Path(__file__).resolve().parent
ROOT = KIT.parents[2]
sys.path.insert(0, str(ROOT / "tools"))

from chapter_scope import current_slices
from layout_gate import MEDIA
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
    if watched:
        jobs.append(Check("motion", [*py, ROOT / "tools/creative/watch.py", project,
                                     "--scenes", ",".join(watched)], ROOT, after="clips"))
    report = edit_checks.run(jobs, folder, args.serial)
    report.update(project=str(project), partial=args.partial, scenes=sorted(scenes))
    codes = {name: row["exit"] for name, row in report["checks"].items()}
    missing = re.findall(r"^.*\.mjs MISSING .*", (folder / "cues.log").read_text("utf8"), re.M)
    report["missing_cues"] = missing
    if before != inputs(home, project):
        print("The build changed while checking. Rebuild and check the current scope.")
        report["changed"] = True
        code = 4
    elif codes.get("motion", 0) not in (0, 1) or codes["clips"] or codes["cues"] or codes["joins"] not in (0, 1) or codes["layout"] not in (0, 1):
        code = 4
    else:
        audit = read(folder / "layout.json", {})
        if not audit.get("samples") or audit.get("missing_media") or "rows" not in audit:
            print("Incomplete layout measurement. Check the media and rerun the assembled layout gate.")
            code = 4
        else:
            code = 1 if missing or any(codes.values()) else 0
    if scenes or scope:
        print("Limited scope. Repeat on the complete assembly before full review.")
    print("Read cue warnings and check every designed scene visually before sharing.")
    return edit_checks.finish(folder, report, code)


if __name__ == "__main__":
    sys.exit(edit_checks.cli(main))
