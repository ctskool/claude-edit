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
import argparse, os, re, shutil, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from paths import project_root
ROOT = project_root()
sys.path[:0] = [str(HERE), str(ROOT / "tools" / "beat_render"), str(ROOT / "tools")]
import clicks
import look_player
import review
import sound_mix
import store

for _s in (sys.stdout, sys.stderr):  # the spawned run logs to a file, which Windows opens as cp1252: a "→" in a tool's output crashed it after the build
    if _s is not None and hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

FACE, FACE_4K = "assets/face_half.mp4", "assets/face_half_4k.mp4"
WORKERS = 6
SPECS = ("1080p30", "4k30")
RULE = "Approve goes straight to the final"


def spec_of(project, asked=None):
    """The final's spec: what was asked on the command line, else work/<id>/final.json, else 1080p30."""
    spec = asked or (store.read_json(review.home_of(project) / "final.json") or {}).get("spec") or "1080p30"
    if spec not in SPECS:
        raise ValueError(f"final spec {spec!r}: autofinal builds {' or '.join(SPECS)} (4K60 is by hand, final-by-hand.md)")
    return spec


def state_file(project, picture_sha):
    folder = review.root_of(project) / "approvals"
    folder.mkdir(exist_ok=True)
    return folder / f"final-{picture_sha[:16]}.json"


def sound_ready(project):
    """Why the sound holds the final, or None. The final freezes sound.json with the picture, so it waits for a sheet of this picture with every sound note closed."""
    if look_player.marker(project):
        return None  # a hand-built look mixes its few cues into the review picture itself: he heard them when he approved
    if not (Path(project) / "sound.json").is_file():
        return "no sound.json yet: section 9 first"
    if sound_mix.sheet_of(project).get("picture_rev") != sound_mix.picture_rev(project):
        return "sound.json is stale against this picture: review it first"
    left = review.sound_notes(project)
    if left:
        return f"{len(left)} sound note(s) still open"
    return None


def status(project, picture_sha):
    s = store.read_json(state_file(project, picture_sha))
    if s and s.get("stage") not in ("done", "error", "after sound") and not store.alive(s.get("pid")):
        return {**s, "stage": "error", "why": "the final stopped with no result"}
    return s


def start(project, picture_sha=None, spec=None):
    """Starts the final in its own process, unless one is already running or done for this picture, or the sound is not ready (then it says so and waits)."""
    if review.kind_of(project) == "longform":
        raise ValueError("a long-form final is render_slices.py work/<id> --rev final --res 4k (templates/charcoal/CARD.md), not autofinal")
    if picture_sha is None:
        active = store.read_json(review.root_of(project) / "approvals" / "active.json")
        if not active:
            raise ValueError("no approved picture: he approves in the player first")
        picture_sha = active["file_sha256"]
    s = status(project, picture_sha)
    if s and s["stage"] not in ("error", "after sound"):
        return s
    held = sound_ready(project)
    if held:
        s = {"stage": "after sound", "why": held, "started": review.now()}
        store.write_json(state_file(project, picture_sha), s)
        return s
    home = review.home_of(project)
    spec = spec_of(project, spec)
    log = open(home / f"final-{picture_sha[:16]}.log", "a", encoding="utf8")
    p = subprocess.Popen([sys.executable, "-B", str(Path(__file__).resolve()), "run", str(project), "--picture", picture_sha, "--spec", spec], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                         creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0))
    log.close()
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
    except Exception as e:  # a candidate can only ever save time: any problem with it is today's path
        print(review.now(), f"prefinal: not used ({e}); building as before", flush=True)
        return False


def run(project, picture_sha, spec=None):
    project = Path(project).resolve()
    home = review.home_of(project)
    path = state_file(project, picture_sha)
    held = {"pid": os.getpid(), "started": review.now()}

    def stage(name, **fields):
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
        return run_look(project, picture_sha, look, home, stage, spec)
    if prefinal_delivered(project, picture_sha, spec, stage):
        return
    try:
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
        base = f"{home.name}_{project.name}_final" + ("_4k30" if four_k else "")
        stage("delivering", spec=spec)
        step([sys.executable, ROOT / "tools/deliver.py", project, base, "--mode", "final", "--stitched", built.group(1).strip()] + (["--source-swap", FACE] if four_k else []), "deliver")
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


def run_look(project, picture_sha, look, home, stage, spec="1080p30"):
    """A hand-built look's final (blueprint, sky): the spec's own `final`, which rebuilds, refuses unless that is the approved composition, and renders 1080p30 (or 4K30) at -14 LUFS."""
    try:
        if not look.get("spec") or not Path(look["spec"]).is_file():
            raise RuntimeError(f"engine.json names no spec file: {look.get('spec')}")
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
        file = ROOT / "out" / f"{home.name}_{project.name}_final{'_4k30' if four_k else ''}.mp4"
        file.parent.mkdir(exist_ok=True)
        shutil.copyfile(built.group(1).strip(), file)
        stage("done", spec=spec, file=str(file), finished=review.now())
    except Exception as e:
        stage("error", why=str(e)[:600])
        raise


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("command", choices=["start", "run"])
    ap.add_argument("project")
    ap.add_argument("--picture")
    ap.add_argument("--spec", choices=SPECS, help="default: work/<id>/final.json, else 1080p30")
    a = ap.parse_args(argv)
    if a.command == "start":
        print(start(Path(a.project).resolve(), a.picture, a.spec))
        return 0
    if not a.picture:
        ap.error("run needs --picture")
    run(a.project, a.picture, a.spec)
    return 0


if __name__ == "__main__":
    sys.exit(main())
