"""Load a rendered charcoal (16:9) MP4 into the wide beat player.

  python templates/charcoal/build_kit/to_player.py work/<id> work/<id>/out/<id>-v1.mp4 --rev v1
  Add --until <seconds> for a pilot. The slice renderer writes the matching *-render.json.
  A pilot click accepts only the pilot. A full click records approval and starts no job.
  Keep both the video and render receipt together. Notes use raw/cut_words.json.
"""
import argparse
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools"))
import long_evidence as evidence
from edit_evidence import digest, object_at, sha
from edit_files import exclusive, write_json
import file_proof


def packet_hashes(video):
    return subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-map", "0:v", "-map", "0:a",
                           "-c", "copy", "-f", "streamhash", "-hash", "sha256", "-"],
                          capture_output=True, text=True, check=True).stdout


def available(root, file_sha, marker):
    folder = root / "stitched" / f"review-{file_sha[:16]}"
    for path in (folder / "stitch.json", root / f"approvals/{file_sha[:16]}.json"):
        old = object_at(path)
        if old and (old.get("lock_revision") != marker["lock_revision"]
                    or old.get("composition_rev") != marker["composition_rev"]
                    or old.get("file_sha256", old.get("approved_file_sha256")) != file_sha):
            return False
    return True


def store_video(root, mp4, marker):
    """Approvals are immutable per MP4 hash. A scope change may have identical packets.
    Give just that case a new container hash. Never replace an approved folder.
    """
    file_sha = marker["render_sha256"]
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        src = mp4
        if not available(root, file_sha, marker):
            src = Path(tmp) / "tagged.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-n", "-i", str(mp4), "-map", "0", "-c", "copy",
                            "-movie_timescale", "48000", "-metadata", "comment=Claude Edit review " + marker["lock_revision"],
                            "-movflags", "+faststart", str(src)], check=True)
            if packet_hashes(src) != packet_hashes(mp4):
                raise ValueError("packet mismatch while separating the two reviews")
            file_sha = sha(src)
            if not available(root, file_sha, marker):
                raise ValueError("conflicting picture history. Render a fresh revision")
        folder = root / "stitched" / f"review-{file_sha[:16]}"
        folder.mkdir(parents=True, exist_ok=True)
        dst = folder / "review.mp4"
        if not dst.exists():
            try:
                with file_proof.Carry() as proof:       # a second name for bytes that were just read
                    proof.add(src)
                    os.link(src, dst)
            except OSError:
                with src.open("rb") as source, dst.open("xb") as target:
                    shutil.copyfileobj(source, target)
        if sha(dst) != file_sha:
            raise ValueError("the existing player copy is different. Preserve it and inspect the review")
    marker["file_sha256"] = file_sha
    return folder


def render_record(home, mp4, rev, until):
    evidence.revision(rev)
    if evidence.FINAL.fullmatch(rev) or rev.lower().startswith(("4k-", "draft")):
        raise ValueError("load a review render, not a final, draft or speculative 4K pass")
    if mp4 != home / "out" / f"{home.name}-{rev}.mp4":
        raise ValueError("use this project's out/<id>-<revision>.mp4 and matching --rev")
    receipt = object_at(mp4.with_name(mp4.stem + "-render.json"))
    if (receipt.get("schema") != 3 or receipt.get("revision") != rev
            or receipt.get("scope") not in ("pilot", "full")):
        raise ValueError("missing matching slice-render receipt. Keep the old load and render a new revision")
    issue = evidence.source_issue(home, receipt)
    if issue:
        raise ValueError(issue)
    measured = evidence.probe(mp4)
    if (any(measured[k] != receipt.get(k) for k in evidence.SPECS)
            or (measured["width"], measured["height"]) != (1920, 1080)):
        raise ValueError("expected the matching 1080p review")
    if sha(mp4) != receipt.get("file_sha256"):
        raise ValueError("review differs from the rendered picture")
    pilot = until is not None or receipt["scope"] == "pilot" or rev.lower().startswith("pilot")
    if not pilot and (measured["frames"], measured["fps"]) != evidence.timeline(home):
        raise ValueError("full review does not cover this cut")
    return {"schema": 3, "scope": "pilot" if pilot else "full", "composition_rev": rev,
            "render_sha256": receipt["file_sha256"], "sources": receipt["sources"],
            "media": receipt["media"], **measured}


def beat_map(H, marker, *, until=None, no_retime=False, sentences=False):
    """Reproduce the review map from the cut and the measured render, without opening a player."""
    fps, total = marker["fps"], marker["frames"]
    faces = json.loads((H / "full/faces.json").read_text())
    if not faces:
        raise ValueError("the build has no face layout")
    if until is None and marker["scope"] == "pilot":
        # Sentence times are before retime. Use the last rendered scene's original end.
        until = evidence.read(H / "full/tools/slices.json")[-1]["end"]
    if until is None:
        until = math.inf

    def corner_at(t):
        place = faces[0]["place"]
        for f in faces:
            if f["t"] <= t + .3:
                place = f["place"]
        return place == "corner"

    # One beat per kept sentence of the cut, up to --until.
    lines = []
    for ln in (H / 'raw' / 'edit.txt').read_text(encoding='utf8').splitlines():
        m = re.match(r'\[\s*([\d.]+)\]\s*(.*)', ln)
        if not m:
            if lines: break
            continue
        t = float(m.group(1))
        if t >= until: break
        lines.append((t, m.group(2).replace('|| ', '').replace('||', '').strip()))
    if not lines:
        raise ValueError("no spoken lines on the requested cut")
    # The cut's own times -> today's (full/tools/retime.json: pauses added after the sections were written).
    rt = H / 'full' / 'tools' / 'retime.json'
    RETIME = json.loads(rt.read_text()) if rt.exists() and not no_retime else []
    mapt = lambda t: t + sum(add for at, add in RETIME if t > at + 1e-6)
    # full/tools/segments.json ([[start, title], ...], starts being sentence starts of raw/edit.txt): one beat per
    # segment (one idea, 10 to 40 s) instead of one per sentence. Sentences are too fine a unit for long-form notes;
    # a note still binds to the exact word under the playhead. --sentences keeps the old list.
    sg = H / 'full' / 'tools' / 'segments.json'
    if sg.exists() and not sentences:
        # an entry may carry its own text as a third item (a segment that starts mid-sentence after a removal)
        segs = [(e[0], e[1], e[2] if len(e) > 2 else None) for e in json.loads(sg.read_text(encoding='utf8')) if e[0] < until]
        gone = [(at + add, at) for at, add in RETIME if add < 0]                      # stretches removed from the cut
        lines = [(lt, say) for lt, say in lines if not any(g0 - 1e-6 <= lt < g1 for g0, g1 in gone)]
        grouped = []
        if not segs or not lines or segs[0][0] - .01 > lines[0][0]:
            raise ValueError("the first segment must start on the first sentence")
        for i, (t, title, own) in enumerate(segs):
            stop = segs[i + 1][0] if i + 1 < len(segs) else 1e9
            text = own or ' '.join(say for lt, say in lines if t - 0.01 <= lt < stop - 0.01)
            if not text:
                raise ValueError(f"segment {title!r} at {t} starts on no sentence of edit.txt")
            grouped.append((t, f"{title.upper()}  |  {text[:260]}{'...' if len(text) > 260 else ''}"))
        lines = grouped
    lines = [(mapt(t), say) for t, say in lines]
    beats = []
    for i, (t, say) in enumerate(lines):
        start = 0 if i == 0 else round(max(0, t - 0.06) * fps)
        beats.append({'beat_id': f'b{i + 1:02d}', 'start_frame': start, 'say': say,
                      'layout': 'full-graphic' if corner_at(t) else 'split'})
    for b, nxt in zip(beats, beats[1:] + [{'start_frame': total}]):
        b['end_frame'] = nxt['start_frame']
    if not beats or any(b["end_frame"] <= b["start_frame"] for b in beats):
        raise ValueError("beat times do not fit the rendered frames. Check --until and --no-retime")

    lock = {"schema": 1, "fps": fps, "total_frames": total, "duration": round(total / fps, 3),
            "beats": [{"beat_id": b["beat_id"], "start_frame": b["start_frame"], "end_frame": b["end_frame"],
                       "plan_start": round(b["start_frame"] / fps, 3), "plan_end": round(b["end_frame"] / fps, 3),
                       "layout": b["layout"]} for b in beats]}
    plan = {"beats": [{"id": b["beat_id"], "say": b["say"]} for b in beats]}
    return lock, plan


def load(a):
    H = evidence.run_dir(a.run)
    P = H / "v2/editorial"
    S = H / "beat"
    if any((P / name).exists() for name in ("ownership.json", "sound.json", "engine.json")):
        raise ValueError("another editor owns this player. Leave the current review in place")
    if a.until is not None and (not math.isfinite(a.until) or a.until <= 0):
        raise ValueError("--until needs a positive, finite duration")
    mp4 = Path(a.mp4).resolve()
    marker = render_record(H, mp4, a.rev, a.until)
    lock, plan = beat_map(H, marker, until=a.until, no_retime=a.no_retime, sentences=a.sentences)
    beats = lock["beats"]
    marker.update(plan_sha256=digest(plan), beats_sha256=digest(lock))
    marker["lock_revision"] = evidence.binding(marker)
    with exclusive(S / ".long.lock"):
        folder = store_video(S, mp4, marker)
        issue = evidence.source_issue(H, marker)
        if issue:
            raise ValueError(issue)
        ref = {k: marker[k] for k in evidence.FIELDS}
        stitch = ref | {"file": "review.mp4",
                        "beats": [{"beat_id": b["beat_id"], "key": f"{a.rev}-{b['beat_id']}",
                                   "start_frame": b["start_frame"], "end_frame": b["end_frame"]} for b in beats]}
        for name, data in (("beats.lock.json", lock), ("stitch.json", stitch)):
            path = folder / name
            if path.exists() and object_at(path) != data:
                raise ValueError("existing review metadata conflicts. Preserve it and inspect the player")
            if not path.exists():
                write_json(path, data)
        active = S / "approvals/active.json"
        if active.exists() and not evidence.binds(object_at(active), ref, active=True):
            active.unlink()  # Retain the original immutable decision, never carry it to a new load.
        write_json(P / "plan.json", plan)
        write_json(P / "longform.json", marker)
        write_json(S / "current.json", {"review": ref | {"stitched": folder.name, "status": "UNVERIFIED"}})
        (S / "last_attempt.json").unlink(missing_ok=True)
    print(f"{marker['scope']}: {len(beats)} beats, {marker['frames']} frames at {marker['fps']} fps, picture {marker['file_sha256']} -> {folder}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('run', help='work/<id>'); ap.add_argument('mp4'); ap.add_argument('--rev', required=True)
    ap.add_argument('--until', type=float)
    ap.add_argument('--sentences', action='store_true', help='one beat per sentence even if full/tools/segments.json exists')
    ap.add_argument('--no-retime', action='store_true', help="raw/edit.txt is already today's cut (he re-cut in the cut review page and --refresh-media --keep wrote retime.json from cut0): do not shift its times again")
    try:
        load(ap.parse_args())
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))


if __name__ == "__main__":
    import timesheet
    timesheet.start()
    main()
