"""Content-aware 60 -> 30 fps retime of the face cam in Chase's split-screen exports.

Why: the finished exports are 60 fps files that carry an irregular ~30 fps camera cadence (camera frames are duplicated or
dropped). A plain fps=30 filter shows source frame 2k at tick k, which sometimes lands on two copies of one camera frame in a
row and skips a unique one, so the face judders.

What this does (the editorial v10 fixer, work/1022-2/v2/editorial/_v10work/retime_*.py, generalised):
1. Stream-decodes the face region ONCE as a small grey proxy (320 px wide, area scale, native frame rate) and keeps only each
   frame's mean abs difference (0-255) to the previous frame. Nothing big is held in memory or written to disk.
2. Unique frames = difference >= 0.3. A DP gives every 30 fps tick k one unique frame i, ticks strictly increasing in i, near
   its capture time i/2: cost |k - i/2|, +1.0 when it is 2 ticks from round(i/2) (never further), +1.5 per unique dropped,
   +1.0 per empty tick (the previous frame is held), +2.0 for an isolated 2-tick hold (step, hold, step).
   Parameters (0.3, 1.5, 1.0, 1.0, 2.0) - the fixer's retime_sweep.solve, bit for bit.
3. Writes the tick -> source-frame map as JSON (with the per-frame differences and old-vs-new stats).
4. For every --crop / --scale / --out group, stream-decodes the source at its native rate through crop + scale (the same
   filters prep_source.py uses) and pipes the mapped frame of each tick to libx264 (crf 16, g 15, preset medium, yuv420p,
   +faststart). The source's colour tags (tv / bt709 for Chase's exports) are set on the INPUT side of the raw pipe, so ffmpeg
   inserts no matrix conversion and the file is tagged like prep_source's output. Tick count = round(duration * 30).

Usage:
  python face_retime.py <source.mp4> --map <out_map.json> [--proxy-crop W:H:X:Y] [--reuse]
                        [--crop W:H:X:Y] [--scale WxH] --out <file.mp4>   [... more groups]

Each --out closes a group; the --crop / --scale given before it apply to that output. No --crop = full frame, no --scale = crop
size, and a -2 (or -1) dimension is derived exactly like ffmpeg's scale=W:-2. The proxy region defaults to the bounding box of
all crops. --reuse loads an existing map instead of solving again when its source, tick count, proxy and parameters match.
Outputs are encoded to a temp file and moved into place; an existing output that is hard-linked (an asset shared by several
projects) is never overwritten. Deterministic: same source + arguments -> same map JSON and same bitstream.
"""
import argparse
import json
import math
import os
import subprocess
import sys
import tempfile

import numpy as np

FPS_OUT = 30
PARAMS = [0.3, 1.5, 1.0, 1.0, 2.0]  # unique threshold, DROP, EMPTY, FAR, ISO (editorial v10 fixer)
HORIZON = 40  # ticks a carried (held) state stays alive in the DP (fixer value)
PROXY_W = 320
DEVNULL = subprocess.DEVNULL
# FACE_RETIME_SHARED_DECODE (read once; on by default on Windows since 2026-12-23, off elsewhere unless set to 1, 0 is the old
# way): every --out group from ONE decode of the source, all encoders at once (encode_shared below), instead of one full
# decode + encode per group in turn. Same frames and same encoder line, so the same files byte for byte (checked on four
# recordings on Windows). When it cannot run, the old way makes the files and the log says so. The pipes are Windows named
# pipes there; the fifo branch for macOS and Linux (_Pipes) has never run.
SHARED_DECODE = os.environ.get("FACE_RETIME_SHARED_DECODE", "1" if sys.platform == "win32" else "0") != "0"


# ---------------------------------------------------------------------------------------------------------------- probing
def probe(src):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries",
                          "stream=width,height,r_frame_rate,color_range,color_space,color_transfer,color_primaries,"
                          "avg_frame_rate,nb_frames,pix_fmt,codec_name,field_order,sample_aspect_ratio"
                          ":stream_side_data=side_data_type"
                          ":format=duration", "-of", "json", src],
                         check=True, capture_output=True, text=True, stdin=DEVNULL).stdout
    d = json.loads(out)
    s = d["streams"][0]
    num, den = s["r_frame_rate"].split("/")

    def tag(key, default):
        v = s.get(key)
        return v if v and v != "unknown" else default

    return {"width": int(s["width"]), "height": int(s["height"]), "fps": float(num) / float(den),
            "duration": float(d["format"]["duration"]),
            "identity_source": (len(d["streams"]) == 1 and s.get("codec_name") == "h264"
                                and not s.get("side_data_list") and s.get("pix_fmt") == "yuv420p"
                                and s.get("field_order") == "progressive"
                                and s.get("sample_aspect_ratio") == "1:1" and s.get("avg_frame_rate") == "30/1"
                                and s.get("color_range") == "tv" and s.get("color_space") == "bt709"
                                and s.get("color_transfer") == s.get("color_primaries") == "bt709"),
            "frames": s.get("nb_frames"),
            "color": {"color_range": tag("color_range", "tv"), "colorspace": tag("color_space", "bt709"),
                      "color_trc": tag("color_transfer", "bt709"), "color_primaries": tag("color_primaries", "bt709")}}


def parse_crop(s):
    p = [int(v) for v in s.split(":")]
    if len(p) != 4 or p[0] <= 0 or p[1] <= 0 or p[2] < 0 or p[3] < 0:
        raise ValueError(f"bad crop {s!r}, want W:H:X:Y")
    return p


def ffmpeg_dims(sw, sh, iw, ih):
    """Output size of ffmpeg's scale=sw:sh on an iw x ih input (-1 / -2 = keep aspect, rounded to a multiple of 1 / 2)."""
    def rescale(a, b, c):  # av_rescale, AV_ROUND_NEAR_INF, positive values
        return (a * b + c // 2) // c
    if sw < 0 and sh < 0:
        sw, sh = iw, ih
    if sw < 0:
        sw = rescale(sh, iw, ih * -sw) * -sw
    if sh < 0:
        sh = rescale(sw, ih, iw * -sh) * -sh
    return sw, sh


def parse_scale(s, crop_w, crop_h):
    if s is None:
        return crop_w, crop_h
    sep = "x" if "x" in s else ":"
    a, b = (int(v) for v in s.split(sep))
    if a == 0 or b == 0 or a < -2 or b < -2:
        raise ValueError(f"bad scale {s!r}, want WxH (a -2 / -1 side keeps the aspect)")
    return ffmpeg_dims(a, b, crop_w, crop_h)


def crop_vf(crop):
    return "crop={}:{}:{}:{},".format(*crop) if crop else ""


# ---------------------------------------------------------------------------------------------------------------- the map
def proxy_diffs(src, crop, pw, ph):
    """Mean abs grey difference of every source frame to the previous one (frame 0 -> 0), streamed from a pw x ph proxy."""
    vf = f"{crop_vf(crop)}scale={pw}:{ph}:flags=area,format=gray"
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-i", src, "-an", "-sn", "-dn", "-fps_mode", "passthrough", "-vf", vf,
           "-f", "rawvideo", "-pix_fmt", "gray", "-"]
    return read_proxy(cmd, pw, ph)


def read_proxy(cmd, pw, ph):
    fs = pw * ph
    diffs, prev = [], None
    with subprocess.Popen(cmd, stdin=DEVNULL, stdout=subprocess.PIPE, bufsize=fs * 8) as p:
        try:
            while True:
                b = p.stdout.read(fs)
                if not b:
                    break
                if len(b) != fs:
                    raise SystemExit(f"proxy decode: truncated frame after {len(diffs)} frames")
                cur = np.frombuffer(b, np.uint8).reshape(ph, pw).astype(np.int16)
                diffs.append(0.0 if prev is None else float(np.abs(cur - prev).mean()))
                prev = cur
        finally:
            p.stdout.close()
        if p.wait() != 0:
            raise SystemExit(f"proxy decode failed (ffmpeg exit {p.returncode})")
    if not diffs:
        raise SystemExit("proxy decode produced no frames")
    return np.array(diffs)


def solve(diff, ticks, ratio, th, DROP, EMPTY, FAR, ISO):
    """retime_sweep.solve from the fixer (ratio = source fps / 30, 2 for the 60 fps exports). Returns (U, frame map)."""
    N = len(diff)
    U = [0] + [i for i in range(1, N) if diff[i] >= th]
    M = len(U)
    r = [int(math.floor(u / ratio + 0.5)) for u in U]
    INF = float("inf")

    def acost(j, k):
        d = abs(k - r[j])
        if d > 2:
            return INF
        return abs(k - U[j] / ratio) + (FAR if d == 2 else 0.0)

    cand = [[] for _ in range(ticks)]
    for j in range(M):
        for k in range(r[j] - 2, r[j] + 3):
            if 0 <= k < ticks:
                cand[k].append(j)
    # state (j, run): unique j on screen, shown for `run` consecutive ticks (capped at 3); ISO charges a hold of exactly 2
    # ticks that is followed by a step (the isolated duplicate that reads as judder)
    best = [{}]
    for j in cand[0]:
        best[0][(j, 1)] = (acost(j, 0) + DROP * j, None)
    for k in range(1, ticks):
        prev = best[k - 1]
        cur = {}
        for (j, run), (c, _) in prev.items():
            if r[j] < k - HORIZON:
                continue
            key = (j, min(run + 1, 3))
            v = c + EMPTY
            if key not in cur or v < cur[key][0]:
                cur[key] = (v, (j, run))
        items = sorted(prev.items())
        for j in cand[k]:
            ac = acost(j, k)
            bestc, bestp = INF, None
            for (jp, run), (c, _) in items:
                if jp >= j:
                    break
                v = c + DROP * (j - jp - 1) + (ISO if run == 2 else 0.0)
                if v < bestc:
                    bestc, bestp = v, (jp, run)
            if bestp is None:
                continue
            key = (j, 1)
            tot = bestc + ac
            if key not in cur or tot < cur[key][0]:
                cur[key] = (tot, bestp)
        if not cur:
            # a frozen stretch longer than HORIZON with no unique near this tick: keep holding (the fixer would stop here;
            # never reached on a normal take, so the result is unchanged whenever the fixer succeeds)
            for (j, run), (c, _) in prev.items():
                key = (j, min(run + 1, 3))
                v = c + EMPTY
                if key not in cur or v < cur[key][0]:
                    cur[key] = (v, (j, run))
        best.append(cur)
    last = best[ticks - 1]
    kend = min(last, key=lambda s: last[s][0] + DROP * (M - 1 - s[0]))
    seq = [None] * ticks
    s = kend
    for k in range(ticks - 1, -1, -1):
        seq[k] = s[0]
        s = best[k][s][1]
    return U, [U[j] for j in seq]


def map_stats(fmap, diff, th, ratio):
    """Judder stats of a tick -> source-frame map, counted on unique groups (frames since the last diff >= th)."""
    uid = np.cumsum(np.r_[0, (diff[1:] >= th).astype(np.int64)])
    starts = np.r_[0, np.nonzero(diff[1:] >= th)[0] + 1]
    ids = uid[np.asarray(fmap)]
    step = ids[1:] != ids[:-1]
    n = len(step)
    iso = sum(1 for i in range(1, n - 1) if step[i - 1] and not step[i] and step[i + 1])
    off = starts[ids] / ratio - np.arange(len(fmap))  # capture time of the shown unique vs its tick, in ticks
    return {"ticks": len(fmap), "uniques": len(starts), "skipped_uniques": int(len(starts) - len(set(ids.tolist()))),
            "held_ticks": int((~step).sum()), "isolated_holds": int(iso),
            "offset_ticks": {"mean": round(float(off.mean()), 3), "p5": round(float(np.percentile(off, 5)), 2),
                             "p95": round(float(np.percentile(off, 95)), 2), "max_abs": round(float(np.abs(off).max()), 2)}}


def proxy_size(proxy):
    return PROXY_W, int(math.floor(PROXY_W * proxy[1] / proxy[0] / 2 + 0.5)) * 2


def build_map(src, info, ticks, proxy, map_path, reuse, *, diff=None):
    ratio = info["fps"] / FPS_OUT
    pw, ph = proxy_size(proxy)
    src_size = os.path.getsize(src)
    if reuse and os.path.exists(map_path):
        d = json.load(open(map_path))
        if (d.get("src_size") == src_size and os.path.basename(d.get("src", "")) == os.path.basename(src)
                and d.get("ticks") == ticks and d.get("params") == PARAMS and d.get("proxy", {}).get("crop") == proxy):
            print(f"face_retime: reusing {map_path}", file=sys.stderr)
            return d
        print(f"face_retime: {map_path} does not match this source / settings, solving again", file=sys.stderr)
    if diff is None:
        diff = proxy_diffs(src, proxy, pw, ph)
    N = len(diff)
    th = PARAMS[0]
    if ratio >= 1.5:
        U, fmap = solve(diff, ticks, ratio, *PARAMS)
        method = "dp"
    else:  # not a high-rate export: nothing to choose between, take the nearest frame like fps=30 does
        fmap = [min(N - 1, int(math.floor(k * ratio + 0.5))) for k in range(ticks)]
        method = "nearest"
    assert len(fmap) == ticks and all(b >= a for a, b in zip(fmap, fmap[1:])) and fmap[-1] < N, "bad frame map"
    plain = [min(N - 1, int(math.floor(k * ratio + 0.5))) for k in range(ticks)]
    d = {"tool": "face_retime.py", "src": os.path.abspath(src), "src_size": src_size, "src_frames": N,
         "src_fps": info["fps"], "duration": info["duration"], "fps": FPS_OUT, "ticks": ticks, "method": method,
         "params": PARAMS, "proxy": {"crop": proxy, "size": [pw, ph]},
         "stats": {"retime": map_stats(fmap, diff, th, ratio), "fps_filter": map_stats(plain, diff, th, ratio)},
         "map": fmap, "diff": [round(float(v), 4) for v in diff]}
    tmp = map_path + ".part"
    with open(tmp, "w") as f:
        json.dump(d, f)
    os.replace(tmp, map_path)
    return d


# ---------------------------------------------------------------------------------------------------------------- encode
def identity_job(info, ticks, proxy, jobs, reuse):
    """Only the first standard, progressive 30 fps half crop can avoid a second decode."""
    if (reuse or len(jobs) != 1 or os.environ.get("CLAUDE_EDIT_FACE_SINGLE_PASS") == "0"
            or info["fps"] != FPS_OUT or not info.get("identity_source") or info.get("frames") != str(ticks)):
        return False
    crop, size, _ = jobs[0]
    return crop == proxy and tuple(size) == tuple(parse_scale("1280x-2", *proxy[:2]))


def encode_identity(src, info, ticks, proxy, map_path, job):
    """Decode once to the usual gray analysis stream and an unpublished crop.

    The raw pipe in encode() assigns time by frame index and carries no SAR.
    Make both explicit here. Preserve the input matrix before the x264 encode.
    """
    crop, (sw, sh), out = job
    pw, ph = proxy_size(proxy)
    vf = (crop_vf(crop) + f"scale={sw}:{sh},format=yuv420p,setsar=0/1,settb=1/30,setpts=N,"
          "setparams=range=tv:colorspace=bt709:color_primaries=bt709:color_trc=bt709")
    with tempfile.TemporaryDirectory(prefix=".face-", dir=os.path.dirname(out)) as folder:
        candidate = os.path.join(folder, "crop.mp4")
        cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", src,
               "-map", "0:v:0", "-an", "-sn", "-dn", "-fps_mode", "passthrough",
               "-vf", crop_vf(proxy) + f"scale={pw}:{ph}:flags=area,format=gray",
               "-f", "rawvideo", "-pix_fmt", "gray", "-",
               "-map", "0:v:0", "-an", "-sn", "-dn", "-fps_mode", "passthrough",
               # The original raw pipe carries no source metadata or chapters.
               "-map_metadata", "-1", "-map_metadata:s:v:0", "-1", "-map_chapters", "-1",
               "-vf", vf, "-c:v", "libx264", "-crf", "16", "-g", "15", "-preset", "medium",
               "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-f", "mp4", candidate]
        diff = read_proxy(cmd, pw, ph)
        result = probe(candidate)
        if (len(diff) != ticks or result["frames"] != str(ticks) or result["fps"] != FPS_OUT
                or result["color"] != info["color"] or (result["width"], result["height"]) != (sw, sh)
                or abs(result["duration"] - ticks / FPS_OUT) > .0011):
            raise ValueError("unexpected frame count, timing, color or size")
        mapping = os.path.join(folder, "map.json")
        data = build_map(src, info, ticks, proxy, mapping, False, diff=diff)
        if data["map"] != list(range(ticks)):
            raise ValueError("camera requires retiming")
        with open(map_path + ".part", "w") as f:
            json.dump(data, f)
        os.replace(map_path + ".part", map_path)
        os.replace(candidate, out)
        return data


def encode(src, info, fmap, crop, size, out):
    sw, sh = size
    if sw % 2 or sh % 2:
        raise SystemExit(f"{out}: yuv420p needs even dimensions, got {sw}x{sh}")
    fs = sw * sh * 3 // 2
    vf = f"{crop_vf(crop)}scale={sw}:{sh}"
    c = info["color"]
    tmp = out + ".part"
    dec = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-i", src, "-an", "-sn", "-dn", "-fps_mode", "passthrough",
                            "-vf", vf, "-f", "rawvideo", "-pix_fmt", "yuv420p", "-"],
                           stdin=DEVNULL, stdout=subprocess.PIPE, bufsize=fs * 4)
    # colour tags are INPUT options on the raw pipe: as output options on an untagged pipe ffmpeg 8 inserts a BT.601 -> BT.709
    # matrix conversion (fixer v10 QA). Tagged on the input, the frames pass through untouched.
    enc = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "yuv420p",
                            "-s", f"{sw}x{sh}", "-r", str(FPS_OUT), "-color_range", c["color_range"],
                            "-colorspace", c["colorspace"], "-color_trc", c["color_trc"],
                            "-color_primaries", c["color_primaries"], "-i", "-", "-an", "-c:v", "libx264", "-crf", "16",
                            "-g", "15", "-preset", "medium", "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-f", "mp4",
                            tmp], stdin=subprocess.PIPE)
    idx, buf, ok = -1, None, False
    try:
        for n, want in enumerate(fmap):
            while idx < want:
                b = dec.stdout.read(fs)
                if len(b) < fs:
                    raise SystemExit(f"{out}: decoder ended at source frame {idx} (tick {n} wants {want})")
                buf, idx = b, idx + 1
            enc.stdin.write(buf)
        enc.stdin.close()
        while len(dec.stdout.read(fs)) == fs:  # drain: the source can run a frame or two past the last tick
            pass
        dec.stdout.close()
        if dec.wait() != 0:
            raise SystemExit(f"{out}: decoder failed (exit {dec.returncode})")
        ok = True
    except BrokenPipeError:
        raise SystemExit(f"{out}: encoder exited early")
    finally:
        if dec.poll() is None:
            dec.kill()
            dec.wait()
        if not ok:  # leave no half-written file behind
            enc.kill()
            enc.wait()
            if os.path.exists(tmp):
                os.remove(tmp)
    if enc.wait() != 0:
        raise SystemExit(f"{out}: encoder failed (exit {enc.returncode})")
    got = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=nb_frames", "-of",
                          "csv=p=0", tmp], check=True, capture_output=True, text=True, stdin=DEVNULL).stdout.strip()
    if got != str(len(fmap)):
        raise SystemExit(f"{out}: wrote {got} frames, expected {len(fmap)}")
    os.replace(tmp, out)


def encoder_cmd(info, size, tmp):
    """The encoder line encode() uses, for one output."""
    sw, sh = size
    c = info["color"]
    return ["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "yuv420p",
            "-s", f"{sw}x{sh}", "-r", str(FPS_OUT), "-color_range", c["color_range"],
            "-colorspace", c["colorspace"], "-color_trc", c["color_trc"],
            "-color_primaries", c["color_primaries"], "-i", "-", "-an", "-c:v", "libx264", "-crf", "16",
            "-g", "15", "-preset", "medium", "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-f", "mp4", tmp]


def shared_decoder_cmd(src, jobs, pipes):
    """One ffmpeg that decodes src once and runs each job's crop + scale (encode()'s filters) as its own filtergraph, so
    the scales run side by side, each graph writing raw yuv420p frames to its own named pipe."""
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", src]
    for i, (crop, (sw, sh), _) in enumerate(jobs):
        cmd += ["-filter_complex", f"[0:v]{crop_vf(crop)}scale={sw}:{sh}[o{i}]"]
    for i, path in enumerate(pipes):
        cmd += ["-map", f"[o{i}]", "-an", "-sn", "-dn", "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "yuv420p", path]
    return cmd


class _Pipes:
    """Named pipes the shared decoder writes into, one per job, read here as plain files. Windows: \\\\.\\pipe\\...
    made with _winapi; elsewhere fifos in a temp folder."""

    def __init__(self, n, fs):
        self.paths, self._h, self._tmp = [], [], None
        if os.name == "nt":
            import _winapi
            for i in range(n):
                path = rf"\\.\pipe\face_retime-{os.getpid()}-{i}"
                self._h.append(_winapi.CreateNamedPipe(path, _winapi.PIPE_ACCESS_INBOUND,
                                                      _winapi.PIPE_WAIT,  # byte mode (PIPE_TYPE_BYTE = PIPE_READMODE_BYTE = 0)
                                                      1, 1 << 20, 1 << 20, 0, _winapi.NULL))
                self.paths.append(path)
        else:
            import tempfile
            self._tmp = tempfile.mkdtemp(prefix="face_retime-")
            for i in range(n):
                path = os.path.join(self._tmp, f"p{i}")
                os.mkfifo(path)
                self.paths.append(path)
        self.fs, self.opened = fs, set()

    def open(self, i):
        """Wait for the decoder to open pipe i; returns it as a binary file."""
        try:
            return self._open(i)
        finally:
            self.opened.add(i)

    def unblock(self):
        """The decoder is gone: open every pipe it never opened from this side and close it again, so a reader still
        waiting for it wakes up and sees the end of the stream instead of waiting forever."""
        for i, path in enumerate(self.paths):
            if i not in self.opened:
                try:
                    if os.name == "nt":
                        open(path, "wb").close()
                    else:
                        os.close(os.open(path, os.O_WRONLY | os.O_NONBLOCK))
                except OSError:
                    pass

    def _open(self, i):
        if os.name == "nt":
            import _winapi
            import msvcrt
            try:
                _winapi.ConnectNamedPipe(self._h[i], False)
            except OSError as e:
                if getattr(e, "winerror", None) != _winapi.ERROR_PIPE_CONNECTED:   # it opened before we waited
                    raise
            return os.fdopen(msvcrt.open_osfhandle(self._h[i], os.O_RDONLY | getattr(os, "O_BINARY", 0)), "rb",
                             buffering=self.fs[i] * 2)
        return open(self.paths[i], "rb", buffering=self.fs[i] * 2)

    def cleanup(self):
        if self._tmp:
            import shutil
            shutil.rmtree(self._tmp, ignore_errors=True)


def encode_shared(src, info, fmap, jobs):
    """encode() for several (crop, size, out) jobs from ONE decode of src. A single ffmpeg decodes the source and runs each
    job's crop + scale in its own filtergraph, each writing to its own named pipe; one thread per job picks each tick's
    mapped frame from its pipe and writes it to that job's encoder, all encoders running at once. The filters per job, the
    frame picked for each tick and the encoder line are encode()'s, so every output is the file encode() writes. Outputs
    are written to .part files and moved into place only when every one is whole."""
    import threading
    for _, (sw, sh), out in jobs:
        if sw % 2 or sh % 2:
            raise SystemExit(f"{out}: yuv420p needs even dimensions, got {sw}x{sh}")
    fss = [sw * sh * 3 // 2 for _, (sw, sh), _ in jobs]
    pipes = _Pipes(len(jobs), fss)
    tmps = [out + ".part" for _, _, out in jobs]
    errors, encs, dec = [], [], None
    try:
        encs = [subprocess.Popen(encoder_cmd(info, size, tmp), stdin=subprocess.PIPE) for (_, size, _), tmp in zip(jobs, tmps)]
        dec = subprocess.Popen(shared_decoder_cmd(src, jobs, pipes.paths), stdin=DEVNULL)

        def feed(i):
            out, fs, enc = jobs[i][2], fss[i], encs[i]
            try:
                with pipes.open(i) as f:
                    idx, buf = -1, None
                    for n, want in enumerate(fmap):
                        while idx < want:
                            b = f.read(fs)
                            if len(b) < fs:
                                raise SystemExit(f"{out}: decoder ended at source frame {idx} (tick {n} wants {want})")
                            buf, idx = b, idx + 1
                        enc.stdin.write(buf)
                    enc.stdin.close()
                    while len(f.read(fs)) == fs:  # drain: the source can run a frame or two past the last tick
                        pass
            except BrokenPipeError:
                errors.append(f"{out}: encoder exited early")
            except BaseException as e:  # noqa: BLE001 - reported below, the decoder is stopped so no thread waits forever
                errors.append(str(e) or repr(e))
            if errors and dec.poll() is None:
                dec.kill()
        threads = [threading.Thread(target=feed, args=(i,), daemon=True) for i in range(len(jobs))]
        for t in threads:
            t.start()
        while any(t.is_alive() for t in threads):
            for t in threads:
                t.join(timeout=0.5)
            if dec.poll() is not None:                      # a pipe it never opened would keep its reader waiting
                pipes.unblock()
        if dec.wait() != 0 and not errors:
            errors.append(f"{', '.join(os.path.basename(o) for _, _, o in jobs)}: decoder failed (exit {dec.returncode})")
        for e, (_, _, out) in zip(encs, jobs):
            if errors:
                e.kill()
            if e.wait() != 0 and not errors:
                errors.append(f"{out}: encoder failed (exit {e.returncode})")
        if errors:
            raise SystemExit(errors[0])
        for tmp, (_, _, out) in zip(tmps, jobs):
            got = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=nb_frames", "-of",
                                  "csv=p=0", tmp], check=True, capture_output=True, text=True, stdin=DEVNULL).stdout.strip()
            if got != str(len(fmap)):
                raise SystemExit(f"{out}: wrote {got} frames, expected {len(fmap)}")
        for tmp, (_, _, out) in zip(tmps, jobs):
            os.replace(tmp, out)
        tmps = []
    finally:
        if dec is not None and dec.poll() is None:
            dec.kill()
            dec.wait()
        for e in encs:
            if e.poll() is None:
                e.kill()
                e.wait()
        for tmp in tmps:  # leave no half-written file behind
            if os.path.exists(tmp):
                os.remove(tmp)
        pipes.cleanup()


# ---------------------------------------------------------------------------------------------------------------- cli
class _Job(argparse.Action):
    def __call__(self, parser, ns, values, option_string=None):
        seq = list(getattr(ns, "job_args", None) or [])
        seq.append((self.dest, values))
        setattr(ns, "job_args", seq)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source")
    ap.add_argument("--map", required=True, help="frame map JSON to write")
    ap.add_argument("--proxy-crop", help="W:H:X:Y region for the unique-frame proxy (default: bounding box of the crops)")
    ap.add_argument("--reuse", action="store_true", help="reuse --map when it matches this source and settings")
    ap.add_argument("--crop", dest="crop", action=_Job, metavar="W:H:X:Y")
    ap.add_argument("--scale", dest="scale", action=_Job, metavar="WxH")
    ap.add_argument("--out", dest="out", action=_Job, metavar="FILE.mp4")
    a = ap.parse_args(argv)

    jobs, cur = [], {}
    for key, val in getattr(a, "job_args", None) or []:
        if key == "out":
            jobs.append((cur.get("crop"), cur.get("scale"), os.path.abspath(val)))
            cur = {}
        elif key in cur:
            ap.error(f"--{key} given twice before --out")
        else:
            cur[key] = val
    if cur:
        ap.error("--crop / --scale must be followed by --out")
    src = os.path.abspath(a.source)
    outs = [j[2] for j in jobs]
    if len(set(os.path.normcase(o) for o in outs)) != len(outs) or os.path.normcase(src) in map(os.path.normcase, outs):
        ap.error("outputs must be distinct and differ from the source")
    for o in outs:
        if os.path.exists(o) and os.stat(o).st_nlink > 1:
            raise SystemExit(f"refusing to overwrite {o}: it is hard-linked ({os.stat(o).st_nlink} links, a shared asset); "
                             "write a new file instead")

    info = probe(src)
    W, H = info["width"], info["height"]
    ticks = int(math.floor(info["duration"] * FPS_OUT + 0.5))
    parsed = []
    for crop, scale, out in jobs:
        try:
            c = parse_crop(crop) if crop else None
            cw, ch = (c[0], c[1]) if c else (W, H)
            if c and (c[0] + c[2] > W or c[1] + c[3] > H):
                raise ValueError(f"crop {crop} exceeds the {W}x{H} source")
            parsed.append((c, parse_scale(scale, cw, ch), out))
        except ValueError as e:
            ap.error(str(e))
    if a.proxy_crop:
        proxy = parse_crop(a.proxy_crop)
    elif parsed and all(c for c, _, _ in parsed):
        x0 = min(c[2] for c, _, _ in parsed)
        y0 = min(c[3] for c, _, _ in parsed)
        x1 = max(c[2] + c[0] for c, _, _ in parsed)
        y1 = max(c[3] + c[1] for c, _, _ in parsed)
        proxy = [x1 - x0, y1 - y0, x0, y0]
    else:
        proxy = [W, H, 0, 0]

    d = None
    if identity_job(info, ticks, proxy, parsed, a.reuse):
        try:
            d = encode_identity(src, info, ticks, proxy, os.path.abspath(a.map), parsed[0])
        except (OSError, subprocess.SubprocessError, ValueError, KeyError, IndexError, SystemExit) as exc:
            print(f"face_retime: single pass unavailable ({exc}). Using separate map and crop.", file=sys.stderr)
    combined = d is not None
    if not combined:
        d = build_map(src, info, ticks, proxy, os.path.abspath(a.map), a.reuse)
    st = d["stats"]
    for label in ("fps_filter", "retime"):
        s = st[label]
        print(f"face_retime: {label:10s} ticks {s['ticks']}  held ticks {s['held_ticks']}  isolated holds "
              f"{s['isolated_holds']}  skipped uniques {s['skipped_uniques']} of {s['uniques']}  offset ticks mean "
              f"{s['offset_ticks']['mean']:+.3f} p5 {s['offset_ticks']['p5']:+.1f} p95 {s['offset_ticks']['p95']:+.1f}",
              file=sys.stderr)
    print(f"face_retime: map -> {os.path.abspath(a.map)} ({d['method']}, {d['src_frames']} source frames at "
          f"{d['src_fps']:g} fps)", file=sys.stderr)
    if SHARED_DECODE and len(parsed) > 1:
        try:
            encode_shared(src, info, d["map"], parsed)
        except (OSError, ImportError, AttributeError, SystemExit) as exc:
            print(f"face_retime: one decode for all files did not work ({exc}). Making them one at a time.", file=sys.stderr)
        else:
            for c, size, out in parsed:
                print(f"face_retime: wrote {out} {size[0]}x{size[1]} {len(d['map'])} frames", file=sys.stderr)
            return
    for c, size, out in parsed:
        if not combined:
            encode(src, info, d["map"], c, size, out)
        else:
            print("face_retime: verified single-pass map and crop", file=sys.stderr)
        print(f"face_retime: wrote {out} {size[0]}x{size[1]} {len(d['map'])} frames", file=sys.stderr)


if __name__ == "__main__":
    main()
