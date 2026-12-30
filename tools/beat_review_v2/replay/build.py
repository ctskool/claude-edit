"""Build a throwaway 6.13 s preview, thumbnail atlas and display data for one verified file.

Uses only the installed FFmpeg and the editor's existing numpy/OpenCV packages.
The master is streamed separately. No editor command, project code or final job is run.
"""
import ast
import base64
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
LENGTHS = (34, 22, 18, 22, 27, 16, 20, 19, 32, 19, 24, 16, 18, 17, 28)
FILL_END = 8 + sum(LENGTHS)
INTRO_FRAMES = FILL_END + 28
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def run(args, *, stdin=None, timeout=90):
    process = subprocess.run([str(x) for x in args], input=stdin, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, timeout=timeout, creationflags=NO_WINDOW)
    if process.returncode:
        raise ValueError("Media sampling failed: " + process.stderr.decode("utf8", "replace")[-300:])
    return process.stdout


def ff(*args, **kw):
    return run(["ffmpeg", "-nostdin", "-v", "error", "-threads", "3", *args], **kw)


def optional(file, default):
    if file.is_symlink() or not file.is_file() or file.resolve() != file or file.stat().st_size > 16_000_000:
        return default
    try:
        obj = json.loads(file.read_text(encoding="utf-8-sig"))
        return obj if isinstance(obj, type(default)) else default
    except (ValueError, OSError):
        return default


def clean(text, limit):
    return " ".join(str(text or "").split())[:limit]


def name_for(project_id):
    words = re.sub(r"^\d{4}[-_]", "", project_id).replace("_", " ").replace("-", " ").split()
    return " ".join(t.upper() if t.lower() in {"ai", "api", "os", "pc", "vsl", "css", "ux", "ui", "cli"}
                    else t.capitalize() for t in words)[:68] or "Final cut"


def scene_list(home, state, frames, fps):
    # Beat boundaries are the exact locked review ranges. Human titles are optional.
    hints = optional(home / "beats.json", {}).get("beats") or []
    labels = {q["id"]: q for q in hints if isinstance(q, dict) and q.get("id")}
    src = state.get("beats") or [{"id": "b01", "start_frame": 0, "end_frame": frames}]
    result = []
    for i, b in enumerate(src):
        x, y = int(b["start_frame"]), int(b["end_frame"])
        if not 0 <= x < y <= frames or (i and x < result[-1]["endFrame"]):
            raise ValueError("Inconsistent beat map")
        hint = labels.get(b["id"], {})
        if hint.get("frame", x) != x or hint.get("end_frame", y) != y:
            hint = {}
        speech = clean(b.get("script") or hint.get("say") or hint.get("words"), 360)
        name = hint.get("name") or hint.get("title")
        if not name:
            name = " ".join(speech.split()[:4]).strip(".?!,:;") or "Scene " + str(i+1).zfill(2)
        result.append(dict(id=clean(b["id"], 32), frame=x, endFrame=y, start=x/fps, end=y/fps,
                           name=clean(name, 60), copy=speech, layout=clean(b.get("layout") or "full", 32)))
    return result


def camera(home, duration, fps):
    raw = home / "raw"
    session = optional(raw / "session.json", {})
    edl = optional(raw / "edl.json", {})
    try:
        rate = float(session.get("fps") or fps)
        kept = [[float(x)/rate, float(y)/rate] for x, y in edl.get("keeps", [])]
        source = float(session["frames"])/rate
        if (kept and all(0 <= x < y <= source+.01 for x, y in kept)
                and abs(sum(y-x for x,y in kept)-duration) < .12):
            return kept, source
    except (KeyError, ValueError, TypeError, ZeroDivisionError):
        pass
    return [[0, duration]], duration


def cue_map(project, home, frames, fps):
    words = optional(home / "words.json", []) or optional(home / "raw" / "cut_words.json", [])
    spoken = []
    for w in words:
        try:
            text, t = (w["text"], w["start"]) if isinstance(w, dict) else w[:2]
            f = round(float(t)*fps)
            if 0 <= f < frames and text and (not spoken or f >= spoken[-1][1]):
                spoken.append((clean(text, 80), f))
        except (KeyError, IndexError, TypeError, ValueError, OverflowError):
            continue
    # Some hand-built looks specify the exact word groups in literal constants.
    # Read only those constants. Never import or execute a video project.
    timing = {}
    source = project / "short.py"
    if ((project / "engine.json").is_file() and source.is_file() and source.resolve() == source
            and source.stat().st_size < 2_000_000):
        try:
            for node in ast.parse(source.read_text(encoding="utf-8-sig")).body:
                if isinstance(node, ast.Assign) and len(node.targets)==1:
                    key = getattr(node.targets[0], "id", "")
                    if key in ("starts", "sync", "steps", "FULL"):
                        try:
                            timing[key] = ast.literal_eval(node.value)
                        except (ValueError, TypeError):
                            pass
        except (OSError, SyntaxError, UnicodeError):
            pass
    wide = []
    for row in timing.get("FULL") or [] if isinstance(timing.get("FULL"), (list,tuple)) else []:
        if (isinstance(row, (list, tuple)) and len(row) == 2 and all(type(x) is int for x in row)
                and 0 <= row[0] < row[1] <= frames):
            wide.append(row)
    starts = timing.get("starts")
    if isinstance(starts, (list, tuple)) and starts and starts[0] == 0 and spoken and len(spoken)==len(words):
        try:
            offsets = [timing.get("sync", {}).get(k, timing.get("steps", {}).get(k, spoken[k][1]-1))
                       for k in starts] + [frames]
            ends = [*starts[1:], len(spoken)]
            if all(type(k) is int and type(t) is int and 0 <= k < j <= len(spoken) and 0 <= t < u <= frames
                   for k,j,t,u in zip(starts, ends, offsets, offsets[1:])):
                return [dict(start=t, end=u, text=" ".join(w for w,_ in spoken[k:j]))
                        for k,j,t,u in zip(starts, ends, offsets, offsets[1:])], wide, True
        except (KeyError, IndexError, TypeError, AttributeError):
            pass
    # Otherwise use short word groups solely to illustrate the speech lane.
    caps = []
    for k, (w,t) in enumerate(spoken):
        if not caps or (t>caps[-1]["start"] and
                        (len(caps[-1]["text"])+len(w)>18 or t-caps[-1]["start"]>fps*.95
                         or t-spoken[k-1][1]>.5*fps or re.search(r"[.?!,]$", spoken[k-1][0]))):
            if caps:
                caps[-1]["end"]=min(t, spoken[k-1][1]+round(fps*.7))
            caps.append(dict(start=t, end=frames, text=w))
        else:
            caps[-1]["text"]+=" "+w
    if caps:
        caps[-1]["end"]=min(frames, spoken[-1][1]+round(fps*.8))
    return caps, wide, False


def audio_map(file, duration, cues):
    rate = 1200
    # The level strip is derived from the delivered mix. Low-rate mono is sufficient.
    levels_hz = 30 if duration < 240 else 10 if duration < 1200 else 4
    try:
        raw = ff("-i", file, "-vn", "-map", "0:a:0", "-ac", "1", "-ar", rate,
                 "-f", "s16le", "pipe:1", timeout=150)
        values = np.abs(np.frombuffer(raw, "<i2").astype(np.float32))/32768
    except (OSError, ValueError, subprocess.TimeoutExpired):
        values = np.zeros(0, dtype=np.float32)
    hop = rate//levels_hz
    n = max(1, len(values)//hop)
    if len(values) < hop:
        values = np.zeros(hop, dtype=np.float32)
    blocks = values[:n*hop].reshape(n,hop)
    peak = np.max(blocks,axis=1)
    rms = np.sqrt(np.mean(blocks**2,axis=1))
    peak = np.clip(100+46*np.log10(peak+1e-6),0,100)
    rms = np.clip(100+46*np.log10(rms+1e-6),0,100)
    energy = np.stack([peak,rms],axis=1).round().astype(int).tolist()
    def peaks(a, b, count):
        clip = values[max(0,int(a*rate)):int(b*rate)]
        if not len(clip):
            return [0]*count
        ids = np.minimum(len(clip)-1, np.arange(count)*len(clip)//count)
        return np.minimum(1,np.sqrt(np.maximum.reduceat(clip,ids))*1.3).round(3).tolist()
    marks = []
    for q in cues:
        try:
            t = float(q.get("t"))
        except (ValueError, TypeError, AttributeError):
            continue
        if not 0 <= t < duration:
            continue
        name = clean(q.get("name") or "Cue",40).removeprefix("iv1-")
        marks.append({"t":t, "name":name, "peaks":[round(v*100) for v in peaks(t,t+.62,48)]})
    marks.sort(key=lambda k:k["t"])
    return peaks(0,duration,2400),energy,levels_hz,marks


def sample(file, start, count, w, h):
    size = w*h*3//2
    clip = ff("-ss", "%.6f" % start, "-i", file, "-map", "0:v:0", "-an",
              "-filter_threads", "2", "-vf", f"fps=30,scale={w}:{h}:flags=fast_bilinear,setsar=1",
              "-frames:v", count, "-threads", "2", "-pix_fmt", "yuv420p", "-f", "rawvideo", "pipe:1",
              timeout=45)
    if len(clip) < size:
        raise ValueError("Could not sample final cut")
    return [memoryview(clip)[j:j+size] for j in range(0,len(clip)-size+1,size)]


@contextmanager
def encoder(result, w, h):
    """Pipe frames straight into the encoder. Only the compressed preview touches disk."""
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-f", "rawvideo", "-pixel_format", "yuv420p",
           "-video_size", f"{w}x{h}", "-framerate", "60", "-i", "pipe:0",
           "-i", str(HERE/"build.m4a"), "-map", "0:v", "-map", "1:a", "-c:a", "copy",
           "-c:v", "libx264", "-threads:v", "4", "-preset", "veryfast", "-crf", "17", "-g", "60",
           "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
           "-movflags", "+faststart", str(result)]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL, creationflags=NO_WINDOW) as proc:
        try:
            yield proc.stdin
            proc.stdin.close()
            if proc.wait(timeout=45):
                raise ValueError("Preview encoding failed")
        finally:
            if proc.poll() is None:
                proc.kill()


def samples(file, scenes, duration, w, h):
    # Two bounded decoders keep the montage responsive without retaining an
    # uncompressed timeline, even when the delivered file is a 4K episode.
    ids = [round(j*(len(scenes)-1)/(len(LENGTHS)-1)) for j in range(len(LENGTHS))]
    with ThreadPoolExecutor(max_workers=2, thread_name_prefix="Replay sample") as pool:
        pending = deque()
        for j, (idx, count) in enumerate(zip(ids, LENGTHS)):
            b = scenes[idx]
            span = b["end"] - b["start"]
            portion = (ids[:j].count(idx)+.5)/ids.count(idx)
            length = max(1, min(count, math.floor(span*30*.85)))
            start = max(0, min(duration-length/30-.03, b["start"]+portion*max(0, span-length/30)))
            pending.append((j, idx, count, start, pool.submit(sample, file, start, length, w, h)))
            if len(pending) == 2:
                yield pending.popleft()
        yield from pending


def assemble(file, scenes, duration, fps, horizontal):
    # Sample a bounded number of short excerpts, even for a multi-hour episode.
    w,h = (960,540) if horizontal else (540,960)
    tw,th = (256,144) if horizontal else (144,256)
    atlas = np.empty((3*th,5*tw,3),np.uint8)
    timeline = []
    return_frames = []
    with tempfile.TemporaryDirectory(prefix="edit-replay-") as tmp:
        root = Path(tmp)
        result = root/"intro.mp4"
        with encoder(result, w, h) as out:
            first = sample(file,0,1,w,h)[0]
            for _ in range(8):
                out.write(first)
            pos = 8
            for j, idx, count, start, task in samples(file,scenes,duration,w,h):
                batch = task.result()
                timeline.append(dict(start=pos,end=pos+count,source=round(start*fps),
                                     beat=idx,step=len(batch)*fps/(count*30)))
                frame = batch[len(batch)//2]
                image = cv2.cvtColor(np.frombuffer(frame,np.uint8).reshape(h*3//2,w),cv2.COLOR_YUV2BGR_I420)
                y,x = divmod(j,5)
                atlas[y*th:(y+1)*th,x*tw:(x+1)*tw]=cv2.resize(image,(tw,th),interpolation=cv2.INTER_AREA)
                return_frames.append(bytes(frame))
                for k in range(count):
                    last = batch[k*len(batch)//count]
                    out.write(last)
                pos += count
            for _ in range(4):
                out.write(last)
            for k in range(22):
                out.write(return_frames[round(14*(1-k/21))])
            out.write(first)
            out.write(first)
        intro = result.read_bytes()
    ok, jpeg = cv2.imencode(".jpg",atlas,[cv2.IMWRITE_JPEG_QUALITY,92])
    if not ok:
        raise ValueError("Unable to prepare replay thumbnails")
    assembly = dict(fps=60, frames=INTRO_FRAMES, duration=INTRO_FRAMES/60, fillEnd=FILL_END,
                    segments=timeline, levels=json.loads((HERE/"build-levels.json").read_text()))
    return assembly,base64.b64encode(jpeg).decode("ascii"),intro


def prepare(project, file, state):
    home = project.parents[1]
    probe = json.loads(run(["ffprobe","-v","error","-select_streams","v:0","-show_entries",
                            "stream=width,height,duration,avg_frame_rate:format=duration","-of","json",file]))
    video = probe["streams"][0]
    duration = float(video.get("duration") or probe["format"]["duration"])
    frames, fps = int(state["frames"]), float(state["fps"])
    if not (0 < fps <= 240 and 0 < duration <= 86400 and abs(duration-frames/fps) <= max(.15,2/fps)):
        raise ValueError("The video duration does not match the approved timing")
    width,height = video["width"],video["height"]
    thumb_wide = width>height
    scenes = scene_list(home,state,frames,fps)
    kept, recorded = camera(home,duration,fps)
    caps,wide,exact = cue_map(project,home,frames,fps)
    peaks, levels, hz, cues = audio_map(file, duration, (state.get("sound") or {}).get("cues") or [])
    intro, thumb, clip = assemble(file,scenes,duration,fps,thumb_wide)
    rate = [float(v) for v in video.get("avg_frame_rate","30/1").split("/")]
    media_fps = round(rate[0]/(rate[1] or 1),2) or fps
    model = dict(title=name_for(home.name),style=("Charcoal" if thumb_wide else project.name.capitalize()),
                 width=width,height=height,fps=fps,displayFPS=media_fps,frames=frames,duration=duration,
                 assembly=intro,keeps=kept,recorded=recorded,peaks=peaks,levels=levels,levelHz=hz,cues=cues,
                 wide=wide,captions=caps,exactCaptions=exact,beats=scenes,sourceName=file.name,
                 logo=(HERE/"mark.txt").read_text(encoding="utf8"),reel=thumb)
    return json.dumps(model,ensure_ascii=True,allow_nan=False,separators=(',',':')).encode('utf8'),clip
