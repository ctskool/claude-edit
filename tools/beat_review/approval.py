"""The approval check, the backstop for a wrong cache. PLAN-V2-BEAT-REVIEW.md Workstream D.

  python tools/beat_review/approval.py check <project> --picture <sha256>       compare only. An explicit start(deep=True) queues an approval worker
  python tools/beat_review/approval.py compare <a.mp4> <b.mp4> --out rows.json  two files, every frame

Comparing a final to a review render is not sound, so every beat is rendered fresh at the same complete review profile, into a separate store that shares nothing with the picture's and never
replaces a segment, then compared to the approved file, every frame, paired by decoded frame number, with no exemption for touched beats. Fresh captures are not bit-identical, so the method has
three zones, set by qualification on clean reruns against planted defects (stage1/phase3-approval-qualification.json): under pass_under passes, over fail_over is a real difference and stops, and
between them no machine can call it, so the differing regions go to Chase. With no qualification, or if clean noise and defects overlapped, nothing passes by itself.

A record is written once, beat/approvals/<file_sha16>.json, and never overwritten. approvals/active.json says which picture is approved now, and any picture change clears it.
"""
import argparse, json, os, re, shutil, subprocess, sys, tempfile, time, uuid
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from functools import lru_cache
import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from paths import project_root
ROOT = project_root()
sys.path[:0] = [str(HERE), str(ROOT / "tools" / "beat_render"), str(ROOT / "tools")]
import ahead
import autofinal
import edit_evidence as evidence
import cut_binding
from edit_files import exclusive
import clicks
import ownership
import review
import sentinel
import sound_mix
import stitch as stitcher
import store

EVIDENCE = ROOT / "reports" / "2026-10-31-moves-plan-page" / "stage1" / "phase3-approval-qualification.json"
RUN = ROOT / "tools" / "beat_render" / "run.py"
PROFILES = ROOT / "tools" / "beat_render" / "profiles.json"
BLOCK_PX, FINE_PX = 48, 24  # at 1080 wide. Scaled with the frame, so a block covers the same part of the picture at every size. A small object is lost in a 48 px block, so a finer one runs too
METRICS = ("block", "fine", "chroma")  # higher is worse. psnr is reported and never decides: a whole-frame number averages a small change away
OK = ("PASS", "RECONCILED", "APPROVED")
GROUP_GAP = 3  # flagged frames this close are one region
MAX_REGIONS = 24
BOX_DIFF = 16  # a pixel this far off counts toward a crop's box
BOX_PAD = 20
SCALE = 2
METHOD = "every decoded frame paired by frame number. Luma PSNR, worst sliding 48 and 24 px luma window and worst 48 px chroma window by mean absolute difference, half-window step"


def approvals(root):
    path = Path(root) / "approvals"
    path.mkdir(exist_ok=True)
    return path


# ---- comparing two files


def frames_of(path, width, height):
    size = sentinel.frame_bytes(width, height)
    # Double buffering keeps the current frame valid while the next pair
    # is read. Only frame_pairs advances these iterators.
    data, other = bytearray(size), bytearray(size)
    with subprocess.Popen(["ffmpeg", "-v", "error", "-threads", "2", "-i", str(path), "-map", "0:v:0", "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "yuv420p", "-"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as p:
        while p.stdout.readinto(data) == size:
            yield data
            data, other = other, data


def frame_pairs(approved, fresh, width, height):
    """One pair ahead, in decoded order. Consume each pair before advancing."""
    with closing(frames_of(approved, width, height)) as left, closing(frames_of(fresh, width, height)) as right:
        pairs = zip(left, right)
        with ThreadPoolExecutor(max_workers=1) as reader:
            pair = next(pairs, None)
            while pair is not None:
                pending = reader.submit(next, pairs, None)
                yield pair
                pair = pending.result()


def planes(data, width, height, *, signed=True):
    n, c = width * height, (width // 2) * (height // 2)
    y = np.frombuffer(data, np.uint8, n, 0).reshape(height, width)
    u = np.frombuffer(data, np.uint8, c, n).reshape(height // 2, width // 2)
    v = np.frombuffer(data, np.uint8, c, n + c).reshape(height // 2, width // 2)
    return tuple(p.astype(np.int16) for p in (y, u, v)) if signed else (y, u, v)


@lru_cache(maxsize=32)
def _grid(length, side):
    # Include the far edge even when it falls between half-window steps.
    return np.append(np.arange(0, length - side, side // 2), length - side)


def worst_window(d, side, *, total=None):
    """The worst mean over any side by side window, stepping half a side, with the last row and column of windows on the frame's edge. Returns value, y, x."""
    h, w = d.shape
    if total is None:
        total = np.pad(d.astype(np.int64).cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    ys, xs = _grid(h, side), _grid(w, side)
    step = side // 2
    if (h - side) % step == (w - side) % step == 0:
        # Both far edges land on the grid for the standard review profiles.
        sums = (total[side::step, side::step] - total[:-side:step, side::step]
                - total[side::step, :-side:step] + total[:-side:step, :-side:step])
    else:
        sums = total[np.ix_(ys + side, xs + side)] - total[np.ix_(ys, xs + side)] - total[np.ix_(ys + side, xs)] + total[np.ix_(ys, xs)]
    at = np.unravel_index(int(sums.argmax()), sums.shape)
    return float(sums[at]) / (side * side), int(ys[at[0]]), int(xs[at[1]])


def _buffers(width, height):
    return (sentinel.block_buffers(width, height), sentinel.block_buffers(width // 2, height // 2),
            np.empty((height, width), dtype=np.float32))


def frame_row(a, b, width, height, *, buffers=None):
    """[psnr, block, fine, chroma, y, x], where y and x are the worst block's corner."""
    ya, ua, va = planes(a, width, height, signed=False)
    yb, ub, vb = planes(b, width, height, signed=False)
    luma, colour, squared = buffers or _buffers(width, height)
    # The two luma grids share one integral image. Keep the qualified
    # float32 reduction for PSNR and the same row-major tie break.
    d, total = sentinel.difference_table(ya, yb, luma)
    np.square(d, dtype=np.float32, out=squared)
    mse = float(squared.mean())
    block, y, x = worst_window(d, max(4, BLOCK_PX * width // 1080), total=total)
    fine = worst_window(d, max(4, FINE_PX * width // 1080), total=total)[0]
    side = max(4, BLOCK_PX * width // 2160)
    chroma = 0.0
    for first, second in ((ua, ub), (va, vb)):
        d, total = sentinel.difference_table(first, second, colour)
        chroma = max(chroma, worst_window(d, side, total=total)[0])
    return [99.0 if mse == 0 else round(float(10 * np.log10(255 * 255 / mse)), 2), round(block, 2), round(fine, 2), round(chroma, 2), y, x]


def compare(approved, fresh, on_frame=None):
    """Every frame of two files. Frames pair by decoded frame number. A frame count that differs is reported, never paired around."""
    stream = stitcher.probe_video(approved)
    other = stitcher.probe_video(fresh)
    width, height = stream["width"], stream["height"]
    if (other["width"], other["height"]) != (width, height):
        raise ValueError(f"{other['width']}x{other['height']} against {width}x{height}: not the same profile")
    rows = {}
    n = identical = 0
    buffers = None
    for a, b in frame_pairs(approved, fresh, width, height):
        if a == b:
            identical += 1
        else:
            if buffers is None:
                buffers = _buffers(width, height)
            rows[n] = frame_row(a, b, width, height, buffers=buffers)
        n += 1
        if on_frame and n % 300 == 0:
            on_frame(n)
    worst = {name: max((r[i + 1] for r in rows.values()), default=0.0) for i, name in enumerate(METRICS)}
    return {"frames_approved": stream["packets"], "frames_fresh": other["packets"], "frames_compared": n, "identical": identical, "width": width, "height": height,
            "worst_psnr": min((r[0] for r in rows.values()), default=99.0), "worst_block": worst["block"], "worst_fine": worst["fine"], "worst_chroma": worst["chroma"],
            "worst_frame": {name: max(rows, key=lambda f: rows[f][i + 1]) if rows else None for i, name in enumerate(METRICS)}, "rows": rows}


def over(row, limits):
    return any(row[i + 1] > limits[name] for i, name in enumerate(METRICS))


def regions(numbers, limits, lock=None):
    """Frames over these limits, grouped into runs, worst frame of each. Worst run first."""
    flagged = sorted(f for f, r in numbers["rows"].items() if over(r, limits))
    runs = []
    for f in flagged:
        if runs and f - runs[-1][-1] <= GROUP_GAP:
            runs[-1].append(f)
        else:
            runs.append([f])
    rows = numbers["rows"]
    score = lambda f: max(rows[f][i + 1] / max(limits[name], 0.01) for i, name in enumerate(METRICS))
    out = []
    for run in runs:
        worst = max(run, key=score)
        beats = [b["beat_id"] for b in (lock or {}).get("beats", []) if b["start_frame"] <= run[-1] and run[0] < b["end_frame"]]
        beat = next((b["beat_id"] for b in (lock or {}).get("beats", []) if b["start_frame"] <= worst < b["end_frame"]), None)
        out.append({"first": run[0], "last": run[-1], "frames": len(run), "worst_frame": worst, "beat": beat, "beats": beats, "block": rows[worst][1], "fine": rows[worst][2], "chroma": rows[worst][3], "y": rows[worst][4], "x": rows[worst][5], "score": round(score(worst), 2)})
    return sorted(out, key=lambda r: -r["score"])


def rgb(data, width, height):
    """yuv420p to an RGB array, BT.709 limited range, as the render is encoded."""
    y, u, v = (p.astype(np.float32) for p in planes(data, width, height))
    u, v = (np.repeat(np.repeat(p, 2, axis=0), 2, axis=1)[:height, :width] - 128 for p in (u, v))
    y = (y - 16) * 1.164
    out = np.stack([y + 1.793 * v, y - 0.213 * u - 0.533 * v, y + 2.112 * u], axis=-1)
    return np.clip(out, 0, 255).astype(np.uint8)


def crop_box(a, b, width, height, region):
    """The box of what differs around the worst block."""
    d = np.abs(planes(a, width, height)[0] - planes(b, width, height)[0])
    side = max(4, BLOCK_PX * width // 1080)
    near = d[max(0, region["y"] - side):region["y"] + 2 * side, max(0, region["x"] - side):region["x"] + 2 * side]
    ys, xs = np.nonzero(near > BOX_DIFF)
    top, left = max(0, region["y"] - side), max(0, region["x"] - side)
    if len(ys):
        return max(0, top + int(ys.min()) - BOX_PAD), max(0, left + int(xs.min()) - BOX_PAD), min(height, top + int(ys.max()) + BOX_PAD), min(width, left + int(xs.max()) + BOX_PAD)
    return top, left, min(height, region["y"] + 2 * side), min(width, region["x"] + 2 * side)


def write_crops(approved, fresh, found, width, height, out):
    """One image per region: the approved picture, the fresh one, and their difference at four times. Frames are found by decoded frame number."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    found = found[:MAX_REGIONS]
    wanted = [r["worst_frame"] for r in found]
    a = sentinel.scan(approved, width, height, wanted)[1]
    b = sentinel.scan(fresh, width, height, wanted)[1]
    for r in found:
        f = r["worst_frame"]
        top, left, bottom, right = crop_box(a[f], b[f], width, height, r)
        left_img, right_img = rgb(a[f], width, height)[top:bottom, left:right], rgb(b[f], width, height)[top:bottom, left:right]
        diff = np.clip(np.abs(left_img.astype(np.int16) - right_img.astype(np.int16)) * 4, 0, 255).astype(np.uint8)
        strip = np.concatenate([left_img, np.full((bottom - top, 8, 3), 128, np.uint8), right_img, np.full((bottom - top, 8, 3), 128, np.uint8), diff], axis=1)
        image = Image.fromarray(strip)
        beat = re.sub(r"[^a-zA-Z0-9_-]", "_", r["beat"] or "beat")
        name = f"frame{f:05d}-{beat}-approved-fresh-diff.png"
        image.resize((image.width * SCALE, image.height * SCALE), Image.NEAREST).save(out / name)
        r["image"] = str(out / name)
    return found


def qualification():
    """The limits the qualification run set, or None."""
    doc = store.read_json(EVIDENCE)
    return doc.get("limits") if doc else None


def decide(numbers, limits):
    """PASS, FAIL or RECONCILE, with why. Frames that do not line up are a FAIL whatever the pixels say."""
    if numbers["frames_approved"] != numbers["frames_fresh"] or numbers["frames_compared"] != numbers["frames_approved"]:
        return "FAIL", f"{numbers['frames_approved']} frames against {numbers['frames_fresh']}, {numbers['frames_compared']} compared"
    if limits is None:
        return "RECONCILE", "the method has no qualification, so nothing passes by itself"
    if any(over(r, limits["fail_over"]) for r in numbers["rows"].values()):
        return "FAIL", "a region is over the line real defects reached"
    if any(over(r, limits["pass_under"]) for r in numbers["rows"].values()):
        return "RECONCILE", "a region is over clean noise and under the line real defects reached"
    if limits.get("overlap"):
        return "RECONCILE", "clean noise and real defects overlapped in qualification, so nothing passes by itself"
    return "PASS", "every frame is inside clean noise"


# ---- the record


def write_once(path, record):
    """Refuses to replace a record, whatever is there. The rename is a hard link, which fails if the name exists."""
    tmp = Path(str(path) + f".{uuid.uuid4().hex}")
    tmp.write_text(json.dumps(record, indent=1, ensure_ascii=False) + "\n", encoding="utf8", newline="\n")
    try:
        os.link(tmp, path)
    finally:
        tmp.unlink()


def record_of(pic, fresh_sha, numbers, result, **extra):
    profile = json.loads(PROFILES.read_text(encoding="utf8"))["profiles"][review.PROFILE]
    limits = qualification()
    return {"approved_file_sha256": pic["file_sha256"], "composition_rev": pic["composition_rev"], "lock_revision": pic["lock_revision"], "profile": profile, "fresh_file_sha256": fresh_sha,
            "method": {"how": METHOD, "limits": limits, "qualification": str(EVIDENCE.relative_to(ROOT)) if limits else None}, "frames_compared": numbers["frames_compared"],
            "worst_psnr": numbers["worst_psnr"], "worst_block": numbers["worst_block"], "worst_fine": numbers["worst_fine"], "worst_chroma": numbers["worst_chroma"], "identical_frames": numbers["identical"],
            "result": result, "created": review.now(), **extra}


def click_record(pic):
    """Chase approved the picture on screen. No second render: the checks are the ones this picture already passed, and the file is the one he watched."""
    profile = json.loads(PROFILES.read_text(encoding="utf8"))["profiles"][review.PROFILE]
    return {"approved_file_sha256": pic["file_sha256"], "composition_rev": pic["composition_rev"], "lock_revision": pic["lock_revision"], "profile": profile,
            "method": {"how": "Chase's Approve click on the picture he watched in the player; no fresh render (approval.py check is the deep check, by hand)"},
            "result": "APPROVED", "created": review.now()}


def activate(root, pic):
    store.write_json(approvals(root) / "active.json", {"file_sha256": pic["file_sha256"], "composition_rev": pic["composition_rev"], "lock_revision": pic["lock_revision"], "approved": review.now()})


def clear(root):
    (approvals(root) / "active.json").unlink(missing_ok=True)


def clear_unless(root, picture_sha):
    if store.read_json(approvals(root) / "active.json", {}).get("file_sha256", picture_sha) != picture_sha:
        clear(root)


def hold_for_notes(project, root, pic):
    """A note a round still owes stops every way a picture becomes approved, because he is still changing it."""
    left = review.open_notes(project, root, pic)
    if left:
        raise ValueError(f"{len(left)} note(s) still open: do them in a round, or drop them")


def bound(record, pic):
    return evidence.binds(record, pic)


# ---- state


def decision_file(path):
    """Absence is normal, unreadable evidence is not an invitation to click again."""
    if not path.is_file():
        return None
    row = evidence.object_at(path)
    if not row:
        raise ValueError(f"empty decision in {path.name}")
    return row


def status(project):
    """none, running, reconcile, blocked, error, failed or approved, for the newest picture."""
    try:
        return _status(project)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        return {"state": "error", "record": None, "why": f"Check the saved review before continuing. {exc}"}


def _status(project):
    root = store.root_of(project)
    pic = review.picture(project)
    empty = {"state": "none", "record": None}
    if pic is None:
        return empty
    folder = root / "approvals"
    tag = pic["file_sha256"][:16]
    running = decision_file(folder / f"running-{tag}.json")
    if running:
        if (type(running.get("pid")) is not int or running["pid"] <= 0
                or not all(isinstance(running.get(k), str) for k in ("stage", "started"))):
            raise ValueError(f"invalid check in running-{tag}.json")
        if store.alive(running["pid"]):
            return {"state": "running", "stage": running["stage"], "started": running["started"], "record": None}
        return {"state": "error", "why": "the check stopped with no result", "record": None}
    record = decision_file(folder / f"{tag}.json")
    active = decision_file(folder / "active.json")
    if record and record.get("result") not in evidence.OK | {"FAIL"}:
        raise ValueError(f"invalid decision in {tag}.json")
    if record and record["result"] == "FAIL":
        return {"state": "failed", "record": record, "regions": record.get("regions", []), "regions_dir": record.get("regions_dir")}
    kind = review.kind_of(project)
    if bound(record, pic) and evidence.binds(active, pic, active=True):
        final = None if kind == "longform" else autofinal.status(project, pic["file_sha256"])
        out = {"state": "approved", "record": record, "final": final, "kind": kind, "next": None}
        if final and final.get("stage") == "after sound":   # a kit short: the click waits for sound; once the sheet is ready, the button is "Sound is good"
            waits = autofinal.sound_ready(project)
            out.update(next=None if waits else "sound_ok", waits=waits)
        return out
    for state in ("reconcile", "blocked", "error"):
        held = decision_file(folder / f"{state}-{tag}.json")
        if held:
            return {**held, "state": state, "record": None}
    ok = decision_file(folder / f"picture-ok-{tag}.json")
    if evidence.picture_ok(ok, pic) and kind == "look":   # picture approved, sound cues next; a second click is "Final without sound"
        return {"state": "picture_ok", "record": None, "picture_ok": ok, "kind": kind, "next": "no_sound"}
    nxt = "picture_ok" if kind == "look" and review.silent_look(project, root, pic) else "approve"
    return {**empty, "record": record, "kind": kind, "next": nxt}


def _launch(project, picture_sha, expected_sound=None, expected_mix=None):
    """The approval is already durable. Wake the listener even if no worker can start."""
    try:
        if expected_sound is None:
            return autofinal.start(project, picture_sha)
        return autofinal.start(project, picture_sha, expected_sound=expected_sound, expected_mix=expected_mix)
    except (ValueError, OSError, RuntimeError, KeyError, TypeError) as exc:
        root = review.root_of(project)
        why = f"Final could not start: {exc}"
        try:
            with exclusive(root / "approvals" / ".launch.lock"):
                path = autofinal.state_file(project, picture_sha)
                # A concurrent worker or an earlier delivery owns its receipt.
                if evidence.object_at(path).get("stage") in (None, "after sound"):
                    store.write_json(path, {"stage": "error", "why": why, "started": review.now()})
        finally:
            clicks.log(root, "final_error", picture_sha, why=why)
        raise


def start(project, picture_sha, deep=False, *, expected_sound=None, expected_mix=None):
    # Sound composition and custom remuxing take this same short-lived lock.
    # Keep the decision and worker identity together. No lock during playback.
    with exclusive(review.root_of(project) / "sound.lock"):
        return _start(project, picture_sha, deep, expected_sound, expected_mix)


def _start(project, picture_sha, deep, expected_sound, expected_mix):
    """Checks everything a quick look can, then approves: his click is the approval, written at once, and the final starts (autofinal.py). The file he approves is the newest picture, byte for byte,
    so a final built from its composition is what he watched. deep=True is the old backstop instead: every beat rendered fresh and compared first, for when a cache is in doubt."""
    project = Path(project).resolve()
    ahead.refuse(project, "approval")
    root = review.root_of(project)
    pic = review.picture(project)
    kind = review.kind_of(project)
    if pic is None or pic["file_sha256"] != picture_sha:
        raise ValueError("that is not the newest picture")
    home = review.home_of(project)
    v3 = cut_binding.v3(home / "raw")
    if v3 and kind == "kit":
        checked, _ = _check_picture(project, picture_sha)
        if not evidence.binds(checked, pic, active=True):
            raise ValueError("the picture or beat timing changed before approval")
    else:
        cut_binding.require_review(home, verify=v3)
        if sound_mix.file_hash(pic["file"]) != picture_sha:
            raise ValueError("the file on disk is not this picture")
    m = review.composition(project) if kind != "longform" else {"composition_rev": pic["composition_rev"]}   # a long-form load has no composition marker: its rev is the render's
    if m is None or m["composition_rev"] != pic["composition_rev"]:
        raise ValueError("the project has moved on from this picture: run run.py change, or go back")
    if kind == "longform":
        marker = evidence.object_at(project / "longform.json")
        if marker.get("schema") == 3:
            from long_evidence import review_issue
            issue = review_issue(review.home_of(project), pic, marker, verify=False)
            if issue:
                raise ValueError(issue)
    if kind in ("look", "kit") and m.get("lock_revision", pic["lock_revision"]) != pic["lock_revision"]:
        raise ValueError("the beat timing changed since the reviewed picture")
    if kind == "look" and m.get("schema") == 3 and not review.look_player.valid_timing(project, pic, m):
        raise ValueError("the custom look timing changed since the reviewed picture")
    left = review.blocking(project, root, pic)
    if left:
        raise ValueError("fix or waive first: " + ", ".join(f["id"] for f in left[:8]))
    hold_for_notes(project, root, pic)
    if kind != "kit":
        # Custom mixes are baked into their own approved picture bytes.
        expected_sound = expected_mix = None
    elif expected_sound and review.sound_view(project).get("identity") != expected_sound:
        raise RuntimeError("The sound changed. Listen to the latest preview before continuing.")
    folder = approvals(root)
    tag = picture_sha[:16]
    record = decision_file(folder / f"{tag}.json")
    active = decision_file(folder / "active.json")
    if record:
        if record.get("result") == "FAIL":
            beats = ",".join(sorted({b for r in record.get("regions", []) for b in r.get("beats") or [r.get("beat") or "?"]}))
            raise ValueError(f"the check failed on this picture and a record is written once. Repair it: run.py draft --force --only {beats}, then run.py stitch. Regions: {record.get('regions_dir')}")
        if not bound(record, pic):
            raise ValueError("a record for this file names another composition, and a record is written once")
        if evidence.binds(active, pic, active=True):
            # The picture decision is still live. Only a new listening decision
            # can advance it. Replaying a click must never retry a failed final.
            current = status(project)
            if current.get("next") != "sound_ok":
                return current
            if expected_sound == "":
                raise RuntimeError("Listen to the new sound before approving it.")
            after = _launch(project, picture_sha, expected_sound, expected_mix)
            if after.get("sound_changed"):
                raise RuntimeError(after["why"])
            if after.get("stage") != "after sound":
                clicks.log(root, "sound_ok", picture_sha, final=after.get("stage"))
            return status(project)
    if record or not deep:
        # A note or a go-back can clear active.json while the immutable record
        # survives. His new picture click must wake the listener again.
        if (folder / f"running-{tag}.json").exists():
            raise ValueError("a deep check was requested. Wait for it or restart that check.")
        if (folder / f"reconcile-{tag}.json").exists():
            raise ValueError("review and reconcile the pending regions first")
        if (folder / f"blocked-{tag}.json").exists() or (folder / f"error-{tag}.json").exists():
            raise ValueError("resolve and retry the requested deep check first")
        ok = folder / f"picture-ok-{tag}.json"
        if kind == "look" and ok.is_file() and not evidence.picture_ok(evidence.object_at(ok), pic):
            raise ValueError("the earlier picture-only decision belongs to another revision")
        if kind == "look" and review.silent_look(project, root, pic) and not ok.is_file():
            # A look short's picture with no cues yet: his click says the picture is good, and sound comes next [Chase, 2026-11-25: sound after the
            # picture]. No final: on 2026-11-30 this click built a final with no sound. A second click is "Final without sound".
            write_once(ok, {"approved_file_sha256": picture_sha, "result": "PICTURE_OK", "created": review.now(),
                            "composition_rev": pic["composition_rev"], "lock_revision": pic["lock_revision"],
                            "how": "Chase's Approve click on a look picture with no sound cues: picture approved, cues next"})
            clicks.log(root, "picture_ok", picture_sha)
            return status(project)
        if not record:
            write_once(folder / f"{tag}.json", click_record(pic))
        activate(root, pic)
        if kind == "longform":   # Claude makes the 4K final with render_slices.py; nothing starts from the page
            clicks.log(root, "longform_ok", picture_sha)
            return status(project)
        f = _launch(project, picture_sha, expected_sound, expected_mix)
        clicks.log(root, "no_sound" if ok.is_file() else "approved", picture_sha, final=f.get("stage"), **({"why": f["why"]} if f.get("why") else {}))
        return status(project)
    # A fast worker may reach the handoff before Popen returns. It takes
    # this same lock before reading the PID and the one-use invitation.
    with exclusive(folder / ".deep.lock"):
        if (state := status(project))["state"] == "running":
            return state
        current, identity = _check_picture(project, picture_sha)
        if not evidence.binds(current, pic, active=True):
            raise ValueError("the picture changed before the check started")
        request = uuid.uuid4().hex
        cmd = [sys.executable, "-B", str(Path(__file__).resolve()), "check", str(project),
               "--picture", picture_sha, "--request", request]
        with (folder / f"{tag}.log").open("a", encoding="utf8") as log:
            p = subprocess.Popen(cmd, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                 creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) |
                                               getattr(subprocess, "CREATE_NO_WINDOW", 0))
        for state in ("reconcile", "blocked", "error"):
            (folder / f"{state}-{tag}.json").unlink(missing_ok=True)
        store.write_json(folder / f"running-{tag}.json", {"pid": p.pid, "stage": "starting", "started": review.now(),
                                                          "request": request, "identity": identity})
    return status(project)


def _check_picture(project, picture_sha):
    """Verify the reviewed bytes, their timing and cut before handing off or accepting a check."""
    if not isinstance(picture_sha, str) or not re.fullmatch(r"[0-9a-f]{64}", picture_sha):
        raise ValueError("expected the full picture hash")
    home = review.home_of(project)
    pic = evidence.latest(home)
    if pic.get("file_sha256") != picture_sha or review.kind_of(project) != "kit":
        raise ValueError("a deep check needs the newest kit picture")
    v3 = cut_binding.v3(home / "raw")
    cut_binding.require_review(home, verify=v3)
    folder = evidence.inside(home, "beat/stitched/" + pic["stitched"])
    file = evidence.inside(folder, "review.mp4")
    if not file.is_file() or evidence.sha(file) != picture_sha:
        raise ValueError("the review file changed on disk")
    stitch = evidence.object_at(folder / "stitch.json")
    if stitch.get("file") != file.name or not evidence.binds(stitch, pic, active=True):
        raise ValueError("the stitch no longer matches this picture")
    profile = evidence.object_at(PROFILES)["profiles"][review.PROFILE]
    if v3 and (stitch.get("profile") != review.PROFILE or stitch.get("profile_hash") != evidence.digest(profile)):
        raise ValueError("the stitch is not of the complete review profile")
    lock = evidence.object_at(project / "beats.lock.json")
    m = ownership.load(project)
    if (not m or m["composition_rev"] != pic["composition_rev"]
            or m.get("lock_revision", pic["lock_revision"]) != pic["lock_revision"]
            or lock.get("revision") != pic["lock_revision"] or lock != evidence.object_at(folder / "beats.lock.json")):
        raise ValueError("the project or timing moved since the reviewed picture")
    if v3:
        def timing(record):
            return [(b["beat_id"], b["start_frame"], b["end_frame"]) for b in record.get("beats", [])]
        if timing(stitch) != timing(lock):
            raise ValueError("the stitch timing differs from the reviewed lock")
    if "shared" in m:
        from lock import revision_of
        from run import stale_files
        if revision_of(lock) != pic["lock_revision"]:
            raise ValueError("the reviewed beat timing no longer matches its revision")
        if stale_files(project, m):
            raise ValueError("review sources changed since the build")
    identity = evidence.digest([str(project), pic["stitched"], stitch, lock, cut_binding.decision_id(home / "raw"), profile])
    return {**pic, "file": str(file)}, identity


def reconcile(project, picture_sha, why):
    """Chase looked at the regions from this exact comparison and says the picture stands."""
    if not (why or "").strip():
        raise ValueError("a reconcile needs a reason")
    project = Path(project).resolve()
    root = store.root_of(project)
    with exclusive(root / "approvals/.deep.lock"), exclusive(review.home_of(project) / ".review-servers/notes.lock"):
        pic, identity = _check_picture(project, picture_sha)
        hold_for_notes(project, root, pic)
        if review.blocking(project, root, pic):
            raise ValueError("fix or waive the outstanding findings before reconciling")
        folder = approvals(root)
        path = folder / f"reconcile-{picture_sha[:16]}.json"
        held = evidence.object_at(path)
        if not held:
            raise ValueError("this picture has no regions waiting for you")
        record = held.get("record") or {}
        if record.get("result") != "RECONCILE" or not bound({**record, "result": "RECONCILED"}, pic):
            raise ValueError("these regions are not from the current picture and check")
        if "identity" in held or cut_binding.v3(review.home_of(project) / "raw"):
            comparison = evidence.object_at(folder / f"compare-{picture_sha[:16]}.json")
            if (held.get("identity") != identity or held.get("regions") != record.get("regions")
                    or comparison.get("pending") != evidence.digest([identity, record])):
                raise ValueError("these regions are not from the current picture and check")
        write_once(folder / f"{picture_sha[:16]}.json", {**record, "result": "RECONCILED",
                                                         "why": why.strip(), "reconciled": review.now()})
        path.unlink()
        activate(root, pic)
    return status(project)


# ---- the check


def _fresh_file(fresh, done, pic, *, legacy):
    """Never follow an absolute filename from a copied store into another checkout."""
    h = done.get("file_sha256")
    if not isinstance(h, str) or not re.fullmatch("[0-9a-f]{64}", h) or done.get("composition_rev") != pic["composition_rev"]:
        raise ValueError("fresh render names another composition or invalid hash")
    folder = Path(done["stitched"].replace("\\", "/")).parent.name
    if not re.fullmatch(r"review-[a-f0-9]{16}(?:-[a-f0-9]{16})?", folder):
        raise ValueError("fresh render names an invalid picture folder")
    file = evidence.inside(fresh, f"stitched/{folder}/review.mp4")
    if not legacy:
        expected = {**pic, "file_sha256": h}
        stitch = evidence.object_at(file.parent / "stitch.json")
        if (not evidence.binds(stitch, expected, active=True) or stitch.get("file") != "review.mp4"
                or stitch.get("profile") != review.PROFILE or evidence.sha(file) != h
                or stitch.get("profile_hash") != evidence.object_at(Path(pic["file"]).parent / "stitch.json").get("profile_hash")
                or evidence.object_at(file.parent / "beats.lock.json") != evidence.object_at(Path(pic["file"]).parent / "beats.lock.json")):
            raise ValueError("fresh file, timing or composition differs from the check")
    return file


def run_check(project, picture_sha, reuse=None, *, request=None, diagnostic=False):
    """Only a worker invited by start can activate a V3 approval. Manual checks just report.

    The pre-V3 Python qualification harness can still exercise its original
    handoff with an explicitly supplied store. The CLI never opts into it.
    """
    project = Path(project).resolve()
    home = review.home_of(project)
    if request is not None and (reuse is not None or diagnostic):
        raise ValueError("an approval worker must render its own fresh picture")
    if not isinstance(picture_sha, str) or not re.fullmatch("[0-9a-f]{64}", picture_sha):
        raise ValueError("expected the full picture hash")
    root = store.root_of(project)
    folder = evidence.inside(home, "beat/approvals")
    tag = picture_sha[:16]
    running = folder / f"running-{tag}.json"
    legacy = reuse is not None and not diagnostic and not cut_binding.v3(home / "raw")
    invited = request is not None or legacy
    held = {"pid": os.getpid(), "started": review.now()}
    if request is not None:
        with exclusive(folder / ".deep.lock"):
            held = evidence.object_at(running)
            if (not request or held.get("request") != request or held.get("pid") != os.getpid()
                    or held.get("stage") != "starting" or not held.get("identity")):
                raise ValueError("this approval check is not queued for this worker")
            store.write_json(running, {**held, "stage": "checking"})

    def stage(name, **fields):
        if invited:
            store.write_json(running, {**held, "stage": name, **fields})
        print(review.now(), name, fields, flush=True)

    def stop(state, **fields):
        if invited:
            store.write_json(folder / f"{state}-{tag}.json", {"created": review.now(), **fields})
        print(review.now(), state, fields.get("why", ""), flush=True)
        return state

    scratch = fresh = None
    try:
        pic, identity = _check_picture(project, picture_sha)
        if request is not None and held["identity"] != identity:
            raise ValueError("the requested picture, cut or timing changed before the check")
        started = time.perf_counter()
        code = None
        if reuse is not None:
            fresh = Path(reuse).resolve()
        else:
            base = evidence.inside(home, "beat-fresh")
            if base.resolve() != base:
                raise ValueError("refusing a redirected fresh store")
            base.mkdir(exist_ok=True)
            # Each invocation owns a new directory. No removal or reuse of a caller-selected path.
            if invited:
                fresh = Path(tempfile.mkdtemp(prefix=tag + "-", dir=base))
            else:
                scratch = tempfile.TemporaryDirectory(prefix=tag + "-", dir=base)
                fresh = Path(scratch.name)
            stage("rendering")
            code = subprocess.run([sys.executable, "-B", str(RUN), "draft", str(project), "--profile", review.PROFILE,
                                   "--store", str(fresh)], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode
        changes = sorted((fresh / "changes").glob("*.json"))
        done = evidence.object_at(changes[-1]) if changes else None
        if code not in (None, 0, 1) or not done or not done.get("file_sha256") or done.get("checks_unfinished"):
            return stop("error", why=f"the fresh render did not finish: run.py exited {code}")
        render_s = round(time.perf_counter() - started, 1)
        fresh_file = _fresh_file(fresh, done, pic, legacy=legacy)
        stage("comparing", render_s=render_s)
        started = time.perf_counter()
        numbers = compare(pic["file"], fresh_file)
        compare_s = round(time.perf_counter() - started, 1)
        limits = qualification()
        result, why = decide(numbers, limits)
        line = limits["pass_under"] if limits else dict.fromkeys(METRICS, 0)
        lock = evidence.object_at(Path(pic["file"]).parent / "beats.lock.json")
        found = regions(numbers, line, lock)
        if not legacy and evidence.sha(fresh_file) != done["file_sha256"]:
            raise ValueError("fresh render changed during comparison")
        fresh_pic = {"file_sha256": done["file_sha256"], "composition_rev": done["composition_rev"],
                     "stitched": fresh_file.parent.name, "status": done["status"]}
        left = review.blocking(project, fresh, fresh_pic)
        if not invited:
            if _check_picture(project, picture_sha)[1] != identity:
                raise ValueError("the requested picture, cut or timing changed during the check")
            verdict = "blocked" if left or code == 1 else result
            print(json.dumps({"result": verdict, "comparison": result, "why": why, "regions": found[:MAX_REGIONS],
                              "findings": left[:24], "fresh_file_sha256": done["file_sha256"], "approved": False}))
            return verdict
        regions_dir = folder / f"regions-{tag}-{uuid.uuid4().hex[:8]}"
        if found:
            write_crops(pic["file"], fresh_file, found, numbers["width"], numbers["height"], regions_dir)
        provenance = {"reused_fresh": bool(reuse), "fresh_store": str(fresh.resolve()), "fresh_file_sha256": done["file_sha256"], "approved_file_sha256": pic["file_sha256"]}
        extra = {"regions": found[:MAX_REGIONS], "regions_dir": str(regions_dir) if found else None, "why": why, "render_s": render_s, "compare_s": compare_s, "render": provenance}
        record = record_of(pic, done["file_sha256"], numbers, result, **extra)
        with exclusive(folder / ".deep.lock"), exclusive(home / ".review-servers/notes.lock"):
            if _check_picture(project, picture_sha)[1] != identity:
                raise ValueError("the requested picture, cut or timing changed during the check")
            if request is not None and evidence.object_at(running).get("request") != request:
                raise ValueError("the check was superseded")
            comparison = {**numbers, "render": provenance}
            if result == "RECONCILE":
                comparison["pending"] = evidence.digest([identity, record])
            store.write_json(folder / f"compare-{tag}.json", comparison)
            # The first all-beat check is visible in the player too.
            for path in (fresh / "checks" / pic["composition_rev"][:16]).glob(f"source-*{done['file_sha256'][:16]}.json"):
                store.write_json(root / "checks" / pic["composition_rev"][:16] / f"source-approval-{tag}.json", evidence.object_at(path))
            left = left or review.blocking(project, root, pic)
            if result == "FAIL":
                write_once(folder / f"{tag}.json", record)
            elif left or code == 1:
                return stop("blocked", why="the fresh render's checks did not pass", findings=left[:24], regions=found[:MAX_REGIONS], regions_dir=extra["regions_dir"])
            elif result == "RECONCILE":
                return stop("reconcile", why=why, regions=found[:MAX_REGIONS], regions_dir=extra["regions_dir"], record=record, identity=identity)
            else:
                write_once(folder / f"{tag}.json", record)
                if not review.open_notes(project, root, pic):
                    activate(root, pic)
        print(review.now(), result, why, {k: v for k, v in numbers.items() if k != "rows"}, flush=True)
        return result
    except Exception as exc:
        if invited:
            stop("error", why=str(exc))
        raise
    finally:
        if scratch is not None:
            scratch.cleanup()
        if invited and (request is None or evidence.object_at(running).get("request") == request):
            running.unlink(missing_ok=True)
        # Retain the invited worker's stitch and evidence, not its private render cache.
        if request is not None and fresh is not None and fresh.resolve() == fresh:
            for name in ("segments", "refs", "plans", "tmp"):
                cache = fresh / name
                if cache.resolve() == cache:
                    shutil.rmtree(cache, ignore_errors=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="command", required=True)
    c = sub.add_parser("check")
    c.add_argument("project")
    c.add_argument("--picture", required=True)
    mode = c.add_mutually_exclusive_group()
    mode.add_argument("--reuse-fresh", help="qualification only: a fresh store of this same composition")
    mode.add_argument("--request", help=argparse.SUPPRESS)
    d = sub.add_parser("compare")
    d.add_argument("a")
    d.add_argument("b")
    d.add_argument("--out")
    a = ap.parse_args(argv)
    if a.command == "check":
        result = run_check(a.project, a.picture, a.reuse_fresh, request=a.request, diagnostic=a.request is None)
        return 1 if result in ("error", "FAIL", "blocked") else 0
    numbers = compare(a.a, a.b)
    if a.out:
        store.write_json(a.out, {k: (v if k != "rows" else {str(f): r for f, r in v.items()}) for k, v in numbers.items()})
    print(json.dumps({k: v for k, v in numbers.items() if k != "rows"}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
