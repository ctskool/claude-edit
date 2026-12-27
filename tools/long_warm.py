"""Render finished chapters ahead, in the background, into the slice cache the real render reads.

  python templates/charcoal/build_kit/render_slices.py work/<id> --warm [A B ... | full] [--res 4k|both] [--watch]
  python tools/chapter_done.py work/<id> A          says that chapter A is done: such chapters are drawn first

While other chapters are still being written, a chapter copy (full-A) whose last review fixes are in is already final
work. This draws its designed scenes and puts them in slices/nv-<res>/, under the keys the assembled
video will ask for (long_keys.py: a scene has one key wherever it is built). It never joins, never writes into
full/ or a chapter copy, and changes nothing the real render does except how much is left to do.

Order: done chapters, the one that was done first in front (it keeps that place when it is said to be done again after a last
repair). CLAUDE_EDIT_WARM_EARLY=1 also draws, while no done chapter waits, the ones that have passed their preflight and wait for
a review: in short reels, only the browser's part. A repair gives the scenes it changes new keys, so those are drawn again and
the others are kept. Off, because of an estimate on a real run (2026-12-24): about 35 s less at the end, for a third more frames
drawn beside the writers' check pictures. CLAUDE_EDIT_WARM_DONE=0 makes no difference between done and not done.
While one reel is drawn the next is made ready (its clips, its page, HyperFrames started).

What it draws depends on the cut. Before Chase approves it: only designed scenes that show none of his footage, and
only their browser picture (the face window is laid on later by ffmpeg). After: footage, clips and finished slices too.
A scene whose window moves, or whose files cannot all be named, waits for the real render.

It gives way. It holds tools/gpu_lock.py as a holder that yields, watches for work that takes no lock (a cut render,
a transcription, a face track, an OBS recording), and then stops its own browser and encoder at once. A finished reel is kept, so
at most one short reel is lost. For the writers' stills and page checks it goes slow and nothing is lost: the less they take
the less slow (Pace; CLAUDE_EDIT_BROWSER_BUDGET=0 draws through). The log says what it waits for or gives way to, and for how
long. --watch waits for more chapters and leaves after --idle minutes with nothing to do.
Going slow and making the next reel ready need RENDER_SLICES_FAST, which is on by default only on Windows. Without it a reel
that has begun is drawn at full speed, and the drawing gives way between two reels.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import contextlib
import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid

TOOLS = Path(__file__).resolve().parent
KIT = TOOLS.parent / "templates/charcoal/build_kit"
sys.path[:0] = [str(TOOLS), str(KIT)]
import browser_budget
import chapter_done
import gpu_lock
import long_build
import long_evidence as evidence
import long_keys
import qos_watch
from cut_binding import v3
from edit_evidence import digest, object_at, read, sha
from edit_files import media_revision, write_json
from long_clips import builder, known_hash

GRACE, POLL = 7., .5
AGAIN = 1.              # the same after a chapter of our own: whoever waited meanwhile has said so (gpu_lock.WAITERS)
REEL_FRAMES = 1800      # one minute of video: what a stop can cost
EARLY_FRAMES = 900      # and for a chapter that is not done yet: a done one never waits longer than this
# Python tools that need the card or the processor and take no lock.
HEAVY = re.compile(r"(?:rawcut|transcribe|asr|make_words|align_words|first_speech|prep_source|new_project|face_track|deliver)\.py$", re.I)
RAW = {"screen": "cut.mp4", "cam": "cam_cut.mp4"}
NOTE_COPY = re.compile(r"full-note\d")     # tools/note_drafts.py: corrections he has not asked for yet are never drawn
CUTS = 3                # finished slices made at once, beside the next reel
PUT_ASIDE = 3           # exit code of a drawing process that left scenes for later
FEW = {1: 4, 2: 3}       # browsers' worth of drawing beside so many pages of stills (browser_budget.SHARE beside more)
RECORDERS = {"obs64.exe", "obs32.exe", "obs"}


# ---------- what may be drawn ----------
def targets(home, names):
    if not names:
        return sorted(p.name for p in home.glob("full-*") if (p / ".writer.json").is_file() and not NOTE_COPY.match(p.name))
    found = []
    for name in names:
        name = name if name == "full" or name.startswith("full-") else "full-" + name
        path = home / name
        if (not re.fullmatch(r"full(?:-[A-Za-z0-9][A-Za-z0-9_-]*)?", name) or path.resolve() != path or not path.is_dir()
                or (name != "full") != (path / ".writer.json").is_file()):
            raise ValueError(f"no chapter copy {name} in {home}")
        found.append(name)
    return found


def checked(home, name):
    """(stamp of the state that passed, None) or (None, why not). Only a build whose newest preflight passed is drawn."""
    project, newest = home / name, None
    for path in (home / "checks").glob("preflight-*/preflight.json"):
        report = object_at(path)
        if Path(report.get("project", "")).name == name and not report.get("scenes") and report.get("started_at"):
            newest = max(newest or ("", {}), (report["started_at"], report), key=lambda r: r[0])
    if not newest:
        return None, "no preflight yet"
    when, report = newest
    layout = (report.get("checks", {}).get("layout") or {}).get("exit")
    # A join note is advice about the cut. Anything else is still going to change.
    if report.get("changed") or report.get("missing_cues") or not (report.get("exit") == 0 or report.get("exit") == 1 and layout == 0):
        return None, "its last preflight did not pass"
    from datetime import datetime
    limit, latest = datetime.fromisoformat(when).timestamp(), 0
    for folder in ("tools", "compositions", "assets", "cards"):
        for path in (project / folder).rglob("*"):
            if path.is_file() and "__pycache__" not in path.parts and not path.is_relative_to(project / "assets/clips"):
                latest = max(latest, path.stat().st_mtime)
    if latest > limit:
        return None, "changed since its preflight"
    return digest([when, latest, approved(home)]), None


def drawable(home, name):
    """(when it was ready, stamp, None) or (None, None, why not). A chapter copy is drawn once somebody said it is done."""
    if name == "full" or os.environ.get("CLAUDE_EDIT_WARM_DONE") == "0":
        stamp, why = checked(home, name)
        return 0, stamp, why
    at, why = chapter_done.state(home, name)
    return (at, digest([at, approved(home)]), None) if at else (None, None, why)


def handed_in(home, name):
    """(stamp, None) for a chapter that passed its preflight and waits for its review, or (None, why not). Its scenes are drawn
    only with CLAUDE_EDIT_WARM_EARLY=1 and while no done chapter waits: about a third of them
    stay as they are, and a changed one gets a new key."""
    if name == "full" or os.environ.get("CLAUDE_EDIT_WARM_DONE") == "0" or os.environ.get("CLAUDE_EDIT_WARM_EARLY") != "1":
        return None, "only done chapters are drawn"
    stamp, why = checked(home, name)
    return (digest(["handed in", stamp]), None) if stamp else (None, why)


def enough(home, pid):
    """There while a done chapter waits for the drawing process `pid`, which draws one that is not done."""
    return home / "slices/_warm" / f"enough-{pid}"


def approved(home):
    """True when raw/cut.mp4 is the cut Chase accepted, rendered in full."""
    done, edl = object_at(home / "raw/rendered.json"), object_at(home / "raw/edl.json")
    return bool(edl.get("reviewed") and done.get("reviewed") and not done.get("draft")
                and done.get("keeps") == edl.get("keeps") and (home / "raw/cut.mp4").is_file())


# ---------- giving way ----------
_written = {}


def recording(p):
    """OBS is often open all day. It is recording when it writes: more than half a megabyte a second since the last look."""
    now, size = time.monotonic(), p.io_counters().write_bytes
    before = _written.get(p.pid)
    if before and now - before[0] < .9:
        return before[2]
    _written[p.pid] = now, size, bool(before) and (size - before[1]) / (now - before[0]) > 500_000
    return _written[p.pid][2]


def busy(allow_obs=False):
    """Name of foreground work that takes no gpu_lock, or None."""
    import psutil
    for p in psutil.process_iter(["name"]):
        name = (p.info["name"] or "").lower()
        if name in RECORDERS and not allow_obs:
            if not hasattr(p, "io_counters"):       # macOS does not say what a program writes
                return "OBS, which is open"
            try:
                if recording(p):
                    return "an OBS recording"
            except (psutil.Error, OSError):
                pass
        if name.startswith("python"):
            try:
                for arg in p.cmdline()[1:5]:
                    if HEAVY.search(arg):
                        return Path(arg).name
            except (psutil.Error, OSError):
                pass
    return None


class Pace(browser_budget.Turn):
    """Gives way by how much the others really do. The stills of one or two pages leave most of the computer free: then drawing
    goes on at more than the least share. Measured 2026-12-24, two browsers taking stills beside 0, 2, 3 and 4 browsers' worth of
    drawing: one caller 2.34, 2.62, 2.44, 2.51 s, two callers 3.31, 3.75, 3.82, 3.92 s. A page check of a chapter took 14.3 s,
    15.8 beside 2 and 17.8 beside 4: page checks and more than two pages of stills therefore keep the least share."""

    def part(self):
        """Browsers' worth of drawing now, of self.browsers."""
        least = browser_budget.share()
        if self.why != "stills" or os.environ.get("CLAUDE_EDIT_WARM_SHARE"):
            return min(least, self.browsers)
        busy, waiting = browser_budget.stills()
        return min(max(least, FEW.get(busy + waiting, 0)), self.browsers)

    def next(self):
        self.now = self.part()
        if self.turn % self.browsers < self.browsers - self.now:
            self.close()
        else:
            self.open()
        self.turn += 1

    def tell(self):
        """The line of the base class, with the speed it really draws at."""
        say, self.say = self.say, None
        try:
            if say:
                least = f"{min(browser_budget.share(), self.browsers)}/{self.browsers} speed"
                self.say = lambda line: say(line.replace(least, f"{self.now}/{self.browsers} speed"))
            super().tell()
        finally:
            self.say = say


def stop(process):
    """End the drawing process and everything it started, now."""
    from beat_render import tied
    if os.name == "nt" and getattr(process, "tied", False):
        lib = ctypes.WinDLL("kernel32", use_last_error=True)
        lib.TerminateJobObject.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        lib.TerminateJobObject(tied.job(), 1)
    elif os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True)
    else:
        import signal
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    try:
        process.wait(timeout=60)
    except subprocess.TimeoutExpired:
        pass


def waiters():
    from beat_review import prefinal
    return prefinal.live_waiters()


def in_the_way(allow_obs):
    """What has to end before anything is drawn, or None."""
    if waiters():
        return "a waiting job"
    if why := busy(allow_obs):
        return why
    if gpu_lock.LOCK.exists():
        o = gpu_lock.owner()
        if o and not gpu_lock.alive(o.get("pid")):
            gpu_lock.release()
        elif o is None:
            gpu_lock.unsigned()         # its owner was ended before it had signed: nobody else would clear it for us
        return (o or {}).get("who") or "the GPU lock"
    return None


def take(who, allow_obs, grace=GRACE):
    """The lock, once the machine has sat free for `grace` seconds. False when something else is running."""
    since = time.monotonic()
    while time.monotonic() - since < grace:
        if in_the_way(allow_obs):
            return False
        time.sleep(POLL)
    try:
        gpu_lock.LOCK.mkdir(parents=True)
    except FileExistsError:
        return False
    (gpu_lock.LOCK / "owner.json").write_text(json.dumps(
        {"who": who, "pid": os.getpid(), "since": time.strftime("%H:%M:%S"), "yields": True}), encoding="utf8")
    return True


def give_back():
    o = gpu_lock.owner()
    if o and o.get("pid") == os.getpid() and o.get("yields"):
        gpu_lock.release()


def sweep(home):
    """What a stopped drawing left: its private folder (its links first, never what they point to) and half-written files."""
    for path in home.glob(".worker-warm-*"):
        long_build.unlink(path / "assets")
        long_build.unlink(path)
        shutil.rmtree(path, ignore_errors=True)
    for path in [*(home / "slices/_warm").glob("pause-*"), *(home / "slices/_warm").glob("enough-*"), *(home / "slices").glob("nv-*/_warm-*")]:
        for _ in range(10):         # a program that was just ended lets go of its file a moment later
            try:
                path.unlink(missing_ok=True)
                break
            except OSError:
                time.sleep(.1)


def draw(home, name, res, a):
    """One chapter at one size in its own process. Returns "done", "failed", "put aside" (a.better: a done chapter waits, so the
    process ends after the reel it is at) or what it gave way to."""
    from beat_render import tied
    cmd = [sys.executable, "-B", str(Path(__file__).resolve()), "--draw", str(home), name, res]
    sweep(home)
    process = tied.spawn(cmd, cwd=TOOLS.parent, env={**os.environ, gpu_lock.ENV: str(os.getpid()), "PYTHONIOENCODING": "utf-8"},
                         start_new_session=os.name != "nt")
    try:
        looked, asked, better = 0, time.monotonic(), getattr(a, "better", None)
        while process.poll() is None:
            time.sleep(POLL)
            why = "a waiting job" if waiters() else None
            if not why and time.monotonic() - looked > 1:
                why, looked = busy(a.obs_ok), time.monotonic()
            if why:
                t = time.monotonic()
                stop(process)
                sweep(home)
                give_back()
                print(f"warm: stopped for {why} in {time.monotonic() - t:.1f} s", flush=True)
                return why
            if better and time.monotonic() - asked > 15:
                if better():
                    enough(home, process.pid).touch()
                    better = None
                asked = time.monotonic()
        return {0: "done", PUT_ASIDE: "put aside"}.get(process.returncode, "failed")
    finally:
        if process.poll() is None:
            stop(process)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("run", type=Path)
    parser.add_argument("--warm", nargs="*", default=[], metavar="A", help="chapter copies (default: every one), or full")
    parser.add_argument("--res", default="", choices=("", "4k", "both"))
    parser.add_argument("--watch", action="store_true", help="wait for more chapters to be done")
    parser.add_argument("--idle", type=float, default=90, help="with --watch: leave after this many minutes with nothing to do")
    parser.add_argument("--obs-ok", action="store_true", help="draw while OBS records (it costs the recording frames)")
    a = parser.parse_args(argv)
    home = evidence.run_dir(a.run)
    if not v3(home / "raw"):
        raise ValueError("rendering ahead is for V3 projects")
    try:
        import psutil  # noqa: F401
    except ImportError:
        raise ValueError("rendering ahead needs psutil to see what else is running: python -m pip install psutil") from None
    if long_keys.off():
        raise ValueError("CLAUDE_EDIT_WIDE_KEYS=1: a chapter copy and the whole video have no key in common then")
    sizes = {"": [""], "4k": ["4k"], "both": ["", "4k"]}[a.res]
    done, told, last = {}, {}, time.monotonic()
    first, own = {}, float("-inf")          # when a chapter was done for the first time; when our last drawing ended
    drew, waited, summed = [0, 0.], 0., 0   # chapters and seconds of drawing; seconds of waiting for other work; chapters in the last sum

    def total(why):
        print(f"warm: {why}. {drew[0]} chapters drawn in {drew[1] / 60:.0f} min, {waited / 60:.0f} min of waiting for other work", flush=True)

    def ready(tell=False, early=True):
        """What could be drawn now, the first to draw first: done chapters, then the ones that wait for their review."""
        jobs = []
        for res in sizes:
            for name in targets(home, a.warm):
                at, state, why = drawable(home, name)
                if tell and why and told.get(name) != why:
                    print(f"warm: {name} waits ({why})", flush=True)
                if tell:
                    told[name] = why
                # A chapter that is said to be done again after a last repair keeps its place: only what the repair changed is left of it.
                at, rank = first.setdefault(name, at) if state else 0, 0
                if not state and early and not res:     # one that was done before is nearly finished: before the others
                    at, state, rank = 0 if name in first else 1, handed_in(home, name)[0], 1
                if state and done.get((name, res)) != state:
                    jobs.append((rank, sizes.index(res), at, name, res, state))
        return sorted(jobs)

    while True:
        jobs = ready(tell=True)
        for rank, _, _, name, res, state in jobs[:1]:
            last, said = time.monotonic(), (float("-inf"), None)
            a.better = (lambda: bool(ready(early=False))) if rank else None
            while not take(f"warm {home.name} {name} (yields)", a.obs_ok, AGAIN if last - own < 1 else GRACE):
                now, why = time.monotonic(), in_the_way(a.obs_ok)
                if why and now - said[0] > (300 if why == said[1] else 60):     # two jobs that take turns are not news each time
                    print(f"warm: {name} waits for {why}, {now - last:.0f} s so far, {len(jobs) - 1} more behind it", flush=True)
                    said = now, why
                time.sleep(2)
                if time.monotonic() - last > a.idle * 60:
                    waited += time.monotonic() - last
                    total("the machine stayed busy, leaving")
                    return 0
            began = time.monotonic()
            waited += max(0, began - last - GRACE)
            try:
                result = draw(home, name, res, a)
            finally:
                give_back()
            last = own = time.monotonic()
            drew = [drew[0] + (result == "done"), drew[1] + last - began]
            if result in ("done", "failed"):
                done[name, res] = state     # a failed chapter is tried again when it changes, not in a loop
        # Then look again: chapters may have changed, and 1080p comes before 4K.
        if not jobs:
            if drew[0] > summed:            # said here too: most watchers are ended from outside before they leave
                total("nothing left to draw now")
                summed = drew[0]
            if not a.watch:
                return 0
            if time.monotonic() - last > a.idle * 60:
                total("nothing to do, leaving")
                return 0
            time.sleep(5)


# ---------- the drawing process ----------
def artwork(home, project, store):
    """{assets/...: sha} of everything a scene could load, with what each file's bytes were read as."""
    book = store / (project.name + ".json")
    old, now = object_at(book), {}
    assets = project / "assets"
    for path in assets.rglob("*"):
        if path.is_relative_to(assets / "clips") or not path.is_file() or ".before-" in path.name:
            continue
        rel, rev = path.relative_to(project).as_posix(), media_revision(path)
        row = old.get(rel) or {}
        now[rel] = row if row.get("revision") == rev and row.get("sha256") else {"revision": rev, "sha256": sha(path)}
    store.mkdir(parents=True, exist_ok=True)
    write_json(book, now)
    return now


def still(project, art):
    """Is every file still what the scenes were drawn from? Windows counts another chapter's link to a shared file as a
    change of it (his camera track is one file in every copy). Same size and write time: its bytes decide."""
    for rel, row in art.items():
        path = project / rel
        if not path.is_file():
            return False
        rev = media_revision(path)
        if rev != row["revision"]:
            if list(rev[:2]) != list(row["revision"][:2]) or sha(path) != row["sha256"] or media_revision(path)[:2] != rev[:2]:
                return False
            row["revision"] = rev
    return True


def twin(w, folder):
    """The working copy `w` once more, for one reel: what was planned, not what a writer has saved since. The clips are the same files."""
    for path in w.iterdir():
        if path.is_file():
            shutil.copy2(path, folder / path.name)
    for name in ("tools", "cards"):
        shutil.copytree(w / name, folder / name)
    (folder / "compositions").mkdir()
    (folder / "assets").mkdir()
    long_build.link(w / "writer-clips", folder / "writer-clips")
    for path in (w / "assets").iterdir():
        if path.is_dir():
            long_build.link(path.resolve(), folder / "assets" / path.name)
        else:
            shutil.copy2(path, folder / "assets" / path.name)
    own_folders(w, folder)


def page_of(folder, scene):
    return (folder / "compositions" / (scene + ".html")).read_text("utf8")


def films(w):
    """{scene: the clips its page shows}, of the build in `w`."""
    writer = (w / ".writer.json").is_file()
    plan = object_at(w / "tools/selection.json") if writer else {"slices": read(w / "tools/slices.json"), "clips": read(w / "tools/clips.json", [])}
    pages = {s["id"]: (w / "compositions" / (s["id"] + ".html")).read_text("utf8") for s in plan["slices"]}
    return {sid: [c["file"] for c in plan["clips"] if f'"{c["file"]}"' in html] for sid, html in pages.items()}


def make_clips(project, w, files, raw, revisions, K):
    """The clips one reel shows, in `w`. One the writer's own checks have cut already is taken from the chapter copy: make_clips.py
    reads its bytes and its recipe again, and cuts it anew unless both are exactly what this build asks for. `revisions` are the ones
    the hashes in `raw` were read at: a cut that has changed since is refused, not cut under the name of the old one."""
    for rel in files:
        for path in (project / rel, (project / rel).with_suffix(".json")):
            dest = w / path.relative_to(project)
            if path.is_file() and not dest.exists():
                try:
                    shutil.copyfile(path, dest)
                except OSError:             # it is being made again right now
                    dest.unlink(missing_ok=True)
    made = subprocess.run([sys.executable, "-B", str(builder(w)), "--preview-files", *files], cwd=w, capture_output=True, text=True,
                          env={**os.environ, "CLIP_SCALE": str(K), "CLAUDE_EDIT_RAW_HASHES": json.dumps(raw),
                               "CLAUDE_EDIT_RAW_REVISIONS": json.dumps(revisions)})
    if made.returncode:
        raise ValueError("make_clips.py failed:\n" + (made.stdout + made.stderr)[-1200:])


def workspace(project, folder):
    """A private copy to build and draw in: small files copied, artwork folders linked, clips made here."""
    for path in project.iterdir():
        if path.is_file() and path.stat().st_size <= long_build.SMALL:
            shutil.copy2(path, folder / path.name)
    for name in ("tools", "cards"):
        if (project / name).is_dir():
            shutil.copytree(project / name, folder / name, ignore=shutil.ignore_patterns("__pycache__"))
    for name in ("compositions", "assets", "assets/clips", "writer-clips", "cards"):
        (folder / name).mkdir(exist_ok=True)
    for path in (project / "assets").iterdir():
        if path.is_dir() and path.name != "clips":
            long_build.link(path, folder / "assets" / path.name)
        elif path.is_file() and path.stat().st_size <= long_build.SMALL:
            shutil.copy2(path, folder / "assets" / path.name)
    own_folders(project, folder)


def own_folders(project, folder):
    """The folders a project added to its chapter are linked into a working copy of it: its tools read there, nothing is copied."""
    for path in project.iterdir():
        if path.is_dir() and not path.name.startswith(".") and path.name != "__pycache__" and not (folder / path.name).exists():
            long_build.link(path.resolve(), folder / path.name)


def encoder(path):
    """The encoder HyperFrames really used, as written in the file; empty when it cannot be read."""
    return subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream_tags=encoder", "-of",
                           "csv=p=0", str(path)], capture_output=True, text=True).stdout.strip()


def one(home, name, res):
    pause = home / "slices/_warm" / f"pause-{os.getpid()}"
    pause.parent.mkdir(parents=True, exist_ok=True)
    os.environ.pop("CLAUDE_EDIT_RENDER_PAUSE", None)
    if browser_budget.on():
        os.environ["CLAUDE_EDIT_RENDER_PAUSE"] = str(pause)     # read by render_fast.mjs, before every frame
    import render_slices as r
    from long_cache import SliceCache
    project, K, began = home / name, {"": 1, "4k": 2}[res], time.time()
    store = home / "slices" / f"nv-{res or '1080'}"
    store.mkdir(parents=True, exist_ok=True)
    cut_ok = approved(home)
    art = artwork(home, project, home / "slices/_warm")
    raw, revisions = {}, {}
    if cut_ok:
        for src, file in RAW.items():
            path = home / "raw" / file
            if path.is_file():
                rev = revisions[src] = media_revision(path)
                raw[src] = known_hash(path, rev) or sha(path)
                if media_revision(path) != rev:
                    raise ValueError(f"raw/{file} changed while it was read")
    # Full priority, like the real render: at a lower one Windows keeps the browser on the slow cores, and it stands still
    # as soon as those are busy. Giving way is standing still between two frames, not a crawl.
    unthrottle = qos_watch.start()
    turn = Pace(pause, int(r.WORKERS) if r.WORKERS.isdigit() else 6, lambda what: print(f"warm {name}: {what}", flush=True))
    with tempfile.TemporaryDirectory(prefix=".worker-warm-", dir=home, ignore_cleanup_errors=True) as tmp:
        w = Path(tmp)
        try:
            workspace(project, w)
            turn.wait()
            return _draw(r, SliceCache, home, project, w, store, K, res, cut_ok, art, raw, revisions, began, turn)
        finally:
            turn.stop()
            unthrottle()
            long_build.unlink(w / "assets")
            long_build.unlink(w)


def plan(home, project, w, hashes, raw, cut_ok):
    """Build the chapter in `w` and name each scene as the assembled video will. Returns (rows, {id: why it waits}, video.json).
    A key counts a clip by its recipe and the cut's bytes: no clip has to be made to know what there is to draw."""
    writer = project.name != "full"
    scope = ["--sections=" + ",".join(object_at(project / ".writer.json")["sections"])] if writer else []
    done = long_build.node(w, *scope)
    if done.returncode:
        raise ValueError("the chapter no longer builds:\n" + (done.stderr or done.stdout)[-1200:])
    if writer:
        plan = object_at(w / "tools/selection.json")
        rows, clips = plan["slices"], plan["clips"]
    else:
        rows, clips = read(w / "tools/slices.json"), read(w / "tools/clips.json", [])
    cfg, holds = object_at(w / "tools/video.json"), read(w / "tools/holds.json", [])
    if cfg.get("fps", 30) != 30:
        raise ValueError("this renderer is for 30 fps projects")
    fps = long_keys.fps_of(home)
    pages = {s["id"]: (w / "compositions" / (s["id"] + ".html")).read_text("utf8") for s in rows}
    own = {s["id"]: [c for c in clips if f'"{c["file"]}"' in pages[s["id"]]] for s in rows}
    scene = long_build.reel_scene(rows)
    shell = None
    if scene:
        built = {name: (w / name).read_bytes() for name in ("index.html", "tools/selection.json") if (w / name).is_file()}
        page = long_build.reel_page(w, scene)
        shell = long_keys.shell(page, home, project) if page else None
        for name, data in built.items():    # make_clips.py asks for the page of the whole chapter
            (w / name).write_bytes(data)
    # The reel build kept one scene's page. The keys read them all.
    for sid, html in pages.items():
        (w / "compositions" / (sid + ".html")).write_text(html, "utf8", newline="")
    narrow = long_keys.Narrow(home, hashes, raw, hashes.get(project.name + "/assets/face.mp4"), cfg.get("face", {}), shell,
                              project.name, where=w)
    start = lambda c: evidence.on_picture(evidence.raw_time(c["start"], holds), fps)
    left = {}
    for s in rows:
        ff = s.get("ff")
        if not cut_ok and (ff or own[s["id"]]):
            left[s["id"]] = "needs the approved cut"
            continue
        try:
            s["key"], page = narrow.key(s, clips, lambda c: evidence.footage_start(c, holds, fps) if c is ff else start(c))
        except long_keys.Unproven as why:
            left[s["id"]] = str(why)
            continue
        if page:
            s["pg"]["pkey"] = page
    return rows, left, cfg


def _draw(r, SliceCache, home, project, w, store, K, res, cut_ok, art, raw, revisions, began, turn):
    hashes = {project.name + "/" + rel: row["sha256"] for rel, row in art.items()}
    # Drawn once at 4K, as render_slices.py does: the 1080p slices are cut from that, and the final finds it.
    D = 2 if r.DRAW_4K else K
    rows, left, cfg = plan(home, project, w, hashes, raw, cut_ok)
    holds = read(w / "tools/holds.json", [])
    cache = SliceCache(store, K, 30, r.frames)
    cache.reels.mkdir(exist_ok=True)
    drawn = cache if D == K else SliceCache(home / "slices/nv-4k", D, 30, r.frames)
    drawn.reels.mkdir(parents=True, exist_ok=True)
    cache.page_index()
    index = drawn.page_index()
    reel, ready = [], []
    for s in rows:
        if s["id"] in left:
            continue
        ff, pg = s.get("ff"), s.get("pg")
        s["mp4"] = store / (s["key"] + ".mp4")
        if cut_ok and cache.hit(s["mp4"], s["frames"]):
            continue
        if ff:
            ready.append((s, r.footage_base(home, ff, holds), ff["win"], ff["place"]))
            continue
        kept, at = cache.cached_page(pg["pkey"], s["frames"]), K
        if not kept and D != K:
            kept, at = drawn.cached_page(pg["pkey"], s["frames"]), D
        if not kept:
            reel.append(s)
        elif cut_ok:
            ready.append((s, r.page_base(kept[0], kept[1], at), pg["win"], pg["place"]))
    print(f"warm {project.name} {res or '1080p'}: {len(rows)} scenes, {len(reel)} to draw, {len(ready)} to cut, {len(left)} left for the real render"
          + ("" if cut_ok else " (cut not approved: browser pictures only)"), flush=True)
    failed = []

    done = lambda: bool(drawable(home, project.name)[1])
    early = not done()                      # its scenes may still change
    aside = enough(home, os.getpid())
    stopped = None

    def why_not():
        """Why nothing more of this chapter is begun, or None. Looked at between two reels."""
        if done():
            return None
        if not early:
            return "it changed, the rest waits until it is done again"
        if aside.exists():
            return "a done chapter comes first, the rest waits"
        return None if handed_in(home, project.name)[0] else "it changed, the rest waits until it has passed its preflight again"

    def cut(s, base, win, place):
        """One finished slice. They are made beside the next reel; one at a time while somebody waits for stills."""
        with (single if getattr(turn, "why", None) else contextlib.nullcontext()):
            turn.wait()
            tmp = store / f"_warm-{s['key']}.mp4"
            ok, got, how, rc = r.make_slice(home, project, s, base, win, place, K, cfg, tmp, store / f"_warm-{s['id']}.log")
        # Footage is read from the cut itself, which nobody else looks at again here.
        same = not s.get("ff") or all(media_revision(home / "raw" / RAW[src])[:2] == rev[:2] for src, rev in revisions.items())
        if ok and same and still(project, art):
            cache.publish(tmp, s["mp4"], got)
            (store / f"_warm-{s['id']}.log").unlink(missing_ok=True)
        else:
            failed.append(s["id"])

    cutter, single, cuts = ThreadPoolExecutor(CUTS), threading.Lock(), []
    if not early:                           # what may still change gets the browser's part only
        cuts += [cutter.submit(cut, *job) for job in ready]
    chunks, chunk = [], []
    for s in reel:
        if chunk and sum(x["frames"] for x in chunk) + s["frames"] > (EARLY_FRAMES if early else REEL_FRAMES):
            chunks.append(chunk)
            chunk = []
        chunk.append(s)
    chunks += [chunk] if chunk else []
    shown = films(w) if cut_ok and chunks else {}
    size = "4k" if D == 2 else ""

    def prepare(i):
        """Reel i up to its first frame, in a working copy of its own: its clips, its page, HyperFrames started and waiting."""
        ids = [s["id"] for s in chunks[i]]
        files = sorted({file for sid in ids for file in shown.get(sid, ())})
        if files:
            make_clips(project, w, files, raw, revisions, D)
        folder, waiting = Path(tempfile.mkdtemp(prefix=".worker-warm-", dir=home)), None
        used.append(folder)
        try:
            twin(w, folder)
        except OSError:
            drop(folder)
            raise
        if getattr(r, "FAST", False) and r.HF_BIN.is_file():
            waiting = r.Waiting(folder, ids, D, drawn.store / f"_warm-{uuid.uuid4().hex}.mp4", drawn.store / f"_warm-reel-{i % 2}.log")
        return folder, waiting

    def drop(folder):
        long_build.unlink(folder / "assets")
        long_build.unlink(folder)
        shutil.rmtree(folder, ignore_errors=True)

    def put_away(made):
        """End a reel that is not needed any more and take its working copy away."""
        try:
            folder, waiting = made.result()
        except (ValueError, OSError):
            return
        if waiting:
            waiting.stop()
        drop(folder)

    def one_reel(i, chunk, folder, ahead):
        t, want, gave = time.time(), sum(s["frames"] for s in chunk), turn.given()
        out, log = drawn.store / f"_warm-{uuid.uuid4().hex}.mp4", drawn.store / "_warm-reel.log"
        rc = -1
        if ahead:
            rc = ahead.draw()
            if not rc:
                out = ahead.out
            else:
                print(f"warm reel {i + 1}: the one made ready stopped (rc {rc}, {ahead.log.name}); drawing it again", flush=True)
                ahead.stop()
        if rc:
            rc = r.draw_reel(folder, [s["id"] for s in chunk], out, size, log)
        got = r.frames(out, D, 30)
        if rc or got not in (want, want + 1) or not still(project, art):
            failed.extend(s["id"] for s in chunk)
            print(f"warm reel {i + 1}: FAILED rc={rc}, {got}/{want} frames, or its artwork changed", flush=True)
            return
        # Its page was built after the plan. The project's tools may read files that nobody watches here (../facts.json, a folder of
        # the chapter's own): a picture is kept only under the name of the page it shows.
        other = [s["id"] for s in chunk if page_of(folder, s["id"]) != page_of(w, s["id"])]
        if other:
            failed.extend(s["id"] for s in chunk)
            print(f"warm reel {i + 1}: not kept, something its tools read changed since the plan: scene {', '.join(other)}", flush=True)
            out.unlink(missing_ok=True)
            return
        kept = drawn.reels / (hashlib.sha1(",".join(s["pg"]["pkey"] for s in chunk).encode()).hexdigest()[:16] + ".mp4")
        table, at = {}, 0
        for s in chunk:
            table[s["pg"]["pkey"]] = [kept.name, at, s["frames"]]
            at += s["frames"]
        kept.with_suffix(".warm").write_text(project.name, "utf8")
        drawn.publish(out, kept, got, pages=table)
        index.update(table)
        drawn.save_index()
        # On a loaded machine HyperFrames' test of the graphics card can fail, and it then encodes in software without a word.
        soft = "" if "nvenc" in encoder(kept) else ", ENCODED IN SOFTWARE (HyperFrames did not get the graphics card's encoder)"
        gave = turn.given() - gave
        print(f"warm reel {i + 1}: {len(chunk)} scenes, {got} frames, {time.time() - t:.0f} s"
              + (f", {gave:.0f} s of it giving way" if gave >= 1 else "") + soft, flush=True)
        if cut_ok and not early:
            cuts.extend(cutter.submit(cut, s, r.page_base(kept, table[s["pg"]["pkey"]][1], D), s["pg"]["win"], s["pg"]["place"]) for s in chunk)

    pool, made, used = ThreadPoolExecutor(1), {}, []
    try:
        for i, chunk in enumerate(chunks):
            turn.wait()
            if stopped := why_not():
                break
            if i not in made:
                made[i] = pool.submit(prepare, i)
            folder, ahead = made.pop(i).result()
            if i + 1 < len(chunks):
                made[i + 1] = pool.submit(prepare, i + 1)       # while this one draws
            one_reel(i, chunk, folder, ahead)
            pool.submit(drop, folder)
    finally:
        for left_over in made.values():
            pool.submit(put_away, left_over)
        cutter.shutdown()
        pool.shutdown()
        until = time.monotonic() + 3        # Windows keeps a folder until the last program that stood in it has ended
        while (used := [folder for folder in used if folder.exists()]) and time.monotonic() < until:
            time.sleep(.1)
            for folder in used:
                drop(folder)
    for job in cuts:
        job.result()                        # an error in one is an error here
    if stopped:
        print(f"warm {project.name} {res or '1080p'}: {stopped}", flush=True)
    print(f"warm {project.name} {res or '1080p'}: done in {time.time() - began:.0f} s" + (f", {slow}" if (slow := turn.summary()) else "")
          + (f", failed: {', '.join(failed)}" if failed else ""), flush=True)
    return 1 if failed else PUT_ASIDE if stopped and aside.exists() else 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["--draw"]:
        try:
            sys.exit(one(evidence.run_dir(sys.argv[2]), sys.argv[3], sys.argv[4]))
        except (ValueError, OSError, KeyError, subprocess.SubprocessError) as exc:
            sys.exit(f"warm: {exc}")
    sys.exit(main())
