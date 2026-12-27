"""Render a charcoal (16:9 long-form) video slice by slice on the GPU and join the slices.

A slice is one scene (a long face/screen shot is divided into pieces of about 22 s by kit.mjs shots()). A full
`node tools/build.mjs` writes full/tools/slices.json. V3 adds the source identity and effective timing to the key.
Rendered slices and their checksums live in work/<id>/slices/nv-<res>/. Changes to camera timing rebuild the affected
shots. Each unchanged slice can be reused after its integrity check.

Every slice is written by the same ffmpeg + NVENC command line, so all of them join by stream copy:
  footage  a slice that is only his footage (slices.json `ff`: camera full frame, or screen full frame with the face
           window still). Decoded and cropped on the GPU (NVDEC) straight from raw/cut.mp4 or raw/cam_cut.mp4, encoded
           by NVENC. A slice that needs scaling or the face window comes back to system memory once in between, for the
           same software lanczos and window composite as before; a 4K camera slice never leaves the card. No browser.
  reel     every designed slice whose face window does not move (slices.json `pg`, moves: false): ONE HyperFrames call
           renders them back to back without the window (`build.mjs --reel=`), then each is cut out of that file and
           gets its window from ffmpeg, as a footage slice does. One start-up for all of them instead of one each.
  page     a designed slice whose window moves or fades during it, or any designed slice of a project whose build.mjs
           has no reel mode yet: `build.mjs --range` + `hyperframes render` as before, then through the same encoder.
If the GPU decode stalls, fails or comes up short (it has hung on camera files before), the slice is built again with
software decode, still encoded by NVENC, so the format never changes. Footage runs first, then the browser.

Usage (from the project root):
  python templates/charcoal/build_kit/render_slices.py work/<id> --rev r2 [--res 4k] [--dry] [--jobs N] [--no-reel] [--background]
  python templates/charcoal/build_kit/render_slices.py work/<id> --rev pilot --partial     # a pilot: the sections written so far
  python templates/charcoal/build_kit/render_slices.py work/<id> --res 4k --candidate      # while he watches the loaded full review
  python templates/charcoal/build_kit/render_slices.py work/<id> --rev final --res 4k      # after his approval of it

--candidate makes the final's own join before the answer: 4K slices, mastered voice, full decode, loudness. It waits in
slices/candidates/ and never in out/. A final with exactly the same review, sources, slices, tools and ffmpeg publishes
those bytes after asking for the approval as always. Anything else is joined again. On by default on
Windows, off elsewhere unless CLAUDE_EDIT_FINAL_CANDIDATE=1 (never run there): off, --candidate only draws the 4K slices.

Writes work/<id>/out/<id>-<rev>.mp4 (slices stream-copied under the full voice track) and <id>-<rev>-chapters.txt.
  python templates/charcoal/build_kit/render_slices.py work/<id> --warm [A B] [--res 4k|both] [--watch]     # tools/long_warm.py

--warm renders chapter copies that were called done (tools/chapter_done.py) ahead, in the background, for a later run to find.
--dry lists what would render and stops. --no-reel sends every designed slice through the page route. --background is
for when he is recording: idle priority and one ffmpeg job (a normal run cost a 60 fps NVENC capture 13% of its frames).
It takes tools/gpu_lock.py, so a second render (or a transcription) waits its turn. Before rendering it runs the project's tools/make_clips.py for the clips designed scenes show. A project made before
2026-11-11 whose build.mjs has no reel mode still renders, one HyperFrames call per designed slice. The software-only
renderer (no NVIDIA card, or a project with x264 slices already rendered) is render_slices_x264.py; its slices live in
slices/<res> and do not join with these (slices/nv-<res>).
"""
import tempfile
import argparse, contextlib, hashlib, json, math, os, queue, re, shutil, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

KIT = Path(__file__).resolve().parent
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'tools'))
import file_proof, finish, gpu_lock, qos_watch
import long_evidence as evidence
from long_cache import SliceCache
from long_clips import builder

PRIO = 0        # Windows process priority for every ffmpeg and HyperFrames call (--background sets idle)


def run(cmd, cwd, log, env=None):
    with open(log, 'ab') as f:
        return subprocess.run(cmd, cwd=cwd, stdout=f, stderr=subprocess.STDOUT, shell=isinstance(cmd, str), creationflags=PRIO, env=env).returncode

# One encoder for every slice (reports/2026-11-11-render-speed/part-2-gpu.md says how it was chosen): NVENC H.264, preset p4
# with an 8-frame look-ahead, constant quality. cq 19 for screen and designed slices, 17 for his camera full frame: each
# is at least as close to the source as libx264 crf 16 was (mean and worst-frame PSNR and SSIM, 1080p and 4K). The level
# and the rate ceiling are fixed per size: left alone, NVENC caps 1080p at its default level's bitrate, and a header that
# differs between slices would break the stream-copy join. Nothing else here may differ between slices.
def nvenc(K, cq=19):
    return ['-c:v', 'h264_nvenc', '-preset', 'p4', '-tune', 'hq', '-profile:v', 'high', '-rc', 'vbr', '-cq', str(cq), '-b:v', '0',
            '-rc-lookahead', '8', '-bf', '0', '-g', '250', *(['-level', '4.2', '-maxrate', '60M', '-bufsize', '120M'] if K == 1 else
                                                              ['-level', '5.1', '-maxrate', '240M', '-bufsize', '480M'])]


CQ_CAMERA = 17
TAGS = ['-colorspace:v', 'bt709', '-color_primaries:v', 'bt709', '-color_trc:v', 'bt709', '-color_range', 'tv',
        '-video_track_timescale', '15360', '-movflags', '+faststart']
# The reel is only an intermediate: encoded by NVENC so the CPU stays on frame capture, at a quality well above the slices'.
REEL_ARGS = '--gpu --crf 10'
CUTS = 5                    # designed slices cut out of a 1080p reel at once
REEL_FRAMES = 9000          # frames per HyperFrames call at most (5 min of designed slices): keeps a failed call affordable
# The three switches below are on by default only on Windows, where they were measured (2026-11-29); elsewhere each is off unless its
# variable is 1. Each =0 is the old path.
ON_HERE = '1' if sys.platform == 'win32' else '0'
# [2026-11-29, RENDER_SLICES_JOIN_FIRST] finish the ffmpeg cuts of one reel before the browser draws the next:
# reel 2 of a test ran at 16 frames a second beside reel 1's cuts, reel 1 at 27 alone.
JOIN_FIRST = os.environ.get('RENDER_SLICES_JOIN_FIRST', ON_HERE) != '0'   # [Chase, 2026-11-29: "Yes, turn them on"]; =0 is the old order
# [2026-11-29, RENDER_SLICES_MOVE_REEL] the moving-window slices (`page` below) as reels too:
# `build.mjs --move-reel=` lays them back to back in one page WITH the face window drawn by the browser as --range draws
# it, one HyperFrames call per REEL_FRAMES, and each slice is cut out of it with no window added. A project whose
# build.mjs has no --move-reel, or a call that fails, renders those slices one by one as before.
MOVE_REEL = os.environ.get('RENDER_SLICES_MOVE_REEL', ON_HERE) != '0'   # =0 renders each moving-window slice alone
# [2026-11-29, RENDER_SLICES_HF_ENV] HyperFrames 0.9.13 settings for every hyperframes call (reel, move reel, page): the
# design-god copy went 993 s -> 859 s with them, frames within the noise floor. They are read from HyperFrames' dist, not its
# documented options, and were only ever tried on Windows. A value already set in the environment is kept.
HF_ENV = {'HF_CAPTURE_PARALLEL_STREAM': 'true', 'PRODUCER_FORCE_SCREENSHOT': 'true', 'HF_CHROME_MEMORY_SAMPLER': 'false',
          'HYPERFRAMES_EXTRACT_CACHE_MAX_MB': '16384'}
HF_RUN_ENV = {**HF_ENV, **os.environ} if os.environ.get('RENDER_SLICES_HF_ENV', ON_HERE) != '0' else None   # None: inherit as before
# The fast route (2026-12-23, on by default on Windows, where it was measured): HyperFrames started through render_fast.mjs, each reel in
# its own working copy with only the clips its page names, and the next reel made ready while this one draws. Same frames.
# RENDER_SLICES_FAST=0 is the route before it. A reel the fast route does not finish is drawn again by that older route.
FAST = os.environ.get('RENDER_SLICES_FAST', ON_HERE) != '0'
# The review is drawn at 1080p, so he gets it as early as possible, and the 4K is drawn while he watches (--candidate).
# RENDER_SLICES_DRAW_4K=1 draws once, at 4K, and cuts the review from it: less work in all, but on an 18 minute video
# (2026-12-23, 183 scenes) he waited 23 minutes for the first review.
DRAW_4K = FAST and os.environ.get('RENDER_SLICES_DRAW_4K') == '1'
WORKERS = os.environ.get('RENDER_SLICES_WORKERS', '6')     # browsers per reel (measured)
HF_BIN = Path(__file__).resolve().parents[3] / 'node_modules' / 'hyperframes' / 'bin' / 'hyperframes.mjs'
BIG = 8 << 20               # an asset over this size is copied only when the reel's page names it


def jsround(x): return math.floor(x + 0.5)


def frames(p, scale=None, fps=30):
    """Miss absent or broken slices cheaply. A matching count alone can hide a wrong-resolution cache hit."""
    if not p.is_file() or not p.stat().st_size:
        return -1
    result = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-count_packets', '-show_entries',
                             'stream=width,height,r_frame_rate,nb_read_packets', '-of', 'json', str(p)],
                            capture_output=True, text=True)
    if not result.returncode:
        try:
            v = json.loads(result.stdout)['streams'][0]
            if scale is not None and (v['width'], v['height'], v['r_frame_rate']) != (1920 * scale, 1080 * scale, f'{fps}/1'):
                return -1
            return int(v['nb_read_packets'])
        except (KeyError, ValueError, IndexError, TypeError):
            pass
    return -1


def snapshot(job, FULL):
    """The page's tools as built, and the artwork's state. Reels copy their page much later, while others draw: an edit
    saved in between must not be drawn and kept under the keys of the page before it."""
    job.built = job.worker('built')
    shutil.copytree(FULL / 'tools', job.built / 'tools')
    job.art = artwork(FULL)


def artwork(FULL):
    """Size and write time of the assets the keys count (long_evidence.media). The render remakes assets/clips itself."""
    root = FULL / 'assets'
    return {p.relative_to(root).as_posix(): (p.stat().st_size, p.stat().st_mtime_ns) for p in root.rglob('*')
            if p.is_file() and p.relative_to(root).parts[0] != 'clips' and '.before-' not in p.name and p.name != 'face.cut.mp4'}


def steady(job, FULL):
    """After a working copy is made: it must hold the artwork the keys were made from."""
    art = getattr(job, 'art', None)
    if art is None: return
    now = artwork(FULL)
    if any(now.get(name) != state for name, state in art.items()):
        raise ValueError('artwork changed since this render started. Run it again.')


def tools_of(job, FULL):
    return (getattr(job, 'built', None) or FULL) / 'tools'


def worker_dir(job, FULL, i):
    """One independent working copy per browser, removed on exit."""
    w = job.worker(i)
    (w / 'compositions').mkdir(parents=True)
    for f in ('hyperframes.json', 'package.json', 'meta.json'):
        shutil.copy2(FULL / f, w / f)
    # The tools this render was planned with, not an edit made since: its slices are kept under those keys.
    shutil.copytree(tools_of(job, FULL), w / 'tools')
    # A hard link lets a worker write through to the project. Creating or removing
    # it also changes the source file's NTFS change time and forces large rehashes
    # on every later status poll. Only cache misses create a worker.
    shutil.copytree(FULL / 'assets', w / 'assets')
    steady(job, FULL)
    return w


def lean_dir(job, FULL, i):
    """A working copy without the big files; add_clips brings the ones a page names. Copies, never links (see worker_dir)."""
    w = job.worker(i)
    (w / 'compositions').mkdir(parents=True)
    for f in ('hyperframes.json', 'package.json', 'meta.json'):
        shutil.copy2(FULL / f, w / f)
    shutil.copytree(tools_of(job, FULL), w / 'tools')       # as planned, see worker_dir
    shutil.copytree(FULL / 'assets', w / 'assets',
                    ignore=lambda d, names: [n for n in names if (p := Path(d) / n).is_file() and p.stat().st_size > BIG])
    return w


def add_clips(w, FULL):
    """Copy the big files the built page names. Returns the others: render_fast.mjs fails the render if the page asks for one."""
    text = '\n'.join(p.read_text(encoding='utf8') for p in [w / 'index.html', *(w / 'compositions').glob('*.html')]).lower()
    want, left = [], []
    for p in (FULL / 'assets').rglob('*'):
        if p.is_file() and p.stat().st_size > BIG:
            rel = p.relative_to(FULL)
            # as a path or a string, with or without its ending. Anything cleverer is caught by the check in render_fast.mjs
            (want if re.search(rf'''[/"'`]{re.escape(p.stem.lower())}[."'`]''', text) else left).append(rel)
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda rel: shutil.copy2(FULL / rel, w / rel), (rel for rel in want if not (w / rel).exists())))
    return [rel.as_posix() for rel in left]


def fast_cmd(K, out):
    return ['node', '--import', (KIT / 'render_fast.mjs').as_uri(), str(HF_BIN), 'render', '--quiet', '--workers', WORKERS,
            *(['--resolution', '4k'] if K == 2 else []), *REEL_ARGS.split(), '-o', str(out)]


class Reel:
    """One reel on the fast route. The constructor builds its page and starts HyperFrames, which compiles, cuts the clip
    frames and then waits; draw() lets it draw and returns its exit code. stop() ends it and everything it started."""

    def __init__(self, job, FULL, i, flag, chunk, K, out, log):
        self.p = self.w = None
        try:
            w = self.w = lean_dir(job, FULL, i)
            self.gate, self.rc = w / '.draw', run(['node', 'tools/build.mjs', flag + ','.join(s['id'] for s in chunk)], w, log)
            if self.rc: return
            left = add_clips(w, FULL)
            if getattr(job, 'strict', False): job.unchanged()       # else the older route asks again, and stops the render
            steady(job, FULL)
            env = {**(HF_RUN_ENV or os.environ), 'CLAUDE_EDIT_RENDER_SOURCE': str(FULL), 'CLAUDE_EDIT_RENDER_GATE': str(self.gate),
                   'CLAUDE_EDIT_RENDER_PARENT': str(os.getpid()), 'CLAUDE_EDIT_RENDER_LEFT_OUT': json.dumps([x.lower() for x in left])}
            cmd = fast_cmd(K, out)
            with open(log, 'ab') as f:
                self.p = subprocess.Popen(cmd, cwd=w, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT, creationflags=PRIO, env=env)
        except Exception as exc:                # the older route still can
            self.rc = f'{type(exc).__name__}: {exc}'
            self.stop()

    def draw(self):
        if self.p is None: return self.rc or -1
        self.gate.touch()
        self.rc = self.p.wait()
        return self.rc

    def stop(self):
        """End what is still running and take the working copy away (gigabytes, when the reel has big clips)."""
        if self.p is not None and self.p.poll() is None:
            try:
                import psutil
            except ImportError:                 # optional: then Windows' own tool, or only HyperFrames itself
                if os.name == 'nt': subprocess.run(['taskkill', '/F', '/T', '/PID', str(self.p.pid)], capture_output=True)
                else: self.p.kill()
                self.p.wait()
            else:
                try:
                    top = psutil.Process(self.p.pid); tree = [*top.children(recursive=True), top]
                except psutil.Error:
                    tree = []
                for q in tree:
                    try: q.kill()
                    except psutil.Error: pass
                psutil.wait_procs(tree, timeout=10)
        for _ in range(20):             # a closing browser holds its folder for a moment
            if self.w is None or not self.w.exists(): return
            shutil.rmtree(self.w, ignore_errors=True)
            if self.w.exists(): time.sleep(.25)


class Waiting(Reel):
    """A reel for drawing ahead (tools/long_warm.py), in a working copy the caller made and takes away: built and compiled, it waits
    before its first frame. draw() and stop() as above."""

    def __init__(self, folder, ids, K, out, log):
        self.p = self.w = None
        self.folder, self.out, self.log, self.gate = folder, out, log, folder / '.draw'
        if log.exists(): log.unlink()
        self.rc = run(['node', 'tools/build.mjs', '--reel=' + ','.join(ids)], folder, log)
        if self.rc: return
        env = {**(HF_RUN_ENV or os.environ), 'CLAUDE_EDIT_RENDER_GATE': str(self.gate), 'CLAUDE_EDIT_RENDER_PARENT': str(os.getpid())}
        with open(log, 'ab') as f:
            self.p = subprocess.Popen(fast_cmd(K, out), cwd=folder, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT, creationflags=PRIO, env=env)


raw_time = evidence.raw_time


@contextlib.contextmanager
def whole(folder):
    """Draw stills aside and move them in complete: a stopped render never leaves half a picture under a name that is trusted."""
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder, prefix='.new-') as t:
        yield t
        for f in Path(t).iterdir():
            try: os.replace(f, folder / f.name)
            except PermissionError:             # another process drew the same picture first and an ffmpeg has it open
                if not (folder / f.name).exists(): raise


STILL_LOCKS = {}            # slices are cut side by side and often share a window: one draws it, the others wait


def facewin_stills(H, place, win, radius, K, edge=''):
    """The window's rings + shadow (full frame, transparent) and its rounded-corner mask, drawn once by headless Chrome."""
    tag = '-' + evidence.digest([win, radius, edge])[:10]   # a changed face.ring draws new stills
    d = H / 'slices' / '_facewin' / f'{K}x{tag}'
    ring, mask = d / f'ring-{place}.png', d / f'mask-{place}.png'
    with STILL_LOCKS.setdefault(str(ring), threading.Lock()):
        if ring.exists() and mask.exists(): return ring, mask
        with whole(d) as t:
            subprocess.run(['node', str(KIT / 'facewin_assets.mjs'), t, place, str(win['x']), str(win['y']), str(win['scale']), str(radius), str(K), edge],
                           check=True, capture_output=True)
    return ring, mask


def card_stills(H, FULL, card, K):
    """A card slice's page (everything but his footage) and the rounded mask of the footage, drawn once by headless Chrome."""
    page = evidence.inside(FULL, card['html'])
    name = hashlib.sha1(page.read_bytes() + card.get('assets', '').encode() + json.dumps([card[k] for k in ('x', 'y', 'w', 'h', 'r')]).encode()).hexdigest()[:12]
    d = H / 'slices' / '_cards' / f'{K}x'
    bg, mask = d / f'bg-{name}.png', d / f'mask-{name}.png'
    with STILL_LOCKS.setdefault(str(bg), threading.Lock()):
        if bg.exists() and mask.exists(): return bg, mask
        with whole(d) as t:
            subprocess.run(['node', str(KIT / 'card_assets.mjs'), str(page), t, name, *(str(card[k]) for k in ('x', 'y', 'w', 'h', 'r')), str(K)],
                           check=True, capture_output=True)
    return bg, mask


def slice_cmd(H, FULL, base, win, place, frame0, n, K, cfg, out, gpu, enc=None):
    """One slice. base = dict(file, ss, fps60, crop, h, size, codec): the picture under the window (footage, or a stretch
    of a rendered page). win = where the face window (assets/face.mp4, from frame `frame0`) goes on top, or None.
    gpu: decode, crop and scale on the card. The window itself is laid on in system memory either way (see below)."""
    W, Hh = 1920 * K, base['h'] * K
    card = base.get('card')            # his footage sits in a rounded rectangle on a still page (card_stills), not full frame
    if card: W, Hh = card['w'] * K, card['h'] * K            # the footage is scaled to the card, then laid on the page
    sw, sh = base['size']
    cmd = ['ffmpeg', '-v', 'error', '-y', '-nostats', '-progress', 'pipe:1']
    # a stretch cut out of a rendered page starts on its first frame's own time: without this ffmpeg repeats that frame
    chain = ['fps=30'] if base['fps60'] else ['setpts=PTS-STARTPTS']
    if gpu:
        cmd += ['-hwaccel', 'cuda', '-hwaccel_output_format', 'cuda']
        if base['crop']:
            # The crop is done by the decoder (NVDEC): `crop` on hardware frames + scale_cuda gave a wrong region in ffmpeg
            # 8.0.1. Even numbers, as the software crop filter rounds them for 4:2:0.
            x, y, w, h = base['crop']; x, y = x // 2 * 2, y // 2 * 2
            cmd += ['-c:v', base.get('codec', 'h264') + '_cuvid', '-crop', f'{y}x{sh - y - h}x{x}x{sw - x - w}']
    elif base['crop']:
        chain.append('crop={2}:{3}:{0}:{1}'.format(*base['crop']))
    cmd += ['-ss', f"{base['ss']:.4f}", '-i', str(base['file'])]
    scaled = bool(base['crop']) or (sw, sh) != (W, Hh)
    oncard = gpu          # are the frames still on the card at this point of the chain?
    if scaled:
        # Scaling is done by the same software lanczos as before, also on the GPU route: scale_cuda is not as faithful
        # (4K screen slice against the source: 43.9 dB with its best mode, 45.9 dB with software lanczos; its lanczos and
        # bicubic also speckle small text when shrinking). So a slice that needs scaling leaves the card after decode + crop.
        if gpu: chain += ['hwdownload', 'format=nv12']; oncard = False
        chain += [f'scale={W}:{Hh}:flags=lanczos', 'setsar=1']
    if base['h'] != 1080:
        if oncard: chain += ['hwdownload', 'format=nv12']; oncard = False
        chain.append(f"pad={W}:{1080 * K}:0:{(1080 - base['h']) // 2 * K}:color=0x0d0d0c")
    if not oncard: chain.append('tpad=stop_mode=clone:stop_duration=1')  # a source that ends a frame early holds its last frame
    pre, nin = '', 1                    # filters that make [0:v]'s chain into the full frame; next free input index
    if card:
        bgf, cmask = card_stills(H, FULL, card, K)
        cmd += ['-loop', '1', '-framerate', '30', '-i', str(bgf), '-i', str(cmask)]
        if oncard: chain += ['hwdownload', 'format=nv12']; oncard = False
        pre = (f"[0:v]{','.join(chain + ['format=yuv444p'])}[c0];"
               f"[2:v]scale={W}:{Hh}:flags=lanczos,format=gray[cm];[c0][cm]alphamerge=eof_action=repeat[cv];"
               f"[1:v]scale={1920 * K}:{1080 * K}:flags=lanczos:out_color_matrix=bt709:out_range=tv,format=yuv420p[pg];"
               f"[pg][cv]overlay={card['x'] * K}:{card['y'] * K}:format=yuv420:eof_action=repeat[cbase];")
        nin, W = 3, 1920 * K
    sysmem = not oncard or bool(win)                             # does the encoder get its frames from system memory?
    if card and not win:
        cmd += ['-filter_complex', pre + '[cbase]format=yuv420p[v]', '-map', '[v]']
    elif not win:
        if sysmem: chain.append('format=yuv420p')
        if chain: cmd += ['-vf', ','.join(chain)]
    else:
        # The window is laid on in system memory, on the window's own rectangle only. overlay_cuda (ffmpeg 8.0.1) cannot be
        # trusted with it: now and then it blends a window frame that is already being overwritten (a ghost window for one
        # frame, measured), and it hands the encoder frames padded to 1088 / 2176 rows. So a GPU slice comes back from the
        # card once, finished except for the window (hwdownload); measured cost at 4K: none.
        w, h = jsround(480 * win['scale']) * K, jsround(600 * win['scale']) * K
        x, y = jsround(win['x'] * K), jsround(win['y'] * K)
        ring, mask = facewin_stills(H, place, win, cfg['face']['radius'], K, cfg['face'].get('ring', ''))
        # the ring still is the whole frame; only the box around the window holds anything (rings 5 px, shadow under 100 px)
        m = math.ceil(120 * win['scale'] * K)
        bx, by = max(0, (x - m) // 2 * 2), max(0, (y - m) // 2 * 2)
        bw, bh = min(W, (x + w + m + 1) // 2 * 2) - bx, min(1080 * K, (y + h + m + 1) // 2 * 2) - by
        # the page shows face frame (slice's first frame + k) on output frame k: seek face.mp4 to that exact frame
        cmd += ['-ss', f"{max(0, frame0 / 30 - 0.008):.4f}", '-i', str(FULL / 'assets' / 'face.mp4'), '-i', str(ring), '-i', str(mask)]
        if oncard: chain += ['hwdownload', 'format=nv12']
        head = pre + '[cbase]format=yuv420p[bg0];' if card else f"[0:v]{','.join(chain + ['format=yuv420p'])}[bg0];"
        fc = (head +
              # ring and mask are single frames: decoded once, repeated by the filters that use them
              f"[{nin + 1}:v]scale={W}:{1080 * K}:flags=lanczos,crop={bw}:{bh}:{bx}:{by},format=yuva444p,scale=out_color_matrix=bt709:out_range=tv[ring];"
              f"[bg0][ring]overlay={bx}:{by}:format=yuv420:eof_action=repeat[bg];"
              f"[{nin}:v]setpts=PTS-STARTPTS,scale={w}:{h}:flags=lanczos,format=yuv444p[f0];"
              f"[{nin + 2}:v]scale={w}:{h}:flags=lanczos,format=gray[m];"
              f"[f0][m]alphamerge=eof_action=repeat[face];"
              f"[bg][face]overlay={x}:{y}:format=yuv420:eof_action=pass,format=yuv420p[v]")
        cmd += ['-filter_complex', fc, '-map', '[v]']
    return cmd + ['-frames:v', str(n), '-r', '30', '-an', *(enc or nvenc(K, base.get('cq', 19))), *TAGS] + (['-pix_fmt', 'yuv420p'] if sysmem else []) + [str(out)]


def footage_base(H, f, holds):
    src = H / 'raw' / ('cut.mp4' if f['src'] == 'screen' else 'cam_cut.mp4')
    return dict(file=src, ss=evidence.footage_start(f, holds, evidence.long_keys.fps_of(H)), fps60=True, crop=None if tuple(f['crop']) == (0, 0, 3840, 2160) else f['crop'],
                h=f['h'], size=(3840, 2160), codec='h264', cq=CQ_CAMERA if f['src'] == 'cam' else 19, card=f.get('card'))


def run_watched(cmd, cwd, log, stall=25, first=60):
    """Run ffmpeg (-progress pipe:1); kill it when no new frame arrives for `stall` s (`first` s before the first one).
    Returns the exit code, -9 when it was killed for stalling."""
    with open(log, 'ab') as lf:
        lf.write((' '.join(map(str, cmd)) + '\n').encode()); lf.flush()
        p = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=lf, creationflags=PRIO)
        st = {'n': 0, 't': time.time()}

        def reader():
            for line in p.stdout:
                if line.startswith(b'frame='):
                    try: k = int(line[6:])
                    except ValueError: continue
                    if k > st['n']: st['n'], st['t'] = k, time.time()
        th = threading.Thread(target=reader, daemon=True); th.start()
        while p.poll() is None:
            time.sleep(0.2)
            if time.time() - st['t'] > (stall if st['n'] else first):
                p.kill(); p.wait(); lf.write(b'STALLED: no new frame, killed\n'); return -9
        th.join(timeout=2)
        return p.returncode


def make_slice(H, FULL, s, base, win, place, K, cfg, tmp, log, gpu=True):
    """One finished slice in `tmp`. Returns (ok, frames, which route, exit code)."""
    how = 'gpu'; rc = -1; n = s['frames']
    if gpu:
        rc = run_watched(slice_cmd(H, FULL, base, win, place, s['frame0'], n, K, cfg, tmp, True), FULL, log)
    if rc != 0 or frames(tmp, K, 30) != n:       # stalled, failed, or short: software decode and filters
        how = 'cpu decode (gpu route: rc %d, %d frames)' % (rc, frames(tmp, K, 30)) if gpu else 'cpu decode'
        rc = run_watched(slice_cmd(H, FULL, base, win, place, s['frame0'], n, K, cfg, tmp, False), FULL, log, stall=90, first=120)
    got = frames(tmp, K, 30)
    return rc == 0 and got == n, got, how, rc


def page_base(file, first_frame, K):
    """A stretch of a rendered page, from `first_frame` of that file."""
    return dict(file=file, ss=max(0, (first_frame - 0.5) / 30), fps60=False, crop=None, h=1080, size=(1920 * K, 1080 * K))


def draw_reel(w, ids, out, res, log):
    """Designed scenes back to back in one HyperFrames render, without the face window."""
    if log.exists(): log.unlink()
    rc = run(['node', 'tools/build.mjs', '--reel=' + ','.join(ids)], w, log)
    if not rc and FAST and HF_BIN.is_file():
        if not run(fast_cmd(2 if res else 1, out), w, log, HF_RUN_ENV): return 0
        out.unlink(missing_ok=True)         # the ordinary command still can
    return rc or run(f"npx hyperframes render --quiet{f' --resolution {res}' if res else ''} {REEL_ARGS} -o \"{out}\"", w, log, HF_RUN_ENV)


# AAC can overshoot a pre-encode limiter. Reserve headroom while targeting
# the card's -1 dBTP ceiling on the actual file.
VOICE_LIMITER_DBTP = -1.8


def measure(path, decode=False):
    """The final run decodes the joined video and measures the encoded voice in the same pass."""
    cmd = ["ffmpeg", "-nostats", "-xerror", "-hide_banner", "-i", str(path)]
    if decode:
        cmd += ["-map", "0:v:0", "-map", "0:a:0", "-fps_mode", "passthrough"]
    cmd += ["-af", f"loudnorm=I=-14:TP={VOICE_LIMITER_DBTP}:LRA=11:print_format=json", "-f", "null", "-"]
    report = subprocess.run(cmd, check=True, capture_output=True, text=True).stderr
    result = json.loads(report[report.rindex("{"):report.rindex("}") + 1])
    if not all(math.isfinite(float(result[k])) for k in ("input_i", "input_tp")):
        raise ValueError("missing or non-measurable final audio")
    return result


def voice_options(voice, total, fps, *, final, precise):
    """Match the final audio sample to the picture, including an incomplete AAC packet."""
    # Preserve legacy review muxing. New 30 fps projects have a 48 kHz AAC-LC voice.
    # A pilot can cut through an AAC packet. Limit that packet's presentation time
    # without re-encoding any speech, including on the software-only route.
    samples = round(total * 48000 / fps)
    end = (["-t", f"{total / fps:.9f}", "-movie_timescale", "48000"] if precise
           else ["-t", f"{total / fps:.4f}"])
    acodec = ["-c:a", "copy"]
    if precise and not final:
        # Keep inner packets intact so a timestamp problem remains observable.
        boundary = fr"if(gte(PTS+1024\,{samples})\,{samples}-PTS\,DURATION)"
        acodec += ["-bsf:a", "setts=duration=" + boundary]
    loudness = {}
    if final:
        j = measure(voice)
        ln = (f"loudnorm=I=-14:TP={VOICE_LIMITER_DBTP}:LRA=11:measured_I={j['input_i']}:measured_TP={j['input_tp']}"
              f":measured_LRA={j['input_lra']}:measured_thresh={j['input_thresh']}:offset={j['target_offset']}:linear=true")
        ln += f",{finish.SAMPLE_CLOCK},atrim=end_sample={samples}"
        acodec = ["-af", ln, "-ar", "48000", "-c:a", "aac", "-b:a", "256k"]
        loudness = {"input_lufs": float(j["input_i"]), "target_lufs": -14, "target_dbtp": -1,
                    "limiter_dbtp": VOICE_LIMITER_DBTP}
    return [*acodec, *end], loudness


def write_chapters(job, path):
    retime = evidence.read(job.home / "full/tools/retime.json", [])
    secs = evidence.read(job.home / "full/tools/sections.json")["sections"]
    rows = []
    for sec in secs:
        start = sec["start"]
        t = int(start + sum(add for at, add in retime if start > at + 1e-6))
        stamp = f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60}:{t % 60:02d}"
        rows.append(f"{stamp} {sec['title']}\n")
    path.write_text("".join(rows), encoding="utf8")
    return path


def check_loudness(loudness):
    print(f"final {loudness['lufs']} LUFS, true peak {loudness['dbtp']} dBTP", flush=True)
    if (abs(loudness["lufs"] - loudness["target_lufs"]) > 1
            or loudness["dbtp"] > loudness["target_dbtp"]):
        raise ValueError("the encoded master missed the loudness or true peak limit. "
                         "Check the voice and limiter before retrying the join.")


def publish_ready(job, found, proofs):
    """His answer arrived for a join that was finished, decoded and measured while he watched. Same bytes, new name.
    publish() asks for the approval, the sources and the review file exactly as it does after a fresh join."""
    folder, data = found
    video = folder / "candidate.mp4"
    print(f"the prepared 4K join matches this review: publishing {folder.name}", flush=True)
    check_loudness(data["loudness"])
    job.record["audio_clock"] = data["audio_clock"]
    job.out.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=job.out.parent, prefix=".join-") as tmp:
        out = Path(tmp) / job.out.name
        job.carry.add(video)
        os.link(video, out)
        job.carry.stamp()
        chapters = write_chapters(job, Path(tmp) / job.chapters.name)
        job.publish(out, chapters, {k: data["output"][k] for k in evidence.SPECS}, proofs, data["loudness"])
    evidence.drop_candidates(job.home)


def join(job, slices, store, fps, cache):
    """One delivery path for NVENC and x264. Only a complete, measured join leaves staging."""
    if job.candidate and job.why:
        print(f"{len(slices)} slices at 4K are ready. No final candidate: {job.why}", flush=True)
        return
    voice = job.home / "full/assets/voice.m4a"
    total = sum(s["frames"] for s in slices)
    master = job.final or job.candidate          # a candidate is the final's own join, made before the answer
    proofs = []
    if master:
        for s in slices:
            proofs.append({"key": s["key"], "frames": s["frames"], **evidence.output_record(s["mp4"])})
    cache.check_join(slices, proofs)
    evidence.drop_unfinished_joins(job.out.parent)
    if master:
        found = job.ready(proofs)
        if found and job.final:
            publish_ready(job, found, proofs)
            print(f"published {job.out}: {total} frames\nchapter list: {job.chapters}", flush=True)
            return
        if found:
            print(f"this final candidate is already prepared: {found[0]}", flush=True)
            return
        if job.final:
            print("no prepared 4K join matches this review: joining now", flush=True)
    lst = store / f"list-{job.rev}.txt"
    lst.write_text("".join(f"file '{s['mp4'].name}'\n" for s in slices), encoding="utf8")
    precise = master or (cache.strict and fps == 30)
    audio, loudness = voice_options(voice, total, fps, final=master, precise=precise)
    job.out.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=job.out.parent, prefix=".join-") as tmp:
        out = Path(tmp) / job.out.name
        subprocess.run(["ffmpeg", "-v", "error", "-n", "-f", "concat", "-safe", "1", "-i", str(lst),
                        "-i", str(voice), "-map", "0:v", "-map", "1:a", "-c:v", "copy", *audio,
                        "-movflags", "+faststart", str(out)], check=True)
        # Four readers of one finished file: they only share the disk cache. Results are judged in the usual order.
        with ThreadPoolExecutor(4) as pool:
            probed = pool.submit(evidence.probe, out)
            clock = pool.submit(finish.picture_clock, out, total, fps) if precise else None
            hashed = pool.submit(evidence.sha, out) if file_proof.store() else None
            decoded = pool.submit(measure, out, decode=True) if master else None
        measured = probed.result()
        if precise:
            job.record["audio_clock"] = clock.result()
            if master:
                loudness["audio_clock"] = job.record["audio_clock"]
        if hashed: hashed.result()               # publish() asks for it again and finds the proof
        cache.check_join(slices, proofs)
        if master:
            actual = decoded.result()
            loudness.update(lufs=float(actual["input_i"]), dbtp=float(actual["input_tp"]))
            check_loudness(loudness)
            for s, proof in zip(slices, proofs):
                st = s["mp4"].stat()
                if (st.st_size, st.st_mtime_ns) != (proof["size"], proof["mtime_ns"]):
                    raise ValueError("slice changed during join")
        if job.candidate:
            folder = job.keep_candidate(out, measured, proofs, loudness)
            print(f"final candidate ready: {total} frames, joined, decoded and measured, waiting for the approval of "
                  f"{job.pic['file_sha256'][:16]} in {folder}", flush=True)
            return
        chapters = write_chapters(job, Path(tmp) / job.chapters.name)
        job.publish(out, chapters, measured, proofs, loudness)
    if job.final:                                # made for another review or an older build: 6 GB nobody will use
        evidence.drop_candidates(job.home)
    print(f"joined {job.out}: {total} frames\nchapter list: {job.chapters}", flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('run', help='work/<id>'); ap.add_argument('--rev', help='name of this render (not needed with --candidate)')
    ap.add_argument('--res', default='', choices=('', '4k'), help='hyperframes --resolution preset, e.g. 4k'); ap.add_argument('--dry', action='store_true')
    ap.add_argument('--jobs', type=int, default=0, help='ffmpeg slices at once (default: 2 of footage at 1080p, 3 at 4K, the measured best; at 1080p 5 cut out of a reel)')
    ap.add_argument('--no-reel', action='store_true', help='render every designed slice on its own (the page route)')
    ap.add_argument('--no-gpu-decode', action='store_true', help='software decode and filters for every slice (still NVENC)')
    ap.add_argument('--background', action='store_true', help='he is recording: idle priority and one ffmpeg job (slower; see the report)')
    ap.add_argument('--partial', action='store_true', help='a pilot: only the first sections exist yet (joined under the start of the voice)')
    ap.add_argument('--candidate', action='store_true', help='while he watches: 4K slices plus the finished, measured join, kept aside until his approval of the review in the player')
    ap.add_argument('--workers', type=int, help="accepted and ignored: the old renderer's option (one HyperFrames call renders the reel)")
    ap.add_argument('--sentences', action='store_true', help='a full review with no full/tools/segments.json: one player beat per sentence')
    a = ap.parse_args()
    evidence.default_rev(ap, a)
    if a.background:
        global PRIO
        PRIO = 0x40 if os.name == 'nt' else 0; a.jobs = a.jobs or 1
    if not nvidia():
        # No NVIDIA encoder on this machine: the software renderer does the same job, slower, and takes run, --rev, --res and --dry.
        print('no NVIDIA encoder here: rendering in software with render_slices_x264.py', flush=True)
        soft = [sys.executable, str(Path(__file__).with_name('render_slices_x264.py')), a.run, '--rev', a.rev] + (['--res', a.res] if a.res else []) + (['--dry'] if a.dry else [])
        if a.partial: soft.append('--partial')
        if a.sentences: soft.append('--sentences')
        if a.candidate: soft.append('--candidate')
        if a.background: soft.append('--background')
        sys.exit(subprocess.run(soft).returncode)
    try:
        with evidence.Render(evidence.run_dir(a.run), a, 'nvenc') as job:
            render(a, job)
    except (ValueError, OSError, KeyError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))


def nvidia():
    """An ffmpeg with NVENC and an NVIDIA driver. Many ffmpeg builds list the encoder on a computer without the card."""
    return bool(shutil.which('nvidia-smi')) and 'h264_nvenc' in subprocess.run(['ffmpeg', '-hide_banner', '-encoders'], capture_output=True, text=True).stdout


def picture_sheet(a, job):
    """One sheet of picture faults after a 1080p review render. It only reports."""
    if 'final' not in a.rev and not a.res:
        tool = str(Path(__file__).with_name('picture_check.py'))
        code = subprocess.run([sys.executable, '-B', tool, str(job.out), '--project', str(job.home)]).returncode
        if code:                                        # it ends with 0 whatever it finds: anything else means that it stopped
            print(f'PICTURE CHECK DID NOT FINISH (exit code {code}, any error stands above). The film is made, but nothing has looked at '
                  f'all of its frames. Run it again: python -B "{tool}" "{job.out}" --project "{job.home}"', flush=True)


def render(a, job):
    H = job.home; FULL = H / 'full'
    cfg = json.loads((FULL / 'tools' / 'video.json').read_text()); FPS = cfg.get('fps', 30)
    if FPS != 30: sys.exit('this renderer is for 30 fps projects; use render_slices_x264.py --no-ff')
    K = {'': 1, '4k': 2}[a.res]
    # Footage is decoded from 4K on the card: more than two at once made each other slower at 1080p. Cutting a designed slice out of
    # a 1080p reel is mostly the start of a program, and the browser stands still meanwhile.
    cuts = a.jobs or (CUTS if K == 1 else 3)
    a.jobs = a.jobs or (2 if K == 1 else 3)
    slices = job.build()
    if not a.dry:
        if getattr(job, 'built', None) is None: snapshot(job, FULL)     # the build fell back to full/ itself
        else: job.art = artwork(FULL)
    job.prepare(slices, FPS)
    hp = FULL / 'tools' / 'holds.json'
    holds = json.loads(hp.read_text()) if hp.exists() else []
    store = H / 'slices' / f"nv-{a.res or '1080'}"; store.mkdir(parents=True, exist_ok=True)
    kind = lambda s: 'footage' if s.get('ff') else 'reel' if s.get('pg') and not s['pg']['moves'] and not a.no_reel else 'page'
    # Kept browser renders (reels/), found by the scene's pkey: {pkey: [reel file name, first frame, frames]}. A reel scene
    # whose page is here skips the browser and only gets its face window again (a re-cut, a moved window, a new ring).
    cache = SliceCache(store, K, FPS, frames)
    cache.reels.mkdir(exist_ok=True)
    cache.page_index()
    D, drawn = K, cache         # the scale the browser draws at, and the store that keeps its reels
    if DRAW_4K and K == 1 and all(s['pg'].get('pkey') for s in slices if kind(s) == 'reel'):
        D = 2; drawn = SliceCache(H / 'slices' / 'nv-4k', D, FPS, frames)
        drawn.page_index()
    todo = []
    if not a.dry: file_proof.warm(store / f"{s['key']}.mp4" for s in slices)
    for s in slices:
        s['kind'] = kind(s)
        if job.reuse(cache, s): continue
        if s['kind'] == 'reel' and s['pg'].get('pkey'):
            s['cached'], s['cached_at'] = job.cached_page(cache, s), K
            if not s['cached'] and D != K:
                s['cached'], s['cached_at'] = job.cached_page(drawn, s), D
            if s['cached']: s['kind'] = 'kept'
        todo.append(s)
    if D != K:
        need = sum(s['frames'] for s in todo if s['kind'] in ('reel', 'page'))
        free = shutil.disk_usage(H).free
        if need * 600_000 + (8 << 30) > free:       # a 4K reel is about 0.4 MB a frame
            print(f"{free / 2**30:.0f} GB free is too little to draw {need} frames at 4K: drawing this review at 1080p, the final will draw again", flush=True)
            D, drawn = K, cache
    reels, pidx = drawn.reels, drawn.pages
    count = lambda k: sum(s['kind'] == k for s in todo)
    print(f"{len(slices)} slices: {len(slices) - len(todo)} re-used, {count('footage')} footage + {count('reel')} reel + {count('page')} page to render, {count('kept')} from kept browser renders "
          f"({sum(s['frames'] for s in todo) / FPS:.0f} s of video)", flush=True)
    for s in todo:
        print(f"  {s['id']:10s} {s['start']:8.2f}-{s['end']:8.2f}  {s['kind']}", flush=True)
    if a.dry:
        return
    if D != K:
        drawn.reels.mkdir(parents=True, exist_ok=True)
        if count('reel') or count('page'): print('designed scenes are drawn at 4K, once for this review and the final', flush=True)
    # Only a fresh browser capture consumes clipTag files. A cached join, raw
    # footage or a kept reel must not rebuild clips at the other resolution.
    if ((count('reel') or count('page')) and (FULL / 'tools' / 'make_clips.py').exists()
            and json.loads((FULL / 'tools' / 'clips.json').read_text())):
        tool = str(builder(FULL)) if cache.strict else 'tools/make_clips.py'
        r = subprocess.run([sys.executable, tool], cwd=FULL, capture_output=True, text=True, env=job.clip_env(D))
        print('clips: ' + (r.stdout.strip().splitlines() or ['none'])[-1], flush=True)
        if r.returncode:
            sys.exit('make_clips.py failed, nothing rendered:\n' + (r.stdout + r.stderr)[-1500:])
    bad = []; t00 = time.time(); spent = {'footage': 0.0, 'capture': 0.0, 'cut': 0.0}
    # Windows can park a background app's helpers on the efficiency cores (HyperFrames' Chrome workers then take 2-3x as
    # long): mark this render's processes as not to be throttled. Not with --background, which is meant to give way.
    unthrottle = (lambda: None) if a.background else qos_watch.start()
    tasks = queue.Queue()           # (slice, base, win, place, route name): one ffmpeg each, `cuts` at a time, a.jobs of them footage
    lock = threading.Lock(); films = threading.Semaphore(max(1, a.jobs))

    def encode(s, base, win, place, route, K=K, cache=cache, mp4=None):
        store = cache.store; mp4 = mp4 or s['mp4']
        log = store / f"{s['id']}.log"; tmp = store / f"_{s['key']}.mp4"; t0 = time.time()
        ok, got, how, rc = make_slice(H, FULL, s, base, win, place, K, cfg, tmp, log, not a.no_gpu_decode)
        if ok: cache.publish(tmp, mp4, got)
        dt = time.time() - t0
        with lock:
            spent['footage' if route == 'footage' else 'cut'] += dt
            if not ok: bad.append(s['id'])
        print(f"{s['id']:10s} {got}/{s['frames']} frames  {dt:5.1f}s  {route:7s} {how:4s} {'ok' if ok else 'FAILED rc=' + str(rc)}", flush=True)

    def gpu_work():
        while True:
            t = tasks.get()
            try:
                if t is None: return
                with films if t[4] == 'footage' else contextlib.nullcontext(): encode(*t)
            except Exception as exc:
                with lock: bad.append(f"{t[0]['id']}: {exc}")
            finally:
                tasks.task_done()

    # The designed slices, in the order they are drawn: the reels, then the moving windows (as reels where the project can).
    def split(rows):
        chunks, cur = [], []
        for s in rows:
            if cur and sum(x['frames'] for x in cur) + s['frames'] > REEL_FRAMES: chunks.append(cur); cur = []
            cur.append(s)
        return chunks + [cur] if cur else chunks

    moving = [s for s in todo if s['kind'] == 'page']
    batch = MOVE_REEL and moving and '--move-reel=' in (FULL / 'tools' / 'build.mjs').read_text(encoding='utf8')
    calls = [('reel', i, ch) for i, ch in enumerate(split([s for s in todo if s['kind'] == 'reel']))]
    calls += [('mreel', i, ch) for i, ch in enumerate(split(moving) if batch else [])]
    paths = lambda name, i: (drawn.store / f'_{name}-{i}.mp4', drawn.store / f'{name}-{i}.log')
    FLAG = {'reel': '--reel=', 'mreel': '--move-reel='}
    fast = FAST and HF_BIN.is_file()
    maker, ready = ThreadPoolExecutor(1), {}
    job.strict = cache.strict

    def prepare(n):
        """Build call n's page and start its HyperFrames in the background. It waits before its first frame."""
        if fast and n < len(calls) and n not in ready:
            name, i, ch = calls[n]; out, log = paths(name, i)
            if log.exists(): log.unlink()
            ready[n] = maker.submit(Reel, job, FULL, n + 1, FLAG[name], ch, D, out, log)

    def browser_work():
        """The designed slices: reels first (one HyperFrames call per REEL_FRAMES of video), then any moving-window slice."""
        plain = []          # the older route's one working copy, made when something needs it

        def older(flag, ids, res, out, log):
            if not plain:
                plain.append(worker_dir(job, FULL, 0))
                if cache.strict: job.unchanged()
            rc = run(['node', 'tools/build.mjs', flag + ids], plain[0], log)
            return rc or run(f'npx hyperframes render --quiet{res} {REEL_ARGS} -o "{out}"', plain[0], log, HF_RUN_ENV)

        res = ' --resolution 4k' if D == 2 else ''
        pages = [] if batch else moving
        for n, (name, i, ch) in enumerate(calls):
            out, log = paths(name, i); want = sum(s['frames'] for s in ch); got, rc, why = -1, -1, ''
            prepare(n)
            reel = ready[n].result() if n in ready else None
            if JOIN_FIRST: tasks.join()
            t0 = time.time()
            drew = reel
            if reel:
                prepare(n + 1)          # the next one gets ready while this one draws
                rc = reel.draw(); got = frames(out, D, FPS)
                if rc or got not in (want, want + 1):
                    print(f"{name} {i + 1}: the fast route stopped (rc {rc}, {got}/{want} frames, {log.name}); drawing it the ordinary way", flush=True)
                    out.unlink(missing_ok=True); reel = None; why = ' ordinary route'
            elif log.exists(): log.unlink()
            if not reel:
                rc = older(FLAG[name], ','.join(s['id'] for s in ch), res, out, log); got = frames(out, D, FPS)
            if drew: maker.submit(drew.stop)
            dt = time.time() - t0; spent['capture'] += dt
            ok = rc == 0 and got in (want, want + 1)
            label = 'reel' if name == 'reel' else 'move reel'
            print(f"{label} {i + 1}/{sum(c[0] == name for c in calls)}: {len(ch)} slices, {got}/{want} frames  {dt:5.0f}s{why}  "
                  + ('ok' if ok else f'FAILED rc={rc}' + (', rendering them one by one' if name == 'mreel' else '')), flush=True)
            if not ok:
                if name == 'mreel': pages = pages + ch
                else:
                    with lock: bad.extend(s['id'] for s in ch)
                continue
            offset = 0
            if name == 'mreel':         # the window is in the picture already: nothing laid on
                for s in ch:
                    tasks.put((s, page_base(out, offset, D), None, None, 'mreel'))
                    if D != K: tasks.put((s, page_base(out, offset, D), None, None, 'mreel4k', D, drawn, drawn.store / f"{s['key']}.mp4"))
                    offset += s['frames']
                continue
            # Keep the browser render: a later run finds each scene in it by pkey (see `cached` above).
            kept = reels / (hashlib.sha1(','.join(s['pg'].get('pkey') or s['key'] for s in ch).encode()).hexdigest()[:16] + '.mp4')
            pages_in_reel = {}
            for s in ch:
                key = s['pg'].get('pkey')
                if key:
                    pages_in_reel[key] = [kept.name, offset, s['frames']]
                offset += s['frames']
            drawn.publish(out, kept, got, pages=pages_in_reel)
            pidx.update(pages_in_reel)
            drawn.save_index()
            offset = 0
            for s in ch:
                pg = s['pg']
                tasks.put((s, page_base(kept, offset, D), pg['win'], pg['place'], 'reel'))
                offset += s['frames']
        if JOIN_FIRST: tasks.join()
        res = f' --resolution {a.res}' if a.res else ''
        if pages and not plain:
            plain.append(worker_dir(job, FULL, 0))
            if cache.strict: job.unchanged()
        w = plain[0] if plain else None
        for s in pages:
            log = store / f"{s['id']}.log"; out = store / f"_page-{s['key']}.mp4"; t0 = time.time()
            if log.exists(): log.unlink()
            rc = run(['node', 'tools/build.mjs', f"--range={s['start']},{s['end']}", '--no-voice'], w, log)
            if rc == 0: rc = run(f'npx hyperframes render --quiet{res} {REEL_ARGS} -o "{out}"', w, log, HF_RUN_ENV)
            spent['capture'] += time.time() - t0
            if rc or frames(out, K, FPS) not in (s['frames'], s['frames'] + 1):
                with lock: bad.append(s['id'])
                print(f"{s['id']:10s} page render FAILED rc={rc}", flush=True); continue
            tasks.put((s, page_base(out, 0, K), None, None, 'page'))

    for s in todo:
        if s['kind'] != 'footage': continue
        f = s['ff']
        base = footage_base(H, f, holds)
        log = store / f"{s['id']}.log"
        if log.exists(): log.unlink()
        tasks.put((s, base, f['win'], f['place'], 'footage'))
    for s in todo:
        if s['kind'] != 'kept': continue
        log = store / f"{s['id']}.log"
        if log.exists(): log.unlink()
        tasks.put((s, page_base(s['cached'][0], s['cached'][1], s['cached_at']), s['pg']['win'], s['pg']['place'], 'kept'))
    # Footage first, then the browser: run together they fight for the CPU and the card and both crawl (measured at
    # 1080p: the reel took 609 s beside the footage jobs, 169 s on its own).
    gts = [threading.Thread(target=gpu_work) for _ in range(max(1, cuts))]
    [t.start() for t in gts]
    try:
        prepare(0)
        tasks.join()
        browser_work()
    finally:
        for f in ready.values():        # a call that never got to draw (an error, Ctrl-C) is still waiting
            try: f.result().stop()
            except Exception: pass
        maker.shutdown()
        for _ in gts: tasks.put(None)
        for t in gts: t.join()
        unthrottle()
    for folder in {store, drawn.store}:
        for pattern in ('_reel-*.mp4', '_page-*.mp4', '_mreel-*.mp4'):
            for f in folder.glob(pattern): f.unlink()
    if not bad:
        for c in {id(c): c for c in (cache, drawn)}.values():
            if a.partial:
                c.save_index()
            else:
                c.prune({s['pg']['pkey'] for s in slices if s.get('pg') and s['pg'].get('pkey')})
    if bad:
        sys.exit('failed slices: ' + ', '.join(sorted(bad)))
    if todo:
        print(f"rendered {len(todo)} slices in {time.time() - t00:.0f}s (browser capture {spent['capture']:.0f}s; ffmpeg job-seconds: "
              f"footage {spent['footage']:.0f}, cutting designed slices {spent['cut']:.0f})", flush=True)
    join(job, slices, store, FPS, cache)
    picture_sheet(a, job)


if __name__ == '__main__':
    import timesheet
    timesheet.start()
    if '--warm' in sys.argv:            # chapters rendered ahead in the background: takes the queue itself, and gives way
        import long_warm
        if not nvidia() and not {'-h', '--help'} & set(sys.argv): sys.exit('drawing ahead needs an NVIDIA card: render_slices_x264.py does not use what it draws')
        try: sys.exit(long_warm.main())
        except (ValueError, OSError) as exc: sys.exit(str(exc))
    if '--dry' in sys.argv or {'-h', '--help'} & set(sys.argv): main()
    else:
        with gpu_lock.held('long-form render ' + ' '.join(sys.argv[1:])[:60]): main()
