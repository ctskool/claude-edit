"""Deliver a voice-only picture preview or the approved picture with its final sound.

  python tools/deliver.py <project> <base> --mode picture-preview|final [--picture file]
  python tools/deliver.py <project> <base> --mode final --stitched <stitched.mp4> [--source-swap path ...]

Pictures carry a render manifest; adopting an old render is an explicit human assertion.
HyperFrames audio is always replaced. A checked listening track can supply the same master.
A project with a beat map is a reviewed project. Its final takes only a stitched picture from tools/beat_review/final.py, which needs the approval record.
From there on the project is the frozen bundle that picture came from, sound included. The output check runs on the delivered file.
"""
import argparse, json, os, re, shutil, subprocess, sys, tempfile, threading, time, uuid
from fractions import Fraction
from pathlib import Path
import ahead
import cut_binding
import sound_mix as sound
from doctor import npm_command

from paths import project_root
ROOT = project_root()
TOOLS = ROOT / "tools"
# CLAUDE_EDIT_DELIVER_DEDUP, read once (gates.py and finish.py read it too, in their own processes): the output check's O6 reuses the
# gates.py report made below when it is of the same bytes and arguments, instead of running gates.py on them a second time. =0 is the old path.
# On by default only on Windows, where it was measured (2026-11-29) [Chase]; elsewhere it is off unless the variable is 1.
DEDUP = os.environ.get("CLAUDE_EDIT_DELIVER_DEDUP", "1" if sys.platform == "win32" else "0") != "0"


def run(args, **kwargs):
    return subprocess.run([str(x) for x in args], check=True, **kwargs)


class PhoneCopy:
    """The 1080-wide phone copy of a delivered file, made in the background while the checks read that file.

    It depends on nothing but the finished file, and the checks take minutes at 4K, so waiting for them first only added
    its whole length to a delivery (64 s of 305 on a 41 s short, 2026-11-12). wait() returns when it is written and raises
    if it could not be; drop() stops it and removes the file, so a delivery that fails a check still leaves no phone copy.
    The encoder is the graphics card's when ffmpeg has one (NVENC, same bitrate ceiling), else libx264 as before.
    """
    RATE = ["-b:v", "3800k", "-maxrate", "4500k", "-bufsize", "8000k"]
    ENCODERS = [["-c:v", "h264_nvenc", "-preset", "p6", "-tune", "hq", "-profile:v", "high", "-rc", "vbr"], ["-c:v", "libx264", "-preset", "slow"]]

    def __init__(self, video, out, width):
        self.out, self.proc, self.error, self.dropped = Path(out), None, None, False
        scale = ["-vf", "scale=1080:1920:flags=area"] if width > 1080 else []
        self.commands = [["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(video), *scale, *enc, *self.RATE,
                          "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(self.out)] for enc in self.ENCODERS]
        self.thread = threading.Thread(target=self._work, daemon=True)
        self.thread.start()

    def _work(self):
        for cmd in self.commands:
            if self.dropped:
                return
            self.proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            _, err = self.proc.communicate()
            if self.proc.returncode == 0 and self.out.is_file():
                self.error = None
                return
            self.error = (err or b"").decode("utf8", "replace")[-400:]  # no NVENC on this machine: the next encoder is libx264

    def wait(self):
        self.thread.join()
        if self.error or not self.out.is_file():
            raise ValueError(f"the phone copy could not be made: {self.error}")

    def drop(self):
        self.dropped = True
        if self.proc and self.proc.poll() is None:
            self.proc.kill()
        self.thread.join(timeout=30)
        self.out.unlink(missing_ok=True)


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2) + "\n", encoding="utf8")


def write_once(path, value):
    """All of it or none, and never over an existing file: the rename is a hard link, which fails if the name exists."""
    path = Path(path)
    tmp = path.with_name(f"{path.name}.{uuid.uuid4().hex}")
    write_json(tmp, value)
    try:
        os.link(tmp, path)
    except FileExistsError:
        raise ValueError(f"render manifest already exists: {path}; choose a new base")
    finally:
        tmp.unlink()


def render(project, base, fps=None, resolution=None):
    picture = project / "renders" / (base + ".mp4")
    if picture.exists():
        raise ValueError(f"render already exists: {picture}; choose a new base")
    cmd = npm_command("npx", "--no-install", "hyperframes", "render", "--quality", "looks", "-o", f"renders/{base}.mp4")
    if cmd is None:
        raise RuntimeError("Node/npm/npx unavailable; run python tools/doctor.py --fix-hints")
    if fps:
        cmd += ["--fps", str(fps)]
    if resolution:
        cmd += ["--resolution", resolution]
    with open(project / "renders" / (base + ".log"), "w", encoding="utf8") as log:
        run(cmd, cwd=project, stdout=log, stderr=subprocess.STDOUT)
    return picture


def picture_info(picture):
    info = sound.probe(picture)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    return {"width": v["width"], "height": v["height"], "fps": float(Fraction(v["avg_frame_rate"])),
            "picture_duration": float(v.get("duration", info["format"]["duration"]))}


def bind_picture(project, picture, base, revision, adopted=False):
    m = {"picture": str(picture.resolve()), "picture_sha256": sound.file_hash(picture),
         "picture_rev": revision, **picture_info(picture), "adopted": adopted}
    path = project / "renders" / (base + ".render.json")
    if path.exists():
        raise ValueError(f"render manifest already exists: {path}; choose a new base")
    write_json(path, m)
    return path, m


def bind_stitched(project, accepted, base, revision):
    """Binds a stitched picture that final.accept has just read in full. Binding is one atomic write, so a picture is bound completely or not at all."""
    record, picture = accepted["record"], accepted["picture"]
    m = {"picture": str(picture), "picture_sha256": record["file_sha256"], "picture_rev": revision, **picture_info(picture), "adopted": False, "stitched": True,
         "composition_rev": record["composition_rev"], "lock_revision": record["lock_revision"], "profile": accepted["profile"], "profile_hash": record["profile_hash"], "engine_hash": record["engine_hash"],
         "decoded_frames": accepted["frames"], "segments": [{"beat_id": b["beat_id"], "key": b["key"], "content_hash": b["content_hash"]} for b in record["beats"]]}
    path = project / "renders" / (base + ".render.json")
    write_once(path, m)
    return path, m


def reuse_picture(project, picture, revision, fps=None, resolution=None):
    digest, info = sound.file_hash(picture), picture_info(picture)
    sizes = {"portrait": (1080, 1920), "portrait-4k": (2160, 3840), "landscape": (1920, 1080),
             "landscape-4k": (3840, 2160), "square": (1080, 1080), "square-4k": (2160, 2160)}
    for path in sorted((project / "renders").glob("*.render.json")):
        m = json.loads(path.read_text(encoding="utf8"))
        if m.get("picture_sha256") != digest or m.get("picture_rev") != revision:
            continue
        if any(m.get(k) != v for k, v in info.items()):
            continue
        if fps and abs(info["fps"] - fps) > 0.001:
            raise ValueError("--picture fps does not match --fps; reuse never renders")
        if resolution and (info["width"], info["height"]) != sizes.get(resolution):
            raise ValueError("--picture dimensions do not match --resolution; reuse never renders")
        return path, m
    raise ValueError("--picture has no matching render manifest for its SHA-256 and current picture_rev; render the current picture, or use --adopt-picture for an old render you have verified")


def _delivery_names(base):
    # Publish the manifest last. The player and handoff code can then rely on it.
    return (f"{base}-sheet.jpg", f"{base}-gates.json", f"preview/{base}_preview.mp4",
            f"{base}.mp4", f"{base}-delivery.json")


def _check_destinations(out, base):
    if out.resolve() != out.absolute() or (out / "preview").resolve() != out.absolute() / "preview":
        raise ValueError("refusing a redirected delivery folder")
    for rel in _delivery_names(base):
        path = out / rel
        if path.exists() or path.is_symlink():
            raise ValueError(f"refusing to overwrite {path}; choose a new base")


def _publish(staging, out, base, report, *, confirm=None):
    """Expose checked bytes only. A concurrent winner or an earlier final is never replaced."""
    _check_destinations(out, base)
    _, gates, preview, video, manifest = names = _delivery_names(base)
    if sound.file_hash(staging / video) != report["output_sha256"]:
        raise ValueError("delivery changed after its media checks")
    prior_video = report.get("output", str(staging / video))
    report.update(output=str(out / video), preview=str(out / preview))
    report["checks"]["gates"]["report"] = str(out / gates)
    gate = json.loads((staging / gates).read_text(encoding="utf8"))
    if gate.get("video") == prior_video:
        write_json(staging / gates, {**gate, "video": str(out / video)})
    write_json(staging / manifest, report)
    (out / "preview").mkdir(exist_ok=True)
    linked = []
    try:
        for rel in names:
            src, dst = staging / rel, out / rel
            os.link(src, dst)
            linked.append((src, dst))
        if confirm:
            confirm()
    except BaseException:
        for src, dst in reversed(linked):
            if dst.exists() and not dst.is_symlink() and src.samefile(dst):
                dst.unlink()
        raise


def deliver(a):
    if (not a.base or Path(a.base).name != a.base or a.base in (".", "..")
            or any(c in a.base for c in (":", "\\", "/"))):
        raise ValueError("base must be a filename without directories")
    project = Path(a.project).resolve()
    ahead.refuse(project, "delivery")
    v3 = project.parent.name == "v2" and cut_binding.v3(project.parents[1] / "raw")
    if v3 and project.parents[1].parent != ROOT / "work":
        raise ValueError("deliver from the working project in this checkout")
    if a.mode == "final" and not getattr(a, "stitched", None) and (
            v3 or (project / "beats.lock.json").is_file() or (project / "ownership.json").is_file()):
        raise ValueError("a reviewed project's final needs --stitched, from tools/beat_review/final.py build, which needs the approval record")
    if getattr(a, "candidate", False):
        # Preflight never publishes to out/ or receives an approval.
        staged = Path(getattr(a, "out", None) or ".").absolute()
        if not (getattr(a, "stitched", None) and a.mode == "final" and staged.name == "out"
                and len(staged.parents) > 3 and staged.parents[1] == project.parents[1] / "prefinal"
                and staged.parents[3] == ROOT / "work" and re.fullmatch("[0-9a-f]{16}-[0-9a-f]{8}", staged.parent.name)
                and a.base == f"{project.parents[1].name}_{project.name}_final-candidate-{staged.parent.name}"):
            raise ValueError("--candidate is prefinal.py's: a stitched final into work/<id>/prefinal/<candidate>/out, never out/")
        _check_destinations(staged, a.base)
        return _deliver(a, staged)
    if not v3 and not getattr(a, "stitched", None):
        return _deliver(a, ROOT / "out")  # legacy, non-player exports
    out = ROOT / "out"
    _check_destinations(out, a.base)
    out.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out, prefix=".delivery-") as staging:
        return _deliver(a, Path(staging), publish=out)


def _deliver(a, out, publish=None):
    project = Path(a.project).resolve()
    source_project = project
    stitched, swaps = getattr(a, "stitched", None), [s for group in a.source_swap for s in group]
    accepted = None
    if stitched and (a.picture or a.adopt_picture or a.fps or a.resolution):
        raise ValueError("--stitched takes the picture as it was validated: no --picture, --adopt-picture, --fps or --resolution")
    if swaps and not stitched:
        raise ValueError("listing a swap does not authorize it: a swap is a derivative revision, from tools/beat_review/final.py")
    candidate = bool(getattr(a, "candidate", False))
    expected = getattr(a, "expected", None)
    if expected is not None and (not stitched or a.mode != "final" or candidate or not re.fullmatch("[0-9a-f]{64}", expected)):
        raise ValueError("expected an authorized input digest for the reviewed final")
    if stitched:
        sys.path.insert(0, str(TOOLS / "beat_review"))
        import final as final_path
        bind = {"candidate": True} if candidate else ({"expected": expected} if expected is not None else {})
        accepted = final_path.accept(project, stitched, a.mode == "final", swaps, **bind)
        project = accepted["project"]
    selected_revision = None
    if (project / "selection.json").is_file():
        from plan_page.common import current_selection, read as read_plan, file_hash as plan_hash
        selected = current_selection(project)
        selected_revision = selected["selection_rev"]
        built = read_plan(project / "build.json")
        if built["selection_rev"] != selected["selection_rev"] or any(plan_hash(project / name) != digest for name, digest in built["files"].items()):
            raise ValueError("stale built picture; rebuild score.js from the current selection before delivery")
    def selection_unchanged():
        if selected_revision and current_selection(project)["selection_rev"] != selected_revision:
            raise ValueError("selection changed during delivery; rebuild the acknowledged selection")
    out.mkdir(exist_ok=True)
    renders = project / "renders"
    if renders.resolve() != renders:
        raise ValueError("refusing a redirected render folder")
    renders.mkdir(exist_ok=True)
    preview = out / "preview" / (a.base + "_preview.mp4")
    preview.parent.mkdir(exist_ok=True)
    video, manifest = out / (a.base + ".mp4"), out / (a.base + "-delivery.json")
    sheet_image, gates_path = out / (a.base + "-sheet.jpg"), out / (a.base + "-gates.json")
    mix_path, mux_path = renders / (a.base + ".mix.wav"), renders / (a.base + ".mux.mov")
    for path in (video, manifest, preview, sheet_image, gates_path, mix_path, mux_path, renders / (a.base + ".proxy-1080.mp4")):
        if path.exists() or path.is_symlink():
            raise ValueError(f"refusing to overwrite {path}; choose a new base")
    revision = sound.picture_rev(project)
    checks = {}
    def check(name, *args):
        r = subprocess.run([sys.executable, str(TOOLS / "sound_mix.py"), name, *map(str, args)], capture_output=True, text=True)
        print(r.stdout, end="")
        checks[name] = {"exit_code": r.returncode, "output": r.stdout + r.stderr}
        if r.returncode:
            raise ValueError(f"{name} failed; delivery stopped")
    sheet_hash, sound_identity = None, None
    if a.mode == "final":
        sheet_path = project / "sound.json"
        if not sheet_path.is_file():
            raise ValueError("final requires sound.json; author a sheet, or migrate an old plan. Use picture-preview for picture notes")
        sheet_hash = sound.file_hash(sheet_path)
        sound_identity = sound.sound_identity(project)
        sheet = sound.sheet_of(project)
        if sheet.get("picture_rev") != revision:
            sound.stale(project)
            raise ValueError("final blocked by stale sound.json; review changed events and regenerate cues against this picture_rev")
        if not sheet.get("cues") and not str(sheet.get("empty_reason") or "").strip():
            raise ValueError("an explicitly empty final sheet requires empty_reason")
        check("check-sheet", project)
        check("check-mix", project)
    else:
        checks["sound"] = {"status": "not applicable", "reason": "picture-preview uses only the voice; sound.json is left alone"}
    def sound_unchanged():
        if sound_identity is None:
            return True
        return sound.sound_identity(project) == sound_identity and (not accepted or sound.sound_identity(source_project) == accepted["source_sound_identity"])
    if a.adopt_picture and not a.picture:
        raise ValueError("--adopt-picture requires --picture")
    render_seconds = 0.0
    if accepted:
        picture = accepted["picture"]
        render_manifest, bound = bind_stitched(project, accepted, a.base, revision)
    elif a.picture:
        picture = Path(a.picture).resolve()
        if a.adopt_picture:
            print("WARN adopting picture: this is a human assertion that the old render matches the current picture and media")
            bind_picture(project, picture, a.base, revision, adopted=True)
        render_manifest, bound = reuse_picture(project, picture, revision, a.fps, a.resolution)
    else:
        render_start = time.perf_counter()
        picture = render(project, a.base, a.fps, a.resolution)
        render_seconds = round(time.perf_counter() - render_start, 3)
        selection_unchanged()
        if sound.picture_rev(project) != revision:
            raise ValueError("picture inputs changed during render; no manifest or delivery can be trusted")
        render_manifest, bound = bind_picture(project, picture, a.base, revision)
    duration = float(sound.plan_of(project)["duration"])
    if abs(bound["picture_duration"] - duration) > max(0.1, 2 / bound["fps"]):
        raise ValueError("picture duration does not match plan.json")
    if sound.picture_rev(project) != revision or not sound_unchanged():
        raise ValueError("inputs changed after checks; rerun against stable inputs")
    sound.mix(project, str(mix_path), voice_only=a.mode == "picture-preview")
    run(["ffmpeg", "-v", "error", "-y", "-i", picture, "-i", mix_path, "-map", "0:v:0", "-map", "1:a:0",
         "-c:v", "copy", "-c:a", "pcm_s24le", "-t", str(duration), mux_path])
    # MOV carries the PCM mix to finish.py without an extra lossy audio encode.
    replay = None
    if accepted and not candidate and a.mode == "final" and DEDUP:
        import listening
        replay = listening.reuse(source_project, accepted, sound_identity, mix_path, mux_path, video)
    if replay:
        listening.finish.sheet(video, sheet_image)
    else:
        run([sys.executable, TOOLS / "finish.py", mux_path, video, "--sheet", sheet_image])
    phone_copy = PhoneCopy(video, preview, bound["width"])  # made while the checks below run; kept only if they all pass
    try:
        gated = video
        if accepted and bound["width"] > 1080:  # gates.py's bands are 1080x1920 pixels
            gated = accepted["proxy"] = final_path.proxy_of(video, renders / (a.base + ".proxy-1080.mp4"))
        gate_cmd = [sys.executable, str(TOOLS / "gates.py"), str(gated), "--band", "0,0,1080,900", "--pack", "editorial", "--json", str(gates_path)]
        gated_sha = sound.file_hash(gated) if DEDUP and accepted else None  # the bytes gates.py is about to read
        gate = subprocess.run(gate_cmd, capture_output=True, text=True)
        if gate.returncode not in (0, 1, 2) or not gates_path.is_file():
            raise ValueError(f"gates.py could not run: {gate.stderr}")
        g = json.loads(gates_path.read_text(encoding="utf8"))
        if gated_sha:
            # for final_path.check_delivered: band and pack as gate_cmd above; output.o6_gates hashes its file again before it uses this
            accepted["gates"] = {"sha256": gated_sha, "args": {"band": "0,0,1080,900", "pack": "editorial"}, "report": g}
        # HOUSE.md makes motion findings warn-only. Audio/black findings still block delivery.
        blocking = [f for f in g["findings"] if f["check"] in ("black", "audio", "loudness", "true-peak")]
        checks["gates"] = {"exit_code": gate.returncode, "report": str(gates_path), "verdict": g["verdict"], "findings": g["findings"], "blocking": blocking}
        report = {"mode": a.mode, "status": "checking", "picture": str(picture), "picture_sha256": bound["picture_sha256"],
                  "hyperframes_invoked": not bool(a.picture or accepted), "render_elapsed_seconds": render_seconds,
                  "picture_rev": revision, "render_manifest": str(render_manifest), "sound_sheet_sha256": sheet_hash,
                  "sound_sheet": str(project / "sound.json") if sheet_hash else None, "sound_identity": sound_identity, "mix": str(mix_path),
                  "output": str(video), "output_sha256": sound.file_hash(video), "duration": duration,
                  "width": bound["width"], "height": bound["height"], "fps": bound["fps"],
                  "source_swaps": swaps, "checks": checks}
        if replay:
            report["listening_master"] = replay
        if accepted:
            approval = accepted.get("approval") or {}
            derivative = accepted["derivative"]
            report.update(composition_rev=accepted["record"]["composition_rev"], lock_revision=accepted["record"]["lock_revision"], profile=accepted["profile"], bundle=str(accepted["home"]), project=str(project),
                          approval={k: approval.get(k) for k in ("approved_file_sha256", "composition_rev", "lock_revision", "result", "created")} if approval else None,
                          derivative=None if not derivative else {k: derivative[k] for k in ("base_composition_rev", "source_edits", "swaps", "sound")},
                          frame_map=None if not derivative else {k: v for k, v in derivative["frame_map"].items() if k != "beats"},
                          sound_audition="UNVERIFIED until Chase listens")
        write_json(manifest, report)
    except BaseException:
        phone_copy.drop()
        raise
    try:
        if blocking:
            raise ValueError(f"gates failed: {blocking}")
        for finding in g["findings"]:
            print(f"WARN gates {finding['check']}: {finding['msg']}")
        check("check-media", video, "--manifest", manifest)
        if accepted:
            output = final_path.check_delivered(accepted, video)
            checks["output"] = {"status": output["status"], "report": output.get("path"), "waived": output.get("waived", []), "coverage": output["checks"].get("O7"),
                                "statuses": {k: c["status"] for k, c in output["checks"].items()}}
            print(f"output check on the delivered file: {output['status']}")
            if output["status"] == "FAIL":
                raise ValueError(f"the output check failed on the delivered file: {output.get('path')}")
        selection_unchanged()
        if sound.picture_rev(project) != revision or sound.file_hash(picture) != bound["picture_sha256"] or not sound_unchanged():
            raise ValueError("inputs changed during delivery; rerun against stable inputs")
        phone_copy.wait()  # started after finish.py, so by now it is usually written
        report.update(status=checks["output"]["status"] if accepted else "PASS", preview=str(preview), preview_sha256=sound.file_hash(preview))
    except Exception as e:
        phone_copy.drop()
        report.update(status="FAIL", error=str(e))
        raise
    except BaseException:
        phone_copy.drop()
        raise
    finally:
        write_json(manifest, report)
    if publish is not None:
        confirm = None
        if accepted:
            def confirm():
                final_path.recheck_delivery(source_project, accepted)
            confirm()
        _publish(out, publish, a.base, report, confirm=confirm)
        video, manifest = publish / video.name, publish / manifest.name
    print(f"{report['status']} delivered {video}; manifest {manifest}")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("project")
    ap.add_argument("base")
    ap.add_argument("--mode", required=True, choices=["picture-preview", "final"])
    ap.add_argument("--picture")
    ap.add_argument("--adopt-picture", action="store_true")
    ap.add_argument("--stitched", help="a stitched.mp4 from tools/beat_review/final.py build")
    ap.add_argument("--expected", help=argparse.SUPPRESS)
    ap.add_argument("--fps", type=float)
    ap.add_argument("--resolution", choices=["portrait", "portrait-4k", "landscape", "landscape-4k", "square", "square-4k"])
    ap.add_argument("--source-swap", action="append", nargs="+", default=[])
    ap.add_argument("--candidate", action="store_true", help="tools/beat_review/prefinal.py only: a final candidate before his click, into --out")
    ap.add_argument("--out", help="with --candidate: work/<id>/prefinal/<candidate>/ (never out/)")
    a = ap.parse_args()
    try:
        sys.exit(deliver(a))
    except (ValueError, KeyError, OSError, StopIteration, subprocess.CalledProcessError) as e:
        print(f"FAIL {e}", file=sys.stderr)
        sys.exit(1)
