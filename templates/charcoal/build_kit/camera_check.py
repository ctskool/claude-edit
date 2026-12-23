#!/usr/bin/env python3
"""Find the places where his camera froze or stuttered, so nobody puts his face full frame there.

  python -B templates/charcoal/build_kit/camera_check.py work/<id>      start it in the background once the light camera copy
                                                                        (raw/review_cam_0.mp4, made for the cut page) exists.
                                                                        Run it again after his cut: seconds, the scan is kept.
  ... --rescan    read the light copy again    --cpu    no GPU decode    --out DIR    write there instead of work/<id>/raw

Two steps, because the light copy alone looks frozen whenever he sits still:
  1. the light copy, whole take: 4 or more frames in a row without change are candidates (d < 0.05, picture_check.py's d)
  2. two seconds of the original camera file for each candidate inside the cut: frozen when 4 or more frames in a row
     have d < 0.2. The rest is him sitting still.
It also lists stutter: a second or more in which every second to fourth frame is a doubled one. That comes from the camera
or OBS clock, not from the edit. It is a list from the light copy, not confirmed on the original.

Writes raw/camera-drops.json (times on the video's clock, with the words said) and raw/camera-scan.npz. When anything froze
it also makes raw/camera-drops.jpg. Uses raw/edl.json, or the draft raw/edl.auto.json before his cut. Never stops anything.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
import time

import numpy as np

import picture_check as pc

STILL, FROZEN, RUN = .05, .2, 4
DOUBLED = 8                              # doubled frames within a second


def stamp(path):
    s = Path(path).stat()
    return [s.st_size, s.st_mtime_ns]


def runs(mask, least):
    """[(first, count)] of the stretches of True that are long enough."""
    edge = np.flatnonzero(np.diff(np.r_[0, np.asarray(mask, np.int8), 0]))
    return [(int(a), int(b - a)) for a, b in zip(edge[::2], edge[1::2]) if b - a >= least]


def join(spans, gap):
    out = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1] + gap:
            out[-1][1] = max(b, out[-1][1])
        else:
            out.append([a, b])
    return [tuple(x) for x in out]


def doubled(d):
    """Stretches [first, last) with a doubled frame at least every fourth frame or so, between frames that do move."""
    d = np.nan_to_num(d)
    n = len(d)
    if n < 40:
        return []
    p = np.pad(d, 2, mode="edge")
    left, right = np.maximum(p[:n], p[1:n + 1]), np.maximum(p[3:n + 3], p[4:n + 4])
    lo, hi = np.minimum(left, right), np.maximum(left, right)
    st = (lo > .1) & (hi <= 3 * lo) & (d <= .35 * lo)
    hits = np.flatnonzero(np.convolve(st.astype(int), np.ones(30, int), "valid") >= DOUBLED)
    out = []
    for a, b in join([(int(h), int(h) + 30) for h in hits], 0):
        k = np.flatnonzero(st[a:b]) + a
        out.append((int(k[0]), int(k[-1]) + 1))
    return out


def takes_of(raw):
    """Per take: its camera file and how a frame of the take (the clock of the cut) becomes a frame of that file."""
    session, out, seen = pc.read_json(raw / "session.json", {}), [], {}
    fps = session.get("fps", 30.0)
    for f in session.get("files", []):
        cam = f.get("camera") or {"path": f["path"], "lag": 0, "seek_off": f.get("seek_off", 0), "frames": f["frames"]}
        k = seen.setdefault(cam["path"], len(seen))
        # rawcut.py render shows camera frame ceil(x + shift - .5) at frame x of the take
        shift = f.get("first", 0) - f["start_frame"] - cam["lag"] + f.get("pic_delay", 0) * fps
        out.append(dict(path=cam["path"], seek_off=cam.get("seek_off", 0), frames=cam.get("frames", f["frames"]), light=raw / f"review_cam_{k}.mp4",
                        first=f["start_frame"], last=f["start_frame"] + f["frames"], shift=int(np.ceil(shift - .5 - 1e-6))))
    return out, fps


def scan_light(raw, out, takes, gpu, again=False):
    """d of every light copy, kept in camera-scan.npz with the size and date of the copy it belongs to."""
    keep, old = out / "camera-scan.npz", {}
    if keep.exists() and not again:
        try:
            with np.load(keep, allow_pickle=False) as z:
                old = {k: z[k] for k in z.files}
        except (OSError, ValueError):
            old = {}
    new, fresh = {}, False
    for light in dict.fromkeys(t["light"] for t in takes):
        k, now = light.stem, np.array(stamp(light), np.int64)
        if k in old and np.array_equal(old.get(k + "-stamp"), now):
            new[k] = old[k]
        else:
            n, fps = pc.probe(light)
            new[k], fresh = pc.scan(light, n, fps, parts=4, gpu=gpu).d, True
            if not np.array_equal(now, np.array(stamp(light), np.int64)):
                raise ValueError(f"{light.name} changed while it was read, run this again")
        new[k + "-stamp"] = now
    if fresh:
        np.savez(out / "camera-scan.new.npz", **new)
        (out / "camera-scan.new.npz").replace(keep)
    return new, fresh


def pieces(raw, takes):
    """The cut as pieces: (first frame on the video's clock, take, first camera frame, frames)."""
    name = next((n for n in ("edl.json", "edl.auto.json") if (raw / n).exists()), None)
    keeps = pc.read_json(raw / name, {}).get("keeps", []) if name else [[t["first"], t["last"]] for t in takes]
    out, at = [], 0
    for a, b in keeps:
        for t in takes:
            x, y = max(a, t["first"]), min(b, t["last"])
            if x < y:
                out.append((at + x - a, t, x + t["shift"], y - x))
        at += b - a
    return out, name


def look(take, frame, fps, gpu):
    """Two seconds of the original camera around a candidate: the frozen runs in it, as camera frames."""
    a = max(0, frame - 15)
    sig = pc.Signals(60, fps)
    for g in ([True, False] if gpu else [False]):
        cmd = pc.command(take["path"], 0, 60, fps, g)
        cmd[cmd.index("-i"):cmd.index("-i")] = ["-ss", f"{max(0, (a - .5) / fps + take['seek_off']):.6f}"]
        raw = subprocess.run(cmd, capture_output=True).stdout
        k = len(raw) // (pc.W * pc.H)
        if k >= 30 or a + 60 > take["frames"] and k > RUN:
            break
    else:
        raise ValueError(f"could not read {Path(take['path']).name} at {pc.clock(a, fps)}")
    pics = np.frombuffer(raw, np.uint8, k * pc.W * pc.H).reshape(k, pc.H, pc.W).astype(np.int16)
    pc.take(sig, pics, 0, 0, np.full(60, -1), {})
    return freezes(sig.d, a)


def freezes(d, first=0):
    """The frozen stretches in d, as frames. A camera that drops out lets a single new frame through now and then and the
    recording's key frames add a little noise, so a confirmed run takes the nearly still runs beside it along."""
    d = np.nan_to_num(d, nan=9.)
    sure = runs(d < FROZEN, RUN)
    near = [(i, i + c) for i, c in runs(d < 2 * FROZEN, RUN)]
    return [(first + a, first + b) for a, b in join(near, 15) if any(a <= i < b for i, _ in sure)]


def confirm(todo, fps, gpu):
    with ThreadPoolExecutor(3) as ex:
        return list(ex.map(lambda c: look(c[0], c[1], fps, gpu), todo))


def check(home, out=None, gpu=True, again=False):
    t0 = time.time()
    raw = Path(home) / "raw"
    out = Path(out) if out else raw
    takes, fps = takes_of(raw)
    if not takes:
        sys.exit("give the project folder work/<id>, not its raw folder" if (Path(home) / "session.json").exists()
                 else f"no session.json in {raw}: run the prep first")
    missing = [t["light"].name for t in takes if not t["light"].exists()]
    if missing:
        sys.exit("the light camera copy is not there yet: " + ", ".join(sorted(set(missing))))
    out.mkdir(parents=True, exist_ok=True)
    seen, fresh = scan_light(raw, out, takes, gpu, again)
    t1 = time.time()
    for t in takes:
        t["d"] = seen[t["light"].stem]
        # The light copy is written at a steady 30 a second from the file's first moment, which can put one extra frame in front.
        t["extra"] = min(2, max(0, len(t["d"]) - t["frames"]))
    cut, source = pieces(raw, takes)

    todo, stutter = [], []
    for at, t, first, count in cut:
        a = max(0, first + t["extra"])
        d = t["d"][a:a + count]
        quiet = np.nan_to_num(d, nan=9.) < STILL
        # its key frames (every 8th) break a freeze into runs of 7: one look every second is enough
        for x, y in join([(x, x + c) for x, c in runs(quiet, RUN)], 8):
            todo += [(t, k) for k in range(first + x, first + y, 40)]
        t.setdefault("cut", []).append((at, first, count))
    for t in {id(t): t for _, t, _, _ in cut}.values():
        for a, b in doubled(t["d"]):
            a, b = a - t["extra"], b - t["extra"]
            stutter += [(at + max(a, f) - f, at + min(b, f + c) - f) for at, f, c in t["cut"] if min(b, f + c) - max(a, f) >= 15]
    frozen = []
    for (t, _), hits in zip(todo, confirm(todo, fps, gpu)):
        for a, b in hits:
            # only the part of the freeze that is in the video
            frozen += [(at + max(a, f) - f, at + min(b, f + c) - f, max(a, f), t) for at, f, c in t["cut"] if min(b, f + c) - max(a, f) >= RUN - 1]
    words = pc.read_json(raw / "cut_words.json", []) if source == "edl.json" else []
    row = lambda a, b: dict(start=round(a / fps, 2), end=round(b / fps, 2), at=pc.clock(a, fps), words=pc.words_between(words, a / fps - .5, b / fps + .5))
    record = dict(cut=source, candidates=len(todo), fps=fps,
                  frozen=[row(a, b) for a, b in join([(a, b) for a, b, _, _ in frozen], 15)],
                  stutter=[row(a, b) for a, b in join(stutter, 15)],
                  seconds=dict(scan=round(t1 - t0, 1) if fresh else 0, all=0))
    if frozen:
        picture(out / "camera-drops.jpg", record["frozen"], frozen, fps, gpu)
    else:
        (out / "camera-drops.jpg").unlink(missing_ok=True)
    record["seconds"]["all"] = round(time.time() - t0, 1)
    new = out / "camera-drops.new.json"
    new.write_text(json.dumps(record, indent=1), encoding="utf8")
    new.replace(out / "camera-drops.json")
    return record


def picture(path, rows, frozen, fps, gpu):
    """One row per frozen place from the original camera: six frames, a fifth of a second apart, across it."""
    from PIL import Image, ImageDraw
    w, h, lines = 320, 180, []
    for r in rows:
        a, _, cam, t = min((f for f in frozen if r["start"] * fps - 1 <= f[0] <= r["end"] * fps + 1), key=lambda f: f[0])
        seek = max(0, (cam - 6 - .5) / fps + t["seek_off"])
        for g in ([True, False] if gpu else [False]):
            cmd = pc.command(t["path"], 0, 31, fps, g, (w, h), "rgb24")
            cmd[cmd.index("-i"):cmd.index("-i")] = ["-ss", f"{seek:.6f}"]
            raw = subprocess.run(cmd, capture_output=True).stdout
            if len(raw) >= 31 * w * h * 3:
                break
        im = np.frombuffer(raw, np.uint8)[:len(raw) // (w * h * 3) * w * h * 3].reshape(-1, h, w, 3)
        line = Image.new("RGB", (6 * w, h + 26), "#17160f")
        ImageDraw.Draw(line).text((6, 3), f"{r['at']} to {pc.clock(round(r['end'] * fps), fps)}   his camera is frozen   says: {r['words']}"[:180], "#ff9b52", pc.font(16))
        for k in range(6):
            if 6 * k < len(im):
                line.paste(Image.fromarray(im[6 * k]), (k * w, 26))
        lines.append(line)
    page = Image.new("RGB", (6 * w, len(lines) * (h + 26)))
    for k, line in enumerate(lines):
        page.paste(line, (0, k * (h + 26)))
    page.save(path, quality=86)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run")
    ap.add_argument("--rescan", action="store_true")
    ap.add_argument("--cpu", action="store_true")
    ap.add_argument("--out")
    a = ap.parse_args()
    try:
        r = check(a.run, a.out, not a.cpu, a.rescan)
    except (ValueError, OSError) as exc:
        sys.exit(f"camera check: {exc}")
    print(f"camera check on {r['cut'] or 'the whole take'}: {r['seconds']['all']} s" + (f", {r['seconds']['scan']} s of it reading the light copy" if r["seconds"]["scan"] else ", scan reused")
          + f"; {r['candidates']} still places looked at in the original")
    for f in r["frozen"]:
        print(f"  frozen   {f['at']:>8} to {pc.clock(round(f['end'] * r['fps']), r['fps'])}   his camera is frozen here   \"{f['words'][:80]}\"")
    if not r["frozen"]:
        print("  frozen   nowhere")
    s = r["stutter"]
    if s:
        print(f"  stutter  {len(s)} stretches, {sum(x['end'] - x['start'] for x in s):.0f} s in all (doubled frames in the recording itself): " + ", ".join(x["at"] for x in s[:12]) + (" ..." if len(s) > 12 else ""))


if __name__ == "__main__":
    main()
