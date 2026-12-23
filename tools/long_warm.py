"""Render finished chapters ahead, in the background, into the slice cache the real render reads.

  python templates/charcoal/build_kit/render_slices.py work/<id> --warm [A B ... | full] [--res 4k|both] [--watch]

While other chapters are still being written, a chapter copy (full-A) that is built and has passed its preflight is
already final work. This draws its designed scenes and puts them in slices/nv-<res>/, under the keys the assembled
video will ask for (long_keys.py: a scene has one key wherever it is built). It never joins, never writes into
full/ or a chapter copy, and changes nothing the real render does except how much is left to do.

What it draws depends on the cut. Before Chase approves it: only designed scenes that show none of his footage, and
only their browser picture (the face window is laid on later by ffmpeg). After: footage, clips and finished slices too.
A scene whose window moves, or whose files cannot all be named, waits for the real render.

It gives way. It holds tools/gpu_lock.py as a holder that yields, watches for work that takes no lock (a cut render,
a transcription, a face track, an OBS recording), and then stops its own browser and encoder at once. A finished reel is kept, so
at most one short reel is lost. --watch waits for more chapters and leaves after --idle minutes with nothing to do.
"""
import argparse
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
import time
import uuid

TOOLS = Path(__file__).resolve().parent
KIT = TOOLS.parent / "templates/charcoal/build_kit"
sys.path[:0] = [str(TOOLS), str(KIT)]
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
REEL_FRAMES = 1800      # one minute of video: what a stop can cost
# Python tools that need the card or the processor and take no lock.
HEAVY = re.compile(r"(?:rawcut|transcribe|asr|make_words|align_words|first_speech|prep_source|new_project|face_track|deliver)\.py$", re.I)
RAW = {"screen": "cut.mp4", "cam": "cam_cut.mp4"}
RECORDERS = {"obs64.exe", "obs32.exe", "obs"}


# ---------- what may be drawn ----------
def targets(home, names):
    if not names:
        return sorted(p.name for p in home.glob("full-*") if (p / ".writer.json").is_file())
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


def take(who, allow_obs):
    """The lock, once the machine has sat free for GRACE seconds. False when something else is running."""
    since = time.monotonic()
    while time.monotonic() - since < GRACE:
        if waiters() or busy(allow_obs):
            return False
        if gpu_lock.LOCK.exists():
            o = gpu_lock.owner()
            if o and not gpu_lock.alive(o.get("pid")):
                gpu_lock.release()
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
        shutil.rmtree(path, ignore_errors=True)
    for path in (home / "slices").glob("nv-*/_warm-*"):
        for _ in range(10):         # a program that was just ended lets go of its file a moment later
            try:
                path.unlink(missing_ok=True)
                break
            except OSError:
                time.sleep(.1)


def draw(home, name, res, a):
    """One chapter at one size in its own process. Returns "done", "failed" or what it gave way to."""
    from beat_render import tied
    cmd = [sys.executable, "-B", str(Path(__file__).resolve()), "--draw", str(home), name, res]
    sweep(home)
    process = tied.spawn(cmd, cwd=TOOLS.parent, env={**os.environ, gpu_lock.ENV: str(os.getpid()), "PYTHONIOENCODING": "utf-8"},
                         start_new_session=os.name != "nt")
    try:
        looked = 0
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
        return "failed" if process.returncode else "done"
    finally:
        if process.poll() is None:
            stop(process)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("run", type=Path)
    parser.add_argument("--warm", nargs="*", default=[], metavar="A", help="chapter copies (default: every one), or full")
    parser.add_argument("--res", default="", choices=("", "4k", "both"))
    parser.add_argument("--watch", action="store_true", help="wait for more chapters to pass their preflight")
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
    while True:
        jobs = []
        for res in sizes:
            for name in targets(home, a.warm):
                state, why = checked(home, name)
                if why and told.get(name) != why:
                    print(f"warm: {name} waits ({why})", flush=True)
                told[name] = why
                if state and done.get((name, res)) != state:
                    jobs.append((name, res, state))
        for name, res, state in jobs:
            last = time.monotonic()
            while not take(f"warm {home.name} {name} (yields)", a.obs_ok):
                time.sleep(2)
                if time.monotonic() - last > a.idle * 60:
                    print("warm: the machine stayed busy, leaving", flush=True)
                    return 0
            try:
                result = draw(home, name, res, a)
            finally:
                give_back()
            last = time.monotonic()
            if result in ("done", "failed"):
                done[name, res] = state     # a failed chapter is tried again when it changes, not in a loop
            break                           # look again: chapters may have changed, and 1080p comes before 4K
        if not jobs:
            if not a.watch:
                return 0
            if time.monotonic() - last > a.idle * 60:
                print("warm: nothing to do, leaving", flush=True)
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


def encoder(path):
    """The encoder HyperFrames really used, as written in the file; empty when it cannot be read."""
    return subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream_tags=encoder", "-of",
                           "csv=p=0", str(path)], capture_output=True, text=True).stdout.strip()


def one(home, name, res):
    import render_slices as r
    from long_cache import SliceCache
    project, K, began = home / name, {"": 1, "4k": 2}[res], time.time()
    store = home / "slices" / f"nv-{res or '1080'}"
    store.mkdir(parents=True, exist_ok=True)
    cut_ok = approved(home)
    art = artwork(home, project, home / "slices/_warm")
    raw = {}
    if cut_ok:
        for src, file in RAW.items():
            path = home / "raw" / file
            if path.is_file():
                raw[src] = known_hash(path, media_revision(path)) or sha(path)
    # Full priority, like the real render: at a lower one Windows keeps the browser on the slow cores, and it stands still
    # as soon as those are busy. Giving way is a stop, not a crawl.
    unthrottle = qos_watch.start()
    with tempfile.TemporaryDirectory(prefix=".worker-warm-", dir=home, ignore_cleanup_errors=True) as tmp:
        w = Path(tmp)
        try:
            workspace(project, w)
            return _draw(r, SliceCache, home, project, w, store, K, res, cut_ok, art, raw, began)
        finally:
            unthrottle()
            long_build.unlink(w / "assets")


def plan(home, project, w, hashes, raw, cut_ok, K=0):
    """Build the chapter in `w` and name each scene as the assembled video will. Returns (rows, {id: why it waits}, video.json).
    K: also make the clips its designed scenes show, at that size."""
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
    need = sorted({c["file"] for s in rows if not s.get("ff") for c in own[s["id"]]})
    if cut_ok and K and need:
        revisions = {src: media_revision(home / "raw" / file) for src, file in RAW.items() if src in raw}
        made = subprocess.run([sys.executable, "-B", str(builder(w)), "--preview-files", *need], cwd=w, capture_output=True, text=True,
                              env={**os.environ, "CLIP_SCALE": str(K), "CLAUDE_EDIT_RAW_HASHES": json.dumps(raw),
                                   "CLAUDE_EDIT_RAW_REVISIONS": json.dumps(revisions)})
        if made.returncode:
            raise ValueError("make_clips.py failed:\n" + (made.stdout + made.stderr)[-1200:])
    scene = long_build.reel_scene(rows)
    shell = None
    if scene:
        page = long_build.reel_page(w, scene)
        shell = long_keys.shell(page, home, project) if page else None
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


def _draw(r, SliceCache, home, project, w, store, K, res, cut_ok, art, raw, began):
    hashes = {project.name + "/" + rel: row["sha256"] for rel, row in art.items()}
    # Drawn once at 4K, as render_slices.py does: the 1080p slices are cut from that, and the final finds it.
    D = 2 if r.DRAW_4K else K
    rows, left, cfg = plan(home, project, w, hashes, raw, cut_ok, D)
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

    def cut(jobs):
        for s, base, win, place in jobs:
            tmp = store / f"_warm-{s['key']}.mp4"
            ok, got, how, rc = r.make_slice(home, project, s, base, win, place, K, cfg, tmp, store / f"_warm-{s['id']}.log")
            if ok and still(project, art):
                cache.publish(tmp, s["mp4"], got)
                (store / f"_warm-{s['id']}.log").unlink(missing_ok=True)
            else:
                failed.append(s["id"])

    cut(ready)
    chunks, chunk = [], []
    for s in reel:
        if chunk and sum(x["frames"] for x in chunk) + s["frames"] > REEL_FRAMES:
            chunks.append(chunk)
            chunk = []
        chunk.append(s)
    for i, chunk in enumerate([*chunks, chunk] if chunk else chunks):
        t, want = time.time(), sum(s["frames"] for s in chunk)
        out, log = drawn.store / f"_warm-{uuid.uuid4().hex}.mp4", drawn.store / "_warm-reel.log"
        rc = r.draw_reel(w, [s["id"] for s in chunk], out, "4k" if D == 2 else "", log)
        got = r.frames(out, D, 30)
        if rc or got not in (want, want + 1) or not still(project, art):
            failed += [s["id"] for s in chunk]
            print(f"warm reel {i + 1}: FAILED rc={rc}, {got}/{want} frames, or its artwork changed", flush=True)
            continue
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
        print(f"warm reel {i + 1}: {len(chunk)} scenes, {got} frames, {time.time() - t:.0f} s{soft}", flush=True)
        if cut_ok:
            cut([(s, r.page_base(kept, table[s["pg"]["pkey"]][1], D), s["pg"]["win"], s["pg"]["place"]) for s in chunk])
    print(f"warm {project.name} {res or '1080p'}: done in {time.time() - began:.0f} s" + (f", failed: {', '.join(failed)}" if failed else ""), flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["--draw"]:
        try:
            sys.exit(one(evidence.run_dir(sys.argv[2]), sys.argv[3], sys.argv[4]))
        except (ValueError, OSError, KeyError, subprocess.SubprocessError) as exc:
            sys.exit(f"warm: {exc}")
    sys.exit(main())
