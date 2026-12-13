"""Mastered listening derivatives. A cache hit can only replace loudnorm, never picture or gates."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import wave

import edit_evidence as ev
from edit_files import write_json
import finish
import sound_mix


def revision(project, picture_sha, sheet):
    """Bind the same voice, timing, sheet and mastering code from listen through delivery.

    Records from an incomplete workspace may have no local voice or duration. They
    cannot match a playable revision. Only inputs() can start an actual audition.
    """
    project = Path(project).resolve()
    voice = Path(sound_mix.voice_of(project)).resolve()
    if not voice.is_relative_to(project):
        raise ValueError("voice must exist inside the reviewed project")
    return {"picture": picture_sha, "sound": sheet, "voice": ev.sha(voice) if voice.is_file() else None,
            "duration": ev.object_at(project / "plan.json").get("duration"), "recipe": 2,
            "mixer": ev.sha(sound_mix.__file__), "master": ev.sha(finish.__file__)}


def mix_id(project, picture_sha, sound):
    """Same ID as X-Review-Mix. Use the cue bytes captured by this caller."""
    return ev.digest(revision(project, picture_sha, ev.digest(sound)))


def inputs(project, picture_sha, sheet):
    binding = revision(project, picture_sha, sheet)
    if not binding["voice"]:
        raise ValueError("voice must exist inside the reviewed project")
    if binding["duration"] is None:
        raise ValueError("the plan needs a duration for a listening preview")
    return binding


def snapshot(project, picture, binding, scratch):
    """The mixer must never re-open a live sheet or cue between two identity checks."""
    project, scratch = Path(project).resolve(), Path(scratch).resolve()
    local = scratch / "source"
    local.mkdir()
    media = scratch / "review.mp4"
    shutil.copyfile(picture, media)
    if ev.sha(media) != binding["picture"]:
        raise ValueError("review changed during listening snapshot")
    write_json(local / "plan.json", {"duration": binding["duration"]})
    voice = Path(sound_mix.voice_of(project)).resolve()
    if not voice.is_relative_to(project):
        raise ValueError("listening voice left the project")
    # A minimal audio tag prevents any absolute path in historical HTML from escaping the snapshot.
    ext = voice.suffix if voice.suffix[1:].isalnum() else ".m4a"
    narrator = local / ("voice" + ext)
    shutil.copyfile(voice, narrator)
    (local / "index.html").write_text(f'<audio id="voice" src="{narrator.name}"></audio>', encoding="utf8")
    if binding["sound"] is not None:
        sheet = (project / "sound.json").read_bytes()
        (local / "sound.json").write_bytes(sheet)
        copied = set()
        for cue in json.loads(sheet)["cues"]:
            name = cue["file"]
            if name in copied:
                continue
            source, dest = ev.inside(project, name), ev.inside(local, name)
            if dest.resolve() != dest or dest.exists():
                raise ValueError(f"ambiguous listening cue path: {name}")
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, dest)
            copied.add(name)
        if ev.digest(sound_mix.sound_identity(local)) != binding["sound"]:
            raise ValueError("sound sheet or cue changed during listening snapshot")
    if inputs(local, binding["picture"], binding["sound"]) != binding:
        raise ValueError("listening sources changed during snapshot")
    return local, media


def target(project, binding, *, create=False):
    folder = Path(project).resolve().parents[1] / "beat" / "sound-preview"
    # Windows can return an extended path prefix if a missing parent appears
    # mid-resolve. The two listening jobs normally race to create this folder.
    if folder.parent.resolve() != folder.parent:
        raise ValueError("listening cache must be local to the review")
    if create:
        folder.mkdir(exist_ok=True)
    path = folder / (ev.digest(binding) + ".mp4")
    if folder.resolve() != folder or any(file.is_symlink() or (file.exists() and file.resolve() != file)
                                         for file in (path, path.with_suffix(".json"))):
        raise ValueError("listening cache must be local to the review")
    return path


def read(path, binding, *, mix=None):
    try:
        data = ev.object_at(path.with_suffix(".json"))
        if (data.get("inputs") != binding or not isinstance(data.get("output"), dict)
                or (mix is not None and ev.sha(mix) != data.get("pcm_sha256"))
                or ev.check_output(path, data["output"], True) != "verified"):
            return None
        return data
    except (OSError, ValueError, TypeError):
        return None


def save(path, binding, pcm, built):
    # The receipt is last. A stopped job cannot leave a usable partial file.
    output = ev.output_record(built)
    os.replace(built, path)
    write_json(path.with_suffix(".json"), {"inputs": binding, "pcm_sha256": ev.sha(pcm),
                                           "output": {**output, "name": path.name}})


def reuse(project, accepted, sound, pcm, picture, video):
    """Remux a verified listening track on the actual final picture. Any doubt uses normal mastering."""
    if not accepted or not sound or accepted.get("derivative"):
        return None
    picture_sha = (accepted.get("approval") or {}).get("approved_file_sha256")
    if not picture_sha:
        return None
    try:
        binding = inputs(project, picture_sha, ev.digest(sound))
        path = target(project, binding)
        data = read(path, binding, mix=pcm)
        if not data:
            return None
        with tempfile.TemporaryDirectory(dir=video.parent, prefix=".audio-") as tmp:
            # Read the approved audio from a private snapshot even if the cache changes.
            src, result = Path(tmp) / "preview.mp4", Path(tmp) / "master.mp4"
            shutil.copyfile(path, src)
            if ev.sha(src) != data["output"]["sha256"]:
                return None
            with wave.open(str(pcm), "rb") as audio:
                if audio.getframerate() != 48000:
                    return None
                samples = audio.getnframes()
            subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-n", "-i", str(picture), "-i", str(src),
                            "-map", "0:v:0", "-map", "1:a:0", "-c", "copy", "-movie_timescale", "48000",
                            "-movflags", "+faststart", str(result)], check=True, timeout=180, capture_output=True)
            clock = finish.check_timing(result)
            if (clock["start_samples"] or clock["duration_samples"] != samples or clock["end_samples"] != samples
                    or ev.sha(pcm) != data["pcm_sha256"]):
                return None
            os.link(result, video)
        return {"preview_sha256": data["output"]["sha256"], "pcm_sha256": data["pcm_sha256"]}
    except (ValueError, KeyError, TypeError, OSError, EOFError, wave.Error, subprocess.SubprocessError):
        if video.exists():
            raise
        return None
