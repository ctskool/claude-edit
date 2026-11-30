"""Lip sync from a clap at the start of each recording.

Why: the camera path's delay changes between recording days even with a fixed OBS mic Sync Offset (2026-11-24: one
day had the voice ~180 ms late, the next was in sync). The speaker claps three times right after pressing record,
hands at chest height in shot; this measures, per take, how far the camera picture runs behind the voice and stores
it as the take's pic_delay, which `rawcut.py render` and the cut review page already apply.

Usage (after `rawcut.py session`, before the cut review page and `render`):
  python tools/clap_sync.py measure <raw_dir> [--secs 40] [--take K ...] [--floor -8] [--apply]
  python tools/clap_sync.py lips    <raw_dir> [--take K] [--n 8]    # no clap: strips around b/p words (needs words.json)

measure: finds the claps in the first --secs of each take's CAMERA file audio (a clap is a sharp transient that dies
within ~0.1 s, unlike a spoken p/b), finds the moment the hands meet in the picture (hand motion peaks, then stops at
contact), and prints the offset per clap and the median. Positive = picture BEHIND the voice. It writes
<raw_dir>/clap/clap_sync.json and one strip per clap (<raw_dir>/clap/take<K>_clap<n>.png: frames around the clap,
labelled with ms from the sound) for a check by eye before trusting the number. --apply writes the median into
session.json as pic_delay (same field `rawcut.py sync` sets). A re-run of `rawcut.py session` drops it: run again.

Accuracy: one frame is 33 ms at 30 fps; the contact time is interpolated within the frame where the motion stops, so
one clap is good to roughly +-15 ms and the median of three to roughly +-10 ms. People notice a voice ~45 ms early or
~125 ms late. If the claps disagree by more than 40 ms, read the strips and decide by eye.

lips: the fallback when he forgot to clap. For each p/b word after a pause it saves a strip of mouth frames around the
sound's onset (<raw_dir>/clap/lips_<n>.png). The lips part at the burst: the frame where they open, minus 0 ms, is the
offset. Read them and set the value with `rawcut.py sync <raw_dir> --pic-delay <s>`. The noise gate can cut a soft
word start, so prefer words that open loud ("But", "Because") and use several.
"""
import argparse
import json
import os
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from rawcut import load, save, ffprobe  # noqa: E402
from ffmpeg_compat import passthrough  # noqa: E402

SR = 48000


def pcm(path, t0, dur):
    """Mono audio from t0 (seconds on the file's video clock: ffmpeg trims both streams to the same output start)."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t0:.4f}", "-i", path, "-t", f"{dur:.3f}", "-vn", "-ac", "1",
                          "-ar", str(SR), "-f", "s16le", "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768


def gray(path, t0, dur, w=320, h=180, crop=None):
    vf = (f"crop={crop}," if crop else "") + f"scale={w}:{h},format=gray"
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t0:.4f}", "-i", path, "-t", f"{dur:.3f}", "-an", "-vf", vf,
                          *passthrough(), "-f", "rawvideo", "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, h, w).astype(np.float32)


def rgb(path, t0, dur, crop, w, h):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t0:.4f}", "-i", path, "-t", f"{dur:.3f}", "-an", "-vf",
                          f"crop={crop},scale={w}:{h}", *passthrough(), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3)


def env_db(x, ms=1):
    n = SR * ms // 1000
    e = np.sqrt(np.convolve(x ** 2, np.ones(n) / n, "same") + 1e-12)
    return 20 * np.log10(e + 1e-6)


def hf_share(x, i):
    """Share of the energy above 4 kHz in the 20 ms from sample i. A clap is broadband (synthetic ~0.75); his speech
    onsets through the OBS mic chain measured 0.000-0.013 (2026-11-25, 66 onsets in two takes)."""
    seg = x[i:i + SR // 50]
    if len(seg) < SR // 50:
        return 0.0
    sp = np.abs(np.fft.rfft(seg * np.hanning(len(seg)))) ** 2
    fr = np.fft.rfftfreq(len(seg), 1 / SR)
    return float(sp[fr > 4000].sum() / (sp.sum() + 1e-12))


def find_claps(x, floor=-8.0):
    """Clap onsets (seconds from the start of x) -> [(t, peak_db)]. A candidate jumps 25+ dB to a peak inside 15 ms
    that reaches floor dBFS, stays within 10 dB of that peak for at most 40 ms, has fallen 15+ dB 40-100 ms later and
    carries real energy above 4 kHz (or is gate-sharp: 15 ms wide at most and fallen 40+ dB). His mic's noise gate makes every word start from silence, so the jump alone is not enough (2026-11-25: 24
    false claps in a minute of speech). Then only a group counts: 2+ candidates 0.3-3 s apart."""
    db = env_db(x)
    step = SR // 1000
    d = db[::step]                                   # 1 ms grid
    cand, k = [], 30
    while k < len(d) - 150:
        if d[k] > -35 and d[k] - d[k - 30:k - 10].min() > 25:
            pk = k + int(np.argmax(d[k:k + 15]))
            width = int((d[pk - 5:pk + 200] > d[pk] - 10).sum())
            decay = d[pk] - d[pk + 40:pk + 100].mean()
            on = k - 10 + int(np.argmax(d[k - 10:pk + 1] > d[pk] - 20))
            s0 = on * step - step
            fine = s0 + int(np.argmax(db[s0:s0 + 2 * step] > d[pk] - 20))
            hf = hf_share(x, fine)
            # His real claps through the OBS mic chain (2026-11-25, two recordings): the noise suppression strips the
            # highs (hf 0.000-0.027) and the gate shuts at once, so they are 4-11 ms wide, fall 47-69 dB and peak at
            # -1 to -4 dBFS. Speech has both shapes too: 2.2 h of his speech in four recordings (2026-11-30) held 150
            # candidates, sibilants with hf up to 0.998 and gated word starts falling 40-57 dB, but every one peaked
            # at -12.6 dBFS or quieter. So a clap must also come close to full scale (floor, default -8 dBFS).
            if d[pk] >= floor and ((width <= 40 and decay >= 15 and hf >= 0.05) or (width <= 15 and decay >= 40)):
                cand.append((fine / SR, float(d[pk])))
            k = pk + 250                             # one event, not its echo
            continue
        k += 1
    grouped = [c for i, c in enumerate(cand)
               if any(0.3 <= abs(c[0] - o[0]) <= 3.0 for j, o in enumerate(cand) if j != i)]
    return grouped


def contact(path, ta, fps, take_tag, outdir, n):
    """Picture time of the hands meeting near the clap heard at ta (camera-file seconds). Returns (tv, info)."""
    win = 0.6
    t0 = round((ta - win) * fps) / fps
    g = gray(path, t0, 2 * win)
    if len(g) < 10:
        return None, "no frames"
    m = np.abs(np.diff(g, axis=0))                   # m[j]: change from frame j to j+1, centred at t0 + (j + .5)/fps
    # the hands: the grid cells that move most in this window
    H, W = g.shape[1:]
    cell = 20
    cells = m.reshape(len(m), H // cell, cell, W // cell, cell).mean((2, 4))
    tot = cells.sum(0)
    mask = tot >= np.percentile(tot, 92)
    s = cells[:, mask].mean(1)
    # Contact = where fast hand motion stops dead. Interval b (frame b -> b+1) holds the contact: the frames before it
    # move at full speed, the ones after barely move, and s[b] is the part of the interval the hands still travelled.
    best = None
    for b in range(3, len(s) - 3):
        tb = t0 + (b + 0.5) / fps
        if abs(tb - ta) > 0.35:                      # the picture can sit up to ~0.3 s either side of the sound
            continue
        before, after = s[b - 3:b].mean(), s[b + 1:b + 4].mean()
        if before > 3 * after + 1e-3 and s[b - 3:b].min() > after:
            score = before - after
            if best is None or score > best[0]:
                best = (score, b, before, after)
    if best is None:
        return None, "no stop in the hand motion"
    _, b, before, after = best
    f = float(np.clip((s[b] - after) / max(1e-6, before - after), 0, 1))
    tv = t0 + (b + f) / fps
    strength = float(before / (after + 1e-3))
    # strip: the hand box at full res, frames around the contact
    ys, xs = np.nonzero(mask)
    st = ffprobe(path, "-select_streams", "v:0", "-show_entries", "stream=width,height")["streams"][0]; vw, vh = int(st["width"]), int(st["height"])
    sx, sy = vw / W, vh / H
    x0, x1 = max(0, (xs.min() - 1) * cell * sx), min(vw, (xs.max() + 2) * cell * sx)
    y0, y1 = max(0, (ys.min() - 1) * cell * sy), min(vh, (ys.max() + 2) * cell * sy)
    cw, ch = int(x1 - x0) // 2 * 2, int(y1 - y0) // 2 * 2
    th = 200
    tw = max(2, int(th * cw / max(1, ch)) // 2 * 2)
    fr = rgb(path, t0, 2 * win, f"{cw}:{ch}:{int(x0)}:{int(y0)}", tw, th)
    try:
        from PIL import Image, ImageDraw
        jc = int(round((tv - t0) * fps))
        sel = [i for i in range(jc - 4, jc + 5) if 0 <= i < len(fr)]
        img = Image.new("RGB", (tw * len(sel), th + 24), "white"); d = ImageDraw.Draw(img)
        for k, i in enumerate(sel):
            img.paste(Image.fromarray(fr[i]), (tw * k, 0))
            d.text((tw * k + 4, th + 5), f"{1000 * (t0 + i / fps - ta):+.0f} ms", fill="black")
        img.save(os.path.join(outdir, f"{take_tag}_clap{n}.png"))
    except ImportError:
        pass
    return tv, f"motion before/after contact {strength:.0f}x"


def measure(a):
    S = load(a.dir, "session.json")
    fps = S["fps"]
    outdir = os.path.join(a.dir, "clap"); os.makedirs(outdir, exist_ok=True)
    report = {}
    for k, f in enumerate(S["files"], 1):
        if a.take and k not in a.take:
            continue
        src = f.get("camera", {}).get("path") or f["path"]
        x = pcm(src, 0, a.secs)
        claps = find_claps(x, a.floor)
        print(f"take {k}: {os.path.basename(src)}: {len(claps)} clap(s) in the first {a.secs:g} s")
        offs = []
        for n, (ta, pk) in enumerate(claps[:6], 1):
            tv, info = contact(src, ta, fps, f"take{k}", outdir, n)
            if tv is None:
                print(f"  clap {n} at {ta:6.3f}s ({pk:.0f} dBFS): no hand contact found ({info})")
                continue
            offs.append(tv - ta)
            print(f"  clap {n} at {ta:6.3f}s ({pk:.0f} dBFS): hands meet at {tv:6.3f}s -> picture {1000 * (tv - ta):+.0f} ms vs voice ({info})")
        rec = {"source": src, "claps": [[round(t, 4), round(p, 1)] for t, p in claps], "offsets_ms": [round(1000 * o) for o in offs]}
        if offs:
            med = float(np.median(offs)); spread = 1000 * (max(offs) - min(offs))
            rec.update(median_ms=round(1000 * med), spread_ms=round(spread))
            flag = "  <-- claps disagree: read the strips" if spread > 40 else ""
            print(f"  => picture {1000 * med:+.0f} ms vs voice (spread {spread:.0f} ms over {len(offs)}){flag}")
            if a.apply and spread <= 40:
                f["pic_delay"] = round(med, 4)
                print(f"  set pic_delay {med:+.4f} s on take {k}")
            elif a.apply:
                print("  not applied: spread over 40 ms")
        else:
            print("  no usable clap: run `clap_sync.py lips` and read the strips"
                  + ("" if claps else " (none heard: a clap must reach --floor dBFS, and OBS noise suppression can eat a soft one)"))
        report[str(k)] = rec
    save(outdir, "clap_sync.json", report)
    if a.apply:
        save(a.dir, "session.json", S)
    print(f"strips and report in {outdir}")


def lips(a):
    S = load(a.dir, "session.json"); fps = S["fps"]
    words = load(a.dir, "words.json")
    outdir = os.path.join(a.dir, "clap"); os.makedirs(outdir, exist_ok=True)
    k = (a.take or 1) - 1
    f = S["files"][k]
    cam = f.get("camera")
    src = cam["path"] if cam else f["path"]
    lag = (cam["lag"] if cam else 0) / fps
    picks = [(s, t) for i, (t, s, e) in enumerate(words) if i and t[:1].lower() in "pb"
             and s - words[i - 1][2] >= 0.25 and f["start"] + 1 <= s < f["start"] + f["dur"] - 1]
    if not picks:
        sys.exit("no p/b word after a pause in this take")
    step = max(1, len(picks) // a.n)
    from PIL import Image, ImageDraw
    st = ffprobe(src, "-select_streams", "v:0", "-show_entries", "stream=width,height")["streams"][0]; vw, vh = int(st["width"]), int(st["height"])
    crop = a.crop or f"{vw * 135 // 1000 // 2 * 2}:{vh * 166 // 1000 // 2 * 2}:{vw * 437 // 1000}:{vh * 546 // 1000}"
    for n, (s, t) in enumerate(picks[::step][:a.n], 1):
        tf = s - f["start"] - lag                         # seconds in the source file
        t0 = round((tf - 0.6) * fps) / fps
        x = pcm(src, t0, 1.2); d = env_db(x)[::SR // 1000]
        w0, w1 = 350, 900
        on = w0 + int(np.argmax(d[w0:w1] > max(-45, np.percentile(d[w0:w1], 10) + 25)))
        tb = t0 + on / 1000
        fr = rgb(src, t0, 1.2, crop, 260, 180)
        jb = int(round((tb - t0) * fps))
        sel = [i for i in range(jb - 7, jb + 4) if 0 <= i < len(fr)]
        img = Image.new("RGB", (260 * len(sel), 204), "white"); dr = ImageDraw.Draw(img)
        for q, i in enumerate(sel):
            img.paste(Image.fromarray(fr[i]), (260 * q, 0))
            dr.text((260 * q + 4, 186), f"{1000 * (t0 + i / fps - tb):+.0f} ms", fill="black")
        p = os.path.join(outdir, f"lips_{n}.png"); img.save(p)
        print(f"{p}: '{t}' at session {s:.2f}s, sound onset {tb:.3f}s in {os.path.basename(src)}")
    print("Read each strip: the first frame with the lips apart, in ms, is the picture's delay behind the voice "
          "(negative = picture early). Set the agreed value with rawcut.py sync <raw_dir> --pic-delay <seconds>.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("measure"); p.add_argument("dir"); p.add_argument("--secs", type=float, default=40)
    p.add_argument("--take", type=int, nargs="*"); p.add_argument("--apply", action="store_true")
    p.add_argument("--floor", type=float, default=-8.0, help="dBFS a clap must reach (default -8; lower it for a quiet mic)")
    p = sub.add_parser("lips"); p.add_argument("dir"); p.add_argument("--take", type=int); p.add_argument("--n", type=int, default=8)
    p.add_argument("--crop", help="mouth crop W:H:X:Y in the camera file (default: centre of a 16:9 face shot)")
    a = ap.parse_args()
    {"measure": measure, "lips": lips}[a.cmd](a)


if __name__ == "__main__":
    main()
