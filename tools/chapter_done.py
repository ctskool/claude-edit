"""Say that a chapter is done: its last review fixes are in, and the preflight passed on exactly the files it has now.

  python -B tools/chapter_done.py work/<id> A [B ...]       done: it can be drawn ahead (render_slices.py --warm --watch)
  python -B tools/chapter_done.py work/<id>                 which chapters are done
  python -B tools/chapter_done.py work/<id> --undo A        not done after all

The word is the writer's or the lead's. The files are checked here: preflight.py notes what it looked at, and the
chapter must still be that. Nobody has to take it back: any change to a file of the chapter ends it, until a new
preflight has passed and this is run again. A later preflight that fails holds it back too. So does a line of the preflight
that may be a fault and has no answer in the chapter's answers.txt (templates/charcoal/build_kit/answers.py). It is not an
approval, and nothing is shown to anybody because of it.
"""
import argparse
import importlib.util
from pathlib import Path
import re
import sys
import time

TOOLS = Path(__file__).resolve().parent
KIT = TOOLS.parent / "templates/charcoal/build_kit"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
from edit_evidence import digest, object_at
from edit_files import write_json

NOTES = {"joins"}                # about the cut, and the assembly stops on it. Anything else a preflight finds still changes the chapter.
RECEIPT = ".writer.json"         # what the lead has collected from this chapter. writers.py --integrate rewrites it: no picture changes.


def stamp(project, snapshot):
    """One name for the chapter's own files, from preflight.inputs()."""
    return digest({path.relative_to(project).as_posix(): list(row) if isinstance(row, tuple) else row
                   for path, row in snapshot.items() if path.is_relative_to(project) and path != project / RECEIPT})


def files(home, project):
    if str(KIT) not in sys.path:
        sys.path.append(str(KIT))
    # By its path: Shorts have a preflight.py too (tools/beat_render), and a render that has drawn finds that one first.
    book = sys.modules.get("long_form_preflight")
    if book is None:
        spec = importlib.util.spec_from_file_location("long_form_preflight", KIT / "preflight.py")
        book = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(book)
        sys.modules["long_form_preflight"] = book
    return {path: row for path, row in book.inputs(home, project).items() if path.is_relative_to(project)}


def glance(project, paths):
    """Size and write time of each file: the same table means the same files, without reading them."""
    out = {}
    for path in paths:
        st = path.stat()
        out[path.relative_to(project).as_posix()] = [st.st_size, st.st_mtime_ns]
    return out


def listing(project):
    """The files preflight.inputs() counts, by name only."""
    found = [project / name for name in ("index.html", "hyperframes.json", "package.json")]
    for name in ("tools", "compositions", "assets", "cards"):
        found.extend(p for p in (project / name).rglob("*")
                     if not p.is_relative_to(project / "assets/clips") and "__pycache__" not in p.parts)
    return [p for p in found if p.is_file()]


def newest(home, name):
    """The last preflight of the whole chapter, and its folder."""
    last = None
    for path in (home / "checks").glob("preflight-*/preflight.json"):
        report = object_at(path)
        if Path(report.get("project", "")).name == name and not report.get("scenes") and report.get("started_at"):
            last = max(last or ("",), (report["started_at"], path.parent.name, report), key=lambda r: r[0])
    return last


def passed(report):
    bad = {k for k, v in report.get("checks", {}).items() if v.get("exit")}
    return (report.get("exit") in (0, 1) and bool(report.get("checks")) and bad <= NOTES and not report.get("changed")
            and not any(report.get(k) for k in ("missing_cues", "empty_first_frames", "renamed"))
            and not (report.get("scene_times") or {}).get("fix"))


def unanswered(project, report):
    """The lines of this preflight that may be a fault and that the writer has not answered."""
    if str(KIT) not in sys.path:
        sys.path.append(str(KIT))
    import answers
    return answers.still_open(project, report.get("answer") or [])


def record(home, name):
    return home / "checks/done" / (name + ".json")


def copy_of(home, name):
    name = name if name.startswith("full-") else "full-" + name
    project = home / name
    if not re.fullmatch(r"full-[A-Za-z0-9][A-Za-z0-9_-]*", name) or project.resolve() != project or not (project / ".writer.json").is_file():
        raise ValueError(f"no chapter copy {name} in {home}")
    return project


def sign(home, name):
    project = copy_of(home, name)
    letter = project.name.removeprefix("full-")
    again = f"python -B templates/charcoal/build_kit/preflight.py work/{home.name} --writer {letter}"
    last = newest(home, project.name)
    if not last:
        raise ValueError(f"{letter}: no preflight of the whole chapter yet. Run {again}")
    if not passed(last[2]):
        raise ValueError(f"{letter}: its last preflight did not pass. Fix what it found, then run {again}")
    now = files(home, project)
    if last[2].get("inputs") != stamp(project, now):
        raise ValueError(f"{letter}: a file changed since its last preflight. Run {again}")
    left = unanswered(project, last[2])
    if left:
        raise ValueError(f"{letter}: {len(left)} line{'s' * (len(left) != 1)} of its last preflight may be a fault and ha{'ve' if len(left) != 1 else 's'} no answer: "
                         f"{', '.join(i['id'] for i in left)}. See them with python -B templates/charcoal/build_kit/answers.py work/{home.name} --writer {letter}")
    write_json(record(home, project.name), {"schema": 1, "chapter": project.name, "at": time.time(), "inputs": last[2]["inputs"],
                                            "preflight": last[1], "files": glance(project, now)})


def state(home, name):
    """(when it was said, None) for a chapter that is done, or (None, why not)."""
    said = object_at(record(home, name))
    if not said.get("inputs") or not said.get("at"):
        return None, "nobody has said it is done"
    last = newest(home, name)                    # the same files can fail later, when his cut has changed
    if last and last[1] != said.get("preflight") and not passed(last[2]):
        return None, "its last preflight did not pass"
    project = home / name
    if last and last[1] != said.get("preflight") and unanswered(project, last[2]):
        return None, "its last preflight has a line without an answer"
    try:
        same = glance(project, listing(project)) == said.get("files") or stamp(project, files(home, project)) == said["inputs"]
    except OSError:                              # a file went or is being written: look again in a moment
        same = False
    return (said["at"], None) if same else (None, "changed since it was said to be done")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("run", type=Path)
    parser.add_argument("chapters", nargs="*", metavar="A")
    parser.add_argument("--undo", action="store_true")
    a = parser.parse_args(argv)
    home = a.run.absolute()
    bad = 0
    for name in a.chapters:
        try:
            if a.undo:
                record(home, copy_of(home, name).name).unlink(missing_ok=True)
                print(f"{name}: not done")
            else:
                sign(home, name)
                print(f"{name}: done, it can be drawn")
        except ValueError as why:
            print(why)
            bad = 1
    if not a.chapters:
        for path in sorted(home.glob("full-*/.writer.json")):
            if path.parent.name.startswith("full-note"):
                continue                    # the draft of a correction (note_drafts.py) is no chapter
            at, why = state(home, path.parent.name)
            print(f"{path.parent.name.removeprefix('full-')}: " + (f"done since {time.strftime('%H:%M', time.localtime(at))}" if at else f"not done ({why})"))
    return bad


if __name__ == "__main__":
    sys.exit(main())
