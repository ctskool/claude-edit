"""Draw only the frames a note changed, and take every other frame, untouched, from the last whole render (look_player.picture).

A whole render of a sky or blueprint short is one H.264 stream made of closed stretches (a key frame and the frames that lean on it).
This finds the frames that changed, has HyperFrames draw the stretches they sit in, on the same route as a whole render (graphics card,
same workers, same checks, same encoder: tools/look_partial.mjs), and swaps those stretches in the kept file packet by packet. Nothing is
encoded twice, and the result takes the place of the whole render: the review picture and the 1080p30 final are both finished from it.

Which frames changed is read from the page itself, not from the name of a beat: tools/look_frames.mjs writes down what the page asks the
browser to draw at every frame, and the kept render has the same list from when it was made. Equal means the same drawing calls, the same
visible elements, the same picture files. On top of that, frames that should NOT have changed are drawn too (three in every beat nobody
touched, and all that share a stretch with a changed one) and compared with the kept picture: one that differs and the whole short is drawn.

The whole short is also drawn when there is no kept render with its list, when a tool, a font, the style sheet, his face video or the
length changed, when the page does something the reader cannot follow, and when most of the short changed anyway. It always says why.
On by default on Windows, where it was measured. Off elsewhere unless LOOK_PARTIAL=1 (never run there); 0 turns all of this off.
"""
import contextlib, json, os, subprocess, sys, tempfile, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ENV = "LOOK_PARTIAL"
LIST = "frames.json"        # renders/frames.json: what each frame of the kept whole render asked for
MOST = 0.7                  # above this share of the short a whole render costs about the same
SMALL = (270, 480)          # frames are compared as 4x4 pixel averages
SAME = 24                   # the most one average (of 255) may differ in a frame that did not change. Two ordinary whole renders of one page differ
                            # by up to 17.5 (measured 2026-12-23 on a real short, 1,743 of 1,993 frames identical); a changed word is over 100
PAGE_FILES = ("hyperframes.json", "package.json")


class Whole(Exception):
    """Why the whole short has to be drawn."""


def tell(line):
    print(line, flush=True)     # HyperFrames writes to the same place from its own process: unflushed, the reason came minutes late


def enabled():
    return os.environ.get(ENV, "1" if sys.platform == "win32" else "0") != "0"


def sha(path):
    from sound_mix import file_hash
    return file_hash(path)


def reader():
    """The list means the same only when it was read by the same code in the same browser, and its frames drawn by the same patch."""
    chrome = Path.home() / ".cache" / "hyperframes" / "chrome" / "chrome-headless-shell"
    return {"reader": sha(HERE / "look_frames.mjs"), "draw": sha(HERE / "look_partial.mjs"), "chrome": sorted(p.name for p in chrome.glob("*")) if chrome.is_dir() else None}


def switched_off():
    """HyperFrames turns its fast parallel capture off for the whole computer after failed renders, until 20 clean ones. A few frames are then
    drawn the slow way, cannot be joined, and the whole short is drawn after all: twice the wait. Read only, and asked before drawing."""
    trip = ((_json(Path.home() / ".hyperframes" / "config.json") or {}).get("deParallelRouterBreaker") or {}).get("trip")
    return bool(trip) and trip.get("version") == "0.9.13" and not os.environ.get("HF_DE_PARALLEL_ROUTER", "").strip()


def kept(renders, rec, tools):
    """The last whole render with its list, if every byte is still what was written down. rec: renders/promote.json."""
    data = _json(renders / LIST)
    if not data or not rec:
        raise Whole("no earlier render with a list of its frames")
    whole = renders / str(rec.get("whole"))
    if Path(str(rec.get("whole"))).name != rec.get("whole") or not whole.is_file():
        raise Whole("the earlier render is gone")
    if data.get("schema") != 1 or data.get("by") != reader():
        raise Whole("the frame reader or its browser changed")
    if data.get("video") != rec.get("video") or not rec.get("video") or sha(whole) != rec.get("whole_sha256"):
        raise Whole("the earlier render is not the one its list was made for")
    if rec.get("tools") != tools:
        raise Whole("a rendering tool changed")
    if len(data.get("frames", ())) != rec.get("frames"):
        raise Whole("the list does not cover the earlier render")
    return {"whole": whole, "sha256": rec["whole_sha256"], "list": data, "inputs": rec["inputs"]}


def still_that_render(base):
    """The kept file is read again long after kept() looked at it, and with CLAUDE_EDIT_LOCK_TAIL=1 another `player` may have put its own film there."""
    try:
        now = sha(base["whole"])
    except OSError:
        now = None
    if now != base["sha256"]:
        raise Whole("the earlier render was replaced while this one was drawn")


def _json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf8"))
    except (OSError, ValueError):
        return None


def changed(old, new, was, now, total):
    """Frames that ask for something else. old and new are lists by look_frames.mjs, was and now the sha256 of every input."""
    for data, which in ((old, "earlier"), (new, "new")):
        if data["unsure"]:
            raise Whole(f"the {which} page cannot be read for certain: {data['unsure'][0]}")
    if len(old["frames"]) != total or len(new["frames"]) != total:
        raise Whole("the length changed")
    if old["css"] != new["css"]:
        raise Whole("the style sheet changed")
    pages = [k for k in PAGE_FILES if was.get(k) != now.get(k)]
    if pages:
        raise Whole(f"{pages[0]} changed")
    if old["root"] != new["root"]:
        raise Whole("the size or length of the page changed")
    video = lambda d: [m for m in d["media"] if m.startswith("VIDEO")]
    if video(old) != video(new):
        raise Whole("the video clips changed")
    fonts = [f for f in new["cssFiles"] if f not in now or was.get(f) != now[f]]
    if fonts or old["cssFiles"] != new["cssFiles"]:
        raise Whole(f"a file the style sheet uses changed: {(fonts or ['list'])[0]}")
    clips = [k for k in {*was, *now} if k.lower().endswith((".mp4", ".mov", ".webm", ".mkv")) and was.get(k) != now.get(k)]
    if clips:
        raise Whole(f"a video clip changed: {sorted(clips)[0]}")
    return [i for i, (a, b) in enumerate(zip(old["frames"], new["frames"])) if a != b]


def stretches(keys, frames, total):
    """The closed stretches of the kept file that hold any of these frames, as [first, end)."""
    if not keys or keys[0] != 0:
        raise Whole("the earlier render does not start with a key frame")
    ends = [*keys[1:], total]
    hit = set(frames)
    out = []
    for a, b in zip(keys, ends):
        if any(f in hit for f in range(a, b)):
            if out and out[-1][1] == a:
                out[-1][1] = b
            else:
                out.append([a, b])
    return out


def witnesses(rows, spans):
    """Frames that must come out as they were: the first, middle and last of what each beat keeps."""
    inside = lambda f: any(a <= f < b for a, b in spans)
    out = set()
    for r in rows:
        left = [f for f in range(r["start_frame"], r["end_frame"]) if not inside(f)]
        if left:
            out |= {left[0], left[len(left) // 2], left[-1]}
    return sorted(out)


def packets(path):
    """(stream facts, [is a key frame, for each frame]) of the kept file, straight from the container."""
    import av
    with av.open(str(path)) as c:
        v = c.streams.video[0]
        keys = [p.is_keyframe for p in c.demux(v) if p.size]
        return {"extradata": bytes(v.codec_context.extradata or b""), "codec": v.codec_context.name, "b": v.codec_context.has_b_frames,
                "size": (v.codec_context.width, v.codec_context.height), "base": v.time_base, "rate": v.average_rate}, keys


def splice(old, part, frames, spans, dst):
    """dst = old with the packets of spans taken from part (whose n-th frame is film frame frames[n]), and the sound of part.
    Packets are copied, never decoded. Refuses unless both files were encoded with exactly the same settings."""
    import av
    place = {f: n for n, f in enumerate(frames)}
    a, old_keys = packets(old)
    b, new_keys = packets(part)
    if a != b:
        raise Whole("the two renders were not encoded alike")
    if a["codec"] != "h264" or a["b"]:
        raise Whole("the earlier render cannot be joined without encoding it again")
    if len(new_keys) != len(frames):
        raise Whole(f"{len(new_keys)} frames were drawn, not {len(frames)}")
    total = len(old_keys)
    for s, e in spans:
        if not new_keys[place[s]] or not old_keys[s] or (e < total and not old_keys[e]):
            raise Whole("a stretch does not start with a key frame")
    take = {f for s, e in spans for f in range(s, e)}
    with av.open(str(old)) as x, av.open(str(part)) as y, av.open(str(dst), "w", format="mp4", options={"movflags": "+faststart", "video_track_timescale": str(a["base"].denominator)}) as z:
        xv, yv, ya = x.streams.video[0], y.streams.video[0], y.streams.audio[0]
        if ya.duration is None or abs(float(ya.duration * ya.time_base) - total / float(a["rate"])) > 0.05:
            raise Whole("the sound does not cover the whole short")
        zv, za = z.add_stream_from_template(xv), z.add_stream_from_template(ya)
        zv.time_base = xv.time_base
        step = 1 / (a["rate"] * xv.time_base)
        if step.denominator != 1:
            raise Whole("the earlier render has an uneven frame clock")
        fresh = {}
        with av.open(str(part)) as only:
            for n, p in enumerate(q for q in only.demux(only.streams.video[0]) if q.size):
                if frames[n] in take:
                    fresh[frames[n]] = (bytes(p), p.is_keyframe)
        sound = (p for p in y.demux(ya) if p.size)
        held = next(sound, None)
        for n, p in enumerate(q for q in x.demux(xv) if q.size):
            if n in take:
                data, key = fresh.pop(n)
                p = av.Packet(data)
                p.is_keyframe = key
            p.stream, p.time_base = zv, xv.time_base
            p.pts = p.dts = n * int(step)
            p.duration = int(step)
            now = float((n + 1) * int(step) * xv.time_base)
            z.mux(p)
            while held is not None and float(held.pts * ya.time_base) <= now:
                held.stream = za
                z.mux(held)
                held = next(sound, None)
        while held is not None:
            held.stream = za
            z.mux(held)
            held = next(sound, None)
        if fresh:
            raise Whole("the join left frames out")


def small(path, want):
    """{frame: 270x480 grey} of these frames of a file, decoded in order."""
    import numpy as np
    w, h = SMALL
    want = sorted(want)
    runs = []
    for f in want:
        if runs and runs[-1][1] == f - 1:
            runs[-1][1] = f
        else:
            runs.append([f, f])
    pick = "+".join(f"between(n,{a},{b})" for a, b in runs)
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-i", str(path), "-map", "0:v:0", "-vf", f"select='{pick}',scale={w}:{h}:flags=area,format=gray", "-fps_mode", "passthrough",
           "-f", "rawvideo", "-"]
    raw = np.frombuffer(subprocess.run(cmd, capture_output=True, check=True).stdout, np.uint8)
    if raw.size != len(want) * w * h:
        raise Whole(f"could not read back the frames of {Path(path).name}")
    return dict(zip(want, raw.reshape(-1, h, w).astype(np.int16)))


def differs(old, part, frames, same):
    """The worst of `same` (film frames that must not have moved): (frame, how far)."""
    import numpy as np
    from concurrent.futures import ThreadPoolExecutor
    place = {f: n for n, f in enumerate(frames)}
    with ThreadPoolExecutor(2) as pool:
        a, b = pool.submit(small, old, same), pool.submit(small, part, [place[f] for f in same])
        a, b = a.result(), b.result()
    return max(((f, int(np.abs(a[f] - b[place[f]]).max())) for f in same), key=lambda r: r[1], default=(None, 0))


def video_id(path):
    """The picture of a file, whatever its sound: a hash of its video packets and their times."""
    from sound_audition import video_fingerprint
    return video_fingerprint(path)["timed_packets_sha256"]


def stop(proc):
    """Only what this module started: the process and the ones it made."""
    if proc is None or proc.poll() is not None:
        return
    try:
        import psutil
        family = [*psutil.Process(proc.pid).children(recursive=True), psutil.Process(proc.pid)]
        for p in family:
            try:
                p.kill()
            except psutil.Error:
                pass
    except ImportError:
        proc.kill()
    except Exception:
        proc.kill()
    proc.wait()


class Film:
    """HyperFrames running, its output shown as it comes and kept. The process tree is kept off the slow cores, as every render here is."""

    def __init__(self, cmd, cwd, env):
        import threading
        import qos_watch
        self.unthrottle = qos_watch.start()
        self.lines = []
        self.proc = subprocess.Popen(cmd, cwd=cwd, env={**os.environ, **env}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.reader = threading.Thread(target=self.tee, daemon=True)
        self.reader.start()

    def tee(self):
        for line in iter(lambda: self.proc.stdout.read1(65536), b""):
            self.lines.append(line)
            try:
                sys.stdout.write(line.decode("utf8", "replace")); sys.stdout.flush()
            except (UnicodeError, ValueError, OSError):
                pass

    def end(self):
        code = self.proc.wait()
        self.reader.join(10)
        return code, b"".join(self.lines).decode("utf8", "replace")

    def close(self):
        stop(self.proc)
        self.unthrottle()


def decide(base, new, inputs, rows, total):
    """(frames to draw, frames that changed, stretches they sit in). Raises Whole with the reason when the whole short has to be drawn."""
    moved = changed(base["list"], new, base["inputs"], inputs, total)
    facts, keys = packets(base["whole"])
    if len(keys) != total or facts["b"]:
        raise Whole("the earlier render cannot be joined without encoding it again")
    spans = stretches([i for i, k in enumerate(keys) if k], moved, total)
    frames = sorted({*witnesses(rows, spans), *(f for a, b in spans for f in range(a, b))})
    if len(frames) > MOST * total:
        raise Whole(f"{len(frames)} of {total} frames would be drawn anyway")
    return frames, moved, spans


def draw(out, whole, rows, total, inputs, rec, tools, *, turn=contextlib.nullcontext, say=tell):
    """Leave a whole render of the page at `whole` and return what is to be written down about it, or None when this route drew nothing and
    the ordinary render has to. rec: the promote.json of the picture before (None at a first picture); turn() is held while a browser draws
    (the graphics card queue, when the caller does not already hold it)."""
    renders = Path(whole).parent
    renders.mkdir(parents=True, exist_ok=True)     # a short whose first render is this one has no renders/ yet
    package = ROOT / "node_modules" / "hyperframes"
    if (_json(package / "package.json") or {}).get("version") != "0.9.13":
        say("whole render: this HyperFrames is not the one the partial draw was written for")
        return None
    began = time.perf_counter()
    with tempfile.TemporaryDirectory(dir=renders, prefix="partial-") as d:
        tmp = Path(d)
        (tmp / "assets.json").write_text(json.dumps({k: v for k, v in inputs.items() if v}), encoding="utf8")
        page = film = base = None
        try:
            with turn():
                part = tmp / "part.mp4"
                page = subprocess.Popen(["node", str(HERE / "look_frames.mjs"), str(out), str(total), str(tmp / "assets.json"), str(tmp / "list.json")])
                # The renderer starts now and gets its list of frames when the page has been read. It needs that time to set up anyway.
                film = Film(["node", "--import", (HERE / "look_partial.mjs").as_uri(), str(package / "bin" / "hyperframes.mjs"),
                             "render", "-o", part.relative_to(out).as_posix()], out, {"CLAUDE_EDIT_FRAMES": str(tmp / "plan.json")})
                reason = frames = None
                spans = []
                try:
                    base = kept(renders, rec, tools)
                    if switched_off():
                        raise Whole("HyperFrames has its fast capture switched off on this computer")
                except Whole as e:
                    reason = str(e)
                while not (tmp / "list.json").is_file() and page.poll() is None and film.proc.poll() is None:
                    time.sleep(0.05)
                new = _json(tmp / "list.json")
                read_s = time.perf_counter() - began
                if new is None:
                    reason = "the page could not be read"
                elif reason is None:
                    try:
                        frames, moved, spans = decide(base, new, inputs, rows, total)
                    except Whole as e:
                        reason = str(e)
                if reason:
                    say(f"whole render: {reason}")
                else:
                    beats = [r["beat_id"] for r in rows if any(r["start_frame"] <= f < r["end_frame"] for f in moved)]
                    say(f"drawing {len(frames)} of {total} frames: {len(moved)} changed, in {', '.join(beats) or 'no beat'}")
                (tmp / "plan.tmp").write_text(json.dumps({"frames": frames, "keys": [a for a, _ in spans]}), encoding="utf8")
                os.replace(tmp / "plan.tmp", tmp / "plan.json")
                code, log = film.end()
            asked = f"[look_partial] drawing {len(frames)} of {total} frames" if frames else "[look_partial] drawing the whole film"
            usual = "drawelement capture" in log and "hardware gpu" in log
            if code or asked not in log or (frames and not usual):
                say("this draw did not take the usual route on the graphics card: whole render, the ordinary way")
                return None
            # HyperFrames can choose another route by itself (after failed frame checks it does so for a while). A whole render is then what the
            # ordinary command gives and is kept, but nothing is joined into it later: no list.
            note = {"list": None if new is None or not usual else {"schema": 1, "by": reader(), **new}, "read_s": round(read_s, 1)}
            if reason:
                note["film"] = sha(part)
                os.replace(part, whole)
                note.update(drawn=total, why=reason)
            else:
                still = [f for f in frames if f not in set(moved)]
                try:
                    at, far = differs(base["whole"], part, frames, still)
                    if far > SAME:
                        beat = next(r["beat_id"] for r in rows if r["start_frame"] <= at < r["end_frame"])
                        raise Whole(f"frame {at} in {beat} should not have changed and did ({far})")
                    still_that_render(base)
                    splice(base["whole"], part, frames, spans, tmp / "joined.mp4")
                    still_that_render(base)     # and nobody put another there while its packets were copied
                except Whole as e:
                    say(f"whole render, the ordinary way: {e}")
                    return None
                note.update(drawn=len(frames), changed=len(moved), stretches=spans, beats=beats, checked=len(still), furthest=far, joined_from=base["sha256"])
                note["film"] = sha(tmp / "joined.mp4")     # what is written down later is about this film and no other (look_player.write_bind)
                os.replace(tmp / "joined.mp4", whole)
            note["seconds"] = round(time.perf_counter() - began, 1)
            return note
        finally:
            if film:
                film.close()
            stop(page)


def remember(renders, note, video):
    """The list of the render now kept, bound to its picture. Without one the next round draws the whole short."""
    path = Path(renders) / LIST
    if not note or not note.get("list"):
        path.unlink(missing_ok=True)
        return
    path.with_suffix(".tmp").write_text(json.dumps({**note["list"], "video": video}), encoding="utf8")
    os.replace(path.with_suffix(".tmp"), path)
