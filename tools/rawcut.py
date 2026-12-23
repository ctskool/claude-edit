"""Raw OBS takes -> one tight, verified split-screen cut that claude-edit can take as its source.

Usage (all files land in <raw_dir>, e.g. work/<id>/raw):
  python rawcut.py session    <raw_dir> <take1.mkv> <take2.mkv> ...   # stitch takes into one session timeline + audio
  python rawcut.py prepare    <raw_dir> <take> ...                    # fresh session, clap check, proxies + transcript
  python rawcut.py transcribe <raw_dir> [--model large-v3]            # words.json, words.txt, script + hints to choose takes
  python rawcut.py move       <raw_dir> --from A --to B --before T    # a block filmed out of place: session seconds A-B go to T
  (write <raw_dir>/drops.json yourself: {"words": [[i, j], ...], "secs": [[a, b], ...]})
  python rawcut.py cut        <raw_dir> [--gap 0.12] [--pad-out 0.10] [--pad-in 0.08] [--min-cut 0.3] [--verify]
  python rawcut.py verify     <raw_dir>                              # re-transcribes the edited audio and diffs it
  python rawcut.py render     <raw_dir> [--draft] [--low]            # cut.mp4 at source res/fps (NVENC), edit audio; in cached pieces (_pieces)
  python rawcut.py times      <raw_dir>                              # every join on the cut timeline, BIG = visible jump

Then: python prep_source.py <raw_dir>/cut.mp4 work/<id> --face-top 0.52   (raw OBS split: seam at 51.9%)

His ear on the cut (tools/cut_review): after `cut`, `python tools/cut_review/server.py <raw_dir>` opens a page where he
listens and moves joins. Approve there rewrites edl.json ("reviewed": true) and runs `render`. A later `cut` writes a
fresh edl.json without his changes; `render` then refuses until `python tools/cut_review/core.py <raw_dir>` (or the
page) has carried them onto it, or --ignore-review is passed.

Camera files (OBS Source Record filter on the camera, named CAMERA-<YYYY-MM-DD hh-mm-ss>.mkv next to the take): `session`
pairs each take with the CAMERA file started within 5 s of it and measures the frame offset (one fixed lag per take; Source
Record starts a few frames late). It matches the mic audio both files carry (Source Record "Different Audio" = Mic/Aux, on
since 2026-11-10), so the camera can be hidden in the take; a CAMERA file without audio falls back to matching face-cam
motion in the take's bottom half, which needs his face visible there. The CAMERA file must record at the take's frame
rate (Source Record Framerate = canvas rate, never a divisor). `render` then
also writes <raw_dir>/cam_cut.mp4 - the clean 4K camera cut on exactly the same frames as cut.mp4. prep_source.py picks
cam_cut.mp4 up automatically for the face crops. --no-camera skips all of it.

drops.json: inclusive word-index ranges (from words.txt) and session-second ranges to remove - failed takes, false
starts, repeats, asides, fillers. Keep the LAST complete take of each line unless an earlier one is clearly better.
The cut step removes on its own: pauses longer than --gap between kept words, breaths, head and tail, and it always
cuts at a take-file boundary. Word edges come from audio energy and a guard stops any cut eating into a kept word.
That guard trusts the transcript's word times, so `cut` also prints RUN-ON for any join that slices through sound no
word accounts for (a number read aloud is timed far too short) and NUMBER for kept number tokens under 0.12 s. Each
RUN-ON is also in cuts.json, `times` marks it and `verify` counts it as an issue. Listen to every one before `render`.

Session timeline: take files back to back, each file's length = its VIDEO length (frames / fps); the audio of each
file is shifted by its stream start offset and padded/trimmed to that length, so frame n and audio sample n/fps*48000
always line up. A keep never spans two files.

Cut + verify logic ported (Windows, faster-whisper, NVENC) from the Creator Skill Pack's cut stage
(explainer-panel-reel scripts 02-05).
"""
import argparse
from bisect import bisect_left
import difflib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import wave
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from pathlib import Path

if __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import cut_binding
from paths import runtime_python
from first_speech import CACHE as VERIFY_CACHE, CHECK, SOURCE, SpeechPass, recognize
from edit_files import exclusive, write_json, write_text

HERE = os.path.dirname(os.path.abspath(__file__))
MATTE_PY = runtime_python(os.path.dirname(HERE), "matte")
SR = 48000
FILL = {"um", "uh", "erm", "er", "ah", "hmm", "mm", "uhm", "umm"}
# Bias Whisper toward verbatim output (fillers, repeats) so failed takes stay visible.
VERBATIM = "Um, uh, so, like, I mean, okay, let me, let me redo that. Uh, okay."


def load(d, name, default=None):
    p = os.path.join(d, name)
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else default


def save(d, name, obj):
    write_json(os.path.join(d, name), obj)


def norm(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


def ffprobe(path, *args):
    return json.loads(subprocess.run(["ffprobe", "-v", "error", "-of", "json", *args, path],
                                     check=True, capture_output=True, text=True).stdout)


# Session probing and queue overlap are on by default. Set the corresponding flag to 0 for the original route.
# RAWCUT_DIRECT_FRAMES=0 bypasses the direct GPU handoff on qualifying V3 sources.
# RAWCUT_FAST_SESSION=1: `session` asks ffprobe once per file (streams with packets counted + the format's start and
#   duration) instead of up to five times, probes every take and CAMERA file and pulls each take's audio at the same time,
#   then runs the same steps on those answers. session.json, a48.wav and a16.wav come out the same.
# RAWCUT_OVERLAP_RENDER=1: `render` queues the cam_cut.mp4 pieces right behind the cut.mp4 pieces in one pool of the same
#   size (4, or 2 with --low: never more encodes at once than before), so the camera pieces start while cut.mp4 is still
#   finishing, being joined and counted. Same pieces, same joins, same files.
FAST_SESSION = os.environ.get("RAWCUT_FAST_SESSION", "1" if sys.platform == "win32" else "0") != "0"
OVERLAP_RENDER = os.environ.get("RAWCUT_OVERLAP_RENDER", "1" if sys.platform == "win32" else "0") != "0"
# RAWCUT_FAST_JOIN: `render` of a V3 cut encodes the cut's sound beside the pieces instead of while joining, checks the kept
#   pieces beside the new encodes, joins both files at once in one pass over the disk, and counts and hashes each joined
#   file at the same time. Same pieces, same packets, same checks. =0 is the old path. A join that cannot be done in one
#   pass is done the old way by itself.
FAST_JOIN = os.environ.get("RAWCUT_FAST_JOIN", "1" if sys.platform == "win32" else "0") != "0"
# Encodes at once when he is not listening. 4 before 2026-12-23.
RENDER_JOBS = max(1, int(os.environ.get("RAWCUT_RENDER_JOBS") or 4))
AUDIO_ARGS = ["-c:a", "aac", "-b:a", "320k"]
_PROBED = {}


def probe_once(path):
    """RAWCUT_FAST_SESSION: everything session() and audio_track() read about a file, from one ffprobe, kept for the run."""
    key = os.path.abspath(path)
    if key not in _PROBED:
        _PROBED[key] = ffprobe(path, "-count_packets", "-show_entries",
                               "stream=index,codec_type,codec_name,pix_fmt,field_order,width,height,r_frame_rate,nb_read_packets,start_time"
                               ":format=start_time,duration")
    return _PROBED[key]


def first_stream(path, kind):
    """[the first `kind` stream] or [], as `-select_streams v:0` / `a:0` gives it."""
    return [s for s in probe_once(path)["streams"] if s.get("codec_type") == kind][:1]


def _decode48(f):
    return subprocess.run(["ffmpeg", "-v", "error", "-i", f, "-vn", "-ac", "2", "-ar", str(SR), "-f", "s16le", "-"],
                          check=True, capture_output=True).stdout


def find_main_audio(take):
    """OBS's main-output file of the same take (DELETE-ME-<timestamp>...), when the take itself is a Source Record
    file. 2026-12-03: Source Record files (SCREEN-*, CAMERA-*) carried a crackle in the voice that the main output of
    the same take did not have, on three takes in a row, so the voice always comes from the main output when it is
    there."""
    import datetime as dt
    stamp = lambda s: dt.datetime.strptime(re.search(r"\d{4}-\d\d-\d\d \d\d-\d\d-\d\d", s).group(0), "%Y-%m-%d %H-%M-%S")
    name = os.path.basename(take)
    if name.upper().startswith("DELETE-ME"):
        return None
    try:
        t = stamp(name)
    except AttributeError:
        return None
    best = None
    for f in os.listdir(os.path.dirname(take)):
        if f.upper().startswith("DELETE-ME") and f.lower().endswith((".mkv", ".mp4", ".mov")):
            try:
                d = abs((stamp(f) - t).total_seconds())
            except AttributeError:
                continue
            if d <= 5 and (best is None or d < best[0]):
                best = (d, os.path.join(os.path.dirname(take), f))
    return best[1] if best else None


def stereo_mean(x, dtype=np.float32):
    # Each source sample is signed 16-bit PCM. Both its sum and half-sum
    # with the other channel are exact in a float32.
    summed = np.add(x[:, 0], x[:, 1], dtype=dtype)
    summed *= 0.5
    return summed


def mix_track(A, B, L):
    """Same original mix. Apply the 20 ms crossfade only around source switches."""
    lo, hi = max(0, -L), min(len(A), len(B) - L)
    ref = stereo_mean(A[lo:hi])
    sm = stereo_mean(B[lo + L:hi + L])
    g = float((ref * sm).sum() / ((sm * sm).sum() + 1e-9))
    sm *= g
    n = (hi - lo) // SR

    def rms(y):
        return np.sqrt((y[:n * SR].reshape(n, SR) ** 2).mean(1)) + 1.0

    keep = rms(sm) > 2.0 * rms(ref)
    del ref, sm
    out = A.copy()
    stops = np.flatnonzero(np.diff(np.r_[False, keep, False])) * SR
    # A rectangular filter over each retained second is flat except for 960-sample edges.
    # Compute these edges by the same convolution to retain its exact rounding.
    if len(stops):
        kernel = np.ones(960) / 960
        up = np.convolve(np.r_[np.zeros(960), np.ones(960)], kernel, 'same')[480:1440, None]
        down = np.convolve(np.r_[np.ones(960), np.zeros(960)], kernel, 'same')[480:1440, None]

    def main_only(start, end):
        block = SR * 12
        for a in range(start, end, block):
            z = min(a + block, end)
            seg = B[lo + L + a:lo + L + z].astype(np.float32)
            seg *= g
            np.rint(seg, out=seg)
            np.clip(seg, -32768, 32767, out=seg)
            out[lo + a:lo + z] = seg

    at = 0
    for j, stop in enumerate(stops):
        a, z = max(0, stop - 480), min(hi - lo, stop + 480)
        if j % 2 == 0:
            main_only(at, a)
        weight = (up if j % 2 == 0 else down)[480 + a - stop:480 + z - stop]
        scaled = B[lo + L + a:lo + L + z].astype(np.float32)
        scaled *= g
        mix = (scaled * (1 - weight) + A[lo + a:lo + z] * weight).astype(np.float32)
        out[lo + a:lo + z] = np.clip(np.rint(mix), -32768, 32767)
        at = z
    main_only(at, hi - lo)
    # The original seconds diagnostic truncates the summed smoothing window.
    # A ramp clipped by either endpoint loses a fraction of a second.
    partial = n and (keep[0] or (keep[-1] and hi - lo - n * SR < 480))
    kept = int(np.count_nonzero(keep)) - int(bool(partial))
    return out.astype("<i2", copy=False).tobytes(), g, kept


def take_audio(f):
    """The take's whole audio as 48 kHz stereo s16 (session's decode). When the take has a DELETE-ME main-output file
    beside it, the voice is taken from that file, lined up to this take's own audio to the sample and level-matched,
    so every time in the session stays the same. Seconds where the main output is much louder than the take (desktop
    sound mixed into it) keep the take's own audio. RAWCUT_OWN_AUDIO=1 turns this off."""
    own = _decode48(f)
    main = None if os.environ.get("RAWCUT_OWN_AUDIO") else find_main_audio(f)
    if not main:
        return own
    try:
        from scipy.signal import correlate
        A = np.frombuffer(own, np.int16).reshape(-1, 2); B = np.frombuffer(_decode48(main), np.int16).reshape(-1, 2)
        lags = []
        for k in range(1, 8):                                         # seven 20 s windows across the take
            s0 = int(len(A) * k / 8); a = stereo_mean(A[s0:s0 + 20 * SR], np.float64); b0 = max(0, s0 - SR)
            b = stereo_mean(B[b0:b0 + len(a) + 2 * SR], np.float64)
            if len(a) < 5 * SR or len(b) <= len(a) or np.abs(a).mean() < 30:
                continue
            c = correlate(b, a, mode="valid", method="fft"); i = int(c.argmax())
            q = c[i] / (np.sqrt((a ** 2).sum() * (b[i:i + len(a)] ** 2).sum()) + 1e-9)
            if q > 0.9:
                lags.append(b0 + i - s0)
        if len(lags) < 3 or max(lags) - min(lags) > 48:
            raise ValueError(f"no steady match (lags {lags})")
        L = int(np.median(lags))
        pcm, g, kept = mix_track(A, B, L)
        print(f"         voice from {os.path.basename(main)} (main output; {L:+d} samples, {20 * np.log10(g):+.1f} dB, "
              f"{kept} s kept from the take because of desktop sound)")
        return pcm
    except Exception as ex:
        print(f"         WARNING: could not take the voice from {os.path.basename(main)} ({ex}); using the take's own audio. "
              "Source Record audio has crackled before: listen before cutting.")
        return own


def read_wav(path):
    w = wave.open(path)
    a = np.frombuffer(w.readframes(w.getnframes()), np.int16).reshape(-1, w.getnchannels()).astype(np.float32) / 32768
    return a, w.getframerate()


def write_wav(path, a, sr):
    a = np.clip(a, -1, 1)
    a = a if a.ndim == 2 else a[:, None]
    o = wave.open(path, "wb")
    o.setnchannels(a.shape[1]); o.setsampwidth(2); o.setframerate(sr)
    o.writeframes((a * 32767).astype(np.int16).tobytes()); o.close()


_FADE = np.linspace(0, 1, int(0.008 * SR))[:, None]


def fade_join(c):
    if len(c) > 2 * len(_FADE):
        c[:len(_FADE)] *= _FADE
        c[-len(_FADE):] *= _FADE[::-1]


def edit_audio(a, keeps, fps):
    """Concatenate the kept frame ranges of session audio with 8 ms fades at every join."""
    parts = []
    for s, e in keeps:
        c = a[int(round(s / fps * SR)): int(round(e / fps * SR))].copy()
        fade_join(c)
        parts.append(c)
    return np.concatenate(parts)


def chunks(audio, max_s=25.0, min_sil=0.35):
    """Split 16 kHz audio at pauses into pieces of at most max_s seconds: [(start_sample, end_sample)].
    Whisper over a whole take merges restarts ("and it's neck, and it is neck and neck") into one sentence with wrong
    times; short independent windows come back verbatim, which is what choosing takes needs."""
    h = 160; m = len(audio) // h
    r = 20 * np.log10(np.sqrt((audio[: m * h].reshape(m, h) ** 2).mean(1)) + 1e-9)
    # quiet = near the noise floor OR 32 dB under loud speech (a noise gate can make the floor digital silence)
    quiet = r < max(np.percentile(r, 10) + 12, np.percentile(r, 90) - 32)
    sil, run = [], 0
    for i, q in enumerate(quiet):
        run = run + 1 if q else 0
        if run >= int(min_sil * 100) and (i + 1 == m or not quiet[i + 1]):
            # cut candidates: middle of a short pause; both ends of a long one (so a chunk starts where speech resumes)
            sil += [i - run // 2] if run < 200 else [i - run + 30, i - 30]
    cuts, start = [0], 0
    for c in sil + [m]:
        while (c - start) / 100 > max_s:                         # too long: cut at the last pause before the limit
            prev = [x for x in sil if start < x < c and (x - start) / 100 <= max_s]
            if prev:
                start = prev[-1]
            else:                                                 # no pause: the quietest 10 ms in the last 10 s of the window
                lo, hi = start + int((max_s - 10) * 100), start + int(max_s * 100)
                start = lo + int(np.argmin(r[lo:hi]))
            cuts.append(start)
    cuts.append(m)
    return [(cuts[k] * h, cuts[k + 1] * h) for k in range(len(cuts) - 1) if cuts[k + 1] > cuts[k]]


def whisper(audio, model_name, speech=None):
    """Keep raw window results separate from merging. The merge always sees the current order and offsets."""
    from asr import load_whisper
    from prep_source import GLOSSARY
    options = dict(language="en", word_timestamps=True, vad_filter=True,
                   condition_on_previous_text=False, initial_prompt=VERBATIM + " " + GLOSSARY)
    windows = chunks(audio)
    rows = speech.run(audio, windows, options) if speech is not None else None
    if rows is None:
        model = load_whisper(model_name)
        rows = [words for words, _ in recognize(model, audio, windows, options)]
    out = []
    for (a0, _), words in zip(windows, rows):
        off = a0 / 16000
        for word, start, end in words:
            t = word.strip()
            if out and (t.startswith("-") or (t[:2].startswith(".") and t[1:2].isdigit() and out[-1][0][-1:].isdigit())):
                out[-1][0] += t; out[-1][2] = round(end + off, 3)  # "open" "-source", "5" ".5" -> one word
            elif any(c.isalnum() for c in t):
                out.append([t, round(start + off, 3), round(end + off, 3)])
    return out


def find_camera(take):
    """CAMERA-<timestamp>.mkv/.mp4 in the take's folder whose timestamp is within 5 s of the take's name timestamp."""
    import datetime as dt
    stamp = lambda s: dt.datetime.strptime(re.search(r"\d{4}-\d\d-\d\d \d\d-\d\d-\d\d", s).group(0), "%Y-%m-%d %H-%M-%S")
    try:
        t = stamp(os.path.basename(take))
    except AttributeError:
        return None
    best = None
    for f in os.listdir(os.path.dirname(take)):
        if f.upper().startswith("CAMERA") and f.lower().endswith((".mkv", ".mp4", ".mov")):
            try:
                d = abs((stamp(f) - t).total_seconds())
            except AttributeError:
                continue
            if d <= 5 and (best is None or d < best[0]):
                best = (d, os.path.join(os.path.dirname(take), f))
    return best and best[1]


def motion(path, vf, secs=60):
    """Per-frame mean abs difference of a small grey proxy (motion energy), every frame (passthrough), first `secs`.
    The camera lag is fixed per take (no drift over 3.5 min measured on 2026-10-23), so a minute is enough."""
    W, H = 96, 82
    cmd = ["ffmpeg", "-v", "error", "-hwaccel", "cuda", "-t", str(secs), "-i", path, "-fps_mode", "passthrough", "-vf",
           f"{vf},scale={W}:{H},format=gray", "-f", "rawvideo", "-"]
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode:
        r = subprocess.run([c for c in cmd if c not in ("-hwaccel", "cuda")], capture_output=True, check=True)
    F = np.frombuffer(r.stdout, np.uint8).reshape(-1, H, W).astype(np.float32)
    m = np.abs(np.diff(F, axis=0)).mean((1, 2))
    return (m - m.mean()) / (m.std() + 1e-9)


def audio_track(path, secs=90, sr=8000):
    """Mono audio of the first `secs` (None if the file has no audio stream) and the time of its first sample on the
    file's video clock (OBS: audio starts ~21 ms before the first video frame)."""
    if FAST_SESSION:
        a = first_stream(path, "audio")
    else:
        a = ffprobe(path, "-select_streams", "a:0", "-show_entries", "stream=start_time")["streams"]
    if not a:
        return None, 0.0
    if FAST_SESSION:
        v = first_stream(path, "video")[0]
    else:
        v = ffprobe(path, "-select_streams", "v:0", "-show_entries", "stream=start_time")["streams"][0]
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-t", str(secs), "-vn", "-ac", "1", "-ar", str(sr),
                          "-f", "s16le", "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768, float(a[0].get("start_time", 0)) - float(v.get("start_time", 0))


def sync_audio(take, cam, fps, max_lag=180, sr=8000):
    """Frame lag (take frame = camera frame + lag) from the mic audio both files carry: (lag, match, sub-frame residual)
    or None when either file is silent. Since 2026-11-10 the Source Record filter records Mic/Aux into the CAMERA file, so
    this works with the camera hidden in the take (screen-only take); older CAMERA files hold digital silence (-91 dB)."""
    xt, ot = audio_track(take, sr=sr); xc, oc = audio_track(cam, sr=sr)
    level = lambda x: 20 * np.log10(np.sqrt((x ** 2).mean()) + 1e-9)
    if xt is None or xc is None or min(len(xt), len(xc)) < 2 * sr or level(xt) < -60 or level(xc) < -60:
        return None
    N = 1 << (len(xt) + len(xc) - 1).bit_length()
    cc = np.fft.irfft(np.fft.rfft(xt, N) * np.conj(np.fft.rfft(xc, N)), N)   # cc[k] = sum xt[i + k] * xc[i]
    K = int(max_lag / fps * sr)
    lags = np.r_[np.arange(0, K + 1), np.arange(-K, 0)]; vals = np.r_[cc[:K + 1], cc[N - K:]]
    k = int(lags[np.argmax(vals)])
    a, b = xt[max(0, k):], xc[max(0, -k):]; n = min(len(a), len(b))
    match = float(np.dot(a[:n], b[:n]) / (np.linalg.norm(a[:n]) * np.linalg.norm(b[:n]) + 1e-12))
    secs = k / sr + ot - oc                       # take time - camera time of the same sound, on each file's video clock
    return int(round(secs * fps)), match, secs * fps - round(secs * fps)


def sync_camera(take, cam, max_lag=180):
    """Frame lag so that take frame = camera frame + lag, from face motion (take's bottom half vs camera centre).
    Needs his face visible in the take's bottom half; a screen-only take gives a meaningless low match."""
    mm = motion(take, "crop=iw:ih*0.46:0:ih*0.54")
    cm = motion(cam, "crop=iw*0.5:ih:iw*0.25:0")
    best = (-9, 0)
    for lag in range(-max_lag, max_lag + 1):
        x, y = mm[max(0, lag):], cm[max(0, -lag):]; n = min(len(x), len(y))
        if n > 60:
            best = max(best, (float((x[:n] * y[:n]).mean()), lag))
    return best[1], best[0]


def keep_history(directory, names, *, retire=False):
    """Preserve edits before a change of timeline. No symlinks and no recursive moves."""
    d = Path(directory)
    paths = [d / name for name in names if (d / name).is_file()]
    if not paths:
        return
    history = d / "_history"
    if history.resolve() != history.absolute() or any(p.resolve() != p.absolute() for p in paths):
        raise ValueError("refusing redirected session history")
    history.mkdir(exist_ok=True)
    target = Path(tempfile.mkdtemp(prefix="timeline-", dir=history))
    for path in paths:
        if retire:
            os.replace(path, target / path.name)
        else:
            shutil.copy2(path, target / path.name)
    print(f"previous timeline saved in {target}")


def compatible_session(previous, record):
    """Compare an unchanged early V3 take in its original schema, without moving the user's decisions."""
    if not previous:
        return record
    old = previous.get("media_stamps")
    if not isinstance(old, dict) or not old or not all(isinstance(s, list) and len(s) == 2 for s in old.values()):
        return record
    compatible = dict(record, media_stamps={p: rev[:2] for p, rev in record["media_stamps"].items()})
    if "audio_hashes" not in previous:
        compatible.pop("audio_hashes")
    if cut_binding.layout_id(previous) != cut_binding.layout_id(compatible):
        return record
    # Old sessions have no format hint. Preserve the exact input digest for an
    # unchanged recording. A real sync or camera update still invalidates the cut.
    def legacy_row(row):
        row = {k: v for k, v in row.items() if k != "video_format"}
        if row.get("camera"):
            row["camera"] = legacy_row(row["camera"])
        return row
    if dict(compatible, files=[legacy_row(r) for r in record["files"]]) == previous:
        return previous
    return compatible


def guide_mono(audio):
    # Keep exactly the 16 kHz sample positions used for verification.
    frame = audio[:: SR // 16000]
    if frame.dtype == np.float32 and frame.ndim == 2 and frame.shape[1] == 2:
        mono = stereo_mean(frame)
        # np.mean starts its sum at +0. A fade can leave two negative
        # zeros. Keep the original bits, including in speech cache keys.
        mono += np.float32(0.0)
        return mono
    return frame.mean(1)


def require_new_session(directory):
    existing = ("session.json", "words.json", "words.txt", "drops.json", "edl.json", "edl.auto.json",
                "cut_review.json", "rendered.json", "a48.wav", "a16.wav")
    if any((Path(directory) / name).exists() for name in existing):
        raise ValueError("existing session. Continue from its current stage or use the separate session command.")


def install_session(directory, record, audio, *, captured=None, fresh=False):
    d = Path(directory)
    m16 = guide_mono(audio)
    with tempfile.TemporaryDirectory(prefix=".session-", dir=d) as temp:
        write_wav(os.path.join(temp, "a48.wav"), audio, SR)
        write_wav(os.path.join(temp, "a16.wav"), m16, 16000)
        bound = cut_binding.v3(d)
        if bound:
            record = dict(record, audio_hashes=cut_binding.audio_hashes(temp))
        with exclusive(d / ".cut-review.lock"):
            if fresh:
                # A second command may have created a session while media were being read.
                require_new_session(d)
            previous = load(d, "session.json")
            if bound:
                record["media_stamps"] = cut_binding.source_stamps(record)
                if captured is not None and (any(captured.get(p) != rev for p, rev in record["media_stamps"].items())
                                             or any(cut_binding.media_revision(p) != rev for p, rev in captured.items()
                                                    if p not in record["media_stamps"])):
                    raise ValueError("recording changed during session preparation. Retry with the finished take.")
                same_audio = (bool(previous) and all((d / name).is_file() for name in record["audio_hashes"])
                              and record["audio_hashes"] == cut_binding.audio_hashes(d))
                if same_audio:
                    record = compatible_session(previous, record)
                same = previous and cut_binding.layout_id(previous) == cut_binding.layout_id(record)
                if not same:
                    # Remove old indices before installing any new recording. A retry cannot
                    # bind another take's script, seconds, review or approval to this one.
                    keep_history(d, ("words.json", "words.txt", "words.whisper.json", "drops.json",
                                     "cut_review.json", "edl.json", "cuts.json", "cut_words.json",
                                     "edl.auto.json", "cut_words.auto.json", "cuts.auto.json",
                                     "verify_words.json", VERIFY_CACHE, "edit.txt", "rendered.json", "session.json"),
                                 retire=True)
                elif same_audio:
                    # A refresh of the same recording preserves manual word timing and approvals.
                    if record != previous:
                        save(d, "session.json", record)
                    return
            for name in ("a48.wav", "a16.wav"):
                os.replace(os.path.join(temp, name), d / name)
            save(d, "session.json", record)


def video_format(stream):
    return [stream.get(k) for k in ("codec_name", "pix_fmt", "field_order")]


def session(a, *, fresh=False):
    os.makedirs(a.dir, exist_ok=True)
    files, audio, frames0, fps0, size0 = [], [], 0, None, None
    pulled = {}
    paths = [os.path.abspath(f) for f in a.files]
    cams = {} if a.no_camera else {p: find_camera(p) for p in paths}
    captured = None
    if cut_binding.v3(a.dir):
        inputs = set(paths) | set(cams.values())
        if FAST_SESSION:
            inputs.update(map(find_main_audio, paths))
        captured = {p: cut_binding.media_revision(p) for p in inputs if p}
    if FAST_SESSION:                                                  # every probe and every take's audio at once
        with ThreadPoolExecutor(4) as ex:
            got = ex.map(lambda p: (p, ffprobe(p, "-count_packets", "-show_entries",
                                               "stream=index,codec_type,codec_name,pix_fmt,field_order,width,height,r_frame_rate,nb_read_packets,start_time"
                                               ":format=start_time,duration")), list(dict.fromkeys(paths + [c for c in cams.values() if c])))
            sound = {p: ex.submit(take_audio, p) for p in dict.fromkeys(paths)}
            _PROBED.update(got)
            pulled = {p: fu.result() for p, fu in sound.items()}
    for f in a.files:
        f = os.path.abspath(f)
        if FAST_SESSION:
            v = first_stream(f, "video")[0]
            au = first_stream(f, "audio")[0]
            fmt0 = float(probe_once(f)["format"].get("start_time", 0))
        else:
            v = ffprobe(f, "-select_streams", "v:0", "-count_packets", "-show_entries",
                        "stream=codec_name,pix_fmt,field_order,width,height,r_frame_rate,nb_read_packets,start_time")["streams"][0]
            au = ffprobe(f, "-select_streams", "a:0", "-show_entries", "stream=start_time")["streams"][0]
            fmt0 = float(ffprobe(f, "-show_entries", "format=start_time")["format"].get("start_time", 0))
        num, den = map(int, v["r_frame_rate"].split("/")); fps = num / den; n = int(v["nb_read_packets"])
        if fps0 and (fps != fps0 or (v["width"], v["height"]) != size0):
            sys.exit(f"{f}: {v['width']}x{v['height']}@{fps} differs from the first take; record takes with the same settings")
        fps0, size0 = fps, (v["width"], v["height"])
        if FAST_SESSION:
            raw = pulled[f]
        else:
            raw = subprocess.run(["ffmpeg", "-v", "error", "-i", f, "-vn", "-ac", "2", "-ar", str(SR), "-f", "s16le", "-"],
                                 check=True, capture_output=True).stdout
        x = np.frombuffer(raw, np.int16).reshape(-1, 2).astype(np.float32) / 32768
        off = int(round((float(v.get("start_time", 0)) - float(au.get("start_time", 0))) * SR))   # audio starts earlier: drop
        x = x[off:] if off >= 0 else np.concatenate([np.zeros((-off, 2), np.float32), x])
        need = int(round(n / fps * SR))
        x = x[:need] if len(x) >= need else np.concatenate([x, np.zeros((need - len(x), 2), np.float32)])
        audio.append(x)
        # -ss counts from the container start (OBS: the audio, ~21 ms before the first video frame)
        files.append({"path": f, "frames": n, "start_frame": frames0, "start": round(frames0 / fps, 3), "dur": round(n / fps, 3),
                      "seek_off": round(float(v.get("start_time", 0)) - fmt0, 6)})
        if a.pic_delay:
            files[-1]["pic_delay"] = a.pic_delay
        print(f"take {len(files):2d}  {os.path.basename(f)}  {n / fps:7.2f}s  at {frames0 / fps:7.2f}s")
        if captured is not None:
            files[-1]["video_format"] = video_format(v)
        cam = cams.get(f)
        if cam:
            if FAST_SESSION:
                cv = first_stream(cam, "video")[0]
                cf0 = float(probe_once(cam)["format"].get("start_time", 0))
            else:
                cv = ffprobe(cam, "-select_streams", "v:0", "-count_packets", "-show_entries",
                             "stream=codec_name,pix_fmt,field_order,width,height,r_frame_rate,nb_read_packets,start_time")["streams"][0]
                cf0 = float(ffprobe(cam, "-show_entries", "format=start_time")["format"].get("start_time", 0))
            cn, cd = map(int, cv["r_frame_rate"].split("/"))
            # Source Record's frame-rate divisor keeps the 60/1 header but writes every 2nd frame: count the real rate
            cdur = probe_once(cam)["format"]["duration"] if FAST_SESSION else ffprobe(cam, "-show_entries", "format=duration")["format"]["duration"]
            real = int(cv["nb_read_packets"]) / max(1e-6, float(cdur))
            if cn / cd != fps or abs(real - fps) > 0.1 * fps:
                sys.exit(f"{cam}: {real:.1f} fps ({cn / cd:g} in the header) but the take is {fps:g} fps; "
                         "set the Source Record filter's Framerate to the canvas rate")
            au = sync_audio(f, cam, fps)
            if au and au[1] >= 0.5:
                lag, corr, how = au[0], au[1], "audio"
            else:
                lag, corr = sync_camera(f, cam); how = "motion"
            files[-1]["camera"] = {"path": cam, "lag": lag, "corr": round(corr, 3), "sync": how,
                                   "frames": int(cv["nb_read_packets"]), "size": [cv["width"], cv["height"]],
                                   "seek_off": round(float(cv.get("start_time", 0)) - cf0, 6)}
            if captured is not None:
                files[-1]["camera"]["video_format"] = video_format(cv)
            note = ""
            if corr < 0.5:
                note = ("  <-- WEAK: the CAMERA file has no mic audio and the take has no face to match; check by eye"
                        if how == "motion" else "  <-- WEAK, check by eye")
            elif how == "audio" and abs(au[2]) > 0.35:
                note = f"  (true offset {lag + au[2]:+.2f} frames: up to half a frame of lip sync either way)"
            print(f"         camera {os.path.basename(cam)} {cv['width']}x{cv['height']}: take frame = camera frame "
                  f"{lag:+d} ({how} match {corr:.2f}{note})")
        frames0 += n
    record = {"fps": fps0, "width": size0[0], "height": size0[1], "frames": frames0, "files": files}
    install_session(a.dir, record, np.concatenate(audio), captured=captured, fresh=fresh)
    print(f"session: {len(files)} takes, {frames0 / fps0:.1f}s at {fps0:g} fps, {size0[0]}x{size0[1]}")


def sync(a):
    with exclusive(Path(a.dir) / ".cut-review.lock"):
        return _sync(a)


def _sync(a):
    """Lip sync: the picture can run behind the voice (camera capture delay; 1116-yogurt measured ~85 ms on hard b/p
    sounds, 2026-11-16). Stored per take as pic_delay; render takes every frame that much later, the cut review page
    shows the same, and word times do not move. Re-render after changing it."""
    S = load(a.dir, "session.json")
    for k, f in enumerate(S["files"], 1):
        if not a.take or k in a.take:
            f["pic_delay"] = round(a.pic_delay, 4)
            print(f"take {k}: picture {a.pic_delay * 1000:+.0f} ms behind the voice  ({os.path.basename(f['path'])})")
    save(a.dir, "session.json", S)


def file_of(S, t):
    return next((k for k, f in enumerate(S["files"]) if f["start"] <= t < f["start"] + f["dur"]), len(S["files"]) - 1)


def prepare(a):
    """For new takes only. Keep manual sync checks, take selection and the listen separate."""
    require_new_session(a.dir)
    from cut_review.core import videos
    with SpeechPass(a.dir, a.model, align_python=MATTE_PY) as speech:
        session(a, fresh=True)
        record = load(a.dir, "session.json")
        for take in record["files"]:
            camera = take.get("camera", {})
            if camera.get("sync") == "motion" and camera.get("corr", 0) < 0.5:
                raise ValueError("weak camera match. Check microphone audio and inspect sync before continuing.")
        print("[first edit] checking claps. Inspect each strip before relying on the delay.", flush=True)
        with exclusive(Path(a.dir) / ".cut-review.lock"):
            if load(a.dir, "session.json") != record:
                raise ValueError("session changed before clap measurement. Inspect the current session.")
            subprocess.run([sys.executable, "-B", os.path.join(HERE, "clap_sync.py"), "measure", a.dir, "--apply"],
                           check=True)
        session_now = load(a.dir, "session.json")
        with ThreadPoolExecutor(max_workers=1) as pool:
            camera = pool.submit(videos, a.dir, session_now, lambda k: print(f"camera copy {k + 1} ready", flush=True))
            _transcribe(a, speech)
            camera.result()


def transcribe(a):
    with SpeechPass(a.dir, a.model, align_python=MATTE_PY) as speech:
        _transcribe(a, speech)


def _transcribe(a, speech):
    S = load(a.dir, "session.json")
    audio_stamp = cut_binding.stamp(Path(a.dir) / "a16.wav")
    if not S or (S.get("audio_hashes") and S["audio_hashes"]["a16.wav"] != cut_binding.sha(Path(a.dir) / "a16.wav")):
        raise ValueError("restore or rebuild the session before transcription")
    x, _ = read_wav(os.path.join(a.dir, "a16.wav"))
    words = whisper(x[:, 0], a.model, speech)
    with tempfile.TemporaryDirectory(prefix=".transcript-", dir=a.dir) as tmp:
        wav, path = os.path.join(a.dir, "a16.wav"), os.path.join(tmp, "words.json")
        save(tmp, "words.json", words)
        aligned = speech.align(wav, path)
        if aligned:
            try:
                candidate = load(tmp, "words.json")
                aligned = (load(tmp, "words.whisper.json") == words
                           and [w[0] for w in candidate] == [w[0] for w in words]
                           and all(len(w) == 3 and np.isfinite(w[1:]).all() for w in candidate))
            except (OSError, ValueError, TypeError, IndexError, KeyError):
                aligned = False
            if not aligned:
                print("[speech] incomplete alignment. Retrying with the original transcript.", file=sys.stderr)
        if not aligned:
            # A failed worker might have written only part of its temporary output.
            save(tmp, "words.json", words)
            (Path(tmp) / "words.whisper.json").unlink(missing_ok=True)
            aligned = subprocess.run([MATTE_PY, os.path.join(HERE, "align_words.py"), wav, path]).returncode == 0
        if aligned:
            words = load(tmp, "words.json")
        else:
            print("!!! alignment failed; keeping Whisper's word times", file=sys.stderr)
        with exclusive(Path(a.dir) / ".cut-review.lock"):
            if load(a.dir, "session.json") != S or audio_stamp != cut_binding.stamp(Path(a.dir) / "a16.wav"):
                raise ValueError("session changed during transcription. Retry on the current recording.")
            prior = load(a.dir, "words.json")
            if prior and prior != words and cut_binding.v3(a.dir):
                keep_history(a.dir, ("words.json", "words.txt", "words.whisper.json", "drops.json"))
            save(a.dir, "words.json", words)
            if (Path(tmp) / "words.whisper.json").is_file():
                os.replace(Path(tmp) / "words.whisper.json", Path(a.dir) / "words.whisper.json")
            write_words_txt(a.dir, S, words)
    print(f"{len(words)} words over {len(S['files'])} takes. Script ([word index, session time] per line):\n")
    start, cur = 0, -1
    for i, (t, s, e) in enumerate(words):
        k = file_of(S, s)
        if k != cur:
            cur = k; print(f"\n===== take {k + 1} ({os.path.basename(S['files'][k]['path'])})")
        last = i == len(words) - 1
        if last or t[-1] in ".?!" or words[i + 1][1] - e > 0.7 or file_of(S, words[i + 1][1]) != k:
            print(f"[{start:4d} {words[start][1]:7.2f}] " + " ".join(w[0] for w in words[start:i + 1]))
            start = i + 1
    print("\nHINTS (read the script yourself as well):")
    n = [norm(w[0]) for w in words]
    for i, x in enumerate(n):
        if x in FILL:
            print(f"  filler   word {i} at {words[i][1]:.2f}: {words[i][0]}")
        if i and x and x == n[i - 1]:
            print(f"  repeat   words {i - 1}-{i} at {words[i - 1][1]:.2f}: {words[i - 1][0]} {words[i][0]}")
    hit = set()
    for i in range(len(n) - 2):
        for j in range(i + 1, min(i + 40, len(n) - 2)):
            if n[i:i + 3] == n[j:j + 3]:
                if (i - 1, j - 1) not in hit:                       # one line per restart, not one per overlapping 3-gram
                    print(f"  restart? words {i}-{j - 1} at {words[i][1]:.2f}: \"{' '.join(w[0] for w in words[i:i + 3])}\" "
                          f"said again at word {j} ({words[j][1]:.2f})")
                hit.add((i, j))
                break


def runons(rms, words, keeps_s, floor=-40.0, min_run=0.15, dip=8):
    """Sound that a join slices through and no transcribed word accounts for.

    rms: dB per 10 ms of the session audio. words: every transcribed word [text, start, end, ...], kept or dropped.
    keeps_s: the kept ranges in session seconds. For each join it takes the unbroken run of sound that starts at the
    cut ("out": he is still talking when the cut lands) or ends at the resume ("in": the next word is already under
    way), and counts the part of it that no word's own times cover. Dropped words cover their own sound, so a retake
    cut mid-flow is not reported. What is left is speech the aligner never timed. The usual case is a number read
    aloud: "$6.72." came back 40 ms long while he said "six dollars and seventy-two cents" for two seconds, and the
    cut took the last second of it.
    Returns [{"join": k, "side": "out"|"in", "t": session second, "secs": uncovered seconds}]."""
    n = len(rms); loud = lambda i: 0 <= i < n and rms[i] > floor
    spans = sorted((w[1] - 0.03, w[2] + 0.03) for w in words)

    def uncovered(a, b):
        left, cur = 0.0, a
        for s, e in spans:
            if e <= cur:
                continue
            if s >= b:
                break
            left += max(0.0, s - cur); cur = max(cur, e)
            if cur >= b:
                return left
        return left + max(0.0, b - cur)

    out = []
    for k in range(len(keeps_s) - 1):
        p, q = keeps_s[k][1], keeps_s[k + 1][0]
        lo, hi = int(round(p * 100)), int(round(q * 100))
        if hi - lo < int(min_run * 100):
            continue
        for side, start, step, stop in (("out", lo, 1, hi), ("in", hi - 1, -1, lo - 1)):
            i = start
            while i != stop and abs(i - start) < 5 and not loud(i):     # sound must be running within 50 ms of the join
                i += step
            if i == stop or not loud(i):
                continue
            first = last = i; quiet = 0
            while i != stop and quiet < dip:                           # a run survives dips shorter than 80 ms
                if loud(i):
                    last, quiet = i, 0
                else:
                    quiet += 1
                i += step
            a, b = (min(first, last) / 100, (max(first, last) + 1) / 100)
            u = uncovered(a, b)
            if u >= min_run:
                out.append({"join": k, "side": side, "t": round(p if side == "out" else q, 3), "secs": round(u, 2)})
    return out


def write_words_txt(d, S, words):
    with open(os.path.join(d, "words.txt"), "w", encoding="utf-8") as f:
        if cut_binding.v3(d):
            f.write(f"transcript: {cut_binding.word_id(words, S)}  (for drops.json, after checking the word ranges)\n")
        cur = -1
        for i, (t, s, e) in enumerate(w[:3] for w in words):
            k = file_of(S, s)
            if k != cur:
                cur = k; f.write(f"----- take {k + 1}: {os.path.basename(S['files'][k]['path'])} (starts {S['files'][k]['start']:.2f}s)\n")
            gap = s - words[i - 1][2] if i else s
            f.write(f"{i:5d}  {s:8.2f} {e:8.2f}  {t}{f'    <- {gap:.1f}s pause' if gap > 0.6 else ''}\n")


def move(a):
    with exclusive(Path(a.dir) / ".cut-review.lock"):
        return _move(a)


def _move(a):
    """Move session seconds [--from, --to) so they start at --before: a block he filmed out of place (a sponsor read
    recorded at the end). The session becomes the same files in pieces, in the new order: session.json gets one entry per
    piece ("first" = the piece's first frame inside its file), a48/a16 and words.json are rearranged to match, and every
    later step (cut, the review page, render) works on the new order with no other change. Run it after `transcribe`
    and before writing drops.json: word indexes change. The originals are kept as *.pre-move.*"""
    S = load(a.dir, "session.json"); FPS = S["fps"]; words = load(a.dir, "words.json")
    if S.get("audio_hashes") and S["audio_hashes"] != cut_binding.audio_hashes(a.dir):
        raise ValueError("the session audio changed. Restore or rebuild it before moving a take.")
    A, B, T = (int(round(x * FPS)) for x in (a.frm, a.to, a.before))
    if not (0 <= A < B <= S["frames"]) or A < T < B or not 0 <= T <= S["frames"]:
        sys.exit("need 0 <= from < to <= session length, and --before outside the moved range")
    cuts = sorted({A, B, T}); pieces = []                             # (old start frame, frames, file entry)
    for f in S["files"]:
        s0, e0 = f["start_frame"], f["start_frame"] + f["frames"]
        edges = [s0] + [c for c in cuts if s0 < c < e0] + [e0]
        pieces += [(u, v - u, f) for u, v in zip(edges, edges[1:])]
    moved = [p for p in pieces if A <= p[0] < B]; rest = [p for p in pieces if not A <= p[0] < B]
    k = next((i for i, p in enumerate(rest) if p[0] >= T), len(rest))
    order = rest[:k] + moved + rest[k:]
    for n in ("session.json", "words.json", "a48.wav", "a16.wav"):
        bak = os.path.join(a.dir, n.replace(".", ".pre-move.", 1))
        if not os.path.exists(bak):
            tmp = bak + ".tmp"
            shutil.copyfile(os.path.join(a.dir, n), tmp)
            os.replace(tmp, bak)
    files, shift, acc = [], [], 0
    for old, n, f in order:
        g = dict(f); g.update(first=f.get("first", 0) + old - f["start_frame"], file_frames=f.get("file_frames", f["frames"]),
                              frames=n, start_frame=acc, start=round(acc / FPS, 3), dur=round(n / FPS, 3))
        files.append(g); shift.append((old, old + n, acc - old)); acc += n
    for name, sr in (("a48.wav", SR), ("a16.wav", 16000)):
        # A later move operates on the current timeline. The first backup stays untouched.
        w = wave.open(os.path.join(a.dir, name)); ch = w.getnchannels()
        x = np.frombuffer(w.readframes(w.getnframes()), np.int16).reshape(-1, ch); w.close()
        y = np.concatenate([x[int(round(old / FPS * sr)): int(round((old + n) / FPS * sr))] for old, n, _ in order])
        tmp = os.path.join(a.dir, name + ".moving")
        with wave.open(tmp, "wb") as o:
            o.setnchannels(ch); o.setsampwidth(2); o.setframerate(sr)
            o.writeframes(y.tobytes())
        os.replace(tmp, os.path.join(a.dir, name))
    out = []
    for w in words:
        m = (w[1] + w[2]) / 2 * FPS
        d = next((d for u, v, d in shift if u <= m < v), shift[-1][2]) / FPS
        out.append([w[0], round(w[1] + d, 3), round(w[2] + d, 3)] + list(w[3:]))
    out.sort(key=lambda w: w[1])
    S2 = dict(S, files=files)
    if cut_binding.v3(a.dir):
        S2["audio_hashes"] = cut_binding.audio_hashes(a.dir)
        review = load(a.dir, "cut_review.json")
        if review:
            mapped = cut_binding.moved_review(review, S, S2, shift)
            keep_history(a.dir, ("cut_review.json", "drops.json", "words.json", "session.json", "edl.json"))
            if mapped:
                save(a.dir, "cut_review.json", mapped)
    save(a.dir, "words.json", out)
    save(a.dir, "session.json", S2)
    write_words_txt(a.dir, S2, out)
    print(f"moved {a.frm:.2f}-{a.to:.2f}s ({(B - A) / FPS:.1f}s) to start at {next(f['start'] for f, p in zip(files, order) if p[0] == A):.2f}s; "
          f"{len(files)} pieces. Word indexes changed: read words.txt again before drops.json.")
    for i, f in enumerate(files):
        print(f"  piece {i + 1}: session {f['start']:8.2f}s, {f['dur']:8.2f}s long, from {f['first'] / FPS:8.2f}s of {os.path.basename(f['path'])}")


def read_session_s16(path, hz, channels):
    """A read-only view of the session files produced by install_session."""
    with open(path, "rb") as source:
        with wave.open(source, "rb") as wav:
            if (wav.getframerate(), wav.getnchannels(), wav.getsampwidth(), wav.getcomptype()) != (hz, channels, 2, "NONE"):
                return None
            n = wav.getnframes()
            offset = source.tell()
            if n == 0:
                return np.empty((0, channels), dtype="<i2")
            return np.memmap(source, dtype="<i2", mode="r", offset=offset, shape=(n, channels))


def cut_energy(directory):
    pcm = read_session_s16(os.path.join(directory, "a48.wav"), SR, 2)
    if pcm is None:
        samples, _ = read_wav(os.path.join(directory, "a48.wav"))
        x = samples.mean(1)
        n = len(x) // 480
        levels = 20 * np.log10(np.sqrt((x[:n * 480].reshape(n, 480) ** 2).mean(1)) + 1e-9)
        return len(x) / SR, np.convolve(levels, np.ones(3) / 3, "same")
    duration = len(pcm) / SR
    h = 480
    m = len(pcm) // h
    energy = np.empty(m, np.float32)

    def summarize(idx):
        end = min(idx + 1400, m)
        stereo = pcm[idx * h:end * h]
        x = np.add(stereo[:, 0], stereo[:, 1], dtype=np.float32)
        x *= 1 / 65536
        np.square(x, out=x)
        energy[idx:end] = x.reshape(-1, h).mean(1)

    blocks = range(0, m, 1400)
    if len(blocks) < 4:
        for start in blocks:
            summarize(start)
    else:
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(summarize, blocks))
    rms = 20 * np.log10(np.sqrt(energy) + 1e-9)
    return duration, np.convolve(rms, np.ones(3) / 3, "same")


def quiet_windows(rms, keeps, nn, min_cut):
    """A breath needs at least 18 consecutive quiet, unvoiced frames inside one keep."""
    mm = min(len(rms), nn)
    candidate = np.zeros(mm, bool)
    # An 18-tick quiet run is necessary. The cut stage then removes
    # 50 and 40 ms at its two ends and subdivides it to protect words.
    # Be conservative by an extra tick at floating-point boundaries.
    needed = max(18, int((min_cut + 0.09) * 100) - 1) if 0 <= min_cut <= 3600 else 18
    for start, end in keeps:
        lo, hi = int(start * 100), min(int(end * 100), mm)
        if hi - lo < needed:
            continue
        runs = np.flatnonzero(np.diff(np.r_[False, rms[lo:hi] < -30, False])).reshape(-1, 2)
        for i, j in runs[runs[:, 1] - runs[:, 0] >= needed]:
            candidate[lo + i:lo + j] = True
    return candidate


def quiet_breaths(directory, rms, keeps, min_cut):
    b = read_session_s16(os.path.join(directory, "a16.wav"), 16000, 1)
    canonical = b is not None
    if not canonical:
        b, _ = read_wav(os.path.join(directory, "a16.wav"))
    b = b[:, 0]
    hop, win = 160, 640
    nn = max(0, (len(b) - win) // hop)
    quiet = quiet_windows(rms, keeps, nn, min_cut)
    wanted = np.flatnonzero(quiet)
    if not len(wanted):
        return quiet

    def classify(s0):
        idx = wanted[s0:s0 + 512]
        fr = np.lib.stride_tricks.sliding_window_view(b, win)[idx * hop]
        if canonical:
            fr = fr.astype(np.float32) / 32768
        fr -= fr.mean(1, keepdims=True)
        X = np.fft.rfft(fr, n=2 * win, axis=1)
        ac = np.fft.irfft(np.abs(X) ** 2, axis=1)[:, :win]
        quiet[idx] = (ac / (ac[:, :1] + 1e-9))[:, 53:229].max(1).astype(np.float32) < 0.45

    blocks = range(0, len(wanted), 512)
    if len(blocks) < 4:
        for pos in blocks:
            classify(pos)
    else:
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(classify, blocks))
    return quiet


def cut(a):
    with exclusive(Path(a.dir) / ".cut-review.lock"):
        return _cut(a)


def _cut(a):
    bound = cut_binding.v3(a.dir)
    fingerprint = {}
    if bound:
        # Check the entire session as before. Analyze the same read-only
        # stereo file concurrently. A replacement during this pass is stale.
        stereo = Path(a.dir) / "a48.wav"
        revision = cut_binding.media_revision(stereo)
        with ThreadPoolExecutor(max_workers=1) as pool:
            energy = pool.submit(cut_energy, a.dir)
            fingerprint["inputs"] = cut_binding.inputs(a.dir, verify=True)
            DUR, rms = energy.result()
        if revision != cut_binding.media_revision(stereo):
            raise ValueError("session changed during analysis. Check the recording and retry.")
    else:
        DUR, rms = cut_energy(a.dir)
    S = load(a.dir, "session.json"); FPS = S["fps"]; words = load(a.dir, "words.json"); D = load(a.dir, "drops.json", {})
    bounds = [f["start"] for f in S["files"][1:]]

    cut_binding.validate_drops(words, D, DUR, require_id=bound, session=S if bound else None)
    dropped = set()
    for i, j in D.get("words", []):
        dropped.update(range(i, j + 1))
    SECS = [tuple(s) for s in D.get("secs", [])]
    for i, (t, s, e) in enumerate(words):
        if any(p <= (s + e) / 2 < q for p, q in SECS):
            dropped.add(i)
    kept = [i for i in range(len(words)) if i not in dropped]
    kept or sys.exit("nothing kept")
    above = lambda t: rms[min(len(rms) - 1, max(0, int(t * 100)))] > -46

    def word_end(i):
        lim = min(words[i][2] + 1.0, words[i + 1][1] if i + 1 < len(words) else DUR)
        lim = min([lim] + [b for b in bounds if b > words[i][2]])
        t = words[i][2]; q = 0
        while t < lim:
            q = 0 if above(t) else q + 1
            if q >= 10:
                return max(words[i][2], t - 0.09), True
            t += 0.01
        return max(words[i][2], lim), False

    def word_start(i):
        # After a pause Whisper starts a word 0.3-0.4 s early, inside the silence: snap forward to the first sustained
        # sound, or every cut before that word leaves that much dead air ahead of it.
        t, hi = words[i][1], min(words[i][2], words[i][1] + 0.8)
        if not above(t):
            while t < hi and not (above(t) and above(t + 0.01)):
                t += 0.01
            if t < hi:
                return round(t - 0.01, 3), True
        lim = max(words[i][1] - 1.0, words[i - 1][2] if i else 0)
        lim = max([lim] + [b for b in bounds if b < words[i][1]])
        t = words[i][1]; q = 0
        while t > lim:
            q = 0 if above(t) else q + 1
            if q >= 10:
                return min(words[i][1], t + 0.09), True
            t -= 0.01
        return min(words[i][1], lim), False

    cuts = [[p, q, "drop"] for p, q in SECS]
    for p, nx in zip(kept, kept[1:]):
        (e, es), (s, ss) = word_end(p), word_start(nx)
        if nx != p + 1 or file_of(S, words[p][1]) != file_of(S, words[nx][1]):    # dropped words or another take
            A, B = e + (a.pad_out if es else 0), s - (a.pad_in if ss else 0)
            if B - A > 0.02:
                cuts.append([A, B, "drop"])
        elif s - e > a.gap:
            A, B = e + a.pad_out, s - a.pad_in
            seg = rms[int(A * 100): int(B * 100)] > -40; run = mx = 0
            for v in seg:
                run = run + 1 if v else 0; mx = max(mx, run)
            if B - A > 0.04 and not (B - A < 0.4 and mx >= 6):     # short gap with sustained sound = part of a word
                cuts.append([A, B, "gap"])
    cuts.append([0, max(0, word_start(kept[0])[0] - 0.08), "head"])
    cuts.append([min(DUR, word_end(kept[-1])[0] + 0.12), DUR, "tail"])
    for b in bounds:                                                  # a keep never spans two take files
        cuts.append([b - 0.001, b + 0.001, "drop"])

    def keeps_from(cs):
        cs = sorted(c for c in cs if c[1] > c[0]); Mg = []
        for p, q, t in cs:
            if Mg and p <= Mg[-1][1] + 0.02:
                Mg[-1][1] = max(Mg[-1][1], q)
            else:
                Mg.append([p, q, t])
        K, cur = [], 0.0
        for p, q, t in Mg:
            if p > cur:
                K.append([cur, p])
            cur = max(cur, q)
        if cur < DUR:
            K.append([cur, DUR])
        return K

    # breaths / air between words: unvoiced AND quiet for >= 0.18 s
    K = keeps_from(cuts)
    quiet = quiet_breaths(a.dir, rms, K, a.min_cut)
    mm = len(quiet)
    breaths = []
    for ks, ke in K:
        run = 0; hi = min(int(ke * 100), mm)
        for i in range(int(ks * 100), hi + 1):
            if i < hi and quiet[i]:
                run += 1
                continue
            if run >= 18:
                t0, t1 = (i - run) / 100, i / 100
                if not [w for w in words if t0 + 0.06 < w[1] < t1 - 0.06] and t0 > ks + 0.05 and t1 < ke - 0.05:
                    breaths.append([t0 + 0.05, t1 - 0.04, "breath"])
            run = 0

    # guard: no cut may eat into a kept word. Whisper's word edges are tight (a trailing "s" or a soft onset falls
    # outside them and looks like a breath), so each kept word is protected out to its audible edges.
    spans = [(word_start(i)[0], word_end(i)[0]) for i in kept]; safe = []
    for p, q, kind in cuts + breaths:
        segs = [[p, q]]
        for s, e in spans:
            if e <= p or s >= q:
                continue
            segs = [g for u, v in segs for g in ([[u, v]] if e <= u or s >= v else [[u, s], [e, v]]) if g[1] - g[0] > 0]
        floor = a.min_cut if kind in ("gap", "breath") else 0.06      # a short pause beats a visible face-cam jump
        safe += [[u, v, kind] for u, v in segs if v - u >= floor or kind in ("head", "tail") or (kind == "drop" and v - u < 0.01)]
    K = keeps_from(safe)
    keeps = [[round(s * FPS), round(e * FPS)] for s, e in K]
    fb = [f["start_frame"] for f in S["files"][1:]]                  # split any keep that still straddles a boundary
    keeps = [k for s, e in keeps for k in ([[s, e]] if not [c for c in fb if s < c < e] else
                                           [[u, v] for u, v in zip([s] + [c for c in fb if s < c < e], [c for c in fb if s < c < e] + [e])])]
    keeps = [k for k in keeps if k[1] - k[0] >= 2]

    starts, acc = [], 0
    for s, e in keeps:
        starts.append(acc); acc += e - s
    total = acc / FPS

    # The first interval ending at or after the timestamp is the one
    # the original linear walk selected, even at a join or inside a gap.
    ends = [end for _, end in keeps]

    def cut_t(t):
        f = t * FPS
        i = bisect_left(ends, f)
        if i == len(keeps):
            return total
        s = keeps[i][0]
        if f < s:
            return starts[i] / FPS
        return (starts[i] + f - s) / FPS

    cw = [[words[i][0], round(cut_t(words[i][1]), 3), round(cut_t(words[i][2]), 3), i] for i in kept]
    joins = []
    for k in range(len(keeps) - 1):
        p, q = keeps[k][1] / FPS, keeps[k + 1][0] / FPS
        kind = max(((min(q, c[1]) - max(p, c[0]), c[2]) for c in safe), default=(0, "gap"))[1]
        take_change = file_of(S, p - 0.01) != file_of(S, q + 0.01)
        joins.append({"t": round(starts[k + 1] / FPS, 3), "removed": round(q - p, 2), "kind": "take" if take_change else kind,
                      "big": bool(take_change or kind == "drop" or q - p > 0.6)})
    # speech a join slices through that the transcript never timed (see runons): listen to each before the render
    flagged = runons(rms, words, [[s / FPS, e / FPS] for s, e in keeps])
    for r in flagged:
        j = joins[r["join"]]
        prev = max((i for i in kept if words[i][1] < r["t"]), default=kept[0]); nxt = min((i for i in kept if words[i][1] >= r["t"] - 0.05), default=kept[-1])
        r.update(word_i=prev if r["side"] == "out" else nxt, word=words[prev if r["side"] == "out" else nxt][0], cut_t=j["t"])
        j.setdefault("runon", []).append({k: r[k] for k in ("side", "secs", "word_i", "word")})
    # a number read aloud takes far longer than the few ms the aligner gives its token
    numbers = [[i, words[i][0], round(words[i][2] - words[i][1], 2)] for i in kept
               if re.search(r"\d", words[i][0]) and words[i][2] - words[i][1] < 0.12]
    short = [k for k in keeps if (k[1] - k[0]) / FPS < 0.2]
    print(f"session {DUR:.1f}s -> cut {total:.1f}s | {len(keeps)} keeps, {len(joins)} joins ({sum(j['big'] for j in joins)} big), "
          f"{len({tuple(c[:2]) for c in safe if c[2] == 'breath'})} breath cuts, {len(dropped)} words dropped")
    if short:
        print(f"WARNING {len(short)} keeps under 0.2s (slivers between cuts), session frames {short[:6]}: check drops.json around them")
    for r in flagged:
        where = f"after \"{r['word']}\" (word {r['word_i']})" if r["side"] == "out" else f"before \"{r['word']}\" (word {r['word_i']})"
        print(f"RUN-ON   at {r['cut_t']:7.2f}s  {r['secs']:.2f}s of sound {where} is cut and no transcribed word covers it. Listen to "
              f"session {r['t']:.2f}s: if he is still speaking, set that word's {'end' if r['side'] == 'out' else 'start'} in words.json and cut again")
    for i, w, d in numbers:
        print(f"NUMBER   word {i} \"{w}\" is timed at {d:.2f}s: a number read aloud runs longer, so check the join after it")
    marks = {next((w[3] for w in cw if w[1] >= j["t"] - 0.02), None) for j in joins if j["big"]}
    lines, start = [], 0
    for i, w in enumerate(cw):
        if i == len(cw) - 1 or w[0][-1] in ".?!":
            lines.append(f"[{cw[start][1]:7.2f}] " + " ".join(("|| " if y[3] in marks else "") + y[0] for y in cw[start:i + 1]))
            start = i + 1
    if bound:
        if fingerprint["inputs"] != cut_binding.inputs(a.dir):
            raise ValueError("input changed while cutting. Check transcript and takes again.")
        fingerprint["timings"] = cut_binding.detail_id(cw, joins)
    save(a.dir, "cut_words.json", cw); save(a.dir, "cuts.json", joins)
    write_text(Path(a.dir) / "edit.txt",
        "\n".join(lines) + "\n\nWORDS (cut-timeline start, end, word)\n" + "\n".join(f"{w[1]:8.2f} {w[2]:8.2f}  {w[0]}" for w in cw) + "\n")
    save(a.dir, "edl.json", {"keeps": keeps, "fps": FPS, "dur": round(total, 3), **fingerprint})
    print("\nEDIT ( || = a big jump cut lands just before this word):\n" + "\n".join(lines))


def edited_session_audio(directory, edl):
    """Convert just the kept signed PCM to float. Preserve the same per-join fades and frame rounding."""
    path = os.path.join(directory, "a48.wav")
    pcm = read_session_s16(path, SR, 2)
    keeps, fps = edl["keeps"], edl["fps"]
    if pcm is None:
        return edit_audio(read_wav(path)[0], keeps, fps)
    ranges = [pcm[round(s / fps * SR):round(e / fps * SR)] for s, e in keeps]
    out = np.empty((sum(map(len, ranges)), 2), dtype=np.float32)
    pos = 0
    for part in ranges:
        buf = out[pos:pos + len(part)]
        np.divide(part, 32768, dtype=np.float32, out=buf)
        fade_join(buf)
        pos += len(part)
    return out


def cut_and_verify(a):
    with SpeechPass(a.dir, CHECK) as speech:
        cut(a)
        _verify(argparse.Namespace(dir=a.dir, model=CHECK), speech)


def verify(a):
    with SpeechPass(a.dir, a.model) as speech:
        _verify(a, speech)


def _verify(a, speech):
    E = load(a.dir, "edl.json")
    cut_binding.validate_cut(a.dir, E, verify=True)
    cw = load(a.dir, "cut_words.json")
    joins = load(a.dir, "cuts.json", []) or []
    ed = edited_session_audio(a.dir, E)
    V = whisper(guide_mono(ed), a.model, speech)
    if not V:
        raise ValueError("verification found no speech. Listen to the audio and check the cut.")
    with exclusive(Path(a.dir) / ".cut-review.lock"):
        if (load(a.dir, "edl.json") != E or load(a.dir, "cut_words.json") != cw
                or (load(a.dir, "cuts.json", []) or []) != joins):
            raise ValueError("cut changed during verification. Recheck the current cut.")
        cut_binding.validate_cut(a.dir, E, verify=True)
        write_wav(os.path.join(a.dir, "edit.wav"), ed, SR)
        save(a.dir, "verify_words.json", V)
    toks = lambda L: [(norm(p), k) for k, w in enumerate(L) for p in w[0].split("-") if norm(p)]   # "open-source" == "open source"
    TA, TB = toks(cw), toks(V); A, B = [t for t, _ in TA], [t for t, _ in TB]; issues = 0
    ctx = lambda L, T, i, j: " ".join(y[0] for y in L[max(0, T[min(i, len(T) - 1)][1] - 3): T[min(max(j - 1, i), len(T) - 1)][1] + 4])
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, A, B, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        issues += 1; t = cw[TA[min(i1, len(TA) - 1)][1]][1]
        name = {"delete": "MISSING", "insert": "EXTRA", "replace": "CHANGED"}[op]
        print(f"{name:8s} at {t:7.2f}s  meant: \"{ctx(cw, TA, i1, i2)}\"  |  heard: \"{ctx(V, TB, j1, j2)}\"")
    for p, q in zip(V, V[1:]):
        if q[1] - p[2] > 0.45:
            issues += 1; print(f"PAUSE    at {p[2]:7.2f}s  {q[1] - p[2]:.2f}s between \"{p[0]}\" and \"{q[0]}\"")
        if norm(p[0]) == norm(q[0]):
            print(f"REPEAT   at {p[1]:7.2f}s  \"{p[0]} {q[0]}\"  (fine if meant)")
    for c in joins:  # found by `cut`; repeated here so the verify log holds it
        for r in c.get("runon", []):
            issues += 1
            print(f"RUN-ON   at {c['t']:7.2f}s  {r['secs']:.2f}s of untimed sound is cut {'after' if r['side'] == 'out' else 'before'} \"{r['word']}\" (word {r['word_i']})")
    dur = len(ed) / SR
    print(f"\nhead {V[0][1]:.2f}s before the first word, tail {dur - V[-1][2]:.2f}s after the last (both should be under ~0.25s)")
    print(f"{issues} issue(s); edit is {dur:.1f}s, {len(V)} words\n\nHEARD: " + " ".join(y[0] for y in V))


ENC = "nvenc-p6-cq17-v1"            # part of every piece's name: change it when the encode settings below change


def direct_frames(cmd, formats):
    """Keep decoded NV12 frames on the GPU only on the tested OBS path."""
    path = cmd[cmd.index("-i") + 1]
    if (formats.get(path) != ["h264", "yuv420p", "progressive"]
            or not cmd[cmd.index("-vf") + 1].startswith("setpts=")):
        return None
    fast = cmd.copy()
    fast[fast.index("-pix_fmt") + 1] = "cuda"
    i = fast.index("-hwaccel") + 2
    fast[i:i] = ["-hwaccel_output_format", "cuda"]
    return fast


SCRATCH = ("list.txt", "list-c.txt", "edit.wav")
NO_CAMERA = "NOTE some kept takes have no CAMERA file: cam_cut.mp4 not written (face crops will come from cut.mp4)"


def queue_pieces(pool, encode, jobs):
    """Start longer pieces first. Return one future per timeline slot in playback order."""
    pending = {}
    for job in sorted(jobs, key=lambda j: -int(j[0][j[0].index("-frames:v") + 1])):
        if job[1] not in pending:
            pending[job[1]] = pool.submit(encode, job)
    return [pending[path] for _, path in jobs]


def pieces(a):
    """The pieces and the sound of the cut as he has it right now in the review page, made while he still listens.

    Nothing he or anyone else reads is touched: no edl.json, no cut.mp4, no approval. It only fills _pieces, whose files
    are named after what they show, so his Approve finds them there and joins. A later change of his makes the piece at
    that edge again."""
    with exclusive(Path(a.dir) / ".cut-render.lock", timeout=5):
        return _render(a, ahead=True)


def ffmpeg_version():
    return subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True, check=True).stdout.splitlines()[0]


def render(a):
    # Multiple tabs or a retry must not touch another render's scratch files.
    with exclusive(Path(a.dir) / ".cut-render.lock", timeout=5):
        return _render(a)


def _render(a, ahead=False):
    """cut.mp4 (his screen, with the cut's sound) and cam_cut.mp4 (the clean camera) from edl.json's keeps.

    Each keep is rendered as pieces of 20 s at most, on a fixed grid of the take's own frames, and every piece is kept
    in <dir>/_pieces under a name made from what it shows. A second render re-uses every piece whose frames did not
    change, so after he moves a join in the cut review page only the piece at that edge is made again. --draft renders
    the machine's cut before he has approved it (the page starts one while he listens), so most pieces already exist
    when he approves and the graphics can be planned against real files. _pieces can be deleted at any time."""
    # Freeze a single set of source, timeline and review decisions. Do not hold
    # the editor lock for the encode. Recheck the inputs before each handoff.
    with exclusive(Path(a.dir) / ".cut-review.lock"):
        S = load(a.dir, "session.json")
        E = load(a.dir, "edl.json")
        R = load(a.dir, "cut_review.json")
        cut_binding.validate_cut(a.dir, E, verify=True)
        if E.get("inputs") and S != load(a.dir, "session.json"):
            raise ValueError("session changed during render setup, retry the current recording")
    FPS = S["fps"]
    if ahead:
        keeps = (R or {}).get("keeps")
        if not (FAST_JOIN and E.get("inputs") and keeps and R.get("inputs") == E["inputs"]):
            print("nothing to make ahead: no saved joins for this cut")
            return
        E = dict(E, keeps=keeps)                                      # his joins so far, only in memory
        a.draft = a.low = True
    if cut_binding.v3(a.dir) and not a.draft and (not E.get("inputs") or not cut_binding.approval_matches(E, R or {})):
        raise ValueError("no matching cut approval. Use --draft while he listens or review the updated cut.")
    if R and not E.get("reviewed") and R.get("keeps") != R.get("auto") and not (a.ignore_review or a.draft):
        sys.exit("This cut was made after Chase moved joins by ear in the cut review page, and his changes are not in it.\n"
                 f"Carry them over first: python tools/cut_review/core.py {a.dir}   (or reopen the page and let him approve).\n"
                 "--ignore-review renders the machine's cut as it is.")
    if E.get("inputs") and not ahead:
        # The two modes differ only in priority and concurrency. A completed, byte-verified
        # draft with exactly these keeps can become the approved render without re-encoding.
        try:
            previous = load(a.dir, "rendered.json")
        except ValueError:
            previous = None
        if (isinstance(previous, dict) and previous.get("encoder") == ENC and
                cut_binding.current_render(a.dir, E, previous, verify=True)):
            with exclusive(Path(a.dir) / ".cut-review.lock"):
                if load(a.dir, "edl.json") != E:
                    raise ValueError("cut changed during reuse, retry the new revision")
                cut_binding.validate_cut(a.dir, E, verify=True)
                if not a.draft:
                    if not cut_binding.approval_matches(E, load(a.dir, "cut_review.json") or {}):
                        raise ValueError("the approval changed during reuse")
                    save(a.dir, "rendered.json", {**previous, "reviewed": True, "draft": False})
            print("reused complete cut after verifying the current inputs and every output hash")
            return
    if a.low and os.name == "nt":                                     # he is listening in the page: stay out of its way
        import ctypes
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x00004000)   # below normal, inherited
    t0 = time.time()
    pdir = os.path.join(a.dir, "_pieces")
    if Path(pdir).resolve() != Path(a.dir).resolve() / "_pieces":
        raise ValueError("use the local rendering cache, without links")
    os.makedirs(pdir, exist_ok=True)
    outputs = {}
    bound = bool(E.get("inputs"))
    formats = {}
    if bound and os.environ.get("RAWCUT_DIRECT_FRAMES") != "0":
        for take_row in S["files"]:
            for row in (take_row, take_row.get("camera") or {}):
                if "path" in row:
                    formats[row["path"]] = row.get("video_format")
    try:
        cache = load(pdir, "pieces.json", {}) if bound else {}
    except ValueError:
        cache = {}
    if not isinstance(cache, dict):
        cache = {}
    cache_lock = threading.Lock()
    # Never leave a previous completion marker around a partially replaced pair.
    if not ahead:
        (Path(a.dir) / "rendered.json").unlink(missing_ok=True)
    for f in os.listdir(pdir):                                        # what a stopped render left half written
        if re.fullmatch(r"[cs]-[a-f0-9]{16}\.part\.mp4|a-[a-f0-9]{16}\.part\.m4a", f) or f in SCRATCH:
            os.remove(os.path.join(pdir, f))
    fast = bound and FAST_JOIN
    write_wav(os.path.join(pdir, "edit.wav"), edited_session_audio(a.dir, E), SR)
    want = sum(e - s for s, e in E["keeps"]); G = int(round(20 * FPS)); used = set(); count = {"made": 0, "reused": 0}

    def piece(kind, path, seek_off, lf, n, total):
        """(command, file) for n frames from local frame lf of path; frames before 0 / past `total` repeat the first / last frame."""
        st = os.stat(path)
        recipe = [ENC, kind, os.path.abspath(path), st.st_size, st.st_mtime_ns if bound else int(st.st_mtime),
                  seek_off, lf, n, total, FPS]
        if bound:
            revision = S.get("media_stamps", {}).get(path)
            if revision and len(revision) > 2:
                recipe.append(revision[2])
        key = hashlib.sha1(json.dumps(recipe).encode()).hexdigest()[:16]
        out = os.path.join(pdir, f"{kind}-{key}.mp4")
        pre, post = max(0, -lf), max(0, lf + n - total)
        pad = f"tpad=start={pre}:start_mode=clone:stop={post}:stop_mode=clone," if pre or post else ""
        return (["ffmpeg", "-v", "error", "-y", "-hwaccel", "cuda", "-ss", f"{(max(lf, 0) - 0.5) / FPS + seek_off:.6f}", "-i", path,
                 "-frames:v", str(n), "-an", "-c:v", "h264_nvenc", "-preset", "p6", "-rc", "vbr", "-cq", "17",
                 "-b:v", "0", "-maxrate", "120M", "-bufsize", "240M", "-pix_fmt", "yuv420p",
                 "-vf", f"{pad}setpts=N/({FPS:g}*TB)", "-fps_mode", "passthrough", "-video_track_timescale", "60000",
                 out[:-4] + ".part.mp4"], out)

    def kept(out):
        """Only complete pieces with a matching journal can be reused for a V3 cut."""
        if os.path.isfile(out) and os.path.getsize(out) > 0 and Path(out).resolve().parent == Path(pdir).resolve():
            if not bound or cut_binding.valid_piece(out, cache.get(os.path.basename(out))):
                return True
        return False

    def sound():
        """The cut's sound, encoded once, beside the pieces. Named after its samples, the settings and the encoder."""
        wav = os.path.join(pdir, "edit.wav")
        key = hashlib.sha256(json.dumps([cut_binding.sha(wav), AUDIO_ARGS, ffmpeg_version()]).encode()).hexdigest()[:16]
        out = os.path.join(pdir, f"a-{key}.m4a")
        if not kept(out):
            part = out[:-4] + ".part.m4a"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", wav, "-map", "0:a", *AUDIO_ARGS, part], check=True)
            os.replace(part, out)
            with cache_lock:
                cache[os.path.basename(out)] = cut_binding.record_output(out)
                save(pdir, "pieces.json", cache)
        return out

    def go(job, *, direct=True, check=True):
        cmd, out = job
        if check and kept(out):
            count["reused"] += 1
            return 0, ""
        # CUDA decode sometimes hangs for good on a segment (0-byte file, ffmpeg alive, seen 2026-11-11 on 4K60 camera
        # files): give it four times the segment's length, 90 s at least, then kill it and decode in software.
        n = int(cmd[cmd.index("-frames:v") + 1])
        if sys.platform == "darwin":
            cmd = list(cmd)
            cmd[cmd.index("cuda")] = "videotoolbox"
            start = cmd.index("-c:v")
            cmd[start:cmd.index("-vf", start)] = ["-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p"]
        try:
            fast = direct_frames(cmd, formats) if direct and sys.platform != "darwin" else None
            rc = 1
            if fast:
                rc = subprocess.run(fast, capture_output=True, text=True, timeout=max(90, 4 * n / FPS)).returncode
            if rc:
                rc = subprocess.run(cmd, capture_output=True, text=True, timeout=max(90, 4 * n / FPS)).returncode
        except subprocess.TimeoutExpired:
            print(f"  hardware decode hung on {os.path.basename(out)}; software decode", flush=True)
            rc = 1
        if rc:                                                        # no CUDA decode, or it hung -> software decode
            soft = [c for c in cmd if c not in ("-hwaccel", "cuda", "videotoolbox")]
            r = subprocess.run(soft, capture_output=True, text=True)
            if r.returncode:
                start = soft.index("-c:v")
                soft[start:soft.index("-vf", start)] = ["-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p"]
                r = subprocess.run(soft, capture_output=True, text=True)
            if r.returncode:
                return r.returncode, r.stderr[-300:]
        os.replace(cmd[-1], out); count["made"] += 1                  # a piece only gets its name once it is whole
        if bound:
            # The player can interrupt a draft the instant Chase accepts a changed join.
            with cache_lock:
                cache[os.path.basename(out)] = cut_binding.record_output(out)
                save(pdir, "pieces.json", cache)
        return 0, ""

    def packets(path):
        report = ffprobe(path, "-select_streams", "v:0", "-count_packets", "-show_entries", "stream=nb_read_packets")
        return int(report["streams"][0]["nb_read_packets"])

    def revoke_short_pieces(jobs):
        # Only inspect individual lengths on failure. Do not keep known-bad
        # bytes in the journal, even if repair is interrupted or fails again.
        unique = {out: cmd for cmd, out in jobs}
        broken = {}
        for out, cmd in unique.items():
            try:
                if packets(out) == int(cmd[cmd.index("-frames:v") + 1]):
                    continue
            except (subprocess.CalledProcessError, ValueError, KeyError, IndexError, TypeError):
                pass
            broken[out] = cmd
        if not broken:
            return []  # mux or destination failure. Keep the good pieces.
        with cache_lock:
            for out in broken:
                cache.pop(os.path.basename(out), None)
            save(pdir, "pieces.json", cache)
        return [(cmd, out) for out, cmd in broken.items()]

    def finished(new):
        """(packets, sha256) of a joined file, read once from the disk for both."""
        before = cut_binding.media_revision(new)
        with ThreadPoolExecutor(1) as ex:
            value = ex.submit(cut_binding.sha, new)
            got = packets(new)
            value = value.result()
        if before != cut_binding.media_revision(new):
            raise ValueError("cut output changed while checking its contents")
        return got, value, before

    def join(lst, aud, new, audio):
        head = ["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst]
        if fast:
            # The index goes to the front in one pass: room for it is kept there (about 45 bytes a frame are used),
            # instead of writing the whole file a second time to make room. No room: the old way below.
            one = head + (["-i", sound_file.result(), "-map", "0:v", "-map", "1:a", "-c:a", "copy"] if audio else ["-map", "0:v"])
            if not subprocess.run([*one, "-c:v", "copy", "-moov_size", str((1 << 16) + 128 * want), new]).returncode:
                return
            print("  the one-pass join failed; joining the old way", flush=True)
        subprocess.run([*head, *aud, "-c:v", "copy", "-movflags", "+faststart", new], check=True)

    def build(name, jobs, audio, done):
        for k, fu in enumerate(done):
            rc, err = fu.result()
            if rc:
                sys.exit(f"{name} piece {k} failed: {err}")
        used.update(os.path.basename(p) for _, p in jobs)
        lst = os.path.join(pdir, "list.txt" if audio else "list-c.txt")
        with open(lst, "w") as L:
            # each piece's exact length is written out: left to the files' own durations, the joined timestamps slip a
            # little at some joins (39 ms over 230 pieces, measured 2026-11-12)
            L.writelines(f"file '{os.path.basename(p)}'\nduration {int(c[c.index('-frames:v') + 1]) / FPS:.6f}\n" for c, p in jobs)
        out = os.path.join(a.dir, name); new = out[:-4] + ".new.mp4"
        aud = ["-i", os.path.join(pdir, "edit.wav"), "-map", "0:v", "-map", "1:a", *AUDIO_ARGS] if audio else ["-map", "0:v"]
        for attempt in range(2):
            try:
                join(lst, aud, new, audio)
                got, value, before = finished(new) if fast else (packets(new), None, None)
                if got != want:
                    raise ValueError(f"{name} FRAME COUNT MISMATCH: {got} vs {want}. Check this recording.")
                break
            except (subprocess.CalledProcessError, ValueError, KeyError, IndexError, TypeError):
                if not bound:
                    raise
                broken = revoke_short_pieces(jobs)
                if attempt or not broken:
                    raise
                cut_binding.validate_cut(a.dir, E, verify=True)
                print(f"{name} did not join cleanly, retrying {len(broken)} piece(s) with standard decode", flush=True)
                for job in broken:
                    rc, err = go(job, direct=False, check=not fast)
                    if rc:
                        sys.exit(f"{name} repair failed: {err}")
        if load(a.dir, "edl.json") != E:
            raise ValueError("cut changed during render, retry the new revision")
        cut_binding.validate_cut(a.dir, E, verify=True)
        for k in range(360):                                          # the draft may still be open in a tool that reads it
            try:
                os.replace(new, out); break
            except PermissionError:
                if k == 0:
                    print(f"  {name} is open in another program (a tool reading the draft?); waiting for it", flush=True)
                time.sleep(5)
        else:
            sys.exit(f"{out} stayed open for 30 minutes; the new cut is in {new}")
        if fast:
            # The bytes were hashed under the .new name. A rename changes neither size, write time nor file.
            now = cut_binding.media_revision(out)
            outputs[name] = ({"stamp": now[:2], "revision": now[2], "sha256": value} if now[:2] == before[:2]
                             else cut_binding.record_output(out))
        else:
            outputs[name] = cut_binding.record_output(out) if bound else {}
        print(f"wrote {out}: {got} frames ({got / FPS:.2f}s), expected {want}", flush=True)

    take = lambda s: next(f for f in reversed(S["files"]) if f["start_frame"] <= s)

    def parts(s, e):
        """A keep as (start, end) pieces, divided where the take's own frame number is a multiple of G."""
        f = take(s); off = f["start_frame"] - f.get("first", 0)
        marks = [s] + list(range(((s - off) // G + 1) * G + off, e, G)) + [e]
        return [(x, y, f) for x, y in zip(marks, marks[1:])]

    P = [q for s, e in E["keeps"] for q in parts(s, e)]
    # pic_delay (s): how far the picture runs behind the voice in this take (camera capture delay; see `sync`).
    # The words stay on the sound's clock; each frame is taken that much later in the file, so lips meet the sound.
    s_jobs = [piece("s", f["path"], f.get("seek_off", 0) + f.get("pic_delay", 0),
                    x - f["start_frame"] + f.get("first", 0), y - x, f.get("file_frames", f["frames"]))
              for x, y, f in P]
    cam_all = all("camera" in f for _, _, f in P)
    c_jobs = [piece("c", f["camera"]["path"], f["camera"]["seek_off"] + f.get("pic_delay", 0),
                    x - f["start_frame"] + f.get("first", 0) - f["camera"]["lag"], y - x, f["camera"]["frames"])
              for x, y, f in P] if cam_all else []
    def render_in_turn():
        """The route before 2026-12-23: RAWCUT_FAST_JOIN=0, and cuts without a V3 binding."""
        s_done = queue_pieces(ex, go, s_jobs)
        c_done = queue_pieces(ex, go, c_jobs) if OVERLAP_RENDER else None
        build("cut.mp4", s_jobs, True, s_done)
        if cam_all:
            if c_done is None:
                c_done = queue_pieces(ex, go, c_jobs)
            build("cam_cut.mp4", c_jobs, False, c_done)
        elif any("camera" in f for f in S["files"]):
            print(NO_CAMERA)

    def start(jobs):
        """{piece file: future}. The missing pieces go to the encoders, longest first. The ones already there are read
        beside them, and one that fails its check is made again."""
        def checked(job):
            row = cache.get(os.path.basename(job[1]))
            if ahead:                                                 # his Approve reads the bytes; now the stamp will do
                ok = isinstance(row, dict) and row.get("stamp") == cut_binding.stamp(job[1])
            else:
                ok = kept(job[1])
            if ok:
                count["reused"] += 1
                return 0, ""
            return ex.submit(go, job, check=False).result()
        there = [j for j in jobs if os.path.isfile(j[1])]
        missing = [j for j in jobs if not os.path.isfile(j[1])]
        todo = dict(zip([out for _, out in missing], queue_pieces(ex, lambda j: go(j, check=False), missing)))
        todo.update(zip([out for _, out in there], queue_pieces(readers, checked, there)))
        return todo

    ex = ThreadPoolExecutor(2 if a.low else RENDER_JOBS)
    readers = ThreadPoolExecutor(2 if a.low else 6)
    side = ThreadPoolExecutor(3)                                      # the sound and the two joins
    try:
        if fast:
            sound_file = side.submit(sound)
            todo = start(s_jobs + c_jobs)
            if ahead:
                for fu in todo.values():
                    rc, err = fu.result()
                    if rc:
                        sys.exit(f"a piece failed: {err}")
                sound_file.result()
                print(f"ahead of his Approve: {count['made']} pieces made, {count['reused']} already there, {time.time() - t0:.0f} s", flush=True)
                return
            joins = [side.submit(build, "cut.mp4", s_jobs, True, [todo[out] for _, out in s_jobs])]
            if cam_all:
                joins.append(side.submit(build, "cam_cut.mp4", c_jobs, False, [todo[out] for _, out in c_jobs]))
            for fu in joins:
                fu.result()
            used.add(os.path.basename(sound_file.result()))
            if not cam_all and any("camera" in f for f in S["files"]):
                print(NO_CAMERA)
        else:
            render_in_turn()
    finally:
        for pool in (ex, readers, side):                              # after a failure nothing new may start
            pool.shutdown(wait=False, cancel_futures=True)
        for pool in (ex, readers, side):
            pool.shutdown(wait=True)
    for f in os.listdir(pdir):                                        # pieces this cut does not use, and the scratch files
        if f not in used and (re.fullmatch(r"[cs]-[a-f0-9]{16}\.mp4|a-[a-f0-9]{16}\.m4a", f) or f in SCRATCH):
            os.remove(os.path.join(pdir, f))
    receipt = {"keeps": E["keeps"], "dur": E.get("dur"),
               "reviewed": bool(E.get("reviewed")) and not a.draft, "draft": bool(a.draft)}
    if bound:
        save(pdir, "pieces.json", {name: cache[name] for name in sorted(used)})
        with exclusive(Path(a.dir) / ".cut-review.lock"):
            if load(a.dir, "edl.json") != E:
                raise ValueError("cut changed during render, retry the new revision")
            cut_binding.validate_cut(a.dir, E, verify=True)
            if not a.draft and not cut_binding.approval_matches(E, load(a.dir, "cut_review.json") or {}):
                raise ValueError("the approval changed during render")
            if set(outputs) != cut_binding.expected_outputs(S, E["keeps"]):
                raise ValueError("incomplete screen/camera pair")
            old_camera = Path(a.dir) / "cam_cut.mp4"
            if "cam_cut.mp4" not in outputs and old_camera.exists():
                if old_camera.resolve().parent != Path(a.dir).resolve() or not old_camera.is_file():
                    raise ValueError("check the previous camera file before continuing")
                archive = old_camera.with_name(f"cam_cut.superseded-{time.time_ns()}.mp4")
                old_camera.rename(archive)
                print(f"kept unused previous camera separately at {archive}")
            if fast:                                                  # which frames sit where, for make_clips.py
                save(a.dir, "cut_frames.json", {
                    name: {"sha256": outputs[name]["sha256"], "fps": FPS,
                           "pieces": [[cache[os.path.basename(out)]["sha256"], int(cmd[cmd.index("-frames:v") + 1])] for cmd, out in jobs]}
                    for name, jobs in (("cut.mp4", s_jobs), ("cam_cut.mp4", c_jobs)) if name in outputs})
            # Which bytes stand where in each track, so a long-form render knows the shots that only moved (long_keys.Cut).
            pieces = {name: [[cache[os.path.basename(p)]["sha256"], int(c[c.index("-frames:v") + 1])] for c, p in jobs]
                      for name, jobs in (("cut.mp4", s_jobs), ("cam_cut.mp4", c_jobs)) if name in outputs}
            save(a.dir, "rendered.json", dict(receipt, inputs=E["inputs"], outputs=outputs, encoder=ENC, pieces=pieces))
    else:
        save(a.dir, "rendered.json", receipt)
    print(f"{'DRAFT of the machine cut, not yet approved. ' if a.draft and not E.get('reviewed') else ''}"
          f"pieces: {count['made']} rendered, {count['reused']} re-used, {time.time() - t0:.0f} s", flush=True)


def times(a):
    cuts = load(a.dir, "cuts.json"); cw = load(a.dir, "cut_words.json"); E = load(a.dir, "edl.json")
    print(f"cut length {E['dur']:.2f}s, {len(cuts)} joins ({sum(c['big'] for c in cuts)} BIG). BIG joins are visible jumps in the "
          "face cam: put a full-graphic takeover or a face punch-in on each.\n")
    for c in cuts:
        k = next((i for i, w in enumerate(cw) if w[1] >= c["t"] - 0.02), len(cw) - 1)
        print(f"{c['t']:8.3f}  {'BIG  ' if c['big'] else 'small'} {c['kind']:6s} removed {c['removed']:5.2f}s   "
              f"...{' '.join(w[0] for w in cw[max(0, k - 3):k])} | {' '.join(w[0] for w in cw[k:k + 3])}..."
              + "".join(f"   RUN-ON {r['secs']:.2f}s {r['side']}" for r in c.get("runon", [])))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prepare", help="new session with clap measurement, proxies and transcription")
    p.add_argument("dir"); p.add_argument("files", nargs="+")
    p.add_argument("--no-camera", action="store_true", help="ignore CAMERA-* Source Record files")
    p.set_defaults(model=SOURCE, pic_delay=0.0)
    p = sub.add_parser("session"); p.add_argument("dir"); p.add_argument("files", nargs="+")
    p.add_argument("--no-camera", action="store_true", help="ignore CAMERA-* Source Record files")
    p.add_argument("--pic-delay", type=float, default=0.0, help="seconds the picture runs behind the voice (see `sync`)")
    p = sub.add_parser("sync", help="set how far the picture runs behind the voice, per take, on an existing session")
    p.add_argument("dir"); p.add_argument("--pic-delay", type=float, required=True,
                                          help="seconds, measured on a hard b/p: lips part this long after the sound (2026-11-16: 0.083)")
    p.add_argument("--take", type=int, nargs="*", help="take numbers from 1 (default: all)")
    for name in ("transcribe", "verify"):
        p = sub.add_parser(name); p.add_argument("dir")
        p.add_argument("--model", default=SOURCE if name == "transcribe" else CHECK)
    p = sub.add_parser("cut"); p.add_argument("dir")
    p.add_argument("--verify", action="store_true", help="verify this cut with the independent speech model")
    p.add_argument("--gap", type=float, default=0.12); p.add_argument("--pad-out", type=float, default=0.10,
                                                                     help="air kept after a word before a cut (lets the sentence land)")
    p.add_argument("--pad-in", type=float, default=0.08, help="air kept before a word after a cut (a join is ~0.2 s of silence)")
    p.add_argument("--min-cut", type=float, default=0.3, help="leave pauses/breaths shorter than this uncut (0.06 = pack's tight cut)")
    p = sub.add_parser("move"); p.add_argument("dir"); p.add_argument("--from", dest="frm", type=float, required=True)
    p.add_argument("--to", type=float, required=True); p.add_argument("--before", type=float, required=True)
    p = sub.add_parser("pieces", help="make the pieces of his joins so far while he listens (the cut review page runs this)")
    p.add_argument("dir")
    p.set_defaults(ignore_review=True, draft=True, low=True)
    for name in ("render", "times"):
        p = sub.add_parser(name); p.add_argument("dir")
        if name == "render":
            p.add_argument("--ignore-review", action="store_true", help="render even though his hand-set joins are not in edl.json")
            p.add_argument("--draft", action="store_true", help="the machine's cut, before his approval: makes the pieces and draft files while he listens")
            p.add_argument("--low", action="store_true", help="below-normal priority and two encodes at once (he is in the cut review page)")
    a = ap.parse_args()
    try:
        if a.cmd == "cut" and a.verify:
            cut_and_verify(a)
        else:
            {"session": session, "prepare": prepare, "sync": sync, "transcribe": transcribe, "move": move,
             "cut": cut, "verify": verify, "render": render, "pieces": pieces, "times": times}[a.cmd](a)
    except (ValueError, OSError) as exc:
        ap.error(str(exc))


if __name__ == "__main__":
    import timesheet
    timesheet.start()
    main()
