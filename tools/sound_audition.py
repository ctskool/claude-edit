"""Compare two sound treatments on the same picture without a render or changes to the player.

Kit: python -B tools/sound_audition.py <project> <picture.mp4> <fresh_dir> --sheet-a <baseline.json>
Look: use --stem-a <baseline.wav> instead. B comes from the project's current sound.json or cues.wav.
Use --choices-b <file.json> to build B from an alternate cue brief without changing the project.
Each pair uses one clean narration, the normal delivery master and the exact original encoded video.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace

import numpy as np

import finish
import sound_mix as sm


def ff(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-n", *map(str, args)], check=True)


def video_fingerprint(path):
    """Hash every encoded packet together with its PTS, DTS, duration and length in order."""
    cmd = ["ffprobe", "-v", "error", "-select_streams", "v:0",
           "-show_entries", "packet=pts_time,dts_time,duration_time,size,data_hash",
           "-show_data_hash", "sha256", "-of", "csv=p=0", str(path)]
    rows = subprocess.run(cmd, capture_output=True, check=True).stdout.splitlines()
    if not rows or not all(b"SHA256:" in row for row in rows):
        raise ValueError(f"missing or unreadable video packets in {path}")
    return {"packets": len(rows), "timed_packets_sha256": hashlib.sha256(b"\n".join(rows)).hexdigest()}


def loudness(path):
    err = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-vn",
                          "-af", "ebur128=peak=true:framelog=quiet", "-f", "null", "-"],
                         capture_output=True, text=True, check=True).stderr
    levels = re.findall(r"I:\s+(-?(?:[\d.]+|inf)) LUFS", err)
    peaks = re.findall(r"Peak:\s+(-?(?:[\d.]+|inf)) dBFS", err)
    if not levels or not peaks:
        raise ValueError(f"could not measure {Path(path).name}")
    return float(levels[-1]), float(peaks[-1])


def peak_time(path):
    """Locate a replay point, in seconds from audio start. The existing true-peak meter decides."""
    audio = [s for s in sm.probe(path)["streams"] if s["codec_type"] == "audio"]
    if len(audio) != 1 or audio[0].get("channels") not in (1, 2):
        raise ValueError("use one mono or stereo audio stream")
    channels = audio[0]["channels"]
    rate = 4 * sm.SR
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", str(path), "-map", "0:a:0",
           "-af", f"aresample={rate}", "-f", "f32le", "-"]
    # Keep channels separate. A stereo spike can disappear in a mono fold.
    top, index, offset = 0.0, None, 0
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
        while block := proc.stdout.read(4 * channels * rate):
            values = np.abs(np.frombuffer(block, dtype="<f4"))
            i = int(values.argmax())
            if not np.isfinite(values[i]) or len(values) % channels:
                raise ValueError("invalid peak scan samples")
            if values[i] > top:
                top, index = values[i], (offset + i) // channels
            offset += len(values)
        if proc.wait() or index is None:
            raise ValueError("could not locate a peak in the audio")
    return index / rate


def measures(path):
    info = sm.probe(path)
    if len([s for s in info["streams"] if s["codec_type"] == "audio"]) != 1:
        raise ValueError("expected exactly one audio stream")
    lu, peak = loudness(path)
    if not math.isfinite(lu) or abs(lu + 14) > 1 or not math.isfinite(peak) or peak > -1.5:
        detail = ""
        if math.isfinite(peak) and peak > -1.5:
            try:
                detail = f". Replay near {peak_time(path):.3f} s from audio start with the clean voice and cues"
            except (OSError, ValueError, KeyError, subprocess.SubprocessError):
                pass  # A failed replay hint must not change or hide the meter failure.
        raise ValueError(f"{Path(path).name} master outside house limits at {lu:.1f} LUFS, {peak:.1f} dBTP{detail}")
    return {"integrated_lufs": lu, "true_peak_dbtp": peak, "duration": float(info["format"]["duration"])}


def to_picture(seconds):
    """Use an exact-length first input. Padding after a sparse mix can end on the last cue or run on."""
    samples = round(seconds * sm.SR)
    if samples <= 0:
        raise ValueError("expected a positive picture duration")
    return (f";anullsrc=channel_layout=stereo:sample_rate={sm.SR},atrim=end_sample={samples},"
            "aformat=sample_fmts=fltp[clock];[clock][m]amix=inputs=2:normalize=0:duration=first:dropout_transition=0")


def mix_stem(voice, stem, seconds, wav):
    """Wash out no voice detail. Always return to the original voice, never stack on a prior master."""
    for source in [voice, stem]:
        if abs(float(sm.probe(source)["format"]["duration"]) - seconds) > .1:
            raise ValueError(f"{Path(source).name} is not coextensive with the picture")
    graph = ("[0:a]aresample=48000,aformat=channel_layouts=stereo[v];"
             "[1:a]aresample=48000,aformat=channel_layouts=stereo[c];"
             "[v][c]amix=inputs=2:normalize=0:dropout_transition=0[m]")
    ff("-i", voice, "-i", stem, "-filter_complex", graph + to_picture(seconds) + "[out]",
       "-map", "[out]", "-t", seconds, "-c:a", "pcm_f32le", wav)


def mix_sheet(project, sheet, voice, seconds, wav):
    if sm.check_sheet(project, candidate=sheet):
        raise ValueError("sheet failed placement checks")
    args, graph = sm.cue_graph(sheet["cues"], project, voice)
    ff(*args, "-filter_complex", graph + to_picture(seconds) + "[pad]", "-map", "[pad]", "-t", seconds,
       "-c:a", "pcm_f32le", wav)


def put_audio(src, wav, mov):
    """Lossless intermediate. No video filter, codec transform or audio generation."""
    ff("-i", src, "-i", wav, "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "copy", mov)


def verify_audio(path, seconds):
    timing = finish.check_timing(path)
    expected = round(seconds * timing["sample_rate"])
    if timing["start_samples"] != 0 or timing["end_samples"] != expected or timing["duration_samples"] != expected:
        raise ValueError(f"{Path(path).name} does not match the picture's {expected} audio samples")
    return expected


def effects_track(project, path, sheet, seconds, output):
    """Solo exact cues with a common +6 dB audition gain. No normalization by treatment."""
    if sheet:
        choices = json.loads(path.read_text(encoding="utf-8-sig"))
        if sm.check_sheet(project, candidate=choices):
            raise ValueError("cue-only export requires a checked sheet")
        args, graph = sm.cue_graph(choices["cues"], project)
    else:
        args, graph = ["-i", path], "[0:a]aresample=48000,aformat=channel_layouts=stereo[m]"
    ff(*args, "-filter_complex", graph + to_picture(seconds) + ",volume=6dB[fx]", "-map", "[fx]",
       "-t", seconds, "-ar", "48000", "-c:a", "aac", "-b:a", "256k", "-movie_timescale", "48000",
       "-movflags", "+faststart", output)
    verify_audio(output, seconds)
    _, peak = loudness(output)
    if peak >= 0:
        raise ValueError("solo effects would clip, audition the full mix without --effects")
    return {"fx_sha256": sm.file_hash(output), "fx_gain_db": 6,
            "fx_true_peak_dbtp": peak if math.isfinite(peak) else None}


def candidate(project, choices, sheet, voice, seconds, tmp):
    """Build a private treatment from data. Never run a historical project spec or write into the project."""
    import sound_design as design
    brief = json.loads(choices.read_text(encoding="utf-8-sig"))
    if sheet:
        result = design.compose(project, brief)
        path = tmp / "candidate.json"
        path.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf8")
    else:
        if not isinstance(brief, dict) or set(brief) != {"actions"} or not isinstance(brief["actions"], list):
            raise ValueError("a look comparison needs an actions list")
        path = tmp / "candidate.wav"
        spec = SimpleNamespace(WORDS=project.parents[1] / "words.json", END=seconds, SOUNDS=brief["actions"])
        design.look_stem(spec, path, voice_path=voice)
    return path


def audition(project, picture, destination, *, sheet_a=None, stem_a=None, choices_b=None, effects=False):
    project, picture, destination = (Path(p).resolve() for p in (project, picture, destination))
    if destination.exists() or destination.is_relative_to(project):
        raise ValueError("use a fresh folder outside the composition")
    start = time.perf_counter()
    voice = Path(sm.voice_of(project)).resolve()
    if not voice.is_relative_to(project):
        raise ValueError("voice must be inside this composition")
    video = video_fingerprint(picture)
    voice_sha = sm.file_hash(voice)
    seconds = float(next(s["duration"] for s in sm.probe(picture)["streams"] if s["codec_type"] == "video"))
    if abs(float(sm.probe(voice)["format"]["duration"]) - seconds) > .1:
        raise ValueError("narration duration does not match the picture")
    if bool(sheet_a) == bool(stem_a):
        raise ValueError("choose one of --sheet-a or --stem-a")
    if sheet_a:
        paths = {"A": Path(sheet_a), "B": project / "sound.json"}
    else:
        paths = {"A": Path(stem_a), "B": project / "assets" / "cues.wav"}
    manifest = {"mode": "sheet" if sheet_a else "stem", "voice_sha256": voice_sha,
                "video": video, "duration": seconds, "treatments": {}}
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as d:
        root = Path(d)
        release = root / "pair"
        release.mkdir()
        if choices_b:
            choices = Path(choices_b)
            manifest["choices_b_sha256"] = sm.file_hash(choices)
            paths["B"] = candidate(project, choices, bool(sheet_a), voice, seconds, root)
        for side, path in paths.items():
            timer = time.perf_counter()
            wav, raw = root / f"{side}.wav", root / f"{side}.mov"
            mp4, m4a = release / f"{side}.mp4", release / f"{side}.m4a"
            digest = sm.file_hash(path)
            if sheet_a:
                mix_sheet(project, json.loads(path.read_text(encoding="utf-8-sig")), voice, seconds, wav)
            else:
                mix_stem(voice, path, seconds, wav)
            put_audio(picture, wav, raw)
            finish.loudnorm(str(raw), str(mp4))
            ff("-i", mp4, "-vn", "-c:a", "copy", "-movie_timescale", "48000", "-movflags", "+faststart", m4a)
            verify_audio(m4a, seconds)
            if video_fingerprint(mp4) != video:
                raise ValueError("video packets or timing changed")
            m = measures(mp4)
            m["audio_samples"] = verify_audio(mp4, seconds)
            if effects:
                m.update(effects_track(project, path, bool(sheet_a), seconds, release / f"{side}-fx.m4a"))
            manifest["treatments"][side] = {
                "source_sha256": digest, "video_verified": True, "mp4_sha256": sm.file_hash(mp4),
                "audio_sha256": sm.file_hash(m4a), **m, "build_s": round(time.perf_counter() - timer, 3)}
        if choices_b and manifest["choices_b_sha256"] != sm.file_hash(choices):
            raise ValueError("choices changed while audition was building")
        if (sm.file_hash(voice) != voice_sha or
                any(sm.file_hash(p) != manifest["treatments"][k]["source_sha256"] for k, p in paths.items())):
            raise ValueError("input changed while audition was building")
        manifest["elapsed_s"] = round(time.perf_counter() - start, 3)
        (release / "report.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf8")
        release.rename(destination)
    return manifest


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ("project", "picture", "destination"):
        ap.add_argument(name, type=Path)
    a = ap.add_mutually_exclusive_group(required=True)
    a.add_argument("--sheet-a", type=Path)
    a.add_argument("--stem-a", type=Path)
    ap.add_argument("--choices-b", type=Path, help="audition alternate cues or actions without changing the project")
    ap.add_argument("--effects", action="store_true", help="also export isolated A-fx.m4a and B-fx.m4a with a shared +6 dB")
    args = ap.parse_args(argv)
    try:
        result = audition(args.project, args.picture, args.destination, sheet_a=args.sheet_a, stem_a=args.stem_a,
                          choices_b=args.choices_b, effects=args.effects)
        print(json.dumps(result, indent=2))
    except (TypeError, ValueError, KeyError, OSError, subprocess.CalledProcessError) as exc:
        print(f"FAIL {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
