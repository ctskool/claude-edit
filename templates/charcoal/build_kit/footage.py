#!/usr/bin/env python3
"""Look at source footage in a second or two, and cut clips from it. One command for both, so nobody scripts ffmpeg.

LOOK: a labelled sheet per clip. A project (work/<id>) or a writer copy (work/<id>/full-A), then one or more clips.
  python -B templates/charcoal/build_kit/footage.py work/<id>/full-A capture/plates/orb_wide.mp4 shared/typing.mp4
  python -B templates/charcoal/build_kit/footage.py work/<id>/full-A raw/cut.mp4 --from 56 --to 154 --every 2
  python -B templates/charcoal/build_kit/footage.py work/<id>/full-A orb_wide --at 4.3,5.7,7.4 --full
A clip is a path in the copy, in the project or anywhere, or just its name when only one clip has it.
12 even frames unless you give --count N, --every S or --at t1,t2. --crop x,y,w,h in pixels of the source. --cell 640
makes the pictures on the sheet that wide. --full takes them from the source itself and also saves each as a PNG.
raw/cut.mp4 and raw/cam_cut.mp4 come with his words. --words prints everything he says in that stretch.

CUT: clips for a scene, the way the kit wants them (30 fps, a keyframe every 15 frames, near lossless, bt709, no sound).
  python -B templates/charcoal/build_kit/footage.py work/<id>/full-A --cut \\
      hk-orb=orb_wide:6.3:13.9  "hk-page=shared/page_scroll.mp4:65.9:69.8:crop=0,30,2720,1530:scale=1920"
  name=clip:from:to, then any of crop=x,y,w,h  scale=W or WxH  speed=2 (twice as fast)  hold=S (the last picture stays
  S seconds longer). `to` can be `end`. Writes full-A/assets/media/<name>.mp4. A clip that would run out is refused,
  unless hold= is given.

PREPARE: after_cut.py starts this in the background. Run it yourself when new captures arrive.
  python -B templates/charcoal/build_kit/footage.py work/<id> --prepare
Makes the small copies the sheets are read from, and one overview sheet per clip in work/<id>/.footage/overview/.

Second t shows the picture that is on screen at t: the last frame that starts at or before it. A cut from t begins with
that same picture, and so does a <video> with data-media-start = t. The small copies hold every frame of the source at
its own time. They live in work/<id>/.footage, are shared by all writer copies, and are never part of the video.
They are made by default on Windows, where this was measured. Elsewhere, and with CLAUDE_EDIT_FOOTAGE_PROXY=0, the sources are
read directly and nothing is prepared; =1 turns the copies on. Nothing here has run on macOS or Linux.
"""
import argparse
from concurrent.futures import Future, ThreadPoolExecutor
import contextlib
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

KIT = Path(__file__).resolve().parent
ROOT = KIT.parents[2]
sys.path[:0] = [str(KIT), str(ROOT / "tools")]
from edit_files import exclusive, process_alive, write_json
import stills

REV = 1                                     # raise when a small copy or a cut is made differently
WIDTH, GOP = 960, 10                        # of a small copy
VIDEO = {".mp4", ".mov", ".m4v", ".webm", ".mkv"}
QUICK = 1800 * 3840 * 2160                  # pixels: a minute of 4K at 30 fps. Longer clips are never waited for
KEEP_RUNS, MIN_FREE = 60, 15 * 1024 ** 3
# The picture on screen at a second (0 here, after -ss): HyperFrames' own rule. A file in milliseconds writes 1/30 as
# 0.033 or 0.067, up to half a millisecond off, so a frame counts from one millisecond before its time.
SHOWN = "settb=AVTB,setpts=(PTS-1000)/{speed},fps=30:start_time=0:round=up"
TAGS = ["-colorspace:v", "bt709", "-color_primaries:v", "bt709", "-color_trc:v", "bt709", "-color_range", "tv"]
TRUE = "accurate_rnd+full_chroma_int+full_chroma_inp"        # without these ffmpeg takes a level or two off the green of a capture
QUIET = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}


class Refused(ValueError):
    """Something the caller has to change. Said in one line."""


def off():
    return os.environ.get("CLAUDE_EDIT_FOOTAGE_PROXY", "1" if sys.platform == "win32" else "0") == "0"


def run(cmd):
    return subprocess.run([str(c) for c in cmd], stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf8", errors="replace", **QUIET)


def g(x):
    return f"{x:.3f}".rstrip("0").rstrip(".")


# ---------- the project and its clips ----------
def home_of(path):
    """(the project work/<id>, the copy that was named or None)"""
    path = Path(path).resolve()
    if not path.is_dir():
        raise Refused(f"no folder {path}")
    if (path.name == "full" or path.name.startswith("full-")) and (path / "tools").is_dir():
        return path.parent, path
    return path, None


def cache(home):
    folder = home / ".footage"
    if not (folder / ".gitignore").is_file():
        folder.mkdir(exist_ok=True)
        (folder / ".gitignore").write_text("*\n", encoding="ascii")
    return folder


def named_in_media(home):
    """Clips MEDIA.md names, looked for from the project and from every folder the page names."""
    try:
        text = (home / "MEDIA.md").read_text(encoding="utf8", errors="replace")
    except OSError:
        return []
    names = [x.strip() for x in re.findall(r"`([^`\n]+)`", text)] + re.findall(r"(?:[A-Za-z]:)?[\w./\\~+-]*\.(?:mp4|mov|m4v|webm|mkv)\b", text)
    bases = [home]
    for n in names:
        with contextlib.suppress(OSError, ValueError):
            if Path(n).is_absolute() and Path(n).is_dir():
                bases.append(Path(n))
    out = []
    for n in names:
        if Path(n).suffix.lower() not in VIDEO or "*" in n:
            continue
        for base in bases:
            with contextlib.suppress(OSError, ValueError):
                if (base / n).is_file():
                    out.append((base / n).resolve())
                    break
    return out


def clips(home):
    """Every clip of the project: the cut, the captures, what is shared, what MEDIA.md names."""
    out = [home / "raw" / n for n in ("cut.mp4", "cam_cut.mp4")]
    for top in ("capture", "shared"):
        for folder, subs, names in os.walk(home / top):
            subs[:] = sorted(s for s in subs if not s.startswith("."))
            out += [Path(folder) / n for n in sorted(names) if Path(n).suffix.lower() in VIDEO and not n.startswith(".")]
    return once(p for p in [*out, *named_in_media(home)] if p.is_file())


def once(paths):
    """Each file one time, under the first name it came with."""
    seen = {}
    for p in paths:
        seen.setdefault(p.resolve(), p)
    return list(seen.values())


def find(name, home, copy):
    for base in (copy, home, Path.cwd()):
        if base and (base / name).is_file():
            return (base / name).resolve()
    known = [*clips(home), *(sorted((copy / "assets/media").glob("*.mp4")) if copy else [])]
    hits = [p for p in known if name in (p.name, p.stem)]
    if len(hits) == 1:
        return hits[0].resolve()
    # A clip and other versions of it in a folder below its own (plates/orb.mp4, plates/fast/orb.mp4): the bare name is the first.
    top = [p for p in hits if all(p.parent in q.parents for q in hits)]
    if len(top) == 1:
        return top[0].resolve()
    if hits:
        raise Refused(f"{name} is more than one clip: " + ", ".join(label(p, home) for p in hits))
    raise Refused(f"no clip {name}. Known: " + ", ".join(label(p, home) for p in known[:40]))


def label(path, home):
    path = Path(path)
    return path.relative_to(home).as_posix() if path.is_relative_to(home) else path.name


def identity(path):
    """What the file is, wherever it stands: size, write time and samples of its bytes. A link or a moved file keeps it."""
    s = path.stat()
    h = hashlib.sha256(f"{REV}/{WIDTH}/{GOP}/{s.st_size}/{s.st_mtime_ns}".encode())
    span = 65536
    with path.open("rb") as f:
        for at in sorted({max(0, s.st_size - span) * i // 15 for i in range(16)}):      # the frame table is in the first or last of them
            f.seek(at)
            h.update(f.read(span))
    return h.hexdigest()[:32]


def probe(path):
    r = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
             "stream=codec_name,width,height,avg_frame_rate,r_frame_rate,time_base,start_time,duration,nb_frames,color_space,color_transfer:"
             "stream_side_data=rotation:format=start_time,duration", "-of", "json", path])
    try:
        data = json.loads(r.stdout)
        v, form = data["streams"][0], data.get("format", {})
    except (ValueError, KeyError, IndexError):
        raise Refused(f"no readable picture in it ({(r.stderr.strip().splitlines() or ['no video stream'])[0].split('] ')[-1][:120]})") from None

    def num(x, other=0.):
        try:
            return float(x)
        except (TypeError, ValueError):
            return other

    def rate(x):
        a, _, b = str(x).partition("/")
        return num(a) / (num(b, 1) or 1)
    begin = num(form.get("start_time"))                         # -ss counts from here: the earliest stream, often the sound
    start = num(v.get("start_time"), begin)
    w, h = int(v["width"]), int(v["height"])
    if any(abs(int(num(s.get("rotation")))) % 180 == 90 for s in v.get("side_data_list", [])):
        w, h = h, w
    fps = rate(v.get("avg_frame_rate")) or rate(v.get("r_frame_rate")) or 30.
    length = num(v.get("duration"))
    if not length:                                              # an MKV only says how long the whole file is, and counts from zero
        times = frame_times(path)
        length = times[-1] - times[0] + 1 / fps if times else 0
    return {"w": w, "h": h, "fps": fps, "off": start - begin, "end": start - begin + length, "start": start, "begin": begin,
            "tb": int(str(v.get("time_base", "1/90000")).partition("/")[2] or 90000), "nb": int(num(v.get("nb_frames"))),
            "matrix": v.get("color_space", "unknown"), "transfer": v.get("color_transfer", "")}


def frame_times(path):
    """Every frame's time in the file's own clock, read from the packets."""
    r = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time,flags", "-of", "csv=p=0", path])
    return sorted(round(float(t), 4) for t, flags in (x.split(",")[:2] for x in r.stdout.split() if "," in x) if t != "N/A" and "D" not in flags)


# ---------- the small copies ----------
@contextlib.contextmanager
def slot(home, kind, n):
    """At most n of a kind of work at once in this project, whoever asks."""
    while True:
        for i in range(n):
            held = exclusive(cache(home) / "locks" / f"{kind}-{i}", timeout=0)
            try:
                held.__enter__()
            except TimeoutError:
                continue
            try:
                yield
            finally:
                held.__exit__(None, None, None)
            return
        time.sleep(.05)


def small_width(info):
    return min(WIDTH, info["w"]) // 2 * 2


def recipes(src, info, part):
    """The card does all of it on about one core. Without one, or for a format it cannot read, four cores do."""
    head = ["ffmpeg", "-v", "error", "-nostdin", "-y"]
    tail = ["-fps_mode", "passthrough", "-enc_time_base", "demux", "-g", GOP, "-bf", "0", "-video_track_timescale", info["tb"], "-movie_timescale", info["tb"], "-f", "mp4", part]
    w = small_width(info)
    h = max(2, round(info["h"] * w / info["w"] / 2) * 2)
    steps, a, b = [], info["w"], info["h"]
    while a >= 2 * w and b >= 2 * h:                  # by halves: one big step on the card makes small type sparkle
        a, b = max(w, a // 4 * 2), max(h, b // 4 * 2)
        steps.append(f"scale_cuda={a}:{b}:interp_algo=bilinear")
        if (a, b) == (w, h):
            break
    if not steps or (a, b) != (w, h):
        steps.append(f"scale_cuda={w}:{h}:interp_algo=bilinear")
    steps[-1] += ":format=yuv420p"
    yield [*head, "-hwaccel", "cuda", "-hwaccel_output_format", "cuda", "-copyts", "-i", src, "-map", "0:v:0", "-an", "-sn", "-dn",
           "-vf", ",".join(steps), "-c:v", "h264_nvenc", "-preset", "p2", "-rc", "constqp", "-qp", "26", *tail]
    yield [*head, "-threads", "4", "-copyts", "-i", src, "-map", "0:v:0", "-an", "-sn", "-dn", "-vf", f"scale={w}:{h}:flags=area,format=yuv420p",
           "-c:v", "libx264", "-preset", "ultrafast", "-qp", "24", "-threads", "4", *tail]


def ready(home, key):
    """(small copy, what is known about its source) or None. The film is put in place last, so it is whole when it is there."""
    folder = cache(home) / "small"
    try:
        info = json.loads((folder / f"{key}.json").read_bytes())
        return (folder / f"{key}.mp4", info) if info.get("same") and (folder / f"{key}.mp4").is_file() else None
    except (OSError, ValueError):
        return None


class Yielded(Exception):
    pass


def make_small(home, src, key, wait=60., busy=None):
    """The small copy, made once however many ask. None when it cannot stand in for the source.
    busy(): asked while it runs. A reason to stop ends it at once."""
    folder = cache(home) / "small"
    folder.mkdir(exist_ok=True)
    with exclusive(cache(home) / "locks" / key, timeout=wait):
        if made := ready(home, key):
            return made
        with contextlib.suppress(OSError, ValueError):
            if json.loads((folder / f"{key}.json").read_bytes()).get("same") is False:
                return None                                            # tried before: this file cannot have one
        for old in folder.glob(f"{key}.*.part"):
            old.unlink(missing_ok=True)
        info = probe(src)
        part = folder / f"{key}.{os.getpid()}.part"
        why = ""
        try:
            for cmd in recipes(src, info, part):
                with slot(home, "make", 2), tempfile.TemporaryFile() as log:
                    p = subprocess.Popen([str(c) for c in cmd], stdin=subprocess.DEVNULL, stdout=log, stderr=log, **QUIET)
                    try:
                        while p.poll() is None:
                            if reason := busy and busy():
                                raise Yielded(reason)
                            time.sleep(.5 if busy else .02)
                    finally:
                        if p.poll() is None:
                            p.kill()
                            p.wait()
                    log.seek(0)
                    why = log.read().decode("utf8", "replace").strip()[-300:]
                if p.returncode or not part.is_file() or not part.stat().st_size:
                    continue
                got = probe(part)
                # Same number of frames, first and last at the same time. When the source does not say, read every time.
                same = bool(info["nb"]) and got["nb"] == info["nb"] and abs(got["start"] - info["start"]) < .002 and abs(got["end"] - info["end"] + info["off"] - got["off"]) < .05
                if not same:
                    a, b = frame_times(src), frame_times(part)
                    same = bool(a) and len(a) == len(b) and max(abs(x - y) for x, y in zip(a, b)) < .001
                if same:
                    if identity(src) != key:
                        raise Refused(f"{src.name} changed while its small copy was made. Ask again.")
                    info.update(small=[got["w"], got["h"]], path=str(src), same=True)
                    write_json(folder / f"{key}.json", info)
                    for wait in (.1, .3, 1, None):
                        try:
                            os.replace(part, folder / f"{key}.mp4")
                            break
                        except PermissionError:                        # a virus scanner has it for a moment
                            if wait is None:
                                raise
                            time.sleep(wait)
                    return ready(home, key)
                why = "its frames do not come out at the source's times"
        finally:
            for _ in range(20):
                try:
                    part.unlink(missing_ok=True)
                    break
                except OSError:
                    time.sleep(.05)
        write_json(folder / f"{key}.json", dict(info, path=str(src), same=False, why=why))
        return None


# ---------- pictures ----------
def grab(file, times, outs, tail):
    """One picture per second asked, all in one ffmpeg. For small copies: every picture is a few frames after a keyframe."""
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-y"]
    for t in times:
        cmd += ["-threads", "1", "-noaccurate_seek", "-ss", f"{max(0, t):.6f}", "-i", file]
    cmd += ["-filter_complex", ";".join(f"[{i}:v:0]{SHOWN.format(speed=1)},{tail}[o{i}]" for i in range(len(times)))]
    for i, out in enumerate(outs):
        cmd += ["-map", f"[o{i}]", "-frames:v", "1", "-update", "1", out]
    r = run(cmd)
    if any(not Path(o).is_file() for o in outs):
        raise Refused(f"no picture from {Path(file).name}: {r.stderr.strip()[-300:]}")


def direct(home, src, times, outs, tail):
    """The same pictures from the source itself. The graphics card decodes when it can, and only the pictures asked for leave
    it. Even steps closer than its keyframes are read in one go, not decoded again for each picture."""
    step = round(times[1] - times[0], 3) if len(times) > 2 else 0
    if 0 < step <= 4 and all(abs(t - times[0] - i * step) < .0005 for i, t in enumerate(times)):
        size = max(3, math.ceil(len(times) / 3))
        groups = [range(i, min(i + size, len(times))) for i in range(0, len(times), size)]
    else:
        groups = [[i] for i in range(len(times))]

    def one(group):
        place = outs[group[0]]
        run_of = place.with_name(f"{place.stem}-%05d{place.suffix}")
        shown = SHOWN.format(speed=1).replace("fps=30", f"fps=1000/{round(step * 1000)}") if len(group) > 1 else SHOWN.format(speed=1)
        with slot(home, "read", 4):                                    # over all writers of the project
            for card in (True, False):
                head = ["-hwaccel", "cuda", "-hwaccel_output_format", "cuda", "-extra_hw_frames", "4"] if card else ["-threads", "2"]
                r = run(["ffmpeg", "-v", "error", "-nostdin", "-y", *head, "-noaccurate_seek", "-ss", f"{times[group[0]]:.6f}", "-i", src, "-map", "0:v:0",
                         "-vf", f"{shown},{'hwdownload,format=nv12,' if card else ''}{tail}", "-frames:v", len(group), "-start_number", "0", run_of])
                got = [Path(str(run_of).replace("%05d", f"{k:05d}")) for k in range(len(group))]
                if all(p.is_file() for p in got):
                    for k, p in zip(group, got):
                        os.replace(p, outs[k])
                    return
        raise Refused(f"no picture from {src.name}: {r.stderr.strip()[-300:]}")
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(one, groups))


def fitted(crop, info, size=None):
    """The crop filter for a file of this size, in even pixels. crop is in pixels of the source."""
    if not crop:
        return ""
    x, y, w, h = crop
    if min(x, y) < 0 or min(w, h) < 2 or x + w > info["w"] or y + h > info["h"]:
        raise Refused(f"crop {x},{y},{w},{h} is not inside the picture ({info['w']}x{info['h']})")
    k = (size[0] / info["w"], size[1] / info["h"]) if size else (1, 1)
    x, y, w, h = (int(v * k[i % 2] + 1e-6) // 2 * 2 for i, v in enumerate((x, y, w, h)))
    return f"crop={max(2, w)}:{max(2, h)}:{x}:{y},"


def matrix(info):
    """An untagged HD file is shown as bt709 (what the browser and HyperFrames assume)."""
    return "setparams=colorspace=bt709," if info["matrix"] in ("unknown", "", None) and info["h"] >= 720 else ""


class Said(stills.Words):
    def __init__(self, file):
        try:
            self.rows = [(str(r[0]), float(r[1]), float(r[2])) for r in json.loads(file.read_bytes())]
        except (OSError, ValueError, TypeError, KeyError, IndexError):
            self.rows = []


def words_for(path, home):
    cut = [home / "raw" / n for n in ("cut.mp4", "cam_cut.mp4")]
    return Said(home / "raw/cut_words.json") if any(path == c.resolve() for c in cut) else None


def moments(a, info):
    """The seconds to show."""
    last = max(0., info["end"] - .5 / max(info["fps"], 1))             # inside the last frame
    if a.at:
        late = [t for t in a.at if t >= info["end"] + .001]
        if late:
            raise Refused(f"the clip ends at {g(info['end'])} s: there is no {', '.join(map(g, late))}")
        return [min(t, last) for t in a.at]                            # its exact length means its last picture
    lo, hi = a.start or 0., info["end"] if a.to is None else a.to
    if lo >= info["end"] or hi <= lo:
        raise Refused(f"nothing between {g(lo)} and {g(hi)} s: the clip is {g(info['end'])} s long")
    hi = min(hi, info["end"])
    if a.every:
        n = math.floor((hi - lo) / a.every - 1e-6) + 1
        return [lo + i * a.every for i in range(n)]
    n = a.count or 12
    hi = min(hi, last)
    step = math.floor((hi - lo) / max(1, n - 1) * 1000) / 1000
    return [round(lo + i * step, 4) for i in range(n)] if step else [lo]


def look(home, src, a, out, name):
    """The sheets of one clip: (paths, one line about them)."""
    t0 = time.time()
    key = identity(src)
    made = None if off() or a.full else ready(home, key)
    info, route, later = made[1] if made else probe(src), "small copy", False
    times = moments(a, info)
    if len(times) > 400:
        raise Refused(f"{len(times)} pictures of {src.name}: choose a longer --every or a shorter stretch")
    cell = a.cell or (1100 if a.full else 640 if len(times) <= 12 else 480)
    # a crop finer than the small copy can show comes from the source
    fine = a.crop and a.crop[2] * small_width(info) / info["w"] < cell * .7
    if off() or a.full or fine:
        made, route = None, "source" if not fine or a.full else "source, for the detail of this crop"
    elif not made:
        if info["w"] * info["h"] * info["fps"] * info["end"] <= QUICK:
            with contextlib.suppress(TimeoutError):
                made = make_small(home, src, key)
            info, route = (made[1], "small copy, just made") if made else (info, "source")
        else:
            route, later = "source; its small copy is being made", True
    with tempfile.TemporaryDirectory(dir=out, prefix=".part-") as td:
        td = Path(td)
        pics = [td / f"{i:04d}.bmp" for i in range(len(times))]
        shrink = f"scale={cell}:-2:flags=area,setsar=1,format=bgr24"
        if made:
            tail = matrix(info) + fitted(a.crop, info, info["small"]) + shrink.replace("area", "bicubic")
            jobs = [(made[0], [t - info["off"] for t in times[i:i + 10]], pics[i:i + 10], tail) for i in range(0, len(times), 10)]
            with ThreadPoolExecutor(4) as pool:
                list(pool.map(lambda j: grab(*j), jobs))
        else:
            tail = matrix(info) + fitted(a.crop, info)
            big = [out / f"{name}_{g(t)}s.png" for t in times] if a.full else []
            direct(home, src, times, big or pics, tail + (f"scale=flags={TRUE},format=rgb24" if a.full else shrink))
            pics = big or pics
        said = words_for(src, home)
        rows, thumbs = [], {}
        for t, file in zip(times, pics):
            thumbs[file.name] = Future()
            thumbs[file.name].set_result(stills.small(file, cell))
            rows.append({"name": file.name, "title": f"{g(t)} s", "said": said.at(t, 6 if cell >= 600 else 4) if said else ""})
        rows[0]["title"] += f"   {src.name}"
        cols = max(1, min(6, 2560 // cell))
        per = cols * max(1, 1900 // (cell * thumbs[rows[0]["name"]].result().height // thumbs[rows[0]["name"]].result().width + 60))
        groups = [rows[i:i + per] for i in range(0, len(rows), per)]
        paths = [stills.sheet(x, thumbs, cols, cell, out / f"{name}{f'-{i + 1:02d}' if len(groups) > 1 else ''}.jpg") for i, x in enumerate(groups)]
    if later:
        ahead(home, src)
    text = f"{label(src, home)}: {len(times)} pictures, {g(times[0])} to {g(times[-1])} s of {g(info['end'])} s, {info['w']}x{info['h']}, {g(info['fps'])} fps, from the {route}, {time.time() - t0:.1f} s"
    if a.words and said:
        lo, hi = (a.start or 0., a.to if a.to is not None else info["end"]) if not a.at else (min(times) - 2, max(times) + 2)
        text += "\n  " + " ".join(f"{w}@{g(s)}" for w, s, _ in said.rows if lo <= s < hi)
    return paths, text


def looks(home, sources, a):
    out = a.out.resolve() if a.out else None
    if not out:
        base = cache(home) / "looks"
        base.mkdir(exist_ok=True)
        for old in sorted(p for p in base.iterdir() if p.is_dir())[:-KEEP_RUNS]:
            shutil.rmtree(old, ignore_errors=True)
        out = Path(tempfile.mkdtemp(prefix=time.strftime("%Y%m%d-%H%M%S-"), dir=base))
    out.mkdir(parents=True, exist_ok=True)
    names = [p.stem if [q.stem for q in sources].count(p.stem) == 1 else f"{p.parent.name}-{p.stem}" for p in sources]

    def one(src, name):
        try:
            return look(home, src, a, out, name)
        except (Refused, OSError) as e:
            return None, f"{label(src, home)}: {e}"
    bad = 0
    with ThreadPoolExecutor(3) as pool:
        for paths, text in pool.map(one, sources, names):
            print(text if paths else f"FAIL  {text}", flush=True)
            bad += not paths
            for p in paths or []:
                print(f"sheet {p}", flush=True)
    return 1 if bad else 0


# ---------- cuts ----------
SPEC = re.compile(r"([\w][\w.-]*?)(?:\.mp4)?=(.+?):([\d.]+):([\d.]+|end)((?::(?:crop|scale|hold|speed)=[^:]+)*)")


def parse(text, home, copy):
    m = SPEC.fullmatch(text.strip())
    if not m:
        raise Refused(f"cannot read {text!r}. Write name=clip:from:to, then any of :crop=x,y,w,h :scale=W :hold=S :speed=X")
    opts = dict(x.split("=", 1) for x in m[5].split(":") if x)
    try:
        c = {"name": m[1], "src": find(m[2], home, copy), "from": float(m[3]), "to": None if m[4] == "end" else float(m[4]),
             "hold": float(opts["hold"]) if "hold" in opts else None, "speed": float(opts.get("speed", 1)),
             "crop": [int(v) for v in opts["crop"].split(",")] if "crop" in opts else None,
             "scale": [int(v) for v in opts["scale"].lower().split("x")] if "scale" in opts else None}
    except ValueError as e:
        raise e if isinstance(e, Refused) else Refused(f"a number in {text!r} cannot be read") from None
    if (c["crop"] and len(c["crop"]) != 4 or c["scale"] and (len(c["scale"]) > 2 or min(c["scale"]) < 2) or not .01 <= c["speed"] <= 1000
            or c["hold"] is not None and not 0 <= c["hold"] <= 600 or c["to"] is not None and c["to"] <= c["from"]):
        raise Refused(f"a value in {text!r} makes no sense")
    return c


def encoders():
    """(how to read, how to write). Without a card ffmpeg refuses to start at all when it is asked to read with one."""
    # 16, not the 17 the writers typed: captures are full range, and normal range leaves the encoder a slightly smaller signal
    yield ["-hwaccel", "cuda"], ["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "constqp", "-qp", "16", "-g", "15", "-bf", "0"]
    yield [], ["-c:v", "libx264", "-preset", "fast", "-crf", "12", "-g", "15", "-bf", "0", "-threads", "4"]       # no NVIDIA card, or wider than it takes


def cut(home, copy, c):
    t0, src, info = time.time(), c["src"], None
    out = copy / "assets/media" / f"{c['name']}.mp4"
    if out.resolve() == src:
        raise Refused("the clip would overwrite its own source")
    key = identity(src)
    made = ready(home, key)
    info = made[1] if made else probe(src)
    if info["transfer"] in ("smpte2084", "arib-std-b67"):
        raise Refused("an HDR source: its colours need a decision first")
    to = info["end"] if c["to"] is None else c["to"]
    short = to - info["end"]
    if c["from"] >= info["end"]:
        raise Refused(f"{src.name} ends at {g(info['end'])} s, before {g(c['from'])} s")
    if short > .5 / 30 and c["hold"] is None:
        raise Refused(f"{src.name} ends at {g(info['end'])} s, {g(short)} s before the {g(to)} s you asked for. Shorten it, "
                      f"or say hold= to keep the last picture up")
    moving = max(1, round((to - c["from"]) / c["speed"] * 30))
    frames = moving + round((c["hold"] or 0) * 30)
    crop = fitted(c["crop"], info)
    w, h = [int(v) for v in crop[5:-1].split(":")[:2]] if crop else (info["w"] // 2 * 2, info["h"] // 2 * 2)
    if c["scale"]:
        W = (c["scale"][0] + 1) // 2 * 2
        H = (c["scale"][1] + 1) // 2 * 2 if len(c["scale"]) == 2 else max(2, round(h * W / w / 2) * 2)
    else:
        W, H = w, h
    recipe = {"rev": REV, "key": key, "from": c["from"], "moving": moving, "frames": frames, "speed": c["speed"], "crop": crop, "size": [W, H]}
    receipt = cache(home) / "cuts" / f"{copy.name}--{c['name']}.json"
    with exclusive(cache(home) / "locks" / f"cut-{copy.name}-{c['name']}", timeout=120):
        with contextlib.suppress(OSError, ValueError):
            s, old = out.stat(), json.loads(receipt.read_bytes())
            if old == dict(recipe, out=[s.st_size, s.st_mtime_ns]):
                return f"ok    {c['name']}.mp4  {W}x{H}  {frames} frames = {g(frames / 30)} s (already there)"
        if copy.name != "full" and (home / "full/assets/media" / out.name).is_file():
            raise Refused(f"the joined video already has a {out.name}, and it keeps what it has. Call the new cut {c['name']}2 "
                          f"and point the scene at it")
        out.parent.mkdir(parents=True, exist_ok=True)
        vf = (SHOWN.format(speed=c["speed"]) + f",trim=end_frame={moving}," + matrix(info) + crop
              + f"scale={W}:{H}:flags=lanczos+{TRUE}:out_color_matrix=bt709:out_range=tv,setsar=1,format=yuv420p,setparams=range=tv:colorspace=bt709:color_primaries=bt709:color_trc=bt709"
              + (",tpad=stop_mode=clone:stop=-1" if c["hold"] is not None else ""))
        with tempfile.TemporaryDirectory(dir=out.parent, prefix=".cut-") as td, slot(home, "cut", 4):
            stage, why = Path(td) / "new.mp4", ""
            for read, enc in encoders():
                r = run(["ffmpeg", "-v", "error", "-nostdin", "-y", *read, "-threads", "4", "-noaccurate_seek",
                         "-ss", f"{c['from']:.6f}", "-i", src, "-map", "0:v:0", "-an", "-sn", "-dn", "-vf", vf, "-frames:v", frames, "-r", "30",
                         *enc, *TAGS, "-video_track_timescale", "15360", "-movflags", "+faststart", stage])
                if r.returncode == 0 and stage.is_file():
                    break
                why = r.stderr.strip()[-300:]
            else:
                raise Refused(f"ffmpeg could not cut it: {why}")
            r = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries", "stream=width,height,nb_read_packets", "-of", "csv=p=0", stage])
            got = [int(x) if x.isdigit() else 0 for x in r.stdout.strip().split(",")]
            if got != [W, H, frames]:
                raise Refused(f"it came out with {got[-1]} frames, not {frames} at {W}x{H}: {src.name} runs out of pictures")
            if identity(src) != key:
                raise Refused(f"{src.name} changed while it was cut. Run it again.")
            for wait in (.1, .3, 1, 2, 4, None):
                try:
                    os.replace(stage, out)
                    break
                except PermissionError:                                # a browser taking stills has the old one open
                    if wait is None:
                        raise Refused(f"{out.name} is in use. Run it again in a moment.") from None
                    time.sleep(wait)
        s = out.stat()
        receipt.parent.mkdir(exist_ok=True)
        write_json(receipt, dict(recipe, out=[s.st_size, s.st_mtime_ns]))
    held = (c["hold"] or 0) + max(0, short) / c["speed"]
    return (f"made  {c['name']}.mp4  {W}x{H}  {frames} frames = {g(frames / 30)} s" + (f", still for the last {g(held)} s" if held else "")
            + (f", enlarged {W / w:.2f}x" if W > w else "") + f"  ({time.time() - t0:.1f} s)")


def cuts(home, copy, specs):
    if copy is None:
        raise Refused("a cut goes into one copy: name work/<id>/full-X, not the project")
    jobs = [parse(s, home, copy) for s in specs]
    names = [c["name"].lower() for c in jobs]
    if twice := {n for n in names if names.count(n) > 1}:
        raise Refused(f"two clips called {', '.join(sorted(twice))}")

    def one(c):
        try:
            return cut(home, copy, c)
        except (Refused, OSError, TimeoutError) as e:
            return f"FAIL  {c['name']}: {e}"
    with ThreadPoolExecutor(3) as pool:
        lines = []
        for line in pool.map(one, jobs):
            print(line, flush=True)
            lines.append(line)
    return 1 if any(x.startswith("FAIL") for x in lines) else 0


# ---------- ahead, in the background ----------
def ahead(home, first=None):
    """Start --prepare on its own, below normal priority. Never raises and never waits."""
    try:
        if off():
            return False
        home = Path(home).resolve()
        folder = cache(home)
        if first:
            (folder / "wanted").mkdir(exist_ok=True)
            name = hashlib.sha256(str(first).encode("utf8")).hexdigest()[:16]
            (folder / "wanted" / name).write_text(str(first), encoding="utf8")
        try:
            with exclusive(folder / "locks" / "prepare", timeout=0):
                pass
        except TimeoutError:
            return True                                                # it runs already and takes the note
        flags = ({"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.BELOW_NORMAL_PRIORITY_CLASS}
                 if os.name == "nt" else {"start_new_session": True})
        with open(folder / "prepare.log", "ab") as log:
            subprocess.Popen([sys.executable, "-B", str(Path(__file__).resolve()), str(home), "--prepare"], cwd=ROOT,
                             stdin=subprocess.DEVNULL, stdout=log, stderr=log, **flags)
        return True
    except Exception as e:                                             # noqa: BLE001 - a convenience must not stop anybody
        print(f"note: the small copies are not being made ({e})", file=sys.stderr)
        return False


_seen = [0., None]


def busy():
    """What this gives way to: a render or anything else under gpu_lock, a cut render, a transcription, a recording."""
    import gpu_lock
    if gpu_lock.LOCK.exists():
        o = gpu_lock.owner()
        if o is None or process_alive(o.get("pid")) is not False:
            return o.get("who", "a render") if o else "a render"
    if time.monotonic() - _seen[0] > 1.5:
        try:
            import long_warm
            _seen[1] = long_warm.busy()
        except Exception:                                              # noqa: BLE001 - no psutil: the lock alone decides
            _seen[1] = None
        _seen[0] = time.monotonic()
    return _seen[1]


def tidy(home):
    """Small copies whose source is gone or is another file now: an old cut's is hundreds of megabytes."""
    folder = cache(home) / "small"
    for note in folder.glob("*.json"):
        with contextlib.suppress(OSError, ValueError):
            src = Path(json.loads(note.read_bytes())["path"])
            if not src.is_file() or identity(src) != note.stem:
                note.with_suffix(".mp4").unlink(missing_ok=True)
                note.unlink()


def overview(home, src, key, info):
    folder = cache(home) / "overview"
    folder.mkdir(exist_ok=True)
    name = re.sub(r"[^\w.-]+", "_", str(Path(label(src, home)).with_suffix("")))
    note, spoken = folder / f"{name}.json", home / "raw/cut_words.json"
    want = [key, identity(spoken) if words_for(src, home) and spoken.is_file() else None]
    with contextlib.suppress(OSError, ValueError):
        if json.loads(note.read_bytes()) == want:
            return False
    for old in folder.glob(f"{name}*.jpg"):
        if re.fullmatch(re.escape(name) + r"(-\d\d)?\.jpg", old.name):
            old.unlink(missing_ok=True)
    count = 12 if info["end"] <= 60 else 25 if info["end"] <= 300 else 60
    look(home, src, argparse.Namespace(at=None, start=None, to=None, every=None, count=count, crop=None, cell=None, full=False, words=False), folder, name)
    write_json(note, want)
    return True


def prepare(home, patience=3 * 3600):
    if off():
        print("small copies are off (CLAUDE_EDIT_FOOTAGE_PROXY): nothing prepared")
        return 0
    folder = cache(home)
    try:
        with exclusive(folder / "locks" / "prepare", timeout=0):
            t0, made, drawn, tried, told, asked = time.time(), 0, 0, {}, None, {}
            tidy(home)
            while True:
                for w in sorted((folder / "wanted").glob("*")) if (folder / "wanted").is_dir() else []:
                    with contextlib.suppress(OSError):
                        asked[Path(w.read_text(encoding="utf8"))] = True        # a clip somebody looked at goes first
                        w.unlink()
                todo = []
                for src in once([*asked, *clips(home)]):
                    with contextlib.suppress(OSError):
                        key = identity(src)
                        if tried.get(src) != key:
                            todo.append((src, key))
                if not todo:
                    break
                src, key = todo[0]
                try:
                    if not ready(home, key):
                        while reason := busy():
                            if told != reason:
                                print(f"waiting for {reason}", flush=True)
                                told = reason
                            if time.time() - t0 > patience:
                                print("the machine stayed busy, leaving", flush=True)
                                return 0
                            time.sleep(2)
                        told = None
                        if shutil.disk_usage(folder).free < MIN_FREE:
                            print("less than 15 GB free: no more small copies", flush=True)
                            return 0
                        t = time.time()
                        if make_small(home, src, key, wait=600, busy=busy):
                            made += 1
                            print(f"{label(src, home)}: small copy in {time.time() - t:.1f} s", flush=True)
                    if copy := ready(home, key):
                        drawn += overview(home, src, key, copy[1])
                    else:
                        print(f"{label(src, home)}: no small copy, the source is read instead", flush=True)
                    tried[src] = key
                except Yielded as e:
                    print(f"{label(src, home)}: stopped for {e}", flush=True)
                except (Refused, OSError, TimeoutError, ValueError) as e:
                    print(f"{label(src, home)}: {e}", flush=True)
                    tried[src] = key
            print(f"{made} small cop{'y' if made == 1 else 'ies'} and {drawn} overview sheet(s) made in {time.time() - t0:.1f} s: {folder / 'overview'}", flush=True)
    except TimeoutError:
        print("already being prepared")
    return 0


def numbers(kind, count=None):
    def read(text):
        try:
            out = [kind(x) for x in text.split(",") if x.strip()]
        except ValueError:
            out = []
        if not out or count and len(out) != count or min(out) < 0:
            raise argparse.ArgumentTypeError(f"numbers with commas between them, not {text!r}")
        return out
    return read


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("project", help="work/<id>, or a writer copy work/<id>/full-X")
    p.add_argument("clips", nargs="*", help="clips to look at")
    p.add_argument("--from", dest="start", type=float, metavar="S")
    p.add_argument("--to", type=float, metavar="S")
    how = p.add_mutually_exclusive_group()
    how.add_argument("--every", type=float, metavar="S", help="a picture every S seconds")
    how.add_argument("--count", type=int, metavar="N", help="N even pictures (default 12)")
    how.add_argument("--at", type=numbers(float), metavar="t1,t2", help="exact seconds")
    p.add_argument("--words", action="store_true", help="also print what he says in this stretch, each word with its second")
    p.add_argument("--crop", type=numbers(int, 4), metavar="x,y,w,h", help="only this part, in pixels of the source")
    p.add_argument("--cell", type=int, metavar="PX", help="width of a picture on the sheet")
    p.add_argument("--full", action="store_true", help="from the source itself, each picture also saved as a PNG")
    p.add_argument("--out", type=Path, help="write here (default work/<id>/.footage/looks/<run>/)")
    p.add_argument("--cut", nargs="+", metavar="name=clip:from:to", help="cut clips into the copy's assets/media")
    p.add_argument("--prepare", action="store_true", help="make every small copy and overview now")
    a = p.parse_args(argv)
    if (a.every is not None and a.every <= 0) or (a.count is not None and not 1 <= a.count <= 400) or (a.cell is not None and not 120 <= a.cell <= 1920):
        p.error("--every is above 0, --count is 1 to 400, --cell is 120 to 1920")
    if bool(a.clips) + bool(a.cut) + a.prepare != 1:
        p.error("name clips to look at, or --cut, or --prepare")
    try:
        home, copy = home_of(a.project)
        if a.prepare:
            return prepare(home)
        if a.cut:
            return cuts(home, copy, a.cut)
        return looks(home, list(dict.fromkeys(find(c, home, copy) for c in a.clips)), a)
    except (Refused, TimeoutError) as e:
        print(e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    import timesheet
    timesheet.start()
    sys.exit(main())
