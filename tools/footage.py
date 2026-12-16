"""Local evidence and non-editorial prep. No project writes or approvals.

python tools/footage.py prepare work/ID [--jobs measurements.json]
python tools/footage.py find work/ID "the spoken words" --frames
python tools/footage.py find work/ID --like reference.png --near 14
python tools/footage.py recut work/ID previous-edl.json 45 80
"""

import argparse
import json
import math
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from creative import clock, joins, pictures
from creative.cache import run_ffmpeg
from creative.search import search, validate, windows
from creative.work import local, prepare

CACHE = Path(__file__).resolve().parents[1] / "work/_creative"


def recording(path):
    """A separate, uncut visual source such as a demo supplied alongside the narration."""
    path = local(path.resolve())
    raw = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-protocol_whitelist",
            "file,pipe",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=start_time,duration,avg_frame_rate:format=start_time,duration",
            "-of",
            "json",
            str(path),
        ],
        timeout=25,
    )
    data = json.loads(raw)
    # A millisecond clock avoids claiming frame accuracy on a VFR file.
    offset = float(data["streams"][0].get("start_time", 0)) - float(data["format"].get("start_time", 0))
    stream = data["streams"][0]
    video_duration = stream.get("duration")
    n = math.floor(
        (float(video_duration) if video_duration else float(data["format"]["duration"]) - offset) * 1000
    )
    num, den = map(int, stream.get("avg_frame_rate", "0/0").split("/"))
    step = math.ceil(1000 * den / num) if num and den else 100
    return clock.Clock(
        {
            "fps": 1000,
            "frames": n,
            "files": [
                {"path": str(path), "frames": n, "start_frame": 0, "seek_off": offset, "frame_step": step}
            ],
        }
    )


def reference(path):
    with tempfile.TemporaryDirectory() as directory:
        dest = Path(directory) / "frame.rgb"
        run_ffmpeg(
            [
                "-i",
                str(local(path.resolve())),
                "-map",
                "0:v:0",
                "-an",
                "-vf",
                pictures.SCALE,
                "-frames:v",
                "1",
                "-f",
                "rawvideo",
                "-",
            ],
            dest,
        )
        return pictures.samples(dest)[0].copy()


def search_project(args, timeline, cache):
    if args.also and not args.query:
        raise ValueError("--also requires a first spoken phrase")
    if args.speech_only and (args.like or not args.query):
        raise ValueError("--speech-only needs a phrase and no image reference")
    if args.video and args.query:
        raise ValueError("use --like or change search for a standalone recording")
    if args.quick and (not args.query or args.speech_only):
        raise ValueError("--quick needs a spoken phrase and samples its surrounding picture")
    validate(timeline, args.limit, args.context, args.near)
    words_file = args.home / "raw/words.json"
    linked = not args.video and (args.query or words_file.is_file())
    transcript = words_file.read_bytes() if linked else None
    words = json.loads(transcript) if transcript else []
    identities = {}
    queries = list(dict.fromkeys([args.query, *args.also]))
    ranges = windows(timeline, words, queries, args.context, args.near) if args.quick else None
    report = prepare(
        timeline,
        cache,
        workers=args.workers,
        scan=not args.speech_only,
        identities=identities,
        windows=ranges,
    )
    ref = reference(args.like) if args.like else None
    features, seen = {}, {}
    for i, first, end in ranges or ():
        record = report["jobs"][f"take:{i}:{first}-{end}"]
        if "error" in record:
            raise ValueError(f"take {i}, sample {first}: {record['error']}. Try --speech-only")
        pixels = pictures.samples(record["file"])
        features.setdefault(i, {})[first] = pictures.features(pixels, ref)
    for i, take in enumerate(timeline.files):
        if args.speech_only or args.quick:
            break
        p = take["path"]
        if p not in seen:
            record = report["jobs"][f"take:{i}"]
            if "error" in record:
                raise ValueError(f"take {i}: {record['error']}. For transcript only use find --speech-only")
            pixels = pictures.samples(record["file"])
            duration = take.get("file_frames", take["frames"]) / timeline.fps
            if abs(len(pixels) / pictures.HZ - duration) > 1:
                raise ValueError(f"take {i}: sample duration disagrees with the session. Verify this source")
            seen[p] = pictures.indexed_features(record, pixels, ref)
        features[i] = seen[p]
    results, missing = [], []
    for query in queries:
        matches = search(
            timeline, features, words, query, ref is not None, args.limit, args.context, args.near
        )
        if query and not matches:
            missing.append(query)
        results.extend(dict(query=query, **row) for row in matches)
    if (args.frames or args.sheet) and results:
        requests = []
        for i, row in enumerate(results):
            context = row["context"]
            point = (row["screen"] or {}).get("at", row["action"])
            k = "cut_frame" if timeline.has_cut else "source_frame"
            step = timeline.files[point["take"]].get("frame_step", 1)
            after = context[k] + max(0, context["frames"] - step)
            for label, f in [("before", context[k]), ("at", point[k]), ("after", after)]:
                requests.append({"name": f"{i + 1}-{label}", "frame": f})
        frames = prepare(timeline, cache, requests, args.workers, scan=False, identities=identities)
        if any(digest != report["sources"].get(p, digest) for p, digest in frames["sources"].items()):
            raise ValueError("source changed since search, repeat")
        report["jobs"].update(frames["jobs"])
        report["sources"].update(frames["sources"])
    if transcript is not None and transcript != words_file.read_bytes():
        raise ValueError("transcript changed, repeat search")
    return dict(
        results=results,
        unmatched=missing,
        **report,
        note="Candidates only. Check the original action and context. "
        "Screen matches are approximate, not OCR or claim verification.",
        sample_hz=None if args.speech_only else pictures.HZ,
        scan="speech" if args.speech_only else "passages" if args.quick else "recording",
    )


def run(args, cache=CACHE):
    start = time.perf_counter()

    def current():
        return recording(args.video) if args.video else clock.load(args.home, args.uncut)

    if args.command == "joins":
        return {"camera_joins": joins.inspect(args.home)}
    timeline = current()
    if args.command == "prepare":
        requests = json.loads(args.jobs.read_bytes()) if args.jobs else []
        if not isinstance(requests, list) or (args.only_jobs and not requests):
            raise ValueError("expected an array of prep jobs")
        report = prepare(timeline, cache, requests, args.workers, not args.only_jobs)
    elif args.command == "find":
        report = search_project(args, timeline, cache)
    else:
        session = json.loads((args.home / "raw/session.json").read_bytes())
        old = clock.Clock(session, json.loads(args.previous.read_bytes()))
        span, _ = old.source_at(args.start)
        path = local(Path(timeline.files[span.take]["path"]))
        timeline.validate_take(path)
        report = {
            "proposed_cut_frames": clock.remap(old, timeline, args.start, args.end),
            "note": "Same-session proposal only. Recheck words, surrounding cuts and holds. No edits applied.",
        }
    if timeline.revision != current().revision:
        raise ValueError("the session or cut changed, repeat against the new timeline")
    result = dict(
        clock="standalone milliseconds" if args.video else "cut" if timeline.has_cut else "raw",
        session_media="recorded stamps" if timeline.media_stamps else "no original stamps",
        fps=timeline.fps,
        revision=timeline.revision,
        elapsed_s=round(time.perf_counter() - start, 4),
        **report,
    )
    if args.command == "find" and args.sheet:
        from creative.sheet import sheet

        result["sheet"] = sheet(cache, result)
    return result


def parser():
    root = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = root.add_subparsers(dest="command", required=True)
    sub.add_parser("joins").add_argument("home", type=Path)
    for command in ("prepare", "find", "recut"):
        p = sub.add_parser(command)
        p.add_argument("home", type=Path)
        if command == "recut":
            p.set_defaults(uncut=False, video=None)
            p.add_argument("previous", type=Path)
            p.add_argument("start", type=int)
            p.add_argument("end", type=int)
            continue
        p.add_argument("--workers", type=int, default=2, choices=range(1, 5))
        sources = p.add_mutually_exclusive_group()
        sources.add_argument("--uncut", action="store_true", help="include discarded takes")
        sources.add_argument("--video", type=Path, help="use a separate demo on a millisecond clock")
        if command == "prepare":
            p.add_argument("--jobs", type=Path)
            p.add_argument("--only-jobs", action="store_true")
        else:
            p.add_argument("query", nargs="?")
            p.add_argument("--also", action="append", default=[], help="additional phrase on the same scan")
            p.add_argument("--like", type=Path)
            p.add_argument("--frames", action="store_true")
            p.add_argument(
                "--sheet", action="store_true", help="write a local contact sheet with full-size frames"
            )
            p.add_argument("--speech-only", action="store_true")
            p.add_argument(
                "--quick", action="store_true", help="scan just the passages around the spoken matches"
            )
            p.add_argument("--context", type=float, default=2.0)
            p.add_argument("--limit", type=int, default=5)
            p.add_argument("--near", type=float, help="seconds on active clock, within --context")
    return root


if __name__ == "__main__":
    try:
        output = run(parser().parse_args())
        print(json.dumps(output, indent=2, ensure_ascii=True))
        sys.exit(1 if any("error" in job for job in output.get("jobs", {}).values()) else 0)
    except (ValueError, KeyError, TypeError, IndexError, OSError, subprocess.SubprocessError) as exc:
        print(f"Footage unavailable: {exc}", file=sys.stderr)
        sys.exit(4)
