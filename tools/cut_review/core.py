"""Cut review state: the tight cut as kept frame ranges that Chase adjusts by ear before any picture is rendered.

Files in <raw_dir> (all next to rawcut.py's own):
  edl.json               what `rawcut.py render` cuts both files from. After an approval it carries "reviewed": true.
  cut_review.json        his review: {"auto": keeps the review started from, "keeps": his keeps, "notes", "general",
                         "approved": ISO time or null}. Saved on every change, so a reload loses nothing.
  edl.auto.json, cut_words.auto.json, cuts.auto.json
                         the machine's cut, copied aside at the first approval after each `rawcut.py cut`.

A new `rawcut.py cut` writes a fresh edl.json without "reviewed". The next load carries his changes onto it:
keeps = (new auto + what he added) - what he removed, as sets of session frames. So a re-cut for one line does not
throw away the joins he already fixed elsewhere.

  python tools/cut_review/core.py <raw_dir>          # carry + apply without the page (after a re-cut)
  python tools/cut_review/core.py <raw_dir> --video  # only make the small camera copies the page plays (see videos)
"""
import argparse
import datetime
import json
import os
import shutil
import struct
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import rawcut  # noqa: E402
import cut_binding  # noqa: E402
from edit_files import exclusive, write_json, write_text  # noqa: E402

SR = rawcut.SR
FADE = int(0.008 * SR)                                               # rawcut.edit_audio's fade at every join


def open_audio(d):
    """a48.wav as an int16 memmap (frames, channels): an 84-minute session is 900 MB, never read whole."""
    p = os.path.join(d, "a48.wav")
    with open(p, "rb") as f:
        if f.read(4) != b"RIFF":
            sys.exit(f"{p}: not a WAV file")
        f.seek(12); ch = None
        while True:
            head = f.read(8)
            if len(head) < 8:
                sys.exit(f"{p}: no data chunk")
            name, size = head[:4], struct.unpack("<I", head[4:])[0]
            if name == b"fmt ":
                fmt = f.read(size); ch, sr, bits = struct.unpack("<H", fmt[2:4])[0], struct.unpack("<I", fmt[4:8])[0], struct.unpack("<H", fmt[14:16])[0]
                if sr != SR or bits != 16:
                    sys.exit(f"{p}: {sr} Hz {bits}-bit, expected {SR} Hz 16-bit")
            elif name == b"data":
                off = f.tell(); n = min(size, os.path.getsize(p) - off) // (2 * ch)
                return np.memmap(p, dtype="<i2", mode="r", offset=off, shape=(n, ch))
            else:
                f.seek(size + (size & 1), 1)


def peaks(A):
    """One peak per 10 ms. The loudest absolute sample can be in any channel."""
    h = SR // 100
    n = len(A) // h
    if not n:
        return b""
    # Reduce both channels together while data is still int16. Widen before
    # negating so that a full-scale -32768 sample is handled correctly.
    samples = A[:n * h].reshape(n, h * A.shape[1])
    high = samples.max(axis=1)
    low = samples.min(axis=1).astype(np.int32)
    p = np.maximum(high, -low)
    return (np.sqrt(np.minimum(p, 32767) / 32767) * 255).astype(np.uint8).tobytes()


def bounds(S):
    return [f["start_frame"] for f in S["files"][1:]]


def norm(keeps, S):
    """Sorted, merged, inside the session, never across two take files, nothing under 2 frames."""
    M = []
    for s, e in sorted([max(0, int(s)), min(S["frames"], int(e))] for s, e in keeps):
        if e <= s:
            continue
        if M and s <= M[-1][1]:
            M[-1][1] = max(M[-1][1], e)
        else:
            M.append([s, e])
    fb = bounds(S); out = []
    for s, e in M:
        cuts = [c for c in fb if s < c < e]
        out += [[u, v] for u, v in zip([s] + cuts, cuts + [e])]
    return [k for k in out if k[1] - k[0] >= 2]


def minus(A, B):
    """Frame ranges of A that are not in B (both sorted, non-overlapping)."""
    out = []
    for s, e in A:
        cur = s
        for p, q in B:
            if q <= cur:
                continue
            if p >= e:
                break
            if p > cur:
                out.append([cur, p])
            cur = max(cur, q)
        if cur < e:
            out.append([cur, e])
    return out


def carry(old_auto, old_keeps, new_auto, S):
    """His changes on an older machine cut, moved onto a new one."""
    added, removed = minus(old_keeps, old_auto), minus(old_auto, old_keeps)
    return norm(minus(norm(new_auto + added, S), removed), S)


def inside(keeps, f):
    return any(s <= f < e for s, e in keeps)


def load_state(d):
    """Everything the page needs. `keeps` is where he left off, `auto` the machine cut it is compared with."""
    S = rawcut.load(d, "session.json"); E = rawcut.load(d, "edl.json"); R = rawcut.load(d, "cut_review.json")
    if not S or not E:
        sys.exit(f"{d}: needs session.json and edl.json (run rawcut.py session, transcribe and cut first)")
    cut_binding.validate_cut(d, E)
    carried = 0
    if (R and E.get("inputs") and not E.get("reviewed")
            and (R.get("layout") != cut_binding.layout_id(S)
                 if R.get("layout") else R.get("inputs") != E["inputs"])):
        # A restored review with a different frame layout must not silently edit this take.
        R = None
    if E.get("reviewed") and os.path.exists(os.path.join(d, "edl.auto.json")):
        if E.get("inputs"):
            base, cw, cuts = cut_binding.machine_cut(d, E)
        else:
            base = rawcut.load(d, "edl.auto.json")["keeps"]
            cw, cuts = rawcut.load(d, "cut_words.auto.json", []), rawcut.load(d, "cuts.auto.json", [])
        auto = norm(base, S); keeps = norm(R["keeps"], S) if R else norm(E["keeps"], S)
        approved = R.get("approved") if R and keeps == norm(E["keeps"], S) and E.get("inputs") == R.get("inputs") else None
    else:
        base = E["keeps"]; cw, cuts = rawcut.load(d, "cut_words.json", []), rawcut.load(d, "cuts.json", [])
        auto = norm(base, S); keeps, approved = [row[:] for row in auto], None
        if R:
            keeps = carry(norm(R["auto"], S), norm(R["keeps"], S), auto, S)
            carried = int(norm(R["auto"], S) != auto and keeps != auto)
    # the machine's joins by their two edges, so an untouched join keeps its kind, BIG flag and RUN-ON warning
    joins = {}
    if len(cuts) == len(base) - 1:
        joins = {f"{base[k][1]}|{base[k + 1][0]}": c for k, c in enumerate(cuts)}
    return {"S": S, "inputs": E.get("inputs"), "fps": S["fps"], "auto": auto, "keeps": keeps, "approved": approved, "carried": carried,
            "base_words": {w[3]: w[0] for w in cw}, "auto_joins": joins,
            "approved_chat": (R or {}).get("approved_chat") if approved else None,
            "notes": (R or {}).get("notes", []), "general": (R or {}).get("general", "")}


def save_draft(d, st):
    layout = cut_binding.layout_id(st["S"]) if st.get("inputs") else None
    if layout:
        old = rawcut.load(d, "cut_review.json")
        if old and (old.get("layout") != layout if old.get("layout") else old.get("inputs") != st["inputs"]):
            rawcut.keep_history(d, ["cut_review.json"])
    write_json(os.path.join(d, "cut_review.json"), {
        "fps": st["fps"], "auto": st["auto"], "keeps": st["keeps"], "notes": st["notes"],
        "general": st["general"], "approved": st["approved"],
        **({"approved_chat": st["approved_chat"]} if st["approved"] and st.get("approved_chat") else {}),
        **({"inputs": st["inputs"], "layout": layout} if st.get("inputs") else {})})


def kept_words(words, st):
    """Word indexes in the cut: the machine's kept words that are still inside a keep, plus dropped words he pulled
    back in (inside a keep now, outside the machine's)."""
    fps, base = st["fps"], st["base_words"]; out = []
    for i, w in enumerate(words):
        m = (w[1] + w[2]) / 2 * fps
        if inside(st["keeps"], m) and (i in base or not inside(st["auto"], m)):
            out.append(i)
    return out


def apply(d, st):
    """His keeps become the cut: edl.json, cut_words.json, cuts.json and edit.txt, the way `rawcut.py cut` writes them."""
    S, fps, keeps = st["S"], st["fps"], st["keeps"]; words = rawcut.load(d, "words.json")
    current = rawcut.load(d, "edl.json")
    cut_binding.validate_cut(d, current, verify=True)
    if st.get("inputs") != current.get("inputs"):
        raise ValueError("this review refers to an older transcript or source")
    if not current.get("reviewed"):               # a fresh machine cut: keep it beside ours
        for n in ("edl", "cut_words", "cuts"):
            if os.path.exists(os.path.join(d, n + ".json")):
                shutil.copyfile(os.path.join(d, n + ".json"), os.path.join(d, n + ".auto.json"))
    machine = rawcut.load(d, "edl.auto.json") if st.get("inputs") else None
    starts, acc = [], 0
    for s, e in keeps:
        starts.append(acc); acc += e - s
    total = acc / fps

    def cut_t(t):
        f = t * fps
        for (s, e), st0 in zip(keeps, starts):
            if f < s:
                return st0 / fps
            if f <= e:
                return (st0 + f - s) / fps
        return total

    kept = kept_words(words, st)
    cw = [[st["base_words"].get(i, words[i][0]), round(cut_t(words[i][1]), 3), round(cut_t(words[i][2]), 3), i] for i in kept]
    joins = []
    for k in range(len(keeps) - 1):
        p, q = keeps[k][1], keeps[k + 1][0]
        take = rawcut.file_of(S, p / fps - 0.01) != rawcut.file_of(S, q / fps + 0.01)
        old = st["auto_joins"].get(f"{p}|{q}")
        j = {"t": round(starts[k + 1] / fps, 3), "removed": round((q - p) / fps, 2)}
        if old:
            j.update({x: old[x] for x in ("kind", "big", "runon") if x in old})
        else:
            j.update(kind="take" if take else "hand", big=bool(take or (q - p) / fps > 0.6))
        joins.append(j)
    write_json(os.path.join(d, "cut_words.json"), cw)
    write_json(os.path.join(d, "cuts.json"), joins)
    marks = {next((w[3] for w in cw if w[1] >= j["t"] - 0.02), None) for j in joins if j["big"]}
    lines, start = [], 0
    for i, w in enumerate(cw):
        if i == len(cw) - 1 or w[0][-1:] in ".?!":
            lines.append(f"[{cw[start][1]:7.2f}] " + " ".join(("|| " if y[3] in marks else "") + y[0] for y in cw[start:i + 1]))
            start = i + 1
    write_text(os.path.join(d, "edit.txt"),
        "\n".join(lines) + "\n\nWORDS (cut-timeline start, end, word)\n" + "\n".join(f"{w[1]:8.2f} {w[2]:8.2f}  {w[0]}" for w in cw) + "\n")
    # Expose the reviewed EDL and approval only after the dependent text files.
    write_json(os.path.join(d, "edl.json"), {"keeps": keeps, "fps": fps, "dur": round(total, 3), "reviewed": True,
                                             **({"inputs": st["inputs"], "timings": cut_binding.detail_id(cw, joins),
                                                 "machine": cut_binding.digest(machine)}
                                                if st.get("inputs") else {})})
    st["approved"] = datetime.datetime.now().isoformat(timespec="seconds")
    save_draft(d, st)
    return {"dur": round(total, 3), "joins": len(joins), "words": len(cw)}


def cut_pcm(A, keeps, fps, a, n):
    """n samples of the cut from cut sample a, as int16 bytes: the same sound `rawcut.py render` writes (8 ms fades)."""
    out = np.zeros((n, A.shape[1]), np.int16); pos = 0
    for s, e in keeps:
        ks, ke = int(round(s / fps * SR)), int(round(e / fps * SR)); L = ke - ks
        lo, hi = max(a, pos), min(a + n, pos + L)
        if lo < hi:
            c = A[ks + lo - pos: ks + hi - pos].astype(np.float32)
            if L > 2 * FADE:
                i = np.arange(lo - pos, lo - pos + len(c), dtype=np.float64)
                c *= np.minimum(1, np.minimum(i, L - 1 - i) / (FADE - 1))[:, None]
            out[lo - a: lo - a + len(c)] = c
        pos += L
        if pos >= a + n:
            break
    return out.tobytes()


def video_sources(S):
    """Per take: the file the page shows (his camera when there is one, else the take) and its frame lag to the take."""
    out, seen = [], {}
    for f in S["files"]:
        v = {"src": f["camera"]["path"], "lag": f["camera"]["lag"]} if "camera" in f else {"src": f["path"], "lag": 0}
        v["vid"] = seen.setdefault(v["src"], len(seen)); v["first"] = f.get("first", 0)   # `rawcut.py move` pieces share a file
        v["delay"] = f.get("pic_delay", 0)                            # picture behind the voice (rawcut.py sync)
        out.append(v)
    return out


def video_path(d, k):
    return os.path.join(d, f"review_cam_{k}.mp4")


def video_record(src, out):
    return {"source": str(Path(src).resolve()), "input": cut_binding.media_revision(src),
            "output": cut_binding.record_output(out)}


def video_current(d, v, *, verify=False):
    out = video_path(d, v["vid"])
    try:
        r = cut_binding.object_at(out + ".json")
        return (r.get("source") == str(Path(v["src"]).resolve()) and r["input"] == cut_binding.media_revision(v["src"])
                and r["output"]["stamp"] == cut_binding.stamp(out) and Path(out).stat().st_size > 0
                and (not verify or cut_binding.valid_piece(out, r["output"])))
    except (ValueError, OSError, KeyError, TypeError):
        return False


# How many stretches of one camera file are copied at once: 3 on Windows, where it was measured. 1, the default elsewhere, is one
# ffmpeg from start to end.
COPY_JOBS = max(1, int(os.environ.get("CUT_COPY_JOBS") or (3 if sys.platform == "win32" else 1)))


def video_parts(src, out, jobs, tail):
    """The page's small camera copy as `jobs` stretches at once, joined by copy. Each stretch starts on a keyframe of the
    copy (every 8 frames) and picks its frames by the file's own clock, so frame n is the same moment as in one long
    encode. False when this file cannot be done this way: the caller then encodes it in one go."""
    try:
        info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                          "stream=r_frame_rate:format=duration,start_time", "-of", "json", src],
                                         capture_output=True, text=True, check=True).stdout)
        secs = float(info["format"]["duration"])
        if info["streams"][0]["r_frame_rate"] != "30/1" or abs(float(info["format"].get("start_time", 0))) > .0005:
            return False                                              # other rates and clocks: only the plain way is proven
    except (subprocess.CalledProcessError, ValueError, KeyError, IndexError):
        return False
    jobs = min(jobs, int(secs // 60))
    if jobs < 2:
        return False
    marks = [int(secs * 30 * k / jobs) // 240 * 240 for k in range(jobs)] + [None]
    parts = [f"{out}.part{k}" for k in range(jobs)]

    def part(k):
        a, b = marks[k], marks[k + 1]
        end = ["-frames:v", str(b - a)] if b else []
        vf = f"fps=30:start_time={max(0, a - 4) / 30:.6f},trim=start_pts={a},setpts=PTS-STARTPTS,scale_cuda=-2:540"
        r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-hwaccel", "cuda", "-hwaccel_output_format", "cuda", "-copyts",
                            "-ss", f"{max(0, a / 30 - .3):.6f}", "-i", src, "-an", "-vf", vf, *end, *tail[2:-1], parts[k]], capture_output=True)
        return not r.returncode and (b is None or count(parts[k]) == b - a)

    def count(file):
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=nb_frames", "-of", "csv=p=0", file],
                           capture_output=True, text=True)
        return int(r.stdout.strip() or 0) if not r.returncode else 0

    lst = out + ".parts.txt"
    try:
        with ThreadPoolExecutor(jobs) as ex:
            if not all(ex.map(part, range(jobs))):
                return False
        sizes = [count(p) for p in parts]
        with open(lst, "w", encoding="utf-8") as f:
            f.writelines(f"file '{Path(p).resolve().as_posix()}'\nduration {n / 30:.6f}\n" for p, n in zip(parts, sizes))
        r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy",
                            "-movflags", "+faststart", "-f", "mp4", out + ".part"], capture_output=True)
        return not r.returncode and count(out + ".part") == sum(sizes)
    finally:
        for p in [*parts, lst]:
            Path(p).unlink(missing_ok=True)


def videos(d, S, done=None):
    """A small copy of each take's camera for the page (540 px high, 30 fps, a keyframe every 8 frames so a jump
    across a join lands fast). About 10x real time on the GPU, so start it right after `session`, in the background:
    it does not need the cut. Reuse only a verified copy of this recording."""
    srcs = {v["vid"]: v["src"] for v in video_sources(S)}

    def one(k):
        with exclusive(video_path(d, k) + ".lock", timeout=600):
            encode(k)
        if done:
            done(k)
        return k

    def encode(k):
        src, out = srcs[k], video_path(d, k)
        if not video_current(d, {"src": src, "vid": k}, verify=True):
            before = cut_binding.media_revision(src)
            tail = ["-r", "30", "-c:v", "h264_nvenc", "-preset", "p1", "-g", "8", "-bf", "0", "-b:v", "1200k", "-movflags",
                    "+faststart", "-f", "mp4", out + ".part"]
            gpu = ["ffmpeg", "-v", "error", "-y", "-hwaccel", "cuda", "-hwaccel_output_format", "cuda", "-i", src, "-an",
                   "-vf", "scale_cuda=-2:540", *tail]
            mac = ["ffmpeg", "-v", "error", "-y", "-hwaccel", "videotoolbox", "-i", src, "-an", "-vf", "scale=-2:540", "-r", "30",
                   "-c:v", "h264_videotoolbox", "-g", "8", "-bf", "0", "-b:v", "1200k", "-pix_fmt", "yuv420p", *tail[tail.index("-movflags"):]]
            if sys.platform == "darwin" and subprocess.run(mac, capture_output=True).returncode == 0:
                pass                                                     # a Mac: VideoToolbox did it (not yet run on a Mac)
            elif (COPY_JOBS < 2 or not video_parts(src, out, COPY_JOBS, tail)) and subprocess.run(gpu, capture_output=True).returncode:    # no CUDA decode for this file: scale on the CPU
                cpu = ["ffmpeg", "-v", "error", "-y", "-i", src, "-an", "-vf", "scale=-2:540", *tail]
                if subprocess.run(cpu, capture_output=True).returncode:  # no NVENC either (no NVIDIA card, a Mac): libx264
                    soft = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "26", "-pix_fmt", "yuv420p", "-g", "8", "-bf", "0"]
                    i, j = cpu.index("-c:v"), cpu.index("-movflags")
                    subprocess.run(cpu[:i] + soft + cpu[j:], check=True)
            record = video_record(src, out + ".part")
            if before != record["input"] or not record["output"]["stamp"][0]:
                raise ValueError("camera changed while preparing the preview")
            os.replace(out + ".part", out)
            write_json(out + ".json", record)

    with ThreadPoolExecutor(2) as ex:
        list(ex.map(one, sorted(srcs)))


def cut_samples(keeps, fps):
    return sum(int(round(e / fps * SR)) - int(round(s / fps * SR)) for s, e in keeps)


def approve_chat(d, expected, quote):
    """Record Chase's explicit chat answer on the matching saved cut. Does not start a renderer."""
    if not isinstance(quote, str) or not quote.strip():
        raise ValueError("enter Chase's actual words approving the cut")
    with exclusive(os.path.join(d, ".cut-review.lock")):
        st = load_state(d)
        if st.get("approved"):
            raise ValueError("the cut is already approved. Check the render.")
        if not expected or expected != cut_binding.decision_id(d):
            raise ValueError("the cut changed since the handoff. Check its current revision before continuing.")
        if not st.get("keeps") or (cut_binding.v3(d) and not st.get("inputs")):
            raise ValueError("no current cut to accept")
        st["approved_chat"] = {"quote": quote.strip(), "revision": expected}
        return apply(d, st)


if __name__ == "__main__":
    if "--approve-chat" in sys.argv:
        ap = argparse.ArgumentParser(description=approve_chat.__doc__)
        ap.add_argument("directory")
        ap.add_argument("--approve-chat", action="store_true", required=True)
        ap.add_argument("--revision", required=True)
        ap.add_argument("--quote", required=True)
        a = ap.parse_args()
        try:
            print(approve_chat(a.directory, a.revision, a.quote))
        except (ValueError, OSError) as exc:
            ap.error(str(exc))
        sys.exit(0)
    if len(sys.argv) == 3 and sys.argv[2] == "--video":
        videos(sys.argv[1], rawcut.load(sys.argv[1], "session.json"), lambda k: print(f"camera copy {k + 1} ready", flush=True))
        sys.exit(0)
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    st = load_state(sys.argv[1])
    if cut_binding.v3(sys.argv[1]) and not st.get("approved"):
        sys.exit("Updated machine cut. The cut player carries his joins and records his approval.")
    r = apply(sys.argv[1], st)
    print(f"applied his review to {sys.argv[1]}: cut {r['dur']:.2f}s, {r['joins']} joins, {r['words']} words"
          + ("  (changes carried onto a new machine cut)" if st["carried"] else ""))
