"""From Chase's Approve click to the delivered file, with nothing in between for him to do.

  python tools/beat_review/autofinal.py start <project> [--spec 4k30]        the approved picture's final, in its own process (Claude, once he is happy with the sound)
  python tools/beat_review/autofinal.py run <project> --picture <sha256> [--spec 4k30]     the same, in this process

approval.start starts it on his click when the sound is ready: sound.json written for this picture and no sound note open. Otherwise the click waits for sound (SKILL.md section 9),
and once the sheet is ready the player's button reads "Sound is good": his click there starts it (approval.start again). Claude runs `start` by hand only when he says it in chat instead.
Every start, landing and stop is a line in beat/approvals/events.jsonl (clicks.py), so a session waiting on him hears it at once.

1080p30 is the default final (Chase, 2026-11-24: no platform plays a short above 1080p).
4K30 only when he asks for it on this short: `--spec 4k30`, or work/<id>/final.json {"spec": "4k30"} so his Approve click builds it. A 4K30 final swaps in
assets/face_half_4k.mp4 for the review face clip (no such file: final-by-hand.md has the recipe). A hand-built look (blueprint, sky) runs its spec's `final <rev>`, with `4k` added for 4K30.
The build waits its turn on gpu_lock, then deliver.py and check-media, the same commands section 10 lists. The file is out/<id>_<style>_final.mp4 (or _final_4k30.mp4 at 4K30).
beat/approvals/final-<file_sha16>.json says how far it got, and the player shows it.
"""
import argparse, json, os, re, shutil, subprocess, sys, tempfile
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from paths import project_root
ROOT = project_root()
sys.path[:0] = [str(HERE), str(ROOT / "tools" / "beat_render"), str(ROOT / "tools")]
import ahead
import clicks
import look_player
import review
import sound_mix
import store
from edit_files import exclusive
import edit_evidence as evidence

for _s in (sys.stdout, sys.stderr):  # the spawned run logs to a file, which Windows opens as cp1252: a "→" in a tool's output crashed it after the build
    if _s is not None and hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

FACE, FACE_4K = "assets/face_half.mp4", "assets/face_half_4k.mp4"
WORKERS = 6
SPECS = ("1080p30", "4k30")
RULE = "Approve goes straight to the final"


def spec_of(project, asked=None):
    """The final's spec: what was asked on the command line, else work/<id>/final.json, else 1080p30."""
    spec = asked or evidence.object_at(review.home_of(project) / "final.json").get("spec", "1080p30")
    if spec not in SPECS:
        raise ValueError(f"final spec {spec!r}: autofinal builds {' or '.join(SPECS)} (4K60 is by hand, final-by-hand.md)")
    return spec


def state_file(project, picture_sha, *, create=True):
    if not isinstance(picture_sha, str) or not re.fullmatch("[a-f0-9]{64}", picture_sha):
        raise ValueError("expected the full picture hash")
    folder = review.root_of(project, create=create) / "approvals"
    if create:
        folder.mkdir(exist_ok=True)
    return folder / f"final-{picture_sha[:16]}.json"


def sound_ready(project):
    """Why the sound holds the final, or None. The final freezes sound.json with the picture, so it waits for a sheet of this picture with every sound note closed."""
    if look_player.marker(project):
        left = review.sound_notes(project)
        return f"{len(left)} sound note(s) still open" if left else None
    if not (Path(project) / "sound.json").is_file():
        return "no sound.json yet: section 9 first"
    # A broken sheet or missing cue must not strand the picture click between
    # activation and the event log. Use the same media and timing as the player.
    sound = review.sound_view(project)
    if sound.get("error") or not sound.get("identity"):
        return "check sound.json: " + (sound.get("error") or "no usable sound revision")
    if sound.get("stale") or any(c["stale"] and not str(c.get("event_id")).startswith("legacy.")
                                 for c in sound["cues"]):
        return "sound.json is stale against this picture: review it first"
    left = review.sound_notes(project, sound=sound)
    if left:
        return f"{len(left)} sound note(s) still open"
    return None


def status(project, picture_sha):
    s = evidence.object_at(state_file(project, picture_sha, create=False)) or None
    if s and s.get("stage") not in ("done", "error", "after sound") and not store.alive(s.get("pid")):
        return {**s, "stage": "error", "why": "the final stopped with no result"}
    if s and s.get("stage") == "done" and s.get("output"):
        # Cheap path for the player's polling loop. Full hashes are checked on handoff.
        file = evidence.recorded_file(project, s)
        if evidence.check_output(file, s["output"], False) in {"missing", "changed"}:
            return {**s, "stage": "error", "why": "the recorded delivery is missing or changed"}
        expected = s.get("inputs", {}).get("sound")
        if expected:
            try:
                same = sound_mix.sound_identity(project) == expected
                if same and (heard := s["inputs"].get("mix")):
                    import listening
                    same = heard == listening.mix_id(project, picture_sha, expected)
            except (OSError, ValueError, KeyError, TypeError):
                same = False
            if not same:
                return {**s, "stage": "after sound", "why": "sound changed since delivery"}
    return s


def start(project, picture_sha=None, spec=None, *, expected_sound=None, expected_mix=None):
    """Starts the final in its own process, unless one is already running or done for this picture, or the sound is not ready (then it says so and waits)."""
    ahead.refuse(project, "a final")
    if review.kind_of(project) == "longform":
        raise ValueError("a long-form final is render_slices.py work/<id> --rev final --res 4k (templates/charcoal/CARD.md), not autofinal")
    if picture_sha is None:
        active = store.read_json(review.root_of(project) / "approvals" / "active.json")
        if not active:
            raise ValueError("no approved picture: he approves in the player first")
        picture_sha = active["file_sha256"]
    with exclusive(review.root_of(project) / "approvals" / ".launch.lock"):
        pic = evidence.latest(review.home_of(project))
        if pic.get("file_sha256") != picture_sha or evidence.approval_of(review.home_of(project), pic) != "approved":
            raise ValueError("this picture has no active matching approval")
        return _start_locked(project, picture_sha, spec, expected_sound=expected_sound, expected_mix=expected_mix)


def _archive(path):
    """Preserve the preceding receipt before any replacement, including legacy receipts."""
    previous = evidence.object_at(path)
    if previous.get("stage") != "done":
        return
    archived = path.parent / "history" / f"{path.stem}-{evidence.digest(previous)}.json"
    if not archived.exists():
        store.write_json(archived, previous)


def _start_locked(project, picture_sha, spec, *, expected_sound=None, expected_mix=None):
    path = state_file(project, picture_sha)
    s = status(project, picture_sha)
    if s and s["stage"] not in ("error", "after sound"):
        if s["stage"] == "done" and s.get("inputs"):
            current = evidence.inputs(project, picture_sha, s["spec"])
            if current != s["inputs"]:
                raise ValueError("delivery inputs changed, review the revision before rebuilding")
            if evidence.check_output(evidence.recorded_file(project, s), s["output"], True) != "verified":
                raise ValueError("the delivery differs from the checked file, preserve it and investigate")
        # A different requested format is a separate output, preserving the prior receipt and file.
        if s["stage"] != "done" or not spec or spec == s.get("spec", "1080p30"):
            return s
        spec_of(project, spec)
        if not s.get("inputs") or not s.get("output"):
            raise ValueError("verify the legacy delivery and approval before starting a new format")
    if s and s.get("stage") == "error" and evidence.object_at(path).get("stage") == "done":
        raise ValueError("a recorded delivery changed or went missing. Investigate before retrying.")
    for other in path.parent.glob("final-*.json"):
        if other != path:
            record = evidence.object_at(other)
            if record.get("stage") not in (None, "done", "error", "after sound") and store.alive(record.get("pid")):
                raise ValueError("a different final is still running for this project")
    held = sound_ready(project)
    changed = False
    if not held:
        spec = spec_of(project, spec)
        # Use this same immutable snapshot for both the listening decision and
        # worker handoff. An empty header only approves the picture.
        ident = evidence.inputs(project, picture_sha, spec)
        sheet_changed = expected_sound is not None and (
            not expected_sound or not ident.get("sound") or evidence.digest(ident["sound"]) != expected_sound)
        mix_changed = expected_mix is not None and ident.get("mix") != expected_mix
        if sheet_changed or mix_changed:
            held = "The sound changed. Listen to the latest preview before continuing."
            changed = True
    if held:
        waiting = {"stage": "after sound", "why": held, "started": review.now()}
        if changed:
            waiting["sound_changed"] = True
        if evidence.object_at(path).get("stage") != "done":
            store.write_json(path, waiting)
        return waiting
    _archive(path)
    home = review.home_of(project)
    # The child validates again after waiting for the parent to publish its PID.
    # There is never a late "waiting" write over a fast candidate's "done".
    expected = evidence.digest(ident)
    cmd = [sys.executable, "-B", str(Path(__file__).resolve()), "run", str(project),
           "--picture", picture_sha, "--expected", expected, "--spec", spec]
    with open(home / f"final-{picture_sha[:16]}.log", "a", encoding="utf8") as log:
        p = subprocess.Popen(cmd, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                             creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0))
    s = {"pid": p.pid, "stage": "waiting", "spec": spec, "started": review.now()}
    store.write_json(state_file(project, picture_sha), s)
    return s


def step(cmd, what):
    print(review.now(), what, " ".join(str(c) for c in cmd), flush=True)
    r = subprocess.run([str(c) for c in cmd], cwd=ROOT, capture_output=True, text=True, encoding="utf8", errors="replace",
                       env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"})
    print(r.stdout[-4000:], r.stderr[-2000:], flush=True)
    if r.returncode:
        raise RuntimeError(f"{what} exited {r.returncode}: {(r.stdout + r.stderr).strip().splitlines()[-1:] or ''}")
    return r.stdout


def prefinal_delivered(project, picture_sha, spec, stage):
    """With tools/beat_review/prefinal.py's switch on: the final candidate it built while he reviewed, delivered in seconds if it is exactly this
    approved picture's and still passes every check. False (switch off, no candidate, or any doubt): the build below runs as before."""
    try:
        import prefinal
        if not prefinal.enabled():
            return False
        return bool(prefinal.promote(project, picture_sha, spec, stage))
    except ChangedDuringDelivery:
        raise
    except Exception as e:  # a candidate can only ever save time: any problem with it is today's path
        print(review.now(), f"prefinal: not used ({e}); building as before", flush=True)
        return False


class ChangedDuringDelivery(RuntimeError):
    pass


def checked_inputs(project, picture_sha, spec):
    from cut_binding import require_review
    require_review(review.home_of(project), verify=True)
    ident = evidence.inputs(project, picture_sha, spec)
    pic = review.picture(project)
    if not pic or pic["file_sha256"] != picture_sha:
        raise ValueError("newer picture before delivery")
    if review.open_notes(project, review.root_of(project), pic) or review.sound_notes(project):
        raise ValueError("unresolved notes on the delivery")
    if review.blocking(project, review.root_of(project), pic):
        raise ValueError("review findings are unresolved")
    if review.kind_of(project) == "longform":
        raise ValueError("use the long-form slice renderer")
    if spec == "4k30" and review.kind_of(project) == "kit":
        from cut_binding import check_prepared
        check_prepared(project, evidence.object_at(Path(project) / "ownership.json"), four_k=True)
    if review.kind_of(project) == "kit" and not ident.get("sound"):
        raise ValueError("kit sound sheet missing")
    from project import inspect_picture
    state, problems = inspect_picture(review.home_of(project), project, pic, review.kind_of(project), True)
    if state != "verified":
        raise ValueError("review evidence changed: " + ", ".join(problems))
    composition = review.composition(project)
    if not composition or composition["composition_rev"] != pic["composition_rev"]:
        raise ValueError("the build no longer matches the approved picture")
    return ident


def _build(project, picture_sha, spec=None, *, authorized_inputs):
    project = Path(project).resolve()
    home = review.home_of(project)
    path = state_file(project, picture_sha)
    held = {"pid": os.getpid(), "started": review.now()}

    def stage(name, **fields):
        if name == "done" and authorized_inputs is not None:
            try:
                output = evidence.output_record(fields["file"])
                if authorized_inputs != checked_inputs(project, picture_sha, spec):
                    raise ValueError("a picture or sound input changed during the build")
                fields.update(schema=3, output=output, inputs=authorized_inputs)
            except Exception as e:
                raise ChangedDuringDelivery(str(e)) from e
        held.update(stage=name, **fields)
        store.write_json(path, held)
        if name in ("done", "error"):   # wakes a session waiting with `clicks.py wait --final`
            clicks.log(review.root_of(project), f"final_{name}", picture_sha, **{k: held[k] for k in ("file", "why") if held.get(k)})

    look = look_player.marker(project)
    try:
        spec = spec_of(project, spec)
    except ValueError as e:
        stage("error", why=str(e))
        raise
    if look:
        return run_look(project, picture_sha, look, home, stage, spec, authorized_inputs=authorized_inputs)
    try:
        if prefinal_delivered(project, picture_sha, spec, stage):
            return
        four_k = spec == "4k30"
        if four_k and not (home / FACE_4K).is_file():
            raise RuntimeError(f"4K30 asked but there is no {FACE_4K}: make it first (final-by-hand.md), or build 1080p30")
        cmd = [sys.executable, "-B", ROOT / "tools/beat_review/final.py", "build", project, "--spec", spec, "--workers", WORKERS]
        if four_k:
            swaps = home / "swaps-4k30.json"
            store.write_json(swaps, {"swaps": [{"path": FACE, "file": str(home / FACE_4K), "source": "prep_source.py face_half_4k: the face rows of raw/cut.mp4 at full width, on the review clip's frame map",
                                                "why": "4K30 final: real 4K camera pixels for the bottom half instead of the 1280-wide review clip",
                                                "authorized_by": f"Chase's Approve click on picture {picture_sha[:16]} at {review.now()}, under the standing rule {RULE}"}]})
            cmd += ["--swaps", swaps]
        stage("waiting", spec=spec)
        lock = [sys.executable, ROOT / "tools/gpu_lock.py", "run", "--who", f"{spec} final {home.name}", "--"]
        stage("building", spec=spec, building=review.now())
        out = step(lock + cmd, "build")
        built = re.search(r"^built \S+: (.+)$", out, re.M)
        if not built:
            raise RuntimeError("the build printed no file")
        import final as final_path
        stitched = Path(built.group(1).strip())
        bundle = final_path.local_bundle(project, stitched)
        base = evidence.free_base(project, ROOT / "out", spec, renders=bundle / "v2/editorial/renders")
        authorized = []
        if authorized_inputs is not None:
            if checked_inputs(project, picture_sha, spec) != authorized_inputs:
                raise ChangedDuringDelivery("the approved inputs changed while preparing the picture")
            authorized = ["--expected", evidence.digest(authorized_inputs)]
        stage("delivering", spec=spec)
        step([sys.executable, ROOT / "tools/deliver.py", project, base, "--mode", "final", "--stitched", stitched,
              *authorized] + (["--source-swap", FACE] if four_k else []), "deliver")
        file = ROOT / "out" / f"{base}.mp4"
        step([sys.executable, ROOT / "tools/sound_mix.py", "check-media", file], "check-media")
        stage("done", spec=spec, file=str(file), finished=review.now())
    except Exception as e:
        stage("error", why=str(e)[:600])
        raise


def look_promoted(look, pic, picture_sha, spec, stage):
    """LOOK_PROMOTE=1 only: the spec's `promote`, which finishes the kept whole review render instead of rendering again (no gpu_lock: it
    renders nothing). The `built 1080p30: <file>` match, or None (switch off, or any refusal or failure): then `final` runs as before."""
    if spec != "1080p30" or not look_player.promote_enabled():
        return None
    stage("delivering", spec=spec, promote="trying", promoting=review.now())
    try:
        out = step([sys.executable, "-B", look["spec"], "promote", pic["composition_rev"], picture_sha], "promote")
    except Exception as e:
        print(review.now(), f"promote: not used ({e}); rendering the final as before", flush=True)
        stage("waiting", spec=spec, promote=f"refused: {str(e)[:300]}")
        return None
    built = re.search(rf"^built {spec}: (.+)$", out, re.M)
    stage("delivering", spec=spec, promote="done" if built else "printed no file")
    return built


def validate_look_media(file, pic, spec):
    """Check the private copy that will actually be linked into out/."""
    import finish
    data = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-count_packets", "-show_streams",
                                                "-of", "json", str(file)], timeout=90))
    streams = data["streams"]
    video = [s for s in streams if s["codec_type"] == "video"]
    audio = [s for s in streams if s["codec_type"] == "audio"]
    if len(video) != 1 or len(audio) != 1:
        raise ValueError("custom output must have one picture and one audio track")
    v, a = video[0], audio[0]
    lock = evidence.object_at(Path(pic["file"]).with_name("beats.lock.json"))
    frames = lock.get("total_frames")
    dimensions = (2160, 3840) if spec == "4k30" else (1080, 1920)
    if (not frames or lock.get("fps") != 30 or (v["width"], v["height"]) != dimensions
            or Fraction(v["avg_frame_rate"]) != 30 or int(v["nb_read_packets"]) != frames
            or abs(float(v["duration"]) - frames / 30) > .001):
        raise ValueError("custom output has the wrong frame count, dimensions or playback rate")
    check = finish.check_timing(file)
    if (int(a["sample_rate"]) != 48000 or abs(float(a.get("start_time", 0))) > .001
            or abs(check["end_samples"] - frames * 1600) > 1600):
        raise ValueError("custom output audio does not match the picture")


def run_look(project, picture_sha, look, home, stage, spec="1080p30", *, authorized_inputs=None):
    """A hand-built look's final (blueprint, sky): the spec's own `final`, which rebuilds, refuses unless that is the approved composition, and renders 1080p30 (or 4K30) at -14 LUFS."""
    try:
        spec_file = evidence.local_spec(project, look)
        look = {**look, "spec": str(spec_file)}
        pic = review.picture(project)
        if pic is None or pic["file_sha256"] != picture_sha:
            raise RuntimeError("the approved picture is no longer the newest")
        four_k = spec == "4k30"
        built = None if four_k else look_promoted(look, pic, picture_sha, spec, stage)
        if not built:
            stage("building", spec=spec, building=review.now())
            lock = [sys.executable, ROOT / "tools/gpu_lock.py", "run", "--who", f"{spec} final {home.name}", "--"]
            out = step(lock + [sys.executable, "-B", look["spec"], "final", pic["composition_rev"]] + (["4k"] if four_k else []), "build")
            built = re.search(rf"^built {spec}: (.+)$", out, re.M)
            if not built:
                raise RuntimeError("the build printed no file")
        stage("delivering", spec=spec)
        file = ROOT / "out" / (evidence.free_base(project, ROOT / "out", spec) + ".mp4")
        source = Path(built.group(1).strip()).resolve()
        expected_dir = Path(project).resolve() / "renders"
        if (source.parent != expected_dir or not source.is_relative_to(Path(ROOT).resolve())
                or source.suffix.lower() != ".mp4" or not source.is_file() or not source.stat().st_size):
            raise RuntimeError("the custom final must return a file inside this project's renders folder")
        file.parent.mkdir(exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=file.parent, prefix=".delivery-", delete=False) as tmp:
            staged = Path(tmp.name)
        try:
            shutil.copyfile(source, staged)
            validate_look_media(staged, pic, spec)
            if authorized_inputs is not None and checked_inputs(project, picture_sha, spec) != authorized_inputs:
                raise ChangedDuringDelivery("the authored look changed before publication")
            os.link(staged, file)  # publish all bytes together, fail if a competing file won
            try:
                stage("done", spec=spec, file=str(file), finished=review.now())
            except ChangedDuringDelivery:
                if file.is_file() and not file.is_symlink() and staged.samefile(file):
                    file.unlink()
                raise
        finally:
            staged.unlink(missing_ok=True)
    except Exception as e:
        stage("error", why=str(e)[:600])
        raise


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("command", choices=["start", "run"])
    ap.add_argument("project")
    ap.add_argument("--picture")
    ap.add_argument("--expected", help=argparse.SUPPRESS)
    ap.add_argument("--spec", choices=SPECS, help="default: work/<id>/final.json, else 1080p30")
    a = ap.parse_args(argv)
    if a.command == "start":
        print(start(Path(a.project).resolve(), a.picture, a.spec))
        return 0
    if not a.picture:
        ap.error("run needs --picture")
    project = Path(a.project).resolve()
    if not re.fullmatch("[a-f0-9]{64}", a.picture):
        ap.error("expected the full picture hash")
    path = state_file(project, a.picture)
    # Guard the CLI as well as the player. The OS releases both locks on a crash.
    with exclusive(path.parent / ".worker.lock", timeout=0):
        with exclusive(path.parent / ".launch.lock"):
            if a.expected:
                queued = evidence.object_at(path)
                if queued.get("pid") != os.getpid() or queued.get("stage") != "waiting":
                    raise ValueError("this final job is no longer queued")
            else:
                prior = status(project, a.picture) or {}
                if prior.get("stage") not in (None, "error", "after sound") or (
                        prior.get("stage") == "error" and evidence.object_at(path).get("stage") == "done"):
                    raise ValueError("final already running or delivered, check status before retrying")
                _archive(path)
            try:
                spec = spec_of(project, a.spec)
                identity = checked_inputs(project, a.picture, spec)
                if a.expected and a.expected != evidence.digest(identity):
                    raise ValueError("approval or delivery inputs changed before the worker started")
                store.write_json(path, {"stage": "waiting", "pid": os.getpid(), "spec": spec, "started": review.now()})
            except Exception as e:
                if a.expected:
                    store.write_json(path, {"stage": "error", "why": str(e), "started": review.now()})
                    clicks.log(review.root_of(project), "final_error", a.picture, why=str(e))
                raise
        _build(project, a.picture, spec, authorized_inputs=identity)
    return 0


if __name__ == "__main__":
    sys.exit(main())
