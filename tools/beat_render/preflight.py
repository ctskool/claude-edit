"""Check one built kit page. No render, approval, revision or player change.

  python -B tools/beat_render/preflight.py <project> --beats b01,b02
  python -B tools/beat_render/preflight.py <project> --all [--at 0.2,1.3,3.5] [--serial]

Keep all chosen stills. Include a midpoint for each uncovered scene window and beat.
Inspect the resulting pictures before starting a separate draft.
"""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import run as renderer
import edit_checks
from edit_checks import Check


def outcome(exits, complete):
    if exits.get("motion", 0) not in (0, 1):
        return 4
    if exits["source"] == 1 or exits.get("lint") == 1 or exits.get("motion") == 1:
        return 1
    if (not complete or exits["source"] not in (0, 3) or exits["geometry"] not in (0, 1)
            or exits.get("lint", 0) or exits.get("media", 0) or exits.get("stills", 0)):
        return 4
    return 3 if exits["source"] == 3 or exits["geometry"] else 0


def check(page, beats, at, serial):
    project = page.project
    rev = page.map["composition_rev"]
    root = page.root / "checks" / rev[:16]
    selected = sorted(set(x.strip() for x in beats.split(","))) if beats is not None else None
    if selected and ("" in selected or set(selected) - set(page.beats)):
        raise ValueError("choose one or more beat IDs in this build")
    scope = ["--beats", ",".join(selected)] if selected else []
    times = [] if selected else edit_checks.snapshot_times(at, page.map["fps"], page.map["total_frames"],
                                                          page.lock["beats"], page.map["owners"])
    folder = edit_checks.output_dir(root)
    py = [sys.executable, "-B"]
    checks = HERE.parent / "beat_check"
    jobs = [Check("source", [*py, checks / "conform.py", project, *(scope or ["--all"])], ROOT),
            Check("geometry", [*py, checks / "geometry.py", project, *scope, "--json", folder / "geometry.json"], ROOT)]
    from creative.watch import enabled
    if enabled([project / "index.html"]):
        jobs.append(Check("motion", [*py, HERE.parent / "creative/watch.py", project, *scope], ROOT))
    if not selected:
        hf = ["node", ROOT / "node_modules/hyperframes/bin/hyperframes.mjs"]
        jobs += [Check("lint", [*hf, "lint"], project),
                 edit_checks.stills(project, folder, times),
                 Check("media", [*py, HERE / "run.py", "plan", project, "--profile", "review"], ROOT)]
    report = edit_checks.run(jobs, folder, serial)
    report.update(scope=selected or "all", composition_rev=rev, times=times)
    exits = {name: row["exit"] for name, row in report["checks"].items()}
    complete = True
    try:
        page.require_snapshot("during preflight")
        if times and not edit_checks.complete_stills(folder, times):
            raise ValueError("incomplete snapshot set")
    except (renderer.Refused, ValueError) as exc:
        print(exc)
        report["problem"] = str(exc)
        complete = False
    if selected:
        print("Early feedback only. Check the whole build before rendering.")
    else:
        print("Inspect every still and finding before rendering. This command never starts a draft.")
    return edit_checks.finish(folder, report, outcome(exits, complete))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--beats", help="early timing and layout checks, comma-separated IDs")
    group.add_argument("--all", action="store_true", help="complete pre-render checks and media preparation")
    parser.add_argument("--at", help="additional snapshot times, comma-separated seconds")
    parser.add_argument("--serial", action="store_true", help="run the same checks one at a time")
    args = parser.parse_args(argv)
    if args.beats is not None and args.at is not None:
        parser.error("--at requires --all")
    try:
        page = renderer.Run(argparse.Namespace(project=args.project, profile="review", workers=None,
                                              store=None, inject_fault=None))
    except renderer.Refused as exc:
        raise ValueError(str(exc)) from exc
    return check(page, args.beats, args.at, args.serial)


if __name__ == "__main__":
    sys.exit(edit_checks.cli(main))
