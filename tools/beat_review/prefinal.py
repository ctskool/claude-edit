"""A short's final, built and checked while Chase still reviews, so his Approve click (or "the sound is good") delivers it in seconds.

  python tools/beat_review/prefinal.py start <project>      a candidate for the picture he is watching, if one is due (the player does this by itself)
  python tools/beat_review/prefinal.py status <project>
  python tools/beat_review/prefinal.py discard <project>    stop the builder and remove every candidate of this project
  python tools/beat_review/prefinal.py build <project> --picture <sha256>    the builder itself; `start` runs it in its own process

ON by default only on Windows, where it was built and measured (ENABLED below); on macOS and Linux it is OFF unless CLAUDE_EDIT_PREFINAL=1
is in the environment of the player and of autofinal.py, and it has never run there. =0 forces it off everywhere.
Off, nothing here runs: autofinal.py and the player only ask enabled().

What a candidate is. Today's final, step for step, with no approval record yet: `final.py build --candidate` (freeze, render, stitch, its checks), then
`deliver.py --candidate` into work/<id>/prefinal/<sha16>-<sound8>/ (accept and its full decode, check-sheet, check-mix, the mix, finish.py, gates,
check-media, the output check on that file, the phone copy), then `sound_mix.py check-media` as autofinal.py runs it. Only a kit short at 1080p30, and only
when the picture could be approved and its sound could start the final: no open note, no round under way, nothing blocking, sound.json of this picture
and no sound note open (autofinal.sound_ready). Its name binds it: the review picture's sha, and the sound sheet, cue bytes and waiver lists it was built with.

At his click autofinal.run calls promote(). It delivers the candidate only if every one of these holds, and otherwise returns None and today's build runs:
the candidate finished and is this picture's; final.approval_of passes (the one check the candidate could not run); active.json names this picture; the
project is still this composition and not stale; the bundle is intact and is this composition, sound and waivers; the stitched picture validates; every
staged file has the bytes it had when its checks passed. Then the files are copied to out/ under the names today's delivery uses, their hashes checked
again, the manifest gets the approval and where it was checked, and check-media runs on the delivered file. A failure there removes what was copied.

The GPU. Every step holds tools/gpu_lock.py with "yields" in owner.json. It takes the lock only after it has sat free for GRACE seconds with nobody
waiting, and while it holds it, anyone who waits (gpu_lock.take, or run.py --no-queue through gpu_lock.nudge) makes it kill its own step at once and
let go; the step runs again later, reusing what it published. So a review render waits about a second for a candidate, never minutes.
A new picture, a note, a round, or a new sound sheet makes the candidate stale: the next start (or the builder's own check every RECHECK s) stops it
and removes it. A failed candidate is kept for its log, and his click falls back.
"""
import argparse, json, os, re, shutil, subprocess, sys, tempfile, time, uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from paths import project_root
ROOT = project_root()
TOOLS = ROOT / "tools"  # commands and their cwd; ROOT names out/, and tests move it
sys.path[:0] = [str(HERE), str(ROOT / "tools" / "beat_render"), str(ROOT / "tools")]
import gpu_lock
import review
import autofinal
import look_player
import sound_mix
import listening
import store
from common import sha

ENABLED = sys.platform == "win32"  # [Chase, 2026-11-29: "Yes, turn both on"]; measured on Windows only. CLAUDE_EDIT_PREFINAL=0 is the old path
ENV = "CLAUDE_EDIT_PREFINAL"
SPEC = "1080p30"
WAIVER_FILES = ("fixture.json", "waivers.json")  # final.WAIVER_FILES; final.py is not imported here, the player loads this module
GRACE = 7.0      # the lock sits free this long before a candidate takes it: gpu_lock.take looks every 5 s, so any waiter gets it first
POLL = 0.5
RECHECK = 10.0   # how often a builder asks whether its candidate is still wanted
FOLDER = "prefinal"
STATE = "candidate.json"
DONE = ("ready", "failed")
STEPS = ("build", "deliver", "check-media")


def enabled():
    v = os.environ.get(ENV)
    if v in ("0", "1"):
        return v == "1"
    return ENABLED


def now():
    return review.now()


# ---- what a candidate is for


def home_rows(home):
    return {name: sound_mix.file_hash(Path(home) / name) for name in WAIVER_FILES if (Path(home) / name).is_file()}


def final_base(project):
    """The name today's delivery uses (autofinal.run, 1080p30)."""
    project = Path(project).resolve()
    return f"{review.home_of(project).name}_{project.name}_final"


def key_of(ident):
    return f"{ident['picture_sha256'][:16]}-{sha([ident['sound'], ident['home_files'], ident.get('mix')])[:8]}"


def eligible(project):
    """(identity, None) when a candidate should exist for what he is watching now, else (None, why). Reads only."""
    project = Path(project).resolve()
    if look_player.marker(project):
        return None, "a hand-built look: its final re-renders in the project folder itself, so it is not built early"
    try:
        spec = autofinal.spec_of(project)
    except ValueError as e:
        return None, str(e)
    if spec != SPEC:
        return None, f"only a {SPEC} final is built early ({spec} names his click as authorized_by)"
    pic = review.picture(project)
    if pic is None:
        return None, "no review picture yet"
    m = review.composition(project)
    if m is None or m["composition_rev"] != pic["composition_rev"]:
        return None, "the project has moved on from the picture: a round is under way"
    root = review.root_of(project)
    if (review.rounds_dir(root) / "frozen.json").is_file():
        return None, "a note round is frozen"
    if review.open_notes(project, root, pic):
        return None, "notes are open on this picture"
    if review.blocking(project, root, pic):
        return None, "findings block approval"
    held = autofinal.sound_ready(project)
    if held:
        return None, held
    final = autofinal.status(project, pic["file_sha256"])
    if final and final.get("stage") in ("waiting", "building", "delivering", "done"):
        return None, f"the final itself is {final['stage']}"
    try:
        sound = sound_mix.sound_identity(project)
        mix = listening.mix_id(project, pic["file_sha256"], sound)
    except (OSError, ValueError, TypeError, KeyError) as e:
        return None, str(e)
    return {"picture_sha256": pic["file_sha256"], "composition_rev": pic["composition_rev"], "lock_revision": pic["lock_revision"], "spec": SPEC,
            "sound": sound, "mix": mix, "home_files": home_rows(review.home_of(project))}, None


# ---- candidates on disk


def _local(path):
    """No saved builder path may redirect a promotion or cleanup to another checkout."""
    path = Path(path).absolute()
    if path.resolve() != path or path.is_symlink():
        raise ValueError(f"redirected candidate path: {path}")
    return path


def folder_of(project):
    return _local(review.home_of(project) / FOLDER)


def candidates(project):
    root = folder_of(project)
    if not root.is_dir():
        return []
    return sorted(p for p in root.iterdir() if re.fullmatch("[0-9a-f]{16}-[0-9a-f]{8}", p.name)
                  and p.is_dir() and p.resolve() == p and (p / STATE).resolve() == p / STATE)


def candidate_paths(folder, state):
    """Reconstruct the only project, base and bundle owned by this candidate."""
    import final
    folder = _local(folder)
    home = folder.parents[1]
    identity = state["identity"]
    if (folder.parent.name != FOLDER or not re.fullmatch("[0-9a-f]{16}-[0-9a-f]{8}", folder.name)
            or folder.name != key_of(identity)):
        raise ValueError("unrecognized candidate folder")
    if not state.get("bundle") and not state.get("stitched"):
        return None
    base = state["final_base"]
    match = re.fullmatch(re.escape(home.name) + r"_([a-zA-Z0-9_-]+)_final", base)
    if not match or state["candidate_base"] != f"{base}-candidate-{folder.name}":
        raise ValueError("candidate filenames do not belong to this project")
    project = _local(home / "v2" / match.group(1))
    bundle = final.local_bundle(project, state["stitched"], candidate=True)
    if (Path(state["bundle"]).absolute() != bundle
            or not bundle.name.startswith(f"{home.name}-final-{identity['composition_rev'][:16]}")):
        raise ValueError("candidate's frozen bundle is outside this project")
    return bundle


def state_of(folder):
    return store.read_json(_local(Path(folder) / STATE))


def running(s):
    return bool(s and s.get("stage") not in DONE + ("stopped",) and s.get("pid") and store.alive(s["pid"]))


def is_builder(pid, folder):
    """A copied receipt or a reused PID must never stop a different project's process."""
    if store.read_json(Path(folder) / "builder.lock", {}).get("pid") != pid:
        return False
    try:
        if os.name == "nt":
            r = subprocess.run(["powershell", "-NoProfile", "-Command", f"(Get-CimInstance Win32_Process -Filter 'ProcessId={int(pid)}').CommandLine"],
                               capture_output=True, text=True, timeout=30)
            line = r.stdout or ""
        else:
            line = Path(f"/proc/{int(pid)}/cmdline").read_bytes().replace(b"\0", b" ").decode()
        return (str(Path(__file__).resolve()) in line and " build " in f" {line} "
                and str(Path(folder).parents[1] / "v2") + os.sep in line)
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


def kill_tree(pid):
    """The process and everything it started. On macOS and Linux that is its process group, which is its own because every process this module
    starts is started in a new session (SESSION below); without that, the group would be the caller's own (untested there)."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
    else:
        try:
            if os.getpgid(pid) == pid:
                os.killpg(pid, 9)
        except OSError:
            pass


# A child of its own process group on macOS and Linux, so kill_tree's killpg never reaches this process or the player. Windows: the flags below.


def stop(folder, why):
    """Stops the builder of a candidate, if it runs. Its files stay."""
    s = state_of(folder)
    if running(s) and s["pid"] != os.getpid() and is_builder(s["pid"], folder):
        kill_tree(s["pid"])
        release_if(s["pid"])
        store.write_json(Path(folder) / STATE, {**s, "stage": "stopped", "why": why, "stopped": now()})


def discard(folder, why):
    """Discard only this candidate. Keep shared check reports, including those cited by real deliveries."""
    folder = Path(folder)
    try:
        s = state_of(folder) or {}
        bundle = candidate_paths(folder, s)
        if bundle:
            _local(bundle / "v2/editorial/renders")
    except (KeyError, OSError, TypeError, ValueError) as exc:
        print(now(), f"prefinal: preserving unverified candidate {folder.name}: {exc}", flush=True)
        return
    stop(folder, why)
    if running(state_of(folder)):
        return
    if bundle:
        _remove_intermediates(bundle, s["candidate_base"])
    shutil.rmtree(folder, ignore_errors=True)
    print(now(), f"prefinal: removed {folder.name}: {why}", flush=True)


def _remove_intermediates(bundle, cbase):
    renders = _local(Path(bundle) / "v2/editorial/renders")
    for ext in (".mix.wav", ".mux.mov", ".proxy-1080.mp4", ".render.json"):
        _local(renders / (cbase + ext)).unlink(missing_ok=True)


def kick(project):
    """Keeps one candidate for the picture he is watching. Starts its builder when it is due, stops one that is not, and removes stale ones."""
    if not enabled():
        return {"state": "off"}
    project = Path(project).resolve()
    ident, why = eligible(project)
    pic = review.picture(project)
    current = key_of(ident) if ident else None
    for folder in candidates(project):
        s = state_of(folder) or {}
        if folder.name == current or s.get("promoted"):
            continue
        if pic and folder.name.startswith(pic["file_sha256"][:16]) and ident is None:
            if not str(why).startswith("the final itself"):
                stop(folder, why)  # he may drop the note: keep what is built, and the binding decides at his click
            continue
        discard(folder, "superseded: another picture, sound sheet or waiver list")
    if ident is None:
        return {"state": "none", "why": why}
    folder = _local(folder_of(project) / current)
    s = state_of(folder)
    if s and (s.get("stage") in DONE or running(s)):
        return s
    folder.mkdir(parents=True, exist_ok=True)
    log = open(folder / "candidate.log", "a", encoding="utf8")
    p = subprocess.Popen([sys.executable, "-B", str(Path(__file__).resolve()), "build", str(project), "--picture", ident["picture_sha256"]], cwd=TOOLS.parent,
                         stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env={**os.environ, ENV: "1", "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"},
                         start_new_session=os.name != "nt", creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0))
    log.close()
    s = {"stage": "waiting", "pid": p.pid, "identity": ident, "started": now()}
    store.write_json(folder / STATE, s)
    return s


def status(project):
    return {f.name: state_of(f) for f in candidates(project)}


# ---- the GPU, given up to anyone who waits


def live_waiters():
    try:
        files = list(gpu_lock.WAITERS.glob("*.json"))
    except OSError:
        return []
    pids = []
    for f in files:
        try:
            pid = int(f.stem)
        except ValueError:
            continue
        if pid == os.getpid():
            continue
        if gpu_lock.alive(pid):
            pids.append(pid)
        else:
            f.unlink(missing_ok=True)
    return pids


def take_yielding(who, wanted):
    """Takes gpu_lock as a holder that yields. Waits for the lock to sit free for GRACE seconds with no waiter. False when the candidate stops being wanted."""
    free_since, checked = None, time.monotonic()
    while True:
        t = time.monotonic()
        if t - checked > RECHECK:
            checked = t
            if not wanted():
                return False
        if gpu_lock.LOCK.exists():
            o = gpu_lock.owner()
            if o and not gpu_lock.alive(o.get("pid")):
                gpu_lock.release()  # as gpu_lock.take does: a dead holder never blocks the queue
            free_since = None
            time.sleep(1.0)
            continue
        if live_waiters():
            free_since = None
            time.sleep(POLL)
            continue
        if free_since is None:
            free_since = t
        if t - free_since < GRACE:
            time.sleep(POLL)
            continue
        try:
            gpu_lock.LOCK.mkdir(parents=True)
        except FileExistsError:
            free_since = None
            continue
        (gpu_lock.LOCK / "owner.json").write_text(json.dumps({"who": who, "pid": os.getpid(), "since": time.strftime("%H:%M:%S"), "yields": True}), encoding="utf8")
        if live_waiters():  # someone came while we took it
            release_if(os.getpid())
            free_since = None
            continue
        return True


def release_if(pid):
    o = gpu_lock.owner()
    if o and o.get("pid") == pid and o.get("yields"):
        gpu_lock.release()


def run_step(cmd, log, wanted):
    """Runs one step as its own process tree under the lock. Returns ("done", stdout), ("failed", stdout), ("yielded", "") or ("stale", "")."""
    out = log.with_suffix(f".{uuid.uuid4().hex[:8]}.out")
    with open(out, "w", encoding="utf8") as f:
        p = subprocess.Popen([str(c) for c in cmd], cwd=TOOLS.parent, stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                             env={**os.environ, gpu_lock.ENV: str(os.getpid()), "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"},
                             start_new_session=os.name != "nt", creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0))
        checked = time.monotonic()
        verdict, verdict_note = None, ""
        while p.poll() is None:
            time.sleep(POLL)
            if live_waiters():
                verdict = "yielded"
            elif time.monotonic() - checked > RECHECK:
                checked = time.monotonic()
                if not wanted():
                    verdict = "stale"
            if verdict:
                decided = time.monotonic()
                if verdict == "yielded":
                    release_if(os.getpid())  # first: taskkill of a Chrome tree took up to ~20 s (measured 2026-11-29), and the waiter needs only the lock
                kill_tree(p.pid)
                try:
                    p.wait(timeout=60)
                except subprocess.TimeoutExpired:
                    pass
                verdict_note = f" (lock let go at once, step tree killed in {time.monotonic() - decided:.1f} s)"
                break
    text = out.read_text(encoding="utf8", errors="replace")
    out.unlink(missing_ok=True)
    with open(log, "a", encoding="utf8") as f:
        f.write(f"{now()} {' '.join(str(c) for c in cmd)}\n{text[-6000:]}\n{now()} {(verdict + verdict_note) if verdict else ('exit ' + str(p.returncode))}\n")
    if verdict:
        return verdict, ""
    return ("done" if p.returncode == 0 else "failed"), text


def build(project, picture_sha):
    """The builder: the three steps of today's final, each under a yielding lock, each again from its start if it had to yield."""
    project = Path(project).resolve()
    ident, why = eligible(project)
    if ident is None or ident["picture_sha256"] != picture_sha:
        print(now(), "prefinal: nothing to build:", why or "another picture is the newest", flush=True)
        return 2
    key = key_of(ident)
    folder = _local(folder_of(project) / key)
    folder.mkdir(parents=True, exist_ok=True)
    lock = folder / "builder.lock"  # one builder per candidate: a second start finds this one alive and leaves
    mine = folder / f"builder.lock.{uuid.uuid4().hex}"
    mine.write_text(json.dumps({"pid": os.getpid()}), encoding="utf8")
    try:
        for _ in range(2):
            try:
                os.link(mine, lock)
                break
            except FileExistsError:
                other = store.read_json(lock, {}).get("pid")
                if other and store.alive(other):
                    print(now(), f"prefinal: builder {other} already runs for {key}", flush=True)
                    return 2
                lock.unlink(missing_ok=True)
        else:
            return 2
    finally:
        mine.unlink(missing_ok=True)
    try:
        return build_in(project, ident, key, folder)
    finally:
        lock.unlink(missing_ok=True)


def build_in(project, ident, key, folder):
    log = folder / "candidate.log"
    staged = folder / "out"
    base, cbase = final_base(project), f"{final_base(project)}-candidate-{key}"
    held = {"stage": "waiting", "pid": os.getpid(), "identity": ident, "started": now(), "final_base": base, "candidate_base": cbase, "steps": {}}

    def stage(name, **fields):
        held.update(stage=name, **fields)
        store.write_json(folder / STATE, held)

    def wanted():
        now_ident, _ = eligible(project)
        return bool(now_ident) and key_of(now_ident) == key

    stage("waiting")
    stitched = None
    py = [sys.executable, "-B"]
    for name in STEPS:
        if name == "build":
            cmd = py + [TOOLS / "beat_review/final.py", "build", project, "--spec", SPEC, "--workers", autofinal.WORKERS, "--candidate"]
        elif name == "deliver":
            cmd = py + [TOOLS / "deliver.py", project, cbase, "--mode", "final", "--stitched", stitched, "--candidate", "--out", staged]
        else:
            cmd = py + [TOOLS / "sound_mix.py", "check-media", staged / f"{cbase}.mp4"]
        row = held["steps"].setdefault(name, {"tries": 0, "gpu_s": 0.0})
        while True:
            stage(f"waiting for the GPU ({name})")
            if not take_yielding(f"final candidate {review.home_of(project).name} ({name}, yields)", wanted):
                stage("stopped", why="no longer wanted while it waited")
                return 3
            row["tries"] += 1
            stage(name)
            started = time.monotonic()
            try:
                verdict, text = run_step(cmd, log, wanted)
            finally:
                release_if(os.getpid())
                row["gpu_s"] = round(row["gpu_s"] + time.monotonic() - started, 1)
            if verdict == "yielded":
                row["yielded"] = row.get("yielded", 0) + 1
                if name == "deliver":
                    clean_delivery(staged, held.get("bundle"), cbase)
                continue
            if verdict == "stale":
                stage("stopped", why="the picture, a note or the sound changed while it built")
                return 3
            if verdict == "failed":
                stage("failed", why=f"{name} failed: {(text.strip().splitlines() or [''])[-1][:400]}", failed=now())
                return 1
            break
        if name == "build":
            built = re.search(r"^built \S+: (.+)$", text, re.M)
            if not built:
                stage("failed", why="the build printed no file", failed=now())
                return 1
            import final
            stitched = Path(built.group(1).strip())
            bundle = final.local_bundle(project, stitched, candidate=True)
            held.update(stitched=str(stitched), stitched_sha256=sound_mix.file_hash(stitched), bundle=str(bundle))
    try:
        files, report = seal(staged, cbase)
    except ValueError as e:
        stage("failed", why=str(e), failed=now())
        return 1
    if not wanted():
        stage("stopped", why="the picture, a note or the sound changed as it finished")
        return 3
    stage("ready", files=files, output_report_folder=report, ready=now(), gpu_s=round(sum(r["gpu_s"] for r in held["steps"].values()), 1))
    print(now(), f"prefinal: ready {key}", flush=True)
    return 0


def seal(staged, cbase):
    """What his click will deliver, byte for byte: the hash of each staged file whose checks just passed, and the output check's folder. Raises unless the staged delivery passed."""
    manifest = store.read_json(Path(staged) / f"{cbase}-delivery.json") or {}
    files = {rel: sound_mix.file_hash(Path(staged) / rel) for rel in staged_names(cbase) if (Path(staged) / rel).is_file()}
    if manifest.get("status") in (None, "FAIL", "checking") or f"{cbase}.mp4" not in files or manifest.get("output_sha256") != files[f"{cbase}.mp4"]:
        raise ValueError(f"the staged delivery is not complete or did not pass: {manifest.get('status')}")
    report = (manifest.get("checks", {}).get("output") or {}).get("report")
    return files, str(Path(report).parent) if report else None


def staged_names(cbase):
    return [f"{cbase}.mp4", f"{cbase}-delivery.json", f"{cbase}-sheet.jpg", f"{cbase}-gates.json", f"preview/{cbase}_preview.mp4"]


def published_names(base):
    return [f"{base}.mp4", f"{base}-delivery.json", f"{base}-sheet.jpg", f"{base}-gates.json", f"preview/{base}_preview.mp4"]


def clean_delivery(staged, bundle, cbase):
    """Before a delivery runs again: deliver.py refuses to overwrite, so what a stopped one left goes. Candidate names only."""
    for rel in staged_names(cbase):
        _local(Path(staged) / rel).unlink(missing_ok=True)
    if bundle:
        _remove_intermediates(bundle, cbase)


# ---- his click


def promote(project, picture_sha, spec, stage, out_dir=None):
    """Delivers the candidate of this approved picture, or returns None and says why, for today's path. Never raises for a candidate problem."""
    project = Path(project).resolve()
    started = time.perf_counter()
    out_dir = Path(out_dir) if out_dir else ROOT / "out"

    def no(why):
        print(now(), f"prefinal: not used: {why}; building as before", flush=True)
        return None

    if spec != SPEC:
        return no(f"the final is {spec}, and only {SPEC} is built early")
    if look_player.marker(project):
        return no("a hand-built look")
    rows = [f for f in candidates(project) if f.name.startswith(picture_sha[:16])]
    ready = [f for f in rows if (state_of(f) or {}).get("stage") == "ready"]
    for f in rows:
        if f not in ready and running(state_of(f)):
            stop(f, "his click came before it finished")  # half-built: today's path, which reuses whatever it published
    if not ready:
        return no(f"no finished candidate for picture {picture_sha[:16]} ({', '.join((state_of(f) or {}).get('stage', '?') for f in rows) or 'none'})")
    try:  # with more than one sheet tried, the candidate of the sheet the project holds now
        now_sound = sound_mix.sound_identity(project)
        current_mix = listening.mix_id(project, picture_sha, now_sound)
        ready.sort(key=lambda f: (state_of(f) or {}).get("identity", {}).get("mix") != current_mix)
    except (OSError, ValueError):
        pass
    folder = ready[0]
    s = state_of(folder)
    ident = s["identity"]
    try:
        import final
        if ident["picture_sha256"] != picture_sha or ident["spec"] != spec:
            return no("the candidate is of another picture or spec")
        m, lock = final.built(project)
        if (m["composition_rev"], lock["revision"]) != (ident["composition_rev"], ident["lock_revision"]):
            return no("the project is not the composition the candidate was built from")
        record = final.approval_of(project, m["composition_rev"], lock["revision"])  # the check the candidate could not run
        proof = {"approval": record}
        if final.cut_binding.v3(review.home_of(project) / "raw"):
            proof["delivery_inputs"] = final.evidence.inputs(project, picture_sha, spec)
        active = store.read_json(review.root_of(project) / "approvals" / "active.json", {})
        if active.get("file_sha256") != picture_sha or record.get("approved_file_sha256") != picture_sha:
            return no("the approved picture is not the candidate's picture")
        sound, homes = final.sound_identity(project), final.home_rows(review.home_of(project))
        if sound != ident["sound"] or homes != ident["home_files"]:
            return no("the sound sheet, a cue or a waiver list changed after the candidate was built")
        if ident.get("mix") != listening.mix_id(project, picture_sha, sound):
            return no("the candidate mix does not match the current narration or mastering recipe")
        bundle = candidate_paths(folder, s)
        if not bundle or s["final_base"] != final_base(project):
            return no("the delivery name differs or the candidate bundle is missing")
        problems = final.bundle_problems(bundle)
        if problems:
            return no("; ".join(problems[:4]))
        final.require_same_voice(project, bundle)
        brec = store.read_json(bundle / final.BUNDLE)
        if (brec["composition_rev"], brec["lock_revision"]) != (m["composition_rev"], lock["revision"]) or (bundle / final.DERIVATIVE).is_file():
            return no("the candidate's bundle is not this composition")
        if (brec.get("sound_identity") or final.sound_identity(final.editorial(bundle))) != sound or brec.get("home_files", {}) != homes:
            return no("the candidate's bundle holds other sound or waivers")
        seen = final.validate_stitched(s["stitched"])
        if seen["record"]["file_sha256"] != s["stitched_sha256"] or seen["record"]["composition_rev"] != m["composition_rev"]:
            return no("the stitched picture is not the one the candidate delivered")
        staged, cbase, base = _local(folder / "out"), s["candidate_base"], s["final_base"]
        _local(out_dir / "preview")
        if set(s["files"]) != set(staged_names(cbase)):
            return no("unexpected or missing candidate files")
        for rel, digest in s["files"].items():
            if not _local(staged / rel).is_file() or sound_mix.file_hash(staged / rel) != digest:
                return no(f"{rel} changed after its checks passed")
        report = store.read_json(staged / f"{cbase}-delivery.json")
        if report.get("status") in (None, "FAIL", "checking") or report.get("output_sha256") != s["files"][f"{cbase}.mp4"] or report.get("picture_sha256") != s["stitched_sha256"]:
            return no("the staged delivery manifest does not bind the staged file")
        pairs = [(staged / a, out_dir / b) for a, b in zip(staged_names(cbase), published_names(base)) if a in s["files"]]
        taken = [str(b) for _, b in pairs if b.exists() or b.is_symlink()]
        if taken:
            return no(f"refusing to overwrite {taken[0]}")
    except Exception as e:  # final.Refused is a ValueError; anything else about a candidate is a doubt too
        return no(f"{type(e).__name__}: {e}")
    checked = round(time.perf_counter() - started, 1)
    stage("delivering", spec=spec, prefinal=folder.name)
    import deliver
    video = out_dir / f"{base}.mp4"
    committing = False

    def confirm():
        nonlocal committing
        r = subprocess.run([sys.executable, str(TOOLS / "sound_mix.py"), "check-media", str(video)], cwd=TOOLS.parent, capture_output=True, text=True, encoding="utf8", errors="replace")
        print(r.stdout, r.stderr, flush=True)
        if r.returncode:
            raise ValueError(f"check-media failed on the delivered file: {(r.stdout + r.stderr).strip().splitlines()[-1:]}")
        final.recheck_delivery(project, proof)
        if ident.get("mix") != listening.mix_id(project, picture_sha, sound_mix.sound_identity(project)):
            raise ValueError("the mix changed while copying the candidate")
        # autofinal also checks the inputs it authorized before starting.
        # Keep rollback available until it accepts this exact output.
        committing = True
        stage("done", spec=spec, file=str(video), finished=now(),
              prefinal={"candidate": folder.name, "checks_s": checked, "wall_s": round(time.perf_counter() - started, 1)})

    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        report.update(approval={k: record.get(k) for k in ("approved_file_sha256", "composition_rev", "lock_revision", "result", "created")},
                      prefinal={"candidate": folder.name, "checked_as": {"output": str(staged / f"{cbase}.mp4"), "manifest": str(staged / f"{cbase}-delivery.json")},
                                "built": s.get("ready"), "delivered": now(), "approval_check": "final.approval_of at his click; every other check ran on these same bytes before it",
                                "checked_sha256": {b.name: s["files"][a.relative_to(staged).as_posix()] for a, b in pairs}})
        # A delivered final must never share a writable inode with a candidate.
        # Copy privately, verify the new bytes and link into place without replacing a winner.
        with tempfile.TemporaryDirectory(dir=out_dir, prefix=".delivery-") as scratch:
            private = Path(scratch)
            (private / "preview").mkdir()
            for a, b in pairs:
                if b.name.endswith("-delivery.json"):
                    continue
                tmp = private / b.relative_to(out_dir)
                shutil.copyfile(a, tmp)
                if sound_mix.file_hash(tmp) != s["files"][a.relative_to(staged).as_posix()]:
                    raise ValueError(f"{b.name}: the copy is not the checked bytes")
            if "delivery_inputs" in proof and final.evidence.approval_of(review.home_of(project), proof["delivery_inputs"]) != "approved":
                raise ValueError("approval changed during delivery")
            deliver._publish(private, out_dir, base, report, confirm=confirm)
    except Exception as e:
        if committing:
            raise  # preserve ChangedDuringDelivery even when autofinal runs as __main__
        return no(f"delivering it failed, and what was copied is removed: {e}")
    try:
        store.write_json(folder / STATE, {**s, "promoted": now(), "delivered": str(video)})
    except OSError as e:
        print(now(), f"prefinal: delivered, could not update the candidate log: {e}", flush=True)
    wall = round(time.perf_counter() - started, 1)
    print(now(), f"prefinal: delivered {video} from candidate {folder.name} in {wall} s", flush=True)
    return video


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["start", "status", "discard", "build"])
    ap.add_argument("project")
    ap.add_argument("--picture")
    a = ap.parse_args(argv)
    project = Path(a.project).resolve()
    if a.command == "status":
        print(json.dumps(status(project), indent=1))
        return 0
    if a.command == "discard":
        for f in candidates(project):
            discard(f, "discarded by hand")
        return 0
    if not enabled():
        print(f"prefinal is off: set ENABLED in {Path(__file__).name}, or {ENV}=1")
        return 2
    if a.command == "start":
        print(json.dumps(kick(project), indent=1))
        return 0
    if not a.picture:
        ap.error("build needs --picture")
    return build(project, a.picture)


if __name__ == "__main__":
    sys.exit(main())
