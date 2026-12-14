"""Build a private, self-contained listening page from verified sound_audition --effects pairs.

Pass the composition, the pair directory and a new .html path. Read a JSON array of
frame windows and plain-language descriptions from stdin. See docs/v3/sound.md.
This does not run a project spec, change a sheet, upload media or record approval.
"""

import argparse
import base64
import hashlib
import json
import math
from pathlib import Path
import random
import subprocess
import sys
import tempfile

import numpy as np
from scipy.io import wavfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sound_spot as spot
import finish
import sound_audition as au
import sound_design as sd
import sound_mix as sm

TEMPLATE = Path(__file__).with_suffix(".html")
WORDS = {"title", "question", "before", "after"}
PAUSE = 10  # frames of the last picture with silent audio between noncontiguous phrases


def spans(row):
    return [(row["first"], row["end"]), *row.get("then", [])]


def checked_windows(rows, sources):
    if not isinstance(rows, list) or not rows:
        raise ValueError("give an array of listening excerpts")
    result = []
    for row in rows:
        if not isinstance(row, dict) or row.keys() - (WORDS | {"source", "first", "end", "then"}):
            raise ValueError("expected title, question, before, after, first, end and optional source or then")
        first, end, source = row.get("first"), row.get("end"), row.get("source", 1)
        if (
            not all(type(n) is int for n in (first, end, source))
            or not 1 <= source <= sources
            or not 0 <= first < end
        ):
            raise ValueError("use a 1-based source and integer start and exclusive end frames")
        clean = {
            "first": first,
            "end": end,
            "source": source,
            **{k: sd.text(row.get(k), k) for k in sorted(WORDS)},
        }
        if "then" in row:
            if not isinstance(row["then"], list) or not row["then"]:
                raise ValueError("then needs a list of later [first, end] frame pairs")
            for pair in row["then"]:
                if (
                    not isinstance(pair, list)
                    or len(pair) != 2
                    or not all(type(n) is int for n in pair)
                    or not end < pair[0] < pair[1]
                ):
                    raise ValueError("then needs separate, chronological [first, end] frame pairs")
                end = pair[1]
            clean["then"] = row["then"]
        result.append(clean)
    return result


def order(n, rng):
    """Randomize once per page, balancing which treatment is heard first."""
    labels = ["A", "B"] * (n // 2)
    if n % 2:
        labels.append(rng.choice(["A", "B"]))
    rng.shuffle(labels)
    return labels


def validate(pair, project):
    voice = Path(sm.voice_of(project)).resolve()
    if not voice.is_relative_to(project):
        raise ValueError("keep clean narration inside the composition")
    report = pair / "report.json"
    hashes = {report: sm.file_hash(report)}
    info = sd.read_json(report)
    hashes[voice] = info["voice_sha256"]
    if sm.file_hash(voice) != hashes[voice]:
        raise ValueError("narration differs from the audition pair")
    inputs = {}
    for side in ("A", "B"):
        t = info["treatments"][side]
        if not t.get("video_verified") or not t.get("fx_sha256") or t.get("fx_gain_db") != 6:
            raise ValueError("use a verified sound_audition pair built with --effects")
        for key, file, field in [
            (side, side + ".mp4", "mp4_sha256"),
            (side + "-fx", side + "-fx.m4a", "fx_sha256"),
        ]:
            path = (pair / file).resolve()
            if path.parent != pair or sm.file_hash(path) != t[field]:
                raise ValueError(f"unexpected or changed pair file {file}")
            hashes[path] = t[field]
            inputs[key] = path
            try:
                au.verify_audio(path, info["duration"])
            except ValueError as exc:
                raise ValueError(
                    f"{file} clock mismatch. Rebuild a fresh pair from clean inputs. {exc}"
                ) from exc
        if au.video_fingerprint(inputs[side]) != info["video"]:
            raise ValueError(f"picture or timing differs for {side}")
    _, frames = spot.picture_clock(inputs["A"])
    if frames != info["video"]["packets"] or abs(frames / 30 - info["duration"]) > 1 / 30:
        raise ValueError("picture and pair clocks differ")
    return voice, inputs, hashes, frames


def dry_master(voice, root, frames):
    """Use the same stereo layout and delivery master as the two treatments."""
    wav, dry = root / "dry.wav", root / "dry.m4a"
    au.ff(
        "-i",
        voice,
        "-af",
        f"aresample=48000,aformat=channel_layouts=stereo,apad=whole_len={frames * spot.FRAME}",
        "-t",
        frames / 30,
        "-c:a",
        "pcm_f32le",
        wav,
    )
    finish.loudnorm(str(wav), str(dry))
    au.verify_audio(dry, frames / 30)
    return dry


def speech_check(clips):
    """Measure unaccompanied speech in identical 10 ms blocks on all three takes."""

    def blocks(x):
        return x[: len(x) // 480 * 480].reshape(-1, 480, 2)

    ref = blocks(clips["voice"])
    keep = np.mean(ref**2, axis=(1, 2)) > 1e-4
    for side in ("A-fx", "B-fx"):
        keep &= np.max(abs(blocks(clips[side])), axis=(1, 2)) < 0.0005
    if keep.sum() < 10:
        raise ValueError("include more clean words before or after the action")
    dry = ref[keep].ravel()
    power = np.sum(dry**2)
    levels = [0.0]
    for name in ("A", "B"):
        heard = blocks(clips[name])[keep].ravel()
        ratio = np.sum(heard**2) / power
        corr = np.sum(heard * dry) / max(1e-15, power * math.sqrt(ratio))
        if not math.isfinite(corr) or corr < 0.96:
            raise ValueError("unmatched speech, check the narration and timing")
        levels.append(10 * math.log10(ratio))
    if max(levels) - min(levels) > 0.3:
        raise ValueError("speech differs by over 0.3 dB, check the masters and excerpt")
    return round(float(max(levels) - min(levels)), 3)


def edit_filters(row):
    """Keep one A/B identity across a setup, its returns and the payoff."""
    pieces = spans(row)
    starts = []
    frames = 0
    sound = []
    for i, (a, b) in enumerate(pieces):
        if i:
            starts.append(frames)
        length = b - a
        frames += length
        chain = (
            f"atrim=start_sample={a * spot.FRAME}:end_sample={b * spot.FRAME},"
            f"asetpts=N/SR/TB,afade=t=in:ns=240,afade=t=out:ss={length * spot.FRAME - 480}:ns=480"
        )
        if i < len(pieces) - 1:
            chain += f",apad=pad_len={PAUSE * spot.FRAME}"
        sound.append(chain)
    end = pieces[-1][1]
    af = f"aresample=48000,apad=whole_len={end * spot.FRAME},"
    if starts:
        # The output clock advances by PAUSE frames before each return. fps
        # holds the previous image across those frames. No duplicates in the speech.
        select = "+".join(f"between(n,{a},{b - 1})" for a, b in pieces)
        pts = "N" + "".join(f"+{PAUSE}*gte(N,{p})" for p in starts)
        vf = f"trim=end_frame={end},select='{select}',settb=1/30,setpts='{pts}'"
        count = len(pieces)
        af += f"asplit={count}" + "".join(f"[u{i}]" for i in range(count)) + ";"
        af += "".join(f"[u{i}]{fc}[v{i}];" for i, fc in enumerate(sound))
        af += "".join(f"[v{i}]" for i in range(count)) + f"concat=n={count}:v=0:a=1,asetpts=N/SR/TB"
    else:
        vf = f"trim=start_frame={row['first']}:end_frame={end},setpts=N/(30*TB)"
        af += sound[0]
    return frames + PAUSE * len(starts), vf + ",fps=30,scale=540:-2:flags=lanczos,setsar=1", af


def check_parts(row, clips, folder):
    """A louder opening must not cancel out a quieter payoff in a joint comparison."""
    reports = []
    pos = 0
    for a, b in spans(row):
        end = pos + (b - a) * spot.FRAME
        part = {k: x[pos:end] for k, x in clips.items()}
        spread = speech_check(part)
        levels = {}
        for k in ("A", "B"):
            wav = folder / "phrase.wav"
            wavfile.write(wav, spot.SR, part[k].astype("<f4"))
            levels[k] = au.loudness(wav)[0]
        if not all(math.isfinite(v) for v in levels.values()) or abs(levels["A"] - levels["B"]) > 0.31:
            raise ValueError(f"recheck levels in the phrase beginning at frame {a}")
        reports.append(dict(first=a, end=b, voice_spread_db=spread, levels=levels))
        pos = end + PAUSE * spot.FRAME
    return reports


def excerpt(row, label, paths, folder):
    """Encode the picture once and copy it to all five clips. No per-take gain changes."""
    frames, vf, af = edit_filters(row)
    size = frames * spot.FRAME
    seconds = frames / 30
    picture = folder / "image.mp4"
    au.ff(
        "-i",
        paths["A"],
        "-map",
        "0:v:0",
        "-an",
        "-vf",
        vf,
        "-frames:v",
        frames,
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-crf",
        "19",
        "-preset",
        "fast",
        "-map_metadata",
        "-1",
        "-movflags",
        "+faststart",
        picture,
    )
    fp = au.video_fingerprint(picture)
    if fp["packets"] != frames:
        raise ValueError("missing a picture frame")
    levels, clips, media = {}, {}, {}
    for key, source in paths.items():
        dst = folder / (key + ".mp4")
        au.ff(
            "-i",
            picture,
            "-i",
            source,
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "copy",
            "-af",
            af,
            "-ar",
            48000,
            "-ac",
            2,
            "-c:a",
            "aac",
            "-b:a",
            "224k",
            "-map_metadata",
            "-1",
            "-movie_timescale",
            "48000",
            "-movflags",
            "+faststart",
            dst,
        )
        au.verify_audio(dst, seconds)
        if au.video_fingerprint(dst) != fp:
            raise ValueError("mismatched comparison picture")
        loud, peak = au.loudness(dst)
        if math.isnan(peak) or peak >= (-0.1 if key.endswith("-fx") else -1):
            raise ValueError("excerpt peak too high, check the mix")
        if not key.endswith("-fx"):
            if not math.isfinite(loud):
                raise ValueError("include a full voiced phrase")
            levels[key] = loud
        x = spot.read_pcm(dst)[:size]
        if len(x) != size or not np.all(np.isfinite(x)):
            raise ValueError("invalid excerpt audio")
        clips[key] = x
        shown = key
        if label == "A" and key != "voice":
            shown = ("B" if key[0] == "A" else "A") + key[1:]
        media[shown] = base64.b64encode(dst.read_bytes()).decode("ascii")
    if np.array_equal(clips["A-fx"], clips["B-fx"]):
        raise ValueError("no change in effects here, check the excerpt boundaries")
    spread = speech_check(clips)
    if abs(levels["A"] - levels["B"]) > 0.31:
        raise ValueError("the two mixes differ by over 0.3 LU, check the excerpt and treatment")
    wave = [round(float(abs(y).max()) * 1000) for y in np.array_split(clips["voice"], 104)]
    result = dict(row, new=label, time=seconds, wave=wave, clips=media)
    report = {"levels": levels, "voice_spread_db": spread, "video": fp}
    if "then" in row:
        report["phrases"] = check_parts(row, clips, folder)
    return result, report


def render(tracks):
    # Encode every user string as data. Escape '<' even inside a JSON string in a script tag.
    data = json.dumps(tracks, separators=(",", ":"), ensure_ascii=True, allow_nan=False).replace("<", r"\u003c")
    key = hashlib.sha256(data.encode()).hexdigest()[:16]
    template = TEMPLATE.read_text(encoding="utf8")
    if template.count("__TRACKS__") != 1 or "__KEY__" not in template:
        raise ValueError("missing listening template markers")
    return template.replace("__KEY__", key).replace("__TRACKS__", data)


def build(sources, rows, target, *, rng=None):
    sources = [(Path(a).resolve(), Path(b).resolve()) for a, b in sources]
    target = Path(target).resolve()
    if target.suffix.lower() != ".html" or target.exists():
        raise ValueError("use a new .html file")
    for project, pair in sources:
        if len(project.parents) < 2 or target.is_relative_to(project.parents[1]) or target.is_relative_to(pair):
            raise ValueError("keep the page outside all edits and audition pairs")
    rows = checked_windows(rows, len(sources))
    labels = order(len(rows), rng or random.SystemRandom())
    hashes, cache, tracks, metrics = {}, {}, [], []
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        tmp = Path(tmp)
        for i, (row, label) in enumerate(zip(rows, labels, strict=True)):
            idx = row["source"]
            if idx not in cache:
                project, pair = sources[idx - 1]
                voice, paths, bound, frames = validate(pair, project)
                if any(p in hashes and hashes[p] != h for p, h in bound.items()):
                    raise ValueError("source changed between pairs")
                hashes.update(bound)
                if spans(row)[-1][1] > frames:
                    raise ValueError("end frame is outside the review")
                root = tmp / f"source{idx}"
                root.mkdir()
                paths["voice"] = dry_master(voice, root, frames)
                cache[idx] = paths, frames
            paths, frames = cache[idx]
            if spans(row)[-1][1] > frames:
                raise ValueError("end frame is outside the review")
            folder = tmp / f"window{i}"
            folder.mkdir()
            track, report = excerpt(row, label, paths, folder)
            tracks.append(track)
            metrics.append(report)
        draft = tmp / "study.html"
        draft.write_text(render(tracks), encoding="utf8")
        if any(sm.file_hash(p) != h for p, h in hashes.items()):
            raise ValueError("media or report changed while building the comparison")
        # Hard-link the completed file, so even a concurrent creator cannot lose their version.
        target.hardlink_to(draft)
    return metrics


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("project", type=Path)
    ap.add_argument("pair", type=Path)
    ap.add_argument("destination", type=Path)
    ap.add_argument("--also", nargs=2, action="append", default=[], metavar=("PROJECT", "PAIR"))
    args = ap.parse_args()
    try:
        rows = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
        checks = build([(args.project, args.pair), *args.also], rows, args.destination)
        print(json.dumps(checks, indent=2, allow_nan=False))
        print("Private listening page", args.destination)
        return 0
    except (ValueError, KeyError, TypeError, OSError, subprocess.CalledProcessError) as exc:
        print(f"FAIL {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
