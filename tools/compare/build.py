"""Build an offline audition. No writes in projects, no decisions or network calls.

Supply a JSON file and an optional destination under out/. Each section
takes two or more clips (file, title, detail, optional fx audio), optional alternate
button text (label and detail) for a matched secondary track, and optional regions
[title, start, end]. File names are relative to the repository. Each comparison
uses one orientation, 1080x1920 for Shorts or 1920x1080 for long form.
"""
import argparse
from pathlib import Path
import hashlib
import json
import shutil
import subprocess
import tempfile
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def media(*args):
    return subprocess.run([str(a) for a in args], check=True, capture_output=True).stdout


def probe(video):
    data = json.loads(media("ffprobe", "-v", "error", "-show_streams", "-of", "json", video))
    streams = {s["codec_type"]: s for s in data["streams"]}
    v = streams["video"]
    geometry = (v["width"], v["height"])
    if geometry not in {(1080, 1920), (1920, 1080)} or "audio" not in streams:
        raise ValueError(f"expected a 1080p portrait or landscape video with audio: {video.name}")
    return int(v["nb_frames"]), float(v["duration"]), geometry[0] > geometry[1]


def waveform(path):
    buf = media("ffmpeg", "-v", "error", "-i", path, "-vn", "-f", "f32le", "-ac", 1, "-ar", 8000, "-")
    x = np.abs(np.frombuffer(buf, dtype="<f4"))
    if len(x) < 176:
        raise ValueError("audio is empty or too short to compare")
    return [round(float(np.max(part))**.6 * 100) for part in np.array_split(x, 176)]


def signature(file):
    h = hashlib.sha256()
    with file.open("rb") as f:
        for chunk in iter(lambda: f.read(524288), b""):
            h.update(chunk)
    return h.hexdigest()


def bundle(definition, dest):
    for face, weight in (("inter", 500), ("inter", 700), ("jetbrains-mono", 500)):
        source = ROOT / "node_modules/@fontsource" / face
        file = f"{face}-latin-{weight}-normal.woff2"
        shutil.copy2(source / "files" / file, dest / file)
        shutil.copy2(source / "LICENSE", dest / (face + "-license.txt"))
    sections = json.loads(definition.read_text(encoding="utf-8-sig"))
    if not isinstance(sections, list) or not sections:
        raise ValueError("expected at least one comparison")
    copies = {}
    for i, section in enumerate(sections):
        if not isinstance(section, dict) or not isinstance(section.get("clips"), list):
            raise ValueError("each comparison needs a list of clips")
        section.setdefault("name", f"Comparison {i + 1}")
        section.setdefault("question", "Which version works better?")
        section.setdefault("desc", "Switch versions at the same frame.")
        if not isinstance(section["name"], str) or not section["name"].strip():
            raise ValueError("use a non-empty section name")
        timing = None
        for n, clip in enumerate(section["clips"]):
            if not isinstance(clip, dict) or not isinstance(clip.get("file"), str):
                raise ValueError("each option needs a local MP4 file")
            clip.setdefault("title", f"Option {n + 1}")
            clip.setdefault("detail", "")
            source = (ROOT / clip["file"]).resolve()
            if not source.is_relative_to(ROOT) or source.suffix != ".mp4":
                raise ValueError("expected local MP4")
            if source not in copies:
                target = dest / f"clip-{i}-{n}.mp4"
                shutil.copyfile(source, target)
                copies[source] = target, probe(target), waveform(target), signature(target)
            target, dims, wave, sha = copies[source]
            if timing and dims != timing:
                raise ValueError(f"picture timing or orientation mismatch for {source}")
            timing = dims
            clip.update(file=target.name, wave=wave, sha=sha)
            if clip.get("fx"):
                fx = (ROOT / clip["fx"]).resolve()
                if not fx.is_relative_to(ROOT) or fx.suffix != ".m4a":
                    raise ValueError("expected local M4A")
                solo = dest / f"solo-{i}-{n}.mp4"
                media("ffmpeg", "-v", "error", "-nostdin", "-i", target, "-i", fx,
                      "-map", "0:v:0", "-map", "1:a:0", "-c", "copy", "-movie_timescale", "48000", "-movflags", "+faststart", solo)
                if probe(solo) != timing:
                    raise ValueError("solo video timing changed")
                clip.update(fx=solo.name, fx_wave=waveform(solo), fx_sha=signature(solo))
        if not timing or len(section["clips"]) < 2:
            raise ValueError("use two or more options")
        section.update(frames=timing[0], duration=timing[1], wide=timing[2])
        for label, start, end in section.get("regions", []):
            if not (0 <= start < end <= timing[1]+.001):
                raise ValueError(f"invalid region {label}")
    data = json.dumps(sections, ensure_ascii=False).replace("<", "\\u003c")
    template = (HERE / "player.html").read_text(encoding="utf8")
    (dest / "index.html").write_text(template.replace("/* CLIPS */[]", data), encoding="utf8")
    (dest / "media.json").write_text(json.dumps(sections, indent=2), encoding="utf8")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("spec", type=Path, help="JSON comparison definition")
    ap.add_argument("--out", type=Path, default=ROOT / "out/comparison")
    a = ap.parse_args()
    dest = a.out.resolve()
    if dest.exists() or dest == ROOT / "out" or not dest.is_relative_to(ROOT / "out"):
        ap.error("select an unused folder under out/")
    dest.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".audition-") as tmp:
        staging = Path(tmp) / "preview"
        staging.mkdir()
        bundle(a.spec, staging)
        staging.rename(dest)
    print(dest / "index.html")


if __name__ == "__main__":
    main()
