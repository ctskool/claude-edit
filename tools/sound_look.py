"""Sound-only rounds for Sky and Blueprint. No HyperFrames or GPU use.

Run via the project's short.py sound. Rebuild in staging to prove that nothing the browser would
read changed except the cue stem. Reuse *both* the current review stream and the retained master,
even if review and master were encoded differently. The player sees a new, unapproved file.
"""
import os
from pathlib import Path
import re
import shutil
import tempfile
from types import SimpleNamespace
import uuid

from cut_binding import require_review
import edit_evidence as ev
import edit_files
import finish
import look_player as lp
import project as state
import sound_audition as audition

STEM = "assets/cues.wav"


def delivered(out, pic, marker, receipt):
    """Check the prior delivery against the loaded inputs. Only the spec may already contain new cue choices."""
    spec = receipt.get("spec")
    if (receipt.get("stage") != "done" or receipt.get("schema") != 3 or spec not in ("1080p30", "4k30")
            or not isinstance(receipt.get("output"), dict)):
        raise lp.Refused("need the completed V3 delivery receipt before revising an approved mix")
    inputs = ev.inputs(out, pic["file_sha256"], spec)
    inputs["look_spec"] = marker["spec_sha256"]
    if (receipt.get("inputs") != inputs
            or ev.check_output(ev.recorded_file(out, receipt), receipt["output"], True) != "verified"):
        raise lp.Refused("the prior delivery or its inputs changed, check the receipt before revising sound")


def baseline(spec, engine, *, from_sha=None):
    """Only the bound whole render of this project, with a current picture approval, can be reused."""
    out = lp.project_of(spec)
    home = out.parents[1]
    if not getattr(spec, "SOUND_V3", False):
        raise lp.Refused("this pass needs SOUND_V3 = True")
    if not spec.SOUNDS and (spec.SOUNDS != [] or from_sha is None):
        raise lp.Refused("removing all cues needs SOUNDS = [] and sound --from <full current review SHA-256>")
    marker = lp.composition(out, editing_sound=True)
    if (not marker or marker.get("schema") != 3 or marker.get("engine") != engine or marker.get("name") != spec.NAME
            or marker.get("spec") != str(Path(spec.__file__).resolve())
            or Path(spec.__file__).resolve().parent != out or not marker.get("audio_inputs") or not marker.get("spec_sha256")):
        raise lp.Refused("need a current V3 picture built from this project's own local spec")
    pic = ev.latest(home)
    if not pic or pic["source"] != "current" or pic["status"] == "FAIL" or pic["composition_rev"] != marker["composition_rev"]:
        raise lp.Refused("need the matching review picture with no unresolved render failure")
    if from_sha is not None and from_sha != pic["file_sha256"]:
        raise lp.Refused("--from must match the full current review SHA-256")
    if not lp.valid_timing(out, pic, marker):
        raise lp.Refused("the approved beat timing changed")
    review = ev.inside(home / "beat", f"stitched/{pic['stitched']}/review.mp4")
    render = out / "renders"
    rec = ev.object_at(render / lp.BIND)
    if (not lp.promote_enabled() or rec.get("schema") != 1 or rec.get("picture_sha256") != pic["file_sha256"]
            or lp.file_hash(review) != pic["file_sha256"]):
        raise lp.Refused("no retained review/master pair for this picture")
    # A second sound note may arrive on a derivative of the approved silent picture. The same
    # PICTURE_OK still authorizes preparing cues, never the final or another picture.
    source = rec.get("sound_source", pic["file_sha256"])
    if not isinstance(source, str) or not re.fullmatch(r"[a-f0-9]{64}", source):
        raise lp.Refused("invalid source picture in the sound binding")
    ok = ev.object_at(home / "beat" / "approvals" / f"picture-ok-{source[:16]}.json")
    if not ev.picture_ok(ok, {**pic, "file_sha256": source}):
        raise lp.Refused("need Chase's picture approval before adding sound")
    require_review(home, verify=from_sha is not None)
    notes = state.open_items(home, pic)
    if notes["picture"] or notes["frozen"]:
        raise lp.Refused("this picture has open or in-progress visual notes")
    decision = ev.approval_of(home, pic)
    receipt = ev.object_at(home / "beat/approvals" / f"final-{pic['file_sha256'][:16]}.json")
    if decision == "approved":
        if from_sha is None:
            raise lp.Refused("revising an approved mix needs sound --from <full current review SHA-256>")
        delivered(out, pic, marker, receipt)
    elif receipt or decision in ("failed", "reconcile", "blocked", "running", "error"):
        raise lp.Refused("picture has a prior delivery without active approval, is in review checks, or blocked")
    whole = ev.inside(render, rec["whole"])
    if lp.file_hash(whole) != rec["whole_sha256"] or rec["frames"] != round(spec.END * 30):
        raise lp.Refused("retained master changed or no longer fits the edit")
    if lp.render_inputs(out) != rec["inputs"] or lp.render_tools() != rec["tools"]:
        raise lp.Refused("an input or rendering tool changed since the last render")
    return rec, review, whole, source


def unchanged_candidate(before, staged):
    values = lp.render_inputs(staged)
    moved = sorted(k for k in set(before) | set(values) if k != STEM and values.get(k) != before.get(k))
    if moved or STEM not in values:
        raise lp.Refused(f"visual or voice inputs changed: {', '.join(moved[:5]) or STEM}")
    if before.get(STEM) == values[STEM]:
        raise lp.Refused("the new cue stem is identical, the existing review stands")
    return values


def fresh_preview(preview, approvals, *, voice_only):
    """An exact reversion must not inherit a prior decision or overwrite its final receipt."""
    def historical(path):
        tag = lp.file_hash(path)[:16]
        return (any(approvals.glob(f"*{tag}.json"))
                or (voice_only and any((approvals.parent / "stitched").glob(f"{lp.PROFILE}-{tag}*"))))

    if historical(preview):
        fresh = preview.with_name("revision.mp4")
        audition.ff("-i", preview, "-map", "0:v:0", "-map", "0:a:0", "-c", "copy",
                    "-metadata", f"comment=Sound review {uuid.uuid4().hex}",
                    "-movie_timescale", "48000", "-movflags", "+faststart", fresh)
        if historical(fresh):
            raise lp.Refused("could not separate this review from an earlier decision")
        return fresh
    return preview


def publish(spec, build, engine, *, from_sha=None):
    out = lp.project_of(spec)
    home, render = out.parents[1], out / "renders"
    if (home != state.project_home(lp.ROOT, home.name) or out.name != engine
            or render.resolve() != render or (home / "beat").resolve() != home / "beat"):
        raise lp.Refused("sound-only needs a local, unfrozen project")
    approvals = home / "beat/approvals"
    if approvals.resolve() != approvals:
        raise lp.Refused("sound-only needs local approval records")
    with (edit_files.exclusive(home / "beat/sound.lock"),
          edit_files.exclusive(approvals / ".worker.lock", timeout=0),
          edit_files.exclusive(approvals / ".launch.lock")):
        if any(ev.object_at(p).get("stage") not in ("done", "error", "after sound")
               for p in approvals.glob("final-*.json")):
            raise lp.Refused("a final is queued or unfinished, check its status before revising sound")
        rec, review, whole, source = baseline(spec, engine, from_sha=from_sha)
        spec_hash = lp.file_hash(spec.__file__)
        with tempfile.TemporaryDirectory(dir=render, prefix="audio-") as d:
            tmp = Path(d)
            candidate = tmp / "candidate"
            build(SimpleNamespace(**{**vars(spec), "OUT": candidate}))
            expected = unchanged_candidate(rec["inputs"], candidate)
            if bool((candidate / "sound.txt").read_text(encoding="utf8").strip()) != bool(spec.SOUNDS):
                raise lp.Refused("the staged cue list does not match the requested sound pass")
            wav, raw, preview = tmp / "mix.wav", tmp / "review.mov", tmp / "review.mp4"
            master = tmp / "sound.mov"
            audition.mix_stem(candidate / "assets/voice.m4a", candidate / STEM, spec.END, wav)
            audition.put_audio(review, wav, raw)
            finish.loudnorm(str(raw), str(preview))
            preview = fresh_preview(preview, approvals, voice_only=not spec.SOUNDS)
            audition.measures(preview)
            audition.put_audio(whole, wav, master)
            if audition.video_fingerprint(whole) != audition.video_fingerprint(master):
                raise lp.Refused("the retained master video packets changed")
            if lp.probe(master) != (30, rec["frames"], True):
                raise lp.Refused("the sounded master does not match the reviewed frame count")
            if baseline(spec, engine, from_sha=from_sha)[0] != rec or lp.file_hash(spec.__file__) != spec_hash:
                raise lp.Refused("sources changed during the audio pass")
            # Index and assets other than cues are untouched. The current revision pointer is
            # replaced last, after checks, just like a first player load. Keep previous files on error.
            protected = (out / STEM, out / "sound.txt", out / "plan.json", out / lp.MARK, render / lp.BIND)
            active = approvals / "active.json"
            if active.is_file():
                protected += (active,)
            backups = {}
            for file in protected:
                if file.resolve() != file:
                    raise lp.Refused(f"refusing a linked destination {file.name}")
                backup = tmp / f"{file.name}.backup"
                shutil.copy2(file, backup)
                backups[file] = backup
            digest = lp.file_hash(master)
            dest = render / f"sound-{digest}.mov"
            if dest.resolve() != dest or (dest.exists() and lp.file_hash(dest) != digest):
                raise lp.Refused("the retained sound master changed")
            try:
                if not dest.exists():
                    os.replace(master, dest)
                os.replace(candidate / STEM, out / STEM)
                os.replace(candidate / "sound.txt", out / "sound.txt")
                if lp.render_inputs(out) != expected:
                    raise lp.Refused("inputs changed before audio publication")
                binding = {**rec, "whole": dest.name, "whole_sha256": digest,
                           "inputs": expected, "picture_sha256": lp.file_hash(preview), "sound_source": source}
                edit_files.write_json(render / lp.BIND, binding)
                if active in backups:
                    active.unlink()
                folder = lp.load(spec, preview, engine, unchanged_video_of=rec["picture_sha256"])
            except BaseException:
                for file, backup in backups.items():
                    os.replace(backup, file)
                raise
    print("Sound ready for listening. Verified the original video packets and timing in both streams.")
    return folder
