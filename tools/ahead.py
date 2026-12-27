"""Keep building a Short while Chase looks at the pilot, in a separate provisional copy.

  python -B tools/ahead.py start work/<id>/v2/<style> --pilot <the mp4 he is looking at>
  ... write and check the rest in work/<id>-ahead/v2/<style>, with the usual commands ...
then, when he has answered:
  python -B tools/ahead.py adopt work/<id>/v2/<style> --quote "<his exact words>"   he approved, or his change stays inside the pilot
  python -B tools/ahead.py drop  work/<id>/v2/<style> --why "<his exact words>"     he changed the look or the direction
  python -B tools/ahead.py status work/<id>/v2/<style>

The copy is a guess at his answer and never more than that. The players, the sound tools, approvals, finals and deliveries refuse it, and
nothing in it is written to the real project before he has answered. `adopt` records his words but approves nothing: the whole video still
goes to the review player for his own click. A change he asks for is made in the real project first, as always, and `adopt` then brings the
rest in around it. It stops, with the real project untouched, when the cut moved, when the copy changed the cut or its approval, when the
pilot's part of the copy no longer looks like the pilot he saw, or when both sides changed the same lines. End every render in the copy
before `adopt` or `drop`. Both refuse while one is running; on macOS and Linux that needs psutil.
`drop` keeps what holds whatever the look is (facts, captures) and throws the rest away. Its text files stay in work/<id>/ahead/ to read.

CLAUDE_EDIT_AHEAD=0 turns this off: wait for his answer, then build the rest, as before.
"""
import argparse, contextlib, json, os, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

ENV = "CLAUDE_EDIT_AHEAD"
MARKER, SUFFIX = "ahead.json", "-ahead"
SHARED = ("assets", "img", "shared")                  # beside v2/: face, voice, logos, captures
LOOK_FREE = ("shared", "img")                         # new files here are worth having whatever he says about the look
NOT_COPIED = {"renders", "checks", "node_modules", "__pycache__", ".hyperframes", ".git", "verification", "_bak"}
TIMING = ("words.json", "face_map.json")              # the cut everything is timed to: these may not move under the copy
MADE = {"index.html", "engine.json", "ownership.json", "beats.lock.json", "events.json", "cues.wav", "captions.json"}   # the build writes these again
TEXT = {".py", ".js", ".mjs", ".cjs", ".css", ".json", ".md", ".txt", ".html", ".svg"}
CODE = {".py", ".js", ".mjs", ".cjs", ".css", ".html", ".svg"}
CARRIED = ("frames.json", "promote.json")
LIMIT = 6_000_000_000
SAME = 24                                             # as look_partial.SAME: two renders of one frame stay under it, a changed word is over 100


class Refused(ValueError):
    pass


def enabled():
    return os.environ.get(ENV) != "0"


def is_ahead(path):
    """True for a provisional copy or anything inside one."""
    path = Path(path).resolve()
    return any((p / MARKER).is_file() for p in (path, *path.parents[:4]))


def refuse(path, what):
    if is_ahead(path):
        raise Refused(f"{what} refused: this is the provisional copy made while he looks at the pilot. "
                      "After his answer, bring it into the real project with tools/ahead.py adopt.")


def paths():
    """For the functions that need the other tools. Not at import: the players and approvals import this file and have their own order."""
    sys.path[:0] = [p for p in (str(HERE), str(HERE / "beat_review"), str(HERE / "beat_render")) if p not in sys.path]


def sha(path):
    from sound_mix import file_hash
    return file_hash(path)


def place(project):
    """home, style and the copy's home for work/<id>/v2/<style>, only for a real working project."""
    paths()
    import editor_config
    project = Path(project).resolve()
    home = project.parents[1]
    if project.parent.name != "v2" or not project.is_dir():
        raise Refused("name the project folder: work/<id>/v2/<style>")
    if is_ahead(project) or editor_config.frozen_id(home.name) or (home / "bundle.json").exists():
        raise Refused("name the real working project, not its provisional copy or a frozen final")
    if (project / "longform.json").is_file():
        raise Refused("long-form chapters go on in the project itself while he watches a pilot, this is for Shorts")
    return project, home, home.with_name(home.name + SUFFIX)


def files(home, style):
    """What a build of this look reads and writes, by its name under the project's home. Pictures already rendered are left out."""
    rows = {p.name: p for p in home.glob("*.json") if p.name != MARKER}
    rows.update({f"raw/{p.name}": p for p in (home / "raw").glob("*.json")})
    for top in (*SHARED, f"v2/{style}"):
        for folder, inner, names in os.walk(home / top):
            inner[:] = [n for n in inner if n not in NOT_COPIED]
            for name in names:
                path = Path(folder) / name
                if not name.endswith(".pyc"):
                    rows[path.relative_to(home).as_posix()] = path
    return rows


def cut_id(home):
    """The approved cut and the word times. Raises when the cut is not approved."""
    import cut_binding
    cut_binding.require_review(home)
    return {"decision": cut_binding.decision_id(home / "raw"),
            **{name: sha(home / name) for name in TIMING if (home / name).is_file()}}


def held_name(copy):
    return copy.with_name(copy.name + ".closing")


def read(copy):
    path = copy / MARKER
    held = held_name(copy)
    if not path.is_file() and (held / MARKER).is_file():     # one that was brought in has lost its marker, whatever else is left of it
        raise Refused(f"bringing the copy in was cut off. It is whole in {held}: check the real project (files that were already replaced are in its "
                      f"ahead/put-* folder, names.json there says which is which), then rename the copy back to {copy.name}")
    if copy.exists() and not path.is_file():
        raise Refused(f"no provisional copy: {copy} only holds what a program wrote there after the copy was closed. End that program, "
                      "take out what you still need and delete the folder")
    if not path.is_file():
        raise Refused(f"no provisional copy: {copy} does not exist. Build the rest in the project itself.")
    return json.loads(path.read_text(encoding="utf8"))


def start(project, pilot):
    project, home, copy = place(project)
    from edit_files import write_json
    pilot = Path(pilot).resolve()
    if not pilot.is_file():
        raise Refused(f"no pilot at {pilot}: the copy is checked against the picture he is looking at")
    if copy.exists():
        read(copy)                          # says so when it is no copy but something left behind
        raise Refused(f"{copy} is already there: go on in it, or `drop` it first")
    if (held_name(copy) / MARKER).is_file():
        read(copy)                          # says what to do: that work is not in the real project yet
    cut = cut_id(home)
    rows = files(home, project.name)
    named = [rel for rel, p in rows.items() if rel.startswith("v2/") and p.suffix in (".py", ".js") and re.search(rf"work[/\\]+{re.escape(home.name)}[/\\\"']", p.read_text(encoding="utf8", errors="replace"))]
    if named:
        raise Refused(f"{named[0]} names its own folder in full, so a copy would write into the real project. Use a path from __file__, or wait for his answer.")
    size = sum(p.stat().st_size for p in rows.values())
    if size > LIMIT:
        raise Refused(f"the copy would take {size / 1e9:.1f} GB, too much for a guess")
    if shutil.disk_usage(home).free < size + 20_000_000_000:
        raise Refused(f"the copy would take {size / 1e9:.1f} GB and leave less than 20 GB of this disk free")
    building = copy.with_name(copy.name + ".part")
    shutil.rmtree(building, ignore_errors=True)
    try:
        base = {}
        for top in (*SHARED, f"v2/{project.name}"):
            for folder, inner, _ in os.walk(home / top):
                inner[:] = [n for n in inner if n not in NOT_COPIED]
                (building / Path(folder).relative_to(home)).mkdir(parents=True, exist_ok=True)
        for rel, path in rows.items():      # real copies, never links: a program that writes into a file must not reach the real project
            (building / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, building / rel)
            base[rel] = sha(building / rel)
            if Path(rel).suffix in TEXT:
                keep = building / "ahead-base" / rel
                keep.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, keep)
        if cut_id(home) != cut or any(sha(p) != base[rel] for rel, p in rows.items()):
            raise Refused("the project changed while it was being copied, start again")
        write_json(building / MARKER, {"schema": 1, "provisional": True, "of": str(home), "style": project.name, "cut": cut,
                                       "pilot": {"file": str(pilot), "sha256": sha(pilot)}, "base": base, "started": time.strftime("%Y-%m-%dT%H:%M:%S%z")})
        os.replace(building, copy)
    except BaseException:
        shutil.rmtree(building, ignore_errors=True)
        raise
    return copy / "v2" / project.name


def merged(base, mine, theirs):
    """git's own three way merge: the real project's lines, with the copy's put in. None when both changed the same lines."""
    r = subprocess.run(["git", "merge-file", "-p", str(mine), str(base), str(theirs)], capture_output=True)
    return r.stdout if r.returncode == 0 else None


def plan(home, copy, rec):
    """What adopting writes: name to a file of the copy, or to merged bytes. Raises with every file both sides changed."""
    base, style = rec["base"], rec["style"]
    now, new = files(home, style), files(copy, style)
    cut = sorted(rel for rel in {*base, *new} if (rel.startswith("raw/") or rel in TIMING) and (sha(new[rel]) if rel in new else None) != base.get(rel))
    if cut:                                 # among these is his approval of the cut: it is only ever given in the real project
        raise Refused(f"the copy changed the cut, its approval or its word times: {', '.join(cut)}. Nothing was written. Put the real project's files back "
                      "in the copy and check the later beats against them, or drop the copy.")
    write, clash = {}, []
    for rel, path in new.items():
        if rel == "run.json":
            continue                        # the real project's clock and settings are its own
        was, theirs = base.get(rel), sha(path)
        mine = sha(now[rel]) if rel in now else None
        if theirs in (was, mine):
            continue
        if mine == was:
            write[rel] = path
        elif Path(rel).name in MADE:
            continue
        else:
            old = copy / "ahead-base" / rel
            text = merged(old, now[rel], path) if rel in now and old.is_file() else None
            if text is None:
                clash.append(rel)
            else:
                write[rel] = text
    gone = [rel for rel in base if rel not in new and rel in now and Path(rel).name not in MADE]
    clash += [f"{rel} (the copy deleted it)" for rel in gone if sha(now[rel]) != base[rel]]
    if clash:
        raise Refused("both the real project and the copy changed: " + ", ".join(clash) + ". Nothing was written. Bring these together by hand "
                      "in the copy, starting from the real project's file, or drop the copy.")
    own = re.compile(rf"work[/\\]+{re.escape(home.name + SUFFIX)}(?![\w-])".encode())
    named = [rel for rel, source in write.items() if Path(rel).suffix in CODE and own.search(source if isinstance(source, bytes) else source.read_bytes())]
    if named:
        raise Refused(f"{', '.join(named)} names the copy's own folder, which is removed after this. Nothing was written. Use a path from __file__ in the copy, then adopt.")
    return write, gone


def rendered(copy, style):
    """The newest whole picture the copy made, or None."""
    from edit_evidence import object_at
    project = copy / "v2" / style
    name = object_at(project / "renders/promote.json").get("whole")
    if name and Path(name).name == name and (project / "renders" / name).is_file():
        return project / "renders" / name
    if (copy / "beat").is_dir():
        import review
        pic = review.picture(project)
        if pic and Path(pic["file"]).is_file():
            return Path(pic["file"])
    return None


def strips(path, count=None):
    import numpy as np
    w, h = 270, 480
    more = ["-frames:v", str(count)] if count else []
    raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-map", "0:v:0", "-vf", f"scale={w}:{h}:flags=area,format=gray", *more, "-f", "rawvideo", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, h, w).astype(np.int16)


def differs(pilot, picture, sheet=None):
    """Frames of the pilot he saw that look different in the whole picture. sheet: where to put up to four of them side by side,
    what he saw on the left, the copy in the middle, what differs on the right."""
    import numpy as np
    from PIL import Image
    seen = strips(pilot)
    now = strips(picture, len(seen))
    far = [int(abs(seen[n] - now[n]).max()) if n < len(now) else 255 for n in range(len(seen))]
    out = [n for n, d in enumerate(far) if d > SAME]
    both = [n for n in out if n < len(now)]
    if sheet and both:                      # the frame that differs most is always one of them: clouds that drift everywhere must not hide a changed word
        shown = sorted({max(both, key=far.__getitem__), *(both[i * (len(both) - 1) // 2] for i in range(3))})
        rows = [np.hstack([seen[n], now[n], np.clip(abs(seen[n] - now[n]) * 4, 0, 255)]) for n in shown]
        Image.fromarray(np.vstack(rows).astype(np.uint8)).save(sheet)
    return out


def spans(frames):
    out = []
    for n in frames:
        if out and n == out[-1][1] + 1:
            out[-1][1] = n
        else:
            out.append([n, n])
    return ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in out)


def put(home, write, gone, kept):
    """All of it or none of it: whatever is replaced is held until the last file is in place."""
    done = []
    with tempfile.TemporaryDirectory(dir=kept, prefix="put-", ignore_cleanup_errors=True) as d:
        d = Path(d)
        for i, (rel, source) in enumerate(write.items()):
            if isinstance(source, bytes):
                (d / f"{i}.new").write_bytes(source)
            else:
                shutil.copy2(source, d / f"{i}.new")
        (d / "names.json").write_text(json.dumps({f"{i}.old": rel for i, rel in enumerate([*write, *gone])}, indent=1), encoding="utf8")   # for a computer that stops halfway
        try:
            for i, rel in enumerate([*write, *gone]):
                target = home / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                old = d / f"{i}.old" if target.exists() else None
                if old:
                    os.replace(target, old)
                done.append((target, old))
                if rel in write:
                    os.replace(d / f"{i}.new", target)
        except BaseException:
            for target, old in reversed(done):
                if old:
                    os.replace(old, target)
                else:
                    target.unlink(missing_ok=True)
            raise


def carried(home, copy, style):
    """Work that is only reused when it still fits: the whole look render with its list of frames, and a kit's beats by content key.
    `player` and `run.py` check every byte of these against the project before they use them."""
    out = {}
    renders = copy / "v2" / style / "renders"
    whole = rendered(copy, style)
    if whole and whole.parent == renders:
        out = {f"v2/{style}/renders/{name}": renders / name for name in (whole.name, *CARRIED) if (renders / name).is_file()}
    for folder in (copy / "beat/segments").glob("*/*"):
        rel = folder.relative_to(copy)
        if (folder / "segment.json").is_file() and not (home / rel).exists():
            out.update({(rel / p.name).as_posix(): p for p in folder.iterdir() if p.is_file()})
    return out


def working(copy):
    """Programs that were started in the copy or name it. Nothing when psutil is missing."""
    try:
        import psutil
    except ImportError:
        return []
    inside, out = re.compile(rf"[/\\]{re.escape(copy.name)}(?![\w.-])"), []
    mine = {os.getpid(), *(p.pid for p in psutil.Process().parents())}
    for p in psutil.process_iter(["pid", "name", "cwd", "cmdline"]):
        if p.info["pid"] not in mine and any(inside.search(x) for x in (p.info["cwd"] or "", *(p.info["cmdline"] or []))):
            out.append(f"{p.info['name']} ({p.info['pid']})")
    return out


@contextlib.contextmanager
def taken(copy):
    """The copy under another name while it is brought in, so nothing goes on working in it. Windows refuses the rename while a render has it
    open, before anything was written. Any error gives it its name back."""
    held = held_name(copy)
    read(copy)
    if held.is_dir() and not (held / MARKER).exists():
        shutil.rmtree(held, ignore_errors=True)     # what a program still had open when an earlier copy was removed
    if os.name != "nt" and (busy := working(copy)):  # there the rename below goes through, and the program would write into nothing
        raise Refused(f"still working in {copy}: {', '.join(busy)}. Nothing was written. Let it end or stop it, then try again")
    try:
        os.replace(copy, held)
    except OSError as e:
        raise Refused(f"another program or terminal still has {copy} open. Nothing was written. Close it or let its render end, then try again ({e.strerror})") from e
    try:
        yield held
    except BaseException:
        os.replace(held, copy)
        raise
    (held / MARKER).unlink(missing_ok=True)         # first: whatever of it cannot be removed now is not a copy any more
    shutil.rmtree(held, ignore_errors=True)


def others(copy, style):
    """Files in the copy that belong to no list above (notes, evidence, a helper beside v2/): never brought in, never thrown away unseen."""
    known, out = files(copy, style), {}
    for folder, inner, names in os.walk(copy):
        top = Path(folder) == copy
        inner[:] = [n for n in inner if n not in NOT_COPIED and not (top and n in ("beat", "ahead-base"))]
        for name in names:
            path = Path(folder) / name
            rel = path.relative_to(copy).as_posix()
            if rel not in known and not name.endswith(".pyc") and not (top and name == MARKER):
                out[rel] = path
    return out


def older(picture, copy, style, write):
    """Files of the look that were changed after the copy's picture was made: that picture no longer says how the pilot's part looks."""
    made, new = picture.stat().st_mtime, files(copy, style)
    return sorted(rel for rel in write if rel in new and rel.split("/")[0] in ("v2", *SHARED) and new[rel].stat().st_mtime > made)


def close(home, copy, rec, note):
    """Keeps the record, the copy's own text files and, under left/, whatever was in the copy that no list knows."""
    from edit_files import write_json
    kept = home / "ahead" / time.strftime("%Y%m%d-%H%M%S")
    for rel, path in files(copy, rec["style"]).items():
        if rel.startswith("v2/") and path.suffix in TEXT and Path(rel).name not in MADE and sha(path) != rec["base"].get(rel):
            (kept / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, kept / rel)
    left = others(copy, rec["style"])
    for rel, path in left.items():
        (kept / "left" / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, kept / "left" / rel)
    write_json(kept / "record.json", {**{k: rec[k] for k in ("style", "cut", "pilot", "started")}, **note, "left": sorted(left), "closed": time.strftime("%Y-%m-%dT%H:%M:%S%z")})
    return kept


def adopt(project, quote, expected=None):
    project, home, copy = place(project)
    from edit_files import exclusive
    if not quote.strip():
        raise Refused("give his exact words with --quote: the copy is only used after he has answered")
    with exclusive(home / "ahead" / ".lock"), taken(copy) as copy:
        rec = read(copy)
        if rec["style"] != project.name or Path(rec["of"]) != home:
            raise Refused("this copy was made from another project or look")
        if cut_id(home) != rec["cut"]:
            raise Refused("the cut or its word times changed since the copy was made: retime the copy by hand or drop it")
        write, gone = plan(home, copy, rec)
        picture, moved, late = rendered(copy, project.name), [], []
        if picture:
            late = older(picture, copy, project.name, write)
            pilot = Path(rec["pilot"]["file"])
            if not pilot.is_file() or sha(pilot) != rec["pilot"]["sha256"]:
                raise Refused("the pilot he was shown is gone or was replaced, so the copy cannot be checked against it")
            sheet = home / "ahead" / "pilot-differs.png"
            moved = differs(pilot, picture, sheet)
            if moved and not expected:
                raise Refused(f"the copy does not show exactly the pilot he saw at frames {spans(moved)}. Look at {sheet} (what he saw, the copy, the "
                              "difference). A pilot built shorter than the video can have its clouds elsewhere: say so with --expected. "
                              "Anything he would notice: put the pilot's part back in the copy first.")
        write.update(carried(home, copy, project.name))
        put(home, write, gone, home / "ahead")
        kept = close(home, copy, rec, {"result": "adopted", "his_words": quote, "files": sorted(write), "removed": gone,
                                       "pilot_checked": bool(picture) and not late, "changed_after_its_picture": late, "pilot_frames_that_differ": moved, "expected": expected})
    return write, bool(picture) and not late, kept


def drop(project, why):
    project, home, copy = place(project)
    from edit_files import exclusive
    with exclusive(home / "ahead" / ".lock"), taken(copy) as copy:
        rec = read(copy)
        now, new = files(home, rec["style"]), files(copy, rec["style"])
        write = {rel: p for rel, p in new.items() if rel.split("/")[0] in LOOK_FREE and rel not in now and rel not in rec["base"]}
        if "facts.json" in new and sha(new["facts.json"]) != rec["base"].get("facts.json") and (
                sha(now["facts.json"]) if "facts.json" in now else None) == rec["base"].get("facts.json"):
            write["facts.json"] = new["facts.json"]
        put(home, write, [], home / "ahead")
        kept = close(home, copy, rec, {"result": "dropped", "his_words": why, "files": sorted(write)})
    return write, kept


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    subs = ap.add_subparsers(dest="command", required=True)
    for name in ("start", "adopt", "drop", "status"):
        sub = subs.add_parser(name)
        sub.add_argument("project", help="work/<id>/v2/<style>, the real project")
        if name == "start":
            sub.add_argument("--pilot", required=True, help="the mp4 he is looking at")
        elif name == "adopt":
            sub.add_argument("--quote", required=True, help="his exact words about the pilot")
            sub.add_argument("--expected", help="why the copy may differ from the pilot he saw")
        elif name == "drop":
            sub.add_argument("--why", required=True, help="his exact words, or why the copy is not needed")
    a = ap.parse_args(argv)
    if a.command == "start" and not enabled():
        print(f"{ENV}=0: no provisional copy. Wait for his answer about the pilot, then build the rest.")
        return 3
    try:
        if a.command == "start":
            print(f"provisional copy: {start(a.project, a.pilot)}\nBuild the rest there. Never show it to him. After his answer: adopt or drop.")
        elif a.command == "adopt":
            write, checked, kept = adopt(a.project, a.quote, a.expected)
            print(f"brought in {len(write)} files, record in {kept}")
            if (kept / "left").is_dir():
                print(f"NOT brought in, because the build does not read them: the copy's other files, now in {kept / 'left'}")
            print("the pilot's part looks as he saw it" if checked and not a.expected else "the pilot's part was NOT compared with what he saw (no picture in the copy, or it was changed after its picture was made): look at it before the review" if not checked else "differences from the pilot recorded as expected")
            print("Nothing is approved. Run the usual full preflight and review render in the real project now.")
        elif a.command == "drop":
            write, kept = drop(a.project, a.why)
            print(f"provisional copy removed. Kept for any look: {', '.join(sorted(write)) or 'nothing new'}. Its text and other files: {kept}")
        else:
            _, _, copy = place(a.project)
            rec = read(copy)
            print(f"provisional copy of {rec['style']} since {rec['started']}: {copy}, whole picture: {rendered(copy, rec['style']) or 'not made yet'}")
    except (ValueError, OSError, subprocess.SubprocessError) as e:
        print("REFUSED:", e)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
