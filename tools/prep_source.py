"""Prepare a split-screen recording for a motion-graphics recut.

Usage: python prep_source.py <video> <work_dir> [--face-top 0.575] [--no-transcribe] [--no-retime] [--wait-draft]
       python prep_source.py --wait half|4k|all <work_dir>

Writes into <work_dir>/assets:
  face_half.mp4  face cam (bottom region of the source), 1280 wide, 30fps, no audio
  face_half_4k.mp4  the same frames at the source's full size, for a 4K final (section 10 swaps it in)
  face_full.mp4  face cam center-cropped to 1080x1920 for full-frame moments, 30fps, no audio
  voice.m4a      source audio
and <work_dir>/metadata.json, <work_dir>/transcript.json (word timestamps), <work_dir>/face_map.json (retime map).

Order and re-runs [Chase, 2026-11-30: "Yes, fix both"; on one short the review render waited 9 min for four face files
and needed two of them]: metadata, voice and words come first, then face_half (a kit build needs nothing more), then
face_half_4k (sky and blueprint read it), then face_full and face_wide. assets/prep.json records what each file was made
from (sha256 of the cut files, crops, sizes). A second run on the same files makes nothing again and says so, which is
what lets prep run on the cut page's draft while he listens:
  --wait-draft   wait for the page's draft render of the machine's cut, then prepare it (normal priority: he said
                 2026-11-20 that nothing runs low unless he says he is recording). Run it in a background task the
                 moment the page opens. After his approval run the plain line again: it answers "same cut" in a
                 second, or "the cut changed" and makes the face files again.
  --wait STAGE   make nothing: return when that stage is ready for the files on disk now (half = face_half, 4k = also
                 face_half_4k, all = every file). Exit 2 = no prep is running, 3 = what is there was made from another cut.
One prep per work folder: a second run on the same files waits for the first, a run on new files stops the older one.
The camera is read from a private copy (<work_dir>/_prep/<pid>/), so his Approve in the cut page never waits for prep
to let go of cam_cut.mp4. A face or voice file new_project.py hard-linked into <work_dir>/v2/*/assets is linked again
after it is made again. Written and tested on Windows; the process-group stop for macOS and Linux has not been run.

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
"""
import argparse
import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
# Words Whisper reliably mishears in Chase's niche; fed as the initial prompt.
GLOSSARY = ("Claude, Claude Code, Claude Motion, Anthropic, Opus, Sonnet, Codex, HyperFrames, Remotion, "
            "Huashu Motion, GitHub, Kling, Seedance, MCP, GSAP, JavaScript, Kimi, Moonshot, ElevenLabs, OpenAI, "
            "Chase AI Plus.")


def run(cmd):
    print(" ".join(cmd), file=sys.stderr)
    subprocess.run(cmd, check=True)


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


# ------------------------------------------------------------------------------- one prep per folder, nothing made twice
STAGES = {"half": ("face_half.mp4",), "4k": ("face_half.mp4", "face_half_4k.mp4")}   # "all" = every file of the run ("plan")
READY = {"face_half.mp4": "a kit build can start", "face_half_4k.mp4": "sky and blueprint can render"}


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


def alive(pid):
    if not pid:
        return False
    if os.name == "nt":
        return str(pid) in subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def stop_tree(pid):
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
    else:                                                             # main() made the prep its own process group
        try:
            os.killpg(pid, 15)
        except OSError:
            try:
                os.kill(pid, 15)
            except OSError:
                pass
    for _ in range(50):
        if not alive(pid):
            return
        time.sleep(0.2)


def load_state(work):
    try:
        with open(os.path.join(work, "assets", "prep.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_state(work, st):
    path = os.path.join(work, "assets", "prep.json")
    with open(path + ".part", "w", encoding="utf-8") as f:
        json.dump(st, f, indent=1)
    for k in range(50):                                               # a --wait may be reading it this instant (Windows)
        try:
            os.replace(path + ".part", path)
            return
        except PermissionError:
            time.sleep(0.1)
    os.replace(path + ".part", path)


def made(work, st, names):
    """True when every named file is on disk at the size prep.json recorded for it."""
    for n in names:
        rec, path = st.get("outputs", {}).get(n), os.path.join(work, "assets", n)
        if not rec or not os.path.isfile(path) or os.path.getsize(path) != rec["bytes"]:
            return False
    return True


def unlink_in_projects(work, name):
    """The copies of assets/<name> that new_project.py hard-linked into <work>/v2/*/assets: removed (face_retime refuses to
    replace a file other names point at, and a replace would leave them on the old cut). Returns them for link_again."""
    src = os.path.join(work, "assets", name); gone = []
    if os.path.isfile(src) and os.stat(src).st_nlink > 1:
        for p in glob.glob(os.path.join(work, "v2", "*", "assets", name)):
            if os.path.samefile(p, src):
                os.remove(p); gone.append(p)
    return gone


def link_again(work, name, paths):
    src = os.path.join(work, "assets", name)
    for p in paths:
        if not os.path.exists(p) and os.path.isfile(src):
            try:
                os.link(src, p)
            except OSError:
                shutil.copy2(src, p)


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
            if R.get("keeps") == E.get("keeps") and os.path.isfile(video):
                return "approved" if R.get("reviewed") else "draft"
        except (OSError, ValueError):
            pass
        if time.time() - t0 > limit:
            print(f"prep: no finished cut render in {d} after {limit // 60} min; nothing prepared. Run prep_source.py after his approval.", file=sys.stderr)
            sys.exit(0)
        if not said:
            print(f"prep: waiting for the cut page's render in {d}", file=sys.stderr, flush=True); said = True
        time.sleep(2)


def wait_stage(stage, work):
    """--wait: nothing is made here. 0 = the stage's files are on disk and were made from the cut files as they are now."""
    work = os.path.abspath(work); said = False; checked = None
    while True:
        st = load_state(work); busy = alive(st.get("pid"))
        names = STAGES.get(stage) or tuple(st.get("plan") or ())
        if names and made(work, st, names) and st.get("inputs"):
            key = json.dumps([st["inputs"], st.get("outputs")], sort_keys=True)
            if key != checked:                                        # hash the cut files once per state, not every 2 s
                current = all(os.path.isfile(p) and sha256_file(p) == h for p, h in st["inputs"].items()); checked = key
            if current:
                print(f"prep: {', '.join(names)} ready, made from the cut on disk" + (" (later files still being made)" if busy else ""), file=sys.stderr)
                return 0
            if not busy:
                print("prep: the face files on disk were made from another cut (his cut changed since the draft?). Run prep_source.py <video> <work_dir> again.", file=sys.stderr)
                return 3
        elif not busy:
            print(f"prep: nothing is preparing {work} and '{stage}' is not there. Run prep_source.py <video> <work_dir> in a background task first.", file=sys.stderr)
            return 2
        if not said:
            print(f"prep: waiting for '{stage}' in {work}", file=sys.stderr, flush=True); said = True
        time.sleep(2)


def main():
    if len(sys.argv) == 4 and sys.argv[1] == "--wait":
        if sys.argv[2] not in ("half", "4k", "all"):
            sys.exit("--wait takes half, 4k or all")
        sys.exit(wait_stage(sys.argv[2], sys.argv[3]))
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("work_dir")
    ap.add_argument("--face-top", type=float, default=0.575)
    ap.add_argument("--face-bottom", type=float, default=1.0,
                    help="where the face region ends, as a fraction of source height (default the bottom edge). For a "
                         "full-frame face take with no split, pick a head-and-shoulders window, e.g. --face-top 0.15 --face-bottom 0.63")
    ap.add_argument("--no-transcribe", action="store_true")
    ap.add_argument("--no-retime", action="store_true",
                    help="encode the face clips with a plain fps=30 filter (old path; can judder on 60 fps exports)")
    ap.add_argument("--camera", help="clean camera file cut on the same frames as <video> (default: cam_cut.mp4 beside a cut.mp4)")
    ap.add_argument("--no-camera", action="store_true", help="always crop the face from the split, even if cam_cut.mp4 exists")
    ap.add_argument("--wait-draft", action="store_true",
                    help="during his cut listen: wait for the cut page's draft render, then prepare it")
    a = ap.parse_args()
    cut_is = None
    if a.wait_draft:
        cut_is = wait_for_draft(a.video)
    if not a.camera and not a.no_camera and os.path.basename(a.video) == "cut.mp4":
        guess = os.path.join(os.path.dirname(a.video), "cam_cut.mp4")
        a.camera = guess if os.path.exists(guess) else None
    camera = bool(a.camera and not a.no_camera)
    if camera and a.no_retime:
        sys.exit("--no-retime is not supported with --camera")

    work, me = os.path.abspath(a.work_dir), os.getpid()
    if os.name != "nt":                                               # so a later prep can stop this one and its ffmpeg children
        try:
            os.setpgrp()
        except OSError:
            pass
    assets = os.path.join(a.work_dir, "assets")
    os.makedirs(assets, exist_ok=True)
    for d in glob.glob(os.path.join(work, "_prep", "*")):             # the private camera copy of a prep that is gone
        if not alive(int(os.path.basename(d)) if os.path.basename(d).isdigit() else 0):
            shutil.rmtree(d, ignore_errors=True)

    # ---- which cut is this, and is another prep at work in this folder
    st = load_state(work)
    other = st.get("pid") if st.get("pid") != me and alive(st.get("pid")) else None
    if not other:
        st["pid"] = me; save_state(work, st)                          # a --wait started now sees a prep at work
    face_src = a.camera if camera else a.video
    inputs = {os.path.abspath(p): sha256_file(p) for p in dict.fromkeys([a.video, face_src])}
    args = {"face_top": a.face_top, "face_bottom": a.face_bottom, "camera": camera, "no_retime": a.no_retime}
    same = st.get("inputs") == inputs and st.get("args") == args
    if other and same:
        print(f"prep: another prep of this same cut is running (pid {other}); waiting for it", file=sys.stderr, flush=True)
        while alive(other):
            time.sleep(1)
        st = load_state(work)
    elif other:
        stop_tree(other)
        print(f"prep: stopped the prep of an older cut (pid {other})", file=sys.stderr)
        st = load_state(work)
    relink = st.get("relink", {})                                     # links a stopped run removed and never put back
    if same and st.get("plan") and made(work, st, st["plan"] + ["voice.m4a"]) \
            and os.path.isfile(os.path.join(a.work_dir, "metadata.json")) \
            and (a.no_transcribe or os.path.isfile(os.path.join(a.work_dir, "transcript.json"))):
        for n, paths in relink.items():
            link_again(work, n, paths)
        st.update({"pid": None, "relink": {}}); save_state(work, st)
        print(f"prep: same cut as the one prepared at {st.get('made', '?')}"
              f"{' on the draft, while he listened' if st.get('cut') == 'draft' else ''}: nothing made again. "
              "Everything built on it stands.", file=sys.stderr)
        return
    if st.get("inputs") and not same:
        print("prep: THE CUT CHANGED since the last prep. Every face file is made again; words.json and every time read "
              "from the old cut are stale: run make_words.py again and re-time the beats.", file=sys.stderr, flush=True)
    if not same:
        st = {"outputs": {}}
    st.update({"pid": me, "inputs": inputs, "args": args, "relink": relink,
               "cut": cut_is or ("draft" if _is_draft(a.video) else "approved")})
    save_state(work, st)

    meta = probe(a.video)
    w, h = meta["width"], meta["height"]
    top = int(h * a.face_top) // 2 * 2
    face_h = (int(h * a.face_bottom) // 2 * 2) - top
    meta.update({"source": os.path.abspath(a.video), "face_top_px": top, "face_region": [w, face_h]})

    # Half-panel face cam: full width of the face region, 1280 wide.
    half_crop = f"{w}:{face_h}:0:{top}"
    # Full-frame face cam: 9:16 center crop of the face region, 1080x1920.
    full_w = int(face_h * 9 / 16) // 2 * 2
    full_crop = f"{full_w}:{face_h}:{(w - full_w) // 2}:{top}"
    if camera:
        cmeta = probe(a.camera)
        rect, score = locate_face_crop(a.video, a.camera, meta, cmeta, top)
        half_c, full_c, wide_c = camera_crops(rect, w / face_h, cmeta["width"], cmeta["height"])
        print(f"camera: split face crop found at x {rect[0]:.0f} y {rect[1]:.0f} {rect[2]:.0f}x{rect[3]:.0f} camera px "
              f"(match {score:.2f}{'  <-- WEAK, check face_half.mp4 by eye' if score < 0.6 else ''}); "
              f"half {half_c}, full {full_c}", file=sys.stderr)
        meta.update({"camera": os.path.abspath(a.camera), "camera_size": [cmeta["width"], cmeta["height"]],
                     "split_crop_in_camera": [round(v) for v in rect], "camera_match": round(score, 3),
                     "camera_crops": {"half": half_c, "full": full_c, "wide": wide_c}})
        # unique-frame detection on the face area only: over the whole room the face's motion is diluted and real camera
        # frames read as duplicates (the clip then holds frames and drifts off the cut by a tick here and there)
        proxy = half_c
        jobs = [("face_half.mp4", half_c, "1280x-2"), ("face_half_4k.mp4", half_c, f"{half_c.split(':')[0]}x-2"),
                ("face_full.mp4", full_c, "1080x1920"), ("face_wide.mp4", wide_c, "1920x1080")]
    else:
        proxy = half_crop                                             # the bounding box of both crops, as one call for all gave it
        jobs = [("face_half.mp4", half_crop, "1280x-2"), ("face_half_4k.mp4", half_crop, f"{w}x-2"),
                ("face_full.mp4", full_crop, "1080x1920")]
    meta["face_retime"] = None if a.no_retime else "face_map.json"
    st["plan"] = [n for n, _, _ in jobs]

    # ---- the small files first: a build can start as soon as face_half is there
    with open(os.path.join(a.work_dir, "metadata.json"), "w") as f:
        json.dump(meta, f, indent=1)
    voice = os.path.join(assets, "voice.m4a")
    if not (same and made(work, st, ["voice.m4a"])):
        relink.setdefault("voice.m4a", []).extend(unlink_in_projects(work, "voice.m4a")); save_state(work, st)
        run(["ffmpeg", "-v", "error", "-y", "-i", a.video, "-vn", "-c:a", "aac", "-b:a", "192k", voice])
        st["outputs"]["voice.m4a"] = {"bytes": os.path.getsize(voice)}
    link_again(work, "voice.m4a", relink.pop("voice.m4a", [])); save_state(work, st)

    if not a.no_transcribe:
        wav = os.path.join(a.work_dir, "audio16k.wav")
        run(["ffmpeg", "-v", "error", "-y", "-i", a.video, "-vn", "-ac", "1", "-ar", "16000", wav])
        run([sys.executable, os.path.join(HERE, "transcribe.py"), wav,
             os.path.join(a.work_dir, "transcript.json"), "large-v3", GLOSSARY])
        matte = sys.executable
        if subprocess.run([matte, os.path.join(HERE, "align_words.py"), wav,
                           os.path.join(a.work_dir, "transcript.json")]).returncode:
            print("!!! alignment failed; keeping Whisper's word times", file=sys.stderr)

    # ---- the face files, one at a time in the order they are needed; a file already made from this cut is kept
    def fresh(job):
        n, crop, scale = job
        return made(work, st, [n]) and st["outputs"][n].get("crop") == crop and st["outputs"][n].get("scale") == scale

    def done(job):
        n, crop, scale = job
        st["outputs"][n] = {"crop": crop, "scale": scale, "bytes": os.path.getsize(os.path.join(assets, n))}
        if n == "face_half.mp4":
            st["made"] = time.strftime("%H:%M")
        link_again(work, n, relink.pop(n, [])); save_state(work, st)
        if n in READY:
            print(f"prep: {n} ready: {READY[n]}", file=sys.stderr, flush=True)

    todo = [j for j in jobs if not fresh(j)]
    for j in jobs:
        if j not in todo:
            link_again(work, j[0], relink.pop(j[0], []))
    priv_dir = os.path.join(work, "_prep", str(me))
    try:
        if todo and a.no_retime:
            enc = lambda vf, crf, out: run(["ffmpeg", "-v", "error", "-y", "-i", a.video, "-an", "-vf", vf, "-c:v", "libx264", "-crf", crf,
                                            "-g", "15", "-preset", "medium", "-pix_fmt", "yuv420p", out])
            for j, (vf, crf) in zip(jobs, ((f"crop={half_crop},scale=1280:-2,fps=30", "16"), (f"crop={half_crop},fps=30", "14"),
                                           (f"crop={full_crop},scale=1080:1920,fps=30", "16"))):
                if j in todo:
                    relink.setdefault(j[0], []).extend(unlink_in_projects(work, j[0])); save_state(work, st)
                    enc(vf, crf, os.path.join(assets, j[0])); done(j)
        elif todo:
            # the camera through a private copy: his Approve replaces cam_cut.mp4, and Windows makes that wait for any reader
            os.makedirs(priv_dir, exist_ok=True)
            src = os.path.join(priv_dir, os.path.basename(face_src))
            if sha256_file(face_src, copy_to=src) != inputs[os.path.abspath(face_src)]:
                sys.exit(f"prep: {face_src} was replaced while prep was reading it. Run prep_source.py again.")
            fmap = os.path.join(a.work_dir, "face_map.json")
            base = [sys.executable, os.path.join(HERE, "face_retime.py"), src, "--map", fmap, "--proxy-crop", proxy]
            group = lambda j: ["--crop", j[1], "--scale", j[2], "--out", os.path.join(assets, j[0])]
            for j in todo:
                relink.setdefault(j[0], []).extend(unlink_in_projects(work, j[0]))
            save_state(work, st)
            if os.environ.get("FACE_RETIME_SHARED_DECODE") == "1":    # one decode for every file: they all land together
                run(base + (["--reuse"] if same else []) + [x for j in todo for x in group(j)])
                for j in todo:
                    done(j)
            else:
                for k, j in enumerate(todo):                          # the first call of a new cut solves the frame map, the rest reuse it
                    run(base + (["--reuse"] if same or k else []) + group(j)); done(j)
            if os.path.isfile(fmap):                                  # the map names the cut's own file, not the private copy
                with open(fmap) as f:
                    d = json.load(f)
                if d.get("src") != os.path.abspath(face_src):
                    d["src"] = os.path.abspath(face_src)
                    with open(fmap + ".part", "w") as f:
                        json.dump(d, f)
                    os.replace(fmap + ".part", fmap)
    finally:
        shutil.rmtree(priv_dir, ignore_errors=True)
        try:
            os.rmdir(os.path.join(work, "_prep"))
        except OSError:
            pass
    st.update({"pid": None, "relink": relink}); save_state(work, st)
    print("prep: all face files ready", file=sys.stderr)


def _is_draft(video):
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(video)), "rendered.json"), encoding="utf-8") as f:
            return not json.load(f).get("reviewed")
    except (OSError, ValueError):
        return False


if __name__ == "__main__":
    main()
