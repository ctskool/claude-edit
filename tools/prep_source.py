"""Prepare a split-screen recording for a motion-graphics recut.

Usage: python prep_source.py <video> <work_dir> [--face-top 0.575] [--no-transcribe] [--no-retime] [--wait-draft] [--needed STAGE]
       python prep_source.py --wait half|4k|full|wide|all <work_dir>

--needed half prepares just the kit face, voice, metadata and words. Other stages add to half. Use 4k for
Sky/Blueprint or a 4K swap, full for full-face beats, wide for a camera-wide layout, or combine e.g. 4k,full.
Default all still makes every available output. Repeat with another stage to extend the exact same cut.

Writes into <work_dir>/assets:
  face_half.mp4  face cam (bottom region of the source), 1280 wide, 30fps, no audio
  face_half_4k.mp4  the same frames at the source's full size, for a 4K final (section 10 swaps it in)
  face_full.mp4  face cam center-cropped to 1080x1920 for full-frame moments, 30fps, no audio
  voice.m4a      source audio
and <work_dir>/metadata.json, <work_dir>/transcript.json (word timestamps), <work_dir>/face_map.json (retime map).

Order and re-runs. Metadata, voice and words come first, then face_half (a kit build needs nothing more), then
face_half_4k (sky and blueprint read it), then face_full and face_wide. assets/prep.json records what each file was made
from (sha256 of the cut files, crops, sizes). A second run on the same files makes nothing again and says so, which is
what lets prep run on the cut page's draft while he listens:
  --wait-draft   wait for the page's draft render of the machine's cut, then prepare it (normal priority: he said
                 2026-11-20 that nothing runs low unless he says he is recording). Run it in a background task the
                 moment the page opens. After his approval run the plain line again: it answers "same cut" in a
                 second, or "the cut changed" and makes the face files again.
  --wait STAGE   make nothing: return when that stage is ready for the files on disk now (half = face_half, 4k = also
                 face_half_4k, all = every file). Exit 2 = no prep is running, 3 = what is there was made from another cut.
A per-work-folder lock serializes writers. Replaced source files cancel publication at the next stage boundary.
The camera is read from a private copy under <work_dir>, so his Approve in the cut page never waits for prep
to let go of cam_cut.mp4. A face or voice file new_project.py hard-linked into <work_dir>/v2/*/assets is linked again
after it is made again.
For a rawcut cut.mp4 the words come from the spine's cut_words.json beside it (no second transcription); --transcribe forces one.

The face clips go through face_retime.py by default: Chase's 60 fps exports carry an irregular ~30 fps camera cadence, and a
plain fps=30 filter sometimes shows one camera frame twice and skips the next, so the face judders. face_retime picks a
unique camera frame for every 30 fps tick (same crops, sizes and frame count as before). --no-retime = the old fps=30 path.

--face-top is where the clean face cam starts, as a fraction of source height. The default
skips the seam + burned-in captions of Chase's finished split-screen exports (seam ~51.7%,
two-line caption tails to ~56.8%). Use 0.52 for a raw OBS split recording without captions (rawcut.py output; seam 51.9%).

Clean camera (--camera, or automatic when <dir>/cam_cut.mp4 sits next to a rawcut <dir>/cut.mp4): the 4K camera file cut on
the same frames. The face clips then come from it instead of the split's bottom half: OBS's face crop is located inside the
camera image by template matching one frame, and face_half / face_full keep that crop's centre and aspect but extend to the
camera's top edge (all the headroom OBS cut off) at native 4K sharpness. Also writes face_wide.mp4 (the whole 16:9 camera,
1920x1080) for cut-out and wide layouts. --no-camera forces the old split-crop path.
When the take's face region is empty (camera hidden in OBS, rawcut synced it by the mic audio), there is nothing to match:
the crop is then centred on his face found in the camera itself (OpenCV Haar), full camera height, same aspect.
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import cut_binding
from paths import runtime_python
from edit_evidence import object_at
from edit_files import exclusive, process_alive, write_json

HERE = os.path.dirname(os.path.abspath(__file__))
# Words Whisper reliably mishears in Chase's niche; fed as the initial prompt.
GLOSSARY = ("Claude, Claude Code, Claude Motion, Anthropic, Opus, Sonnet, Codex, HyperFrames, Remotion, "
            "Huashu Motion, GitHub, Kling, Seedance, Higgsfield, MCP, GSAP, JavaScript, Kimi, Moonshot, ElevenLabs, OpenAI, "
            "Chase AI Plus.")


def run(cmd):
    print(" ".join(cmd), file=sys.stderr)
    subprocess.run(cmd, check=True)


def spine_words(video, meta, out):
    """A rawcut cut.mp4 already has its words: cut_words.json beside it ([text, start, end, session_i] on the cut's
    timeline, large-v3 + Qwen aligned in the spine, and the file his cut-review Approve writes). Write them as
    transcribe.py's transcript.json instead of transcribing and aligning the cut a second time. Returns False (so the
    caller transcribes) when the file is missing or does not belong to this render of the cut."""
    d = os.path.dirname(os.path.abspath(video))
    cw_p, edl_p = os.path.join(d, "cut_words.json"), os.path.join(d, "edl.json")
    if os.path.basename(video) != "cut.mp4" or not (os.path.isfile(cw_p) and os.path.isfile(edl_p)):
        return False
    why = None
    if os.path.getmtime(cw_p) > os.path.getmtime(video) + 1:
        why = "cut_words.json is newer than cut.mp4 (a re-cut not rendered yet?)"
    else:
        dur = json.load(open(edl_p, encoding="utf-8")).get("dur")
        if dur is None or abs(dur - meta["duration"]) > 0.15:
            why = f"edl.json says {dur} s but cut.mp4 is {meta['duration']:.2f} s"
    cw = json.load(open(cw_p, encoding="utf-8"))
    if not why and not cw:
        why = "cut_words.json is empty"
    if why:
        print(f"!!! not using the spine's words: {why}; transcribing cut.mp4 instead", file=sys.stderr)
        return False
    words = [{"start": round(s, 3), "end": round(e, 3), "word": t} for t, s, e, *_ in cw]
    words[0]["word"] = words[0]["word"][:1].upper() + words[0]["word"][1:]   # the cut can start mid-sentence in the session
    text = " ".join(w["word"] for w in words)
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"language": "en", "duration": meta["duration"], "source": "raw/cut_words.json (spine words, not re-transcribed)",
                   "segments": [{"start": words[0]["start"], "end": words[-1]["end"], "text": text, "words": words}],
                   "text": text}, f, indent=1, ensure_ascii=False)
    print(f"words: {len(words)} from {cw_p} (no second transcription; --transcribe forces one)", file=sys.stderr)
    return True


def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height,r_frame_rate:format=duration", "-of", "json", path],
                         check=True, capture_output=True, text=True).stdout
    d = json.loads(out)
    s = d["streams"][0]
    num, den = s["r_frame_rate"].split("/")
    return {"width": s["width"], "height": s["height"], "fps": float(num) / float(den),
            "duration": float(d["format"]["duration"])}


def grab(path, t, w, h):
    """One RGB frame at t seconds as a numpy array (h, w, 3)."""
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", path, "-frames:v", "1", "-f", "rawvideo",
                          "-pix_fmt", "rgb24", "-"], check=True, capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(h, w, 3)


def locate_face_crop(video, cam, meta, cmeta, top):
    """Where the split's face region (rows top..h of `video`) sits inside the camera frame: (x, y, w, h) in camera px, score.
    Multi-scale normalised cross-correlation on a quarter-size camera frame, median over three moments."""
    import cv2
    import numpy as np
    W, H, Wc, Hc = meta["width"], meta["height"], cmeta["width"], cmeta["height"]
    fw, fh = W, H - top; f = 960 / Wc; hits = []
    for t in (meta["duration"] * x for x in (0.25, 0.5, 0.75)):
        face = cv2.cvtColor(grab(video, t, W, H)[top:], cv2.COLOR_RGB2GRAY)
        small = cv2.cvtColor(cv2.resize(grab(cam, t, Wc, Hc), None, fx=f, fy=f, interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2GRAY)
        best = (-2, 0, (0, 0))
        for s in np.linspace(fh / Hc, 1.8, 90):                 # s = split px per camera px
            tw, th = round(fw * f / s), round(fh * f / s)
            if tw > small.shape[1] or th > small.shape[0]:
                continue
            res = cv2.matchTemplate(small, cv2.resize(face, (tw, th), interpolation=cv2.INTER_AREA), cv2.TM_CCOEFF_NORMED)
            _, v, _, loc = cv2.minMaxLoc(res)
            best = max(best, (v, s, loc))
        v, s, (lx, ly) = best
        hits.append((lx / f, ly / f, fw / s, fh / s, v))
    x, y, w, h, v = (float(np.median([hh[i] for hh in hits])) for i in range(5))
    return (x, y, w, h), v


def region_empty(video, meta, top, bottom):
    """True when rows top..bottom of the take hold no picture in three frames: the camera was hidden in OBS while recording
    (screen-only take, his face comes from the CAMERA file alone), so there is nothing to template-match."""
    W, H = meta["width"], meta["height"]
    return all(grab(video, meta["duration"] * x, W, H)[top:bottom].mean(2).std() < 6 for x in (0.25, 0.5, 0.75))


def face_geometry(video, n=9):
    """Median face box over n frames of the camera cut (OpenCV Haar): cx, top of hair (estimated), chin, in source px.
    Moved here from the archived tools/formats.py on 2026-11-11, unchanged."""
    import cv2
    import numpy as np
    det = cv2.CascadeClassifier(os.path.join(cv2.data.haarcascades, "haarcascade_frontalface_default.xml"))
    info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=width,height", "-of", "json", video],
                                     check=True, capture_output=True, text=True).stdout)
    d = float(info["format"]["duration"]); boxes = []
    for k in range(n):
        t = d * (k + 0.5) / n
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", video, "-frames:v", "1", "-vf", "scale=960:-2",
                              "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True, check=True).stdout
        h = len(raw) // 960
        g = np.frombuffer(raw, np.uint8).reshape(h, 960)
        f = det.detectMultiScale(g, 1.1, 6, minSize=(120, 120))
        if len(f):
            x, y, w, hh = max(f, key=lambda b: b[2] * b[3]); boxes.append((x, y, w, hh))
    if not boxes:
        sys.exit("no face found in the camera cut")
    s = info["streams"][0]["width"] / 960
    x, y, w, h = (float(np.median([b[i] for b in boxes])) for i in range(4))
    # Haar box: mid-forehead to the mouth. Measured on Chase's 4K framing (2026-10-24): hair top ~0.35 box heights above it,
    # chin ~0.22 box heights below it.
    return {"cx": round((x + w / 2) * s), "top": round(max(0, y - 0.35 * h) * s), "chin": round((y + h * 1.22) * s),
            "box": [round(v * s) for v in (x, y, w, h)], "frames": len(boxes)}


def face_crop_from_camera(cam, cmeta, aspect):
    """The split face rect for a take with no face in it: full camera height, `aspect` wide, centred on his face (OpenCV
    Haar median over 9 frames, face_geometry above). On 1030-1 and 1023-test OBS's own crop sat 120-140 px off his face
    centre and reached the camera's bottom edge; camera_crops() keeps the centre and bottom and extends to the top."""
    g = face_geometry(cam)
    Wc, Hc = cmeta["width"], cmeta["height"]
    w = min(Wc, Hc * aspect)
    return (g["cx"] - w / 2, 0, w, Hc), g


def camera_crops(rect, aspect, Wc, Hc):
    """half / full / wide crop strings for the clean camera: OBS's crop centre, extended up to the camera's top edge."""
    x, y, w, h = rect
    cx, bottom = x + w / 2, min(Hc, y + h)
    ev = lambda v: int(v) // 2 * 2

    def box(ratio):
        ch = bottom; cw = ch * ratio
        if cw > Wc:
            cw = Wc; ch = cw / ratio
        cw, ch = ev(cw), ev(ch)
        return f"{cw}:{ch}:{ev(min(max(cx - cw / 2, 0), Wc - cw))}:{ev(bottom - ch)}"
    return box(aspect), box(9 / 16), f"{Wc}:{Hc}:0:0"


# ---- the full plan is independent of a particular request
HALF, FOUR, FULL, WIDE = "face_half.mp4", "face_half_4k.mp4", "face_full.mp4", "face_wide.mp4"
VOICE = "voice.m4a"
STAGES = {"half": (HALF,), "4k": (HALF, FOUR), "full": (HALF, FULL), "wide": (HALF, WIDE)}
READY = {HALF: "a kit build can start", FOUR: "sky and blueprint can render"}
SCHEMA = 2


def requested(stage, camera):
    """Preserve the historical job order. All always means the full set available from the source."""
    plan = [HALF, FOUR, FULL] + ([WIDE] if camera else [])
    if stage == "all":
        return plan
    keys = stage.split(",")
    if not all(k in STAGES for k in keys):
        raise ValueError("choose half, 4k, full, wide, a comma-separated combination, or all")
    if "wide" in keys and not camera:
        raise ValueError("wide needs a clean camera")
    return [n for n in plan if any(n in STAGES[k] for k in keys)]


def sha256_file(path, copy_to=None):
    h = hashlib.sha256()
    out = open(copy_to, "wb") if copy_to else None
    try:
        with open(path, "rb") as f:
            for block in iter(lambda: f.read(8 << 20), b""):
                h.update(block)
                if out:
                    out.write(block)
    finally:
        if out:
            out.close()
    return h.hexdigest()


def load_state(work):
    try:
        return object_at(Path(work) / "assets" / "prep.json")
    except (OSError, ValueError):
        return {}


def save_state(work, st):
    write_json(Path(work) / "assets" / "prep.json", st)


def identity(inputs, args):
    return hashlib.sha256(json.dumps([inputs, args], sort_keys=True).encode()).hexdigest()


def record(st, path, **extra):
    size = path.stat().st_size
    if not size:
        raise ValueError(f"empty prep output {path.name}")
    return dict(bytes=size, sha256=sha256_file(path), input_id=st["input_id"], **extra)


def matches(st, path, rec):
    if not isinstance(rec, dict) or not path.is_file() or not rec.get("bytes") or path.stat().st_size != rec["bytes"]:
        return False
    if st.get("schema") is None:   # legacy --wait on a pre-V3 prep
        return True
    return (st.get("schema") == SCHEMA and rec.get("input_id") == st.get("input_id")
            and path.resolve() == path and sha256_file(path) == rec.get("sha256"))


def made(work, st, names):
    return all(matches(st, Path(work) / "assets" / n, st.get("outputs", {}).get(n))
               and not st.get("relink", {}).get(n) for n in names)


def auxiliary(st, work, name):
    return matches(st, work / name, st.get("support", {}).get(name))


def support_ready(work, st):
    return (auxiliary(st, work, "metadata.json")
            and (not st.get("want_words", True) or auxiliary(st, work, "transcript.json"))
            and (st["args"]["no_retime"] or auxiliary(st, work, "face_map.json")))


def cut_current(video, inputs):
    """A completed file alone cannot validate a changed EDL or an interrupted cut/camera pair."""
    raw = video.parent
    if video.name != "cut.mp4":
        return True
    edl = object_at(raw / "edl.json")
    if not (raw / "rendered.json").exists() and "inputs" not in edl:
        # A standalone import is fine. Never mistake an interrupted V3 session for an import.
        return not (cut_binding.v3(raw) and any((raw / file).exists() for file in
                                                ("session.json", "cut_review.json", "edl.json", "words.json")))
    rendered = object_at(raw / "rendered.json")
    if not cut_binding.current_render(raw, edl, rendered):
        return False
    # New cut records include content hashes. Check our hashes even on a same-size, same-time replacement.
    if "inputs" in edl:
        for name in ("cut.mp4", "cam_cut.mp4"):
            path = str(raw / name)
            if path in inputs and rendered["outputs"].get(name, {}).get("sha256") != inputs[path]:
                return False
    return True


def input_paths(video, camera):
    words = video.with_name("cut_words.json")
    return list(dict.fromkeys([video, camera or video] + ([words] if words.is_file() else [])))


def current_inputs(st):
    inputs = st.get("inputs", {})
    if not inputs or not all(Path(p).is_file() and sha256_file(p) == h for p, h in inputs.items()):
        return False
    if st.get("schema") is None:
        return True
    video = Path(st["video"])
    if st.get("auto_camera") and video.with_name("cam_cut.mp4").is_file() != st["args"]["camera"]:
        return False
    if video.with_name("cut_words.json").is_file() != (str(video.with_name("cut_words.json")) in inputs):
        return False
    return st["input_id"] == identity(inputs, st["args"]) and cut_current(video, inputs)


def writer_active(work, st):
    """A reused PID from an interrupted prep does not prove anyone still owns this job."""
    if not process_alive(st.get("pid")):
        return False
    if st.get("schema") is None and not st.get("pending"):
        return True  # pre-V3 writer, before the per-work lock
    lock = work / ".prep.lock"
    if not lock.is_file() or lock.resolve() != lock:
        return False
    try:
        with exclusive(lock, timeout=0):
            return False
    except TimeoutError:
        return True


def wait_stage(stage, work):
    """Only report ready after verifying current input, dependencies and the exact requested artifacts."""
    work = Path(work).absolute()
    requested(stage, True)  # reject typos even if no prep has started
    said = False
    while True:
        st = load_state(work)
        busy = writer_active(work, st)
        if st.get("schema") and st.get("work") != str(work):
            print("prep: this prep record belongs to another work folder", file=sys.stderr)
            return 3
        names = (st.get("plan") if stage == "all" else requested(stage, True)) or []
        if stage == "all" and st.get("schema") == SCHEMA:
            names = requested("all", st.get("args", {}).get("camera", True))
        if busy and st.get("pending"):
            names = []
        ready = False
        try:
            if names and made(work, st, [VOICE, *names]):
                ready = (st.get("schema") is None or support_ready(work, st)) and current_inputs(st)
                if ready and load_state(work) == st:
                    print(f"prep: {', '.join(names)} ready, made from the cut on disk"
                          + (" (later files still being made)" if busy else ""), file=sys.stderr)
                    return 0
                if ready:
                    continue  # the writer published another stage during verification
            if not busy:
                if st.get("inputs") and not current_inputs(st):
                    print("prep: the cut has changed. Run prep_source.py again.", file=sys.stderr)
                    return 3
                print(f"prep: '{stage}' is unavailable or incomplete. Run prep_source.py with --needed {stage}.", file=sys.stderr)
                return 2
        except (OSError, ValueError, KeyError):
            if not busy:
                print("prep: unable to verify the current cut and outputs", file=sys.stderr)
                return 3
        if not said:
            print(f"prep: waiting for '{stage}' in {work}", file=sys.stderr, flush=True)
            said = True
        time.sleep(.5)


def project_paths(work, name):
    for path in (work / "v2").glob(f"*/assets/{name}"):
        if path.resolve() == path and path.is_file():
            yield path


def link_again(work, st, name):
    """Never follow a stored absolute link into a different project or through a junction."""
    src = work / "assets" / name
    if not src.is_file():
        return
    for raw in st.get("relink", {}).get(name, []):
        dst = work / raw
        if (dst.resolve() != dst or not dst.is_relative_to(work / "v2")
                or len(dst.relative_to(work).parts) != 4 or dst.parent.name != "assets" or dst.name != name):
            raise ValueError(f"refusing a foreign project link for {name}")
        if not dst.parent.is_dir() or dst.exists():
            continue
        try:
            os.link(src, dst)
        except OSError:
            shutil.copy2(src, dst)
    st["relink"].pop(name, None)


def detach(work, st, name):
    """Journal the affected links before replacing the asset. Preserve independent hand edits."""
    src = work / "assets" / name
    if not src.is_file():
        return
    # new_project.setup falls back to a copy when links are unavailable. Refresh a copy only
    # when every byte still matches. A custom derivative with the same name stays untouched.
    todo = [p for p in project_paths(work, name) if p.samefile(src) or
            (p.stat().st_size == src.stat().st_size and sha256_file(p) == sha256_file(src))]
    if todo:
        links = st["relink"].setdefault(name, [])
        links.extend(str(p.relative_to(work)) for p in todo)
        save_state(work, st)
        for p in todo:
            p.unlink()


def publish(work, st, name, new, **extra):
    path = work / "assets" / name
    info = record(st, new, **extra)
    detach(work, st, name)
    os.replace(new, path)
    st["outputs"][name] = info
    link_again(work, st, name)
    save_state(work, st)


def retire(work, st, names):
    """Deferred derivatives from another cut must not be found by tools that only test file presence."""
    archive = None
    for name in names:
        path = work / "assets" / name
        if path.is_file():
            if archive is None:
                archive = Path(tempfile.mkdtemp(prefix="previous-prep-", dir=work))
            detach(work, st, name)
            os.replace(path, archive / name)
            print(f"prep: old {name} retained in {archive.name} until a fresh one is requested", file=sys.stderr)
    save_state(work, st)


def wait_for_draft(video, limit=1800):
    """Until the cut on disk is the cut edl.json describes: the page's draft render (or, if he approved first, his render)
    ended. rendered.json is written last, after cut.mp4 and cam_cut.mp4 are in place."""
    d = os.path.dirname(os.path.abspath(video)); t0 = time.time(); said = False
    while True:
        try:
            with open(os.path.join(d, "rendered.json"), encoding="utf-8") as f:
                R = json.load(f)
            with open(os.path.join(d, "edl.json"), encoding="utf-8") as f:
                E = json.load(f)
            if os.path.isfile(video) and cut_binding.current_render(Path(d), E, R):
                return "approved" if R.get("reviewed") else "draft"
        except (OSError, ValueError):
            pass
        if time.time() - t0 > limit:
            print(f"prep: no finished cut render in {d} after {limit // 60} min; nothing prepared. Run prep_source.py after his approval.", file=sys.stderr)
            sys.exit(0)
        if not said:
            print(f"prep: waiting for the cut page's render in {d}", file=sys.stderr, flush=True); said = True
        time.sleep(2)


def analyze(a, camera):
    meta = probe(a.video)
    w, h = meta["width"], meta["height"]
    top = int(h * a.face_top) // 2 * 2
    face_h = (int(h * a.face_bottom) // 2 * 2) - top
    if not (0 <= top < top + face_h <= h and face_h >= 4):
        raise ValueError("invalid face region, check --face-top and --face-bottom")
    meta.update({"source": os.path.abspath(a.video), "face_top_px": top, "face_region": [w, face_h]})
    if getattr(a, "full_source", False):
        if camera or w * 16 != h * 9 or w % 2 or h % 2:
            raise ValueError("--full-source requires an even 9:16 portrait camera take. Check its framing.")
        meta["full_frame_source"] = True

    if camera:
        cmeta = probe(a.camera)
        # The face window's shape when it comes from the camera alone. A vertical split take gives it (w / face_h, ~1.17);
        # a landscape screen-only take (1920x1080) would give 3.7:1, a strip that cuts his face at the nose.
        # Then use the shorts' face area, 1080 x 922 (sky/blueprint/charcoal bottom half).
        face_aspect = w / face_h if w / face_h < 2 else 1080 / 922
        if region_empty(a.video, meta, top, top + face_h):        # camera hidden in the take: find his face in the camera
            rect, g = face_crop_from_camera(a.camera, cmeta, face_aspect); score, how = None, "face"
            half_c, full_c, wide_c = camera_crops(rect, face_aspect, cmeta["width"], cmeta["height"])
            print(f"camera: the take's face region is empty (camera hidden in OBS); crop centred on his face in the camera "
                  f"(centre x {g['cx']}, face in {g['frames']} of 9 frames{'  <-- FEW, check face_half.mp4 by eye' if g['frames'] < 6 else ''}); "
                  f"half {half_c}, full {full_c}", file=sys.stderr)
        else:
            rect, score = locate_face_crop(a.video, a.camera, meta, cmeta, top); how = "split"
            if score < 0.5:
                # Screen pixels can fill the lower half even when the camera overlay is hidden.
                # A weak match there can cut off the face. In that case use the camera itself.
                print(f"camera: split match {score:.2f} is too weak to trust (no face in the take?); centring on his face "
                      f"in the camera instead", file=sys.stderr)
                rect, g = face_crop_from_camera(a.camera, cmeta, face_aspect); how = "face"
            half_c, full_c, wide_c = camera_crops(rect, face_aspect if how == "face" else w / face_h, cmeta["width"], cmeta["height"])
            print(f"camera: face crop at x {rect[0]:.0f} y {rect[1]:.0f} {rect[2]:.0f}x{rect[3]:.0f} camera px "
                  f"(from {how}, split match {score:.2f}); half {half_c}, full {full_c}", file=sys.stderr)
        meta.update({"camera": os.path.abspath(a.camera), "camera_size": [cmeta["width"], cmeta["height"]],
                     "split_crop_in_camera": [round(v) for v in rect], "camera_crop_from": how,
                     "camera_match": None if score is None else round(score, 3),
                     "camera_crops": {"half": half_c, "full": full_c, "wide": wide_c}})
    meta["face_retime"] = None if a.no_retime else "face_map.json"
    return meta


def face_jobs(meta):
    if "camera_crops" in meta:
        c = meta["camera_crops"]
        half, full, wide = c["half"], c["full"], c["wide"]
    else:
        w, h = meta["face_region"]
        top = meta["face_top_px"]
        full_w = int(h * 9 / 16) // 2 * 2
        half = f"{w}:{h}:0:{top}"
        full = (f"{meta['width']}:{meta['height']}:0:0" if meta.get("full_frame_source")
                else f"{full_w}:{h}:{(w - full_w) // 2}:{top}")
        wide = None
    jobs = [(HALF, half, "1280x-2"), (FOUR, half, f"{half.split(':')[0]}x-2"), (FULL, full, "1080x1920")]
    if wide:
        jobs.append((WIDE, wide, "1920x1080"))
    return jobs


def transcript(a, meta, tmp):
    if not a.transcribe and spine_words(a.video, meta, str(tmp / "transcript.json")):
        return
    if not a.no_transcribe:
        wav = os.path.join(str(tmp), "audio16k.wav")
        run(["ffmpeg", "-v", "error", "-y", "-i", a.video, "-vn", "-ac", "1", "-ar", "16000", wav])
        run([sys.executable, os.path.join(HERE, "transcribe.py"), wav,
             os.path.join(str(tmp), "transcript.json"), "large-v3", GLOSSARY])
        matte = runtime_python(os.path.dirname(HERE), "matte")
        if subprocess.run([matte, os.path.join(HERE, "align_words.py"), wav,
                           os.path.join(str(tmp), "transcript.json")]).returncode:
            print("!!! alignment failed; keeping Whisper's word times", file=sys.stderr)


def require_current(st):
    if not current_inputs(st):
        raise ValueError("the cut changed during prep. Wait for a complete cut and run prep_source.py again.")


def encode_faces(a, work, st, tmp, jobs, todo, face_src):
    """Publish one stage at a time. Neither the old asset nor its project links are touched by an encoder."""
    def done(job):
        name, crop, scale = job
        if name == HALF:
            st["made"] = time.strftime("%H:%M")
        publish(work, st, name, tmp / name, crop=crop, scale=scale)
        if name in READY:
            print(f"prep: {name} ready: {READY[name]}", file=sys.stderr, flush=True)

    if a.no_retime:
        for job in todo:
            name, crop, scale = job
            resize = "" if name == FOUR else ",scale=" + scale.replace("x", ":")
            run(["ffmpeg", "-v", "error", "-y", "-i", a.video, "-an", "-vf", f"crop={crop}{resize},fps=30",
                 "-c:v", "libx264", "-crf", "14" if name == FOUR else "16", "-g", "15", "-preset", "medium",
                 "-pix_fmt", "yuv420p", str(tmp / name)])
            require_current(st)
            done(job)
        return

    # Keep the cut page free to replace its camera during approval. --reuse alone checks only
    # the source name and size. Our binding also checks the cut, settings and exact map bytes.
    src = tmp / "source" / face_src.name
    src.parent.mkdir()
    if sha256_file(face_src, copy_to=src) != st["inputs"][str(face_src)]:
        raise ValueError(f"{face_src} was replaced while prep copied it")
    fmap = tmp / "face_map.json"
    reuse = auxiliary(st, work, fmap.name)
    if reuse:
        shutil.copy2(work / fmap.name, fmap)
    base = [sys.executable, os.path.join(HERE, "face_retime.py"), str(src), "--map", str(fmap),
            "--proxy-crop", jobs[0][1]]
    # One decode for every file of a batch (face_retime.py). Without --needed the kit starts on the half, so that one still comes first.
    if os.environ.get("FACE_RETIME_SHARED_DECODE", "1" if sys.platform == "win32" else "0") == "0":
        batches = [[job] for job in todo]
    elif (a.needed or "all") == "all" and todo and todo[0][0] == HALF:
        batches = [group for group in (todo[:1], todo[1:]) if group]
    else:
        batches = [todo] if todo else []
    for group in batches:
        args = [v for name, crop, scale in group for v in ("--crop", crop, "--scale", scale, "--out", str(tmp / name))]
        run(base + (["--reuse"] if reuse else []) + args)
        require_current(st)
        if not reuse:
            data = object_at(fmap)
            data["src"] = str(face_src)
            out = tmp / "source-map.json"
            out.write_text(json.dumps(data), encoding="utf-8")
            os.replace(out, work / fmap.name)
            st["support"][fmap.name] = record(st, work / fmap.name)
            shutil.copy2(work / fmap.name, fmap)
            reuse = True
        elif sha256_file(fmap) != st["support"][fmap.name]["sha256"]:
            raise ValueError("the frame map changed during extension. Verify the retime settings.")
        for job in group:
            done(job)


def prepare(a, work, prev, tmp):
    cut_is = wait_for_draft(a.video) if a.wait_draft else None
    video = Path(a.video).absolute()
    auto_camera = not a.camera and not a.no_camera and video.name == "cut.mp4"
    if auto_camera and video.with_name("cam_cut.mp4").is_file():
        a.camera = str(video.with_name("cam_cut.mp4"))
    camera = bool(a.camera and not a.no_camera)
    if camera and a.no_retime:
        raise ValueError("--no-retime is not supported with --camera")
    names = requested(a.needed or "all", camera)
    face_src = Path(a.camera).absolute() if camera else video
    inputs = {str(p): sha256_file(p) for p in input_paths(video, face_src)}
    if not cut_current(video, inputs):
        raise ValueError("the cut render is incomplete or stale. Finish the cut before preparing it.")
    args = {"face_top": a.face_top, "face_bottom": a.face_bottom, "camera": camera, "no_retime": a.no_retime}
    if getattr(a, "full_source", False):
        args["full_source"] = True
    same = prev.get("inputs") == inputs and prev.get("args") == args
    key = identity(inputs, args)
    if same and prev.get("schema") is None and not a.needed and not a.transcribe:
        # Preserve existing complete V2 prep on a legacy rerun. An explicit V3 request starts a
        # verified generation; size-only legacy records cannot attest to a same-size replacement.
        if (made(work, prev, [VOICE, *names]) and (work / "metadata.json").is_file()
                and (a.no_transcribe or (work / "transcript.json").is_file())):
            print("prep: same cut, all legacy files present. Nothing made again.", file=sys.stderr)
            return
    # Reject a mistaken portrait request before superseding verified crop records.
    portrait = analyze(a, camera) if getattr(a, "full_source", False) and not same else None
    verified = same and prev.get("schema") == SCHEMA and prev.get("input_id") == key
    st = prev if verified else {"outputs": {}, "support": {}, "relink": prev.get("relink", {})}
    st.update(schema=SCHEMA, pid=os.getpid(), work=str(work), video=str(video), auto_camera=auto_camera,
              inputs=inputs, input_id=key, args=args, plan=requested("all", camera), requested=names,
              want_words=not a.no_transcribe, cut=cut_is or ("draft" if _is_draft(a.video) else "approved"))
    save_state(work, st)
    if prev.get("inputs") and not same:
        print("prep: THE CUT CHANGED. Run make_words.py again and re-time the beats.", file=sys.stderr, flush=True)
    # Retry interrupted link publication without encoding known-good bytes again.
    for name in (VOICE, *requested("all", True)):
        if st["relink"].get(name) and matches(st, work / "assets" / name, st["outputs"].get(name)):
            link_again(work, st, name)
    # Never leave a deferred 4K swap from another cut at a path autofinal can find. This
    # also covers a power interruption just after the new input identity was written.
    retire(work, st, [n for n in requested("all", True) if n not in names and n not in st["outputs"]
                      and (a.needed or n in prev.get("outputs", {}))])
    if not a.transcribe and support_ready(work, st) and made(work, st, [VOICE, *names]):
        print(f"prep: same cut as the one prepared at {st.get('made', '?')}: nothing made again. "
              "Everything built on it stands.", file=sys.stderr)
        return

    if auxiliary(st, work, "metadata.json"):
        meta = object_at(work / "metadata.json")
        print("prep: reusing verified crop geometry", file=sys.stderr)
    else:
        meta = portrait or analyze(a, camera)
        require_current(st)
        write_json(work / "metadata.json", meta)
        st["support"]["metadata.json"] = record(st, work / "metadata.json")
    jobs = face_jobs(meta)
    if not made(work, st, [VOICE]):
        run(["ffmpeg", "-v", "error", "-y", "-i", a.video, "-vn", "-c:a", "aac", "-b:a", "192k", str(tmp / VOICE)])
        require_current(st)
        publish(work, st, VOICE, tmp / VOICE)

    if not a.no_transcribe and (a.transcribe or not auxiliary(st, work, "transcript.json")):
        transcript(a, meta, tmp)
        require_current(st)
        os.replace(tmp / "transcript.json", work / "transcript.json")
        st["support"]["transcript.json"] = record(st, work / "transcript.json")
        if (tmp / "audio16k.wav").is_file():
            os.replace(tmp / "audio16k.wav", work / "audio16k.wav")
    save_state(work, st)

    has_map = a.no_retime or auxiliary(st, work, "face_map.json")
    todo = []
    for job in jobs:
        name, crop, scale = job
        if name not in names:
            continue
        rec = st["outputs"].get(name, {})
        if (not has_map or rec.get("crop") != crop or rec.get("scale") != scale
                or not made(work, st, [name])):
            todo.append(job)
    if todo:
        encode_faces(a, work, st, tmp, jobs, todo, face_src)
    print("prep: ready " + ", ".join(names), file=sys.stderr)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) == 3 and argv[0] == "--wait":
        return wait_stage(argv[1], argv[2])
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("work_dir")
    ap.add_argument("--face-top", type=float, default=0.575)
    ap.add_argument("--face-bottom", type=float, default=1.0,
                    help="where the face region ends, as a fraction of source height (default the bottom edge). For a "
                         "full-frame face take with no split, pick a head-and-shoulders window, e.g. --face-top 0.15 --face-bottom 0.63")
    ap.add_argument("--no-transcribe", action="store_true")
    ap.add_argument("--transcribe", action="store_true",
                    help="transcribe and align <video> again even when the spine's cut_words.json sits beside it")
    ap.add_argument("--no-retime", action="store_true",
                    help="encode the face clips with a plain fps=30 filter (old path; can judder on 60 fps exports)")
    ap.add_argument("--camera", help="clean camera file cut on the same frames as <video> (default: cam_cut.mp4 beside a cut.mp4)")
    ap.add_argument("--full-source", action="store_true",
                    help="portrait camera-only take. Use the whole 9:16 source for the full derivative, "
                         "retaining the chosen window for half. Implies --no-camera. Does not authorize its use.")
    ap.add_argument("--no-camera", action="store_true", help="always crop the face from the split, even if cam_cut.mp4 exists")
    ap.add_argument("--wait-draft", action="store_true",
                    help="during his cut listen: wait for the cut page's draft render, then prepare it")
    ap.add_argument("--needed", metavar="STAGES", help="half, 4k, full, wide, e.g. 4k,full, or all (default)")
    a = ap.parse_args(argv)
    if a.full_source:
        if a.camera:
            ap.error("--full-source takes the portrait source directly, without --camera")
        a.no_camera = True
    requested(a.needed or "all", True)
    work = Path(a.work_dir).absolute()
    assets = work / "assets"
    owned = [work, assets, work / ".prep.lock", assets / "prep.json",
             *(assets / n for n in (VOICE, *requested("all", True))),
             *(work / n for n in ("metadata.json", "face_map.json", "transcript.json", "audio16k.wav"))]
    if any(p.resolve() != p for p in owned):
        raise ValueError("use a local work folder and asset directory, without links")
    assets.mkdir(parents=True, exist_ok=True)
    with exclusive(work / ".prep.lock", timeout=3600):
        # An unreadable journal may hold links awaiting restoration. Never overwrite it as a blank job.
        prev = object_at(assets / "prep.json")
        save_state(work, {**prev, "pid": os.getpid(), "pending": True})
        try:
            with tempfile.TemporaryDirectory(prefix=".preparing-", dir=work) as private:
                prepare(a, work, prev, Path(private))
        finally:
            state = load_state(work)
            if state.get("pid") == os.getpid():
                state.pop("pending", None)
                state["pid"] = None
                save_state(work, state)
    return 0


def _is_draft(video):
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(video)), "rendered.json"), encoding="utf-8") as f:
            return not json.load(f).get("reviewed")
    except (OSError, ValueError):
        return False


if __name__ == "__main__":
    import timesheet
    timesheet.start()
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as e:
        sys.exit(f"prep: {e}")
