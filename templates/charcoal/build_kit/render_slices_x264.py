"""Render and join a charcoal (16:9 long-form) video with libx264 on a machine without an NVIDIA card.
Software and GPU renders use separate caches.

A slice is one scene (a long face/screen shot is divided into pieces of about 22 s by kit.mjs shots()). A full
`node tools/build.mjs` writes full/tools/slices.json. V3 adds the source identity and effective timing to the key.
Rendered slices and their checksums live in work/<id>/slices/<res>/. Changes to camera timing rebuild the affected
shots. Each unchanged slice can be reused after its integrity check.

Two routes, chosen per slice:
  footage  ffmpeg reads the camera or screen in raw/cut.mp4 or raw/cam_cut.mp4. The camera can also appear in a
           stationary face window. A card uses the page background and mask captured once by headless Chrome.
           slices.json marks these `ff`.
           Measured 2026-11-11: about 137 fps at 1080p against 16-18 fps through HyperFrames, same picture
           (reports/2026-11-11-render-speed). The encoder settings are HyperFrames' own, so both kinds join by copy.
  page     everything else (designed scenes): `build.mjs --range` + `hyperframes render`, as before.

Usage (from the project root):
  python templates/charcoal/build_kit/render_slices_x264.py work/<id> --rev r2 [--workers 2] [--res 4k] [--dry] [--no-ff] [--partial] [--background]

Writes work/<id>/out/<id>-<rev>.mp4 (slices stream-copied under the full voice track) and <id>-<rev>-chapters.txt.
--dry lists what would render and stops. --no-ff sends every slice through the page route. It takes tools/gpu_lock.py, so a second
render waits its turn. The project needs the slice build (slices.json), which every project made from this kit has.
"""
import argparse, json, os, queue, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'tools'))
import file_proof, gpu_lock, qos_watch
import long_evidence as evidence

import render_slices
from render_slices import facewin_stills, frames, join, run, worker_dir
from long_cache import SliceCache
from long_clips import builder

raw_time = evidence.raw_time
# HyperFrames 0.9.13's encoder arguments (read from its running ffmpeg and the x264 options in a rendered slice).
# -video_track_timescale 15360 matters: with another timescale the joined file's timestamps are wrong.
X264 = ['-c:v', 'libx264', '-preset', 'medium', '-crf', '16', '-bf', '0',
        '-x264-params', 'aq-mode=3:aq-strength=0.8:deblock=1,1:colorprim=bt709:transfer=bt709:colormatrix=bt709']
TAGS = ['-colorspace:v', 'bt709', '-color_primaries:v', 'bt709', '-color_trc:v', 'bt709', '-color_range', 'tv',
        '-video_track_timescale', '15360', '-pix_fmt', 'yuv420p', '-movflags', '+faststart']


def ff_slice(H, FULL, s, K, cfg, holds, out, log):
    """One footage slice with ffmpeg: the footage full frame; for a screen, the face window (assets/face.mp4) on top."""
    f = s['ff']; n = s['frames']
    if f.get('card'):
        # Reuse the local card layout, mask and camera composite without requiring NVENC.
        base = render_slices.footage_base(H, f, holds)
        cmd = render_slices.slice_cmd(H, FULL, base, f.get('win'), f.get('place'), s['frame0'], n, K,
                                      cfg, out, False, enc=X264)
        return run(cmd, FULL, log)
    cx, cy, cw, ch = f['crop']
    src = H / 'raw' / ('cut.mp4' if f['src'] == 'screen' else 'cam_cut.mp4')
    # tpad: the very last slice can want a frame more than the raw file holds; repeat its last frame rather than fail
    pre = 'fps=30,tpad=stop_mode=clone:stop_duration=1,' + ('' if (cx, cy, cw, ch) == (0, 0, 3840, 2160) else f'crop={cw}:{ch}:{cx}:{cy},')
    cmd = ['ffmpeg', '-v', 'error', '-y', '-ss', f"{evidence.footage_start(f, holds, evidence.long_keys.fps_of(H)):.4f}", '-i', str(src)]
    top = (1080 - f['h']) // 2
    base = pre + f"scale={1920 * K}:{f['h'] * K}:flags=lanczos" + (f",pad={1920 * K}:{1080 * K}:0:{top * K}:color=0x0d0d0c" if f['h'] != 1080 else '')
    if not f['win']:
        cmd += ['-vf', base + ',format=yuv420p']
    else:
        w, h = round(480 * f['win']['scale']), round(600 * f['win']['scale'])
        ring, mask = facewin_stills(H, f['place'], f['win'], cfg['face']['radius'], K, cfg['face'].get('ring', ''))
        # the page shows face frame (slice's first frame + n) on output frame n: seek face.mp4 to that exact frame
        cmd += ['-ss', f"{max(0, s['frame0'] / 30 - 0.008):.4f}", '-i', str(FULL / 'assets' / 'face.mp4'), '-loop', '1', '-i', str(ring), '-loop', '1', '-i', str(mask)]
        fc = (f"[0:v]{base}[bg0];"
              f"[2:v]scale={1920 * K}:{1080 * K}:flags=lanczos,format=yuva444p,scale=out_color_matrix=bt709:out_range=tv[ring];"
              f"[bg0][ring]overlay=0:0:format=yuv420:shortest=0[bg];"
              f"[1:v]setpts=PTS-STARTPTS,scale={w * K}:{h * K}:flags=lanczos,format=yuv444p[f0];"
              f"[3:v]scale={w * K}:{h * K}:flags=lanczos,format=gray[m];"
              f"[f0][m]alphamerge[face];"
              f"[bg][face]overlay={f['win']['x'] * K}:{f['win']['y'] * K}:format=yuv420,format=yuv420p[v]")
        cmd += ['-filter_complex', fc, '-map', '[v]']
    cmd += ['-frames:v', str(n), '-r', '30', '-an', *X264, '-threads', '16', *TAGS, str(out)]
    return run(cmd, FULL, log)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('run', help='work/<id>'); ap.add_argument('--rev', help='name of this render (not needed with --candidate)'); ap.add_argument('--workers', type=int, default=2)
    ap.add_argument('--res', default='', choices=('', '4k'), help='hyperframes --resolution preset, e.g. 4k'); ap.add_argument('--dry', action='store_true')
    ap.add_argument('--no-ff', action='store_true', help='send every slice through the page route')
    ap.add_argument('--partial', action='store_true', help='render only the pilot sections')
    ap.add_argument('--background', action='store_true', help='recording mode, idle priority and one worker')
    ap.add_argument('--sentences', action='store_true', help='a full review with no full/tools/segments.json: one player beat per sentence')
    ap.add_argument('--candidate', action='store_true', help='while he watches: 4K slices plus the finished, measured join, kept aside until his approval of the review in the player')
    a = ap.parse_args()
    evidence.default_rev(ap, a)
    if a.background:
        render_slices.PRIO = 0x40 if os.name == 'nt' else 0
        a.workers = 1
    if a.workers < 1:
        ap.error('--workers must be positive')
    try:
        with evidence.Render(evidence.run_dir(a.run), a, 'x264') as job:
            render(a, job)
    except (ValueError, OSError, KeyError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))


def render(a, job):
    H = job.home; FULL = H / 'full'
    cfg = json.loads((FULL / 'tools' / 'video.json').read_text()); FPS = cfg.get('fps', 30)
    K = {'': 1, '4k': 2}[a.res]
    slices = job.build()
    job.prepare(slices, FPS)
    hp = FULL / 'tools' / 'holds.json'
    holds = json.loads(hp.read_text()) if hp.exists() else []
    store = H / 'slices' / (a.res or '1080'); store.mkdir(parents=True, exist_ok=True)
    cache = SliceCache(store, K, FPS, frames)
    if not a.dry: file_proof.warm(store / f"{s['key']}.mp4" for s in slices)
    pages, footage = queue.Queue(), queue.Queue()
    for s in slices:
        if not job.reuse(cache, s):
            (footage if s.get('ff') and not a.no_ff and FPS == 30 else pages).put(s)
    todo = list(footage.queue) + list(pages.queue)
    print(f"{len(slices)} slices: {len(slices) - len(todo)} re-used, {footage.qsize()} footage + {pages.qsize()} page to render "
          f"({sum(s['frames'] for s in todo) / FPS:.0f} s of video)", flush=True)
    for s in todo:
        print(f"  {s['id']:10s} {s['start']:8.2f}-{s['end']:8.2f}  {'footage' if s.get('ff') and not a.no_ff else 'page'}", flush=True)
    if a.dry:
        return
    # The clips the page route needs (kit.mjs clipTag), at this render's size: every clip with --no-ff, else only designed scenes'.
    if (not pages.empty() and (FULL / 'tools' / 'make_clips.py').exists()
            and json.loads((FULL / 'tools' / 'clips.json').read_text())):
        tool = str(builder(FULL)) if cache.strict else 'tools/make_clips.py'
        r = subprocess.run([sys.executable, tool] + (['--all'] if a.no_ff or FPS != 30 else []), cwd=FULL, capture_output=True, text=True,
                           env=job.clip_env(K))
        print('clips: ' + (r.stdout.strip().splitlines() or ['none'])[-1], flush=True)
        if r.returncode:
            sys.exit('make_clips.py failed, nothing rendered:\n' + (r.stdout + r.stderr)[-1500:])
    bad = []; t00 = time.time()
    unthrottle = (lambda: None) if a.background else qos_watch.start()

    def done(s, tmp, rc, t0, route):
        got = frames(tmp, K, FPS)
        if rc == 0 and got == s['frames'] + 1:      # one frame over: drop it without re-encoding
            t2 = tmp.with_suffix('.trim.mp4')
            subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(tmp), '-frames:v', str(s['frames']), '-c', 'copy', str(t2)], check=True)
            os.replace(t2, tmp); got = frames(tmp, K, FPS)
        ok = rc == 0 and got == s['frames']
        if ok:
            cache.publish(tmp, s['mp4'], got)
            seed = s['mp4'].with_suffix('.seed')
            if seed.exists(): seed.unlink()
        print(f"{s['id']:10s} {got}/{s['frames']} frames  {time.time() - t0:5.0f}s  {route:7s} {'ok' if ok else 'FAILED rc=' + str(rc)}", flush=True)
        if not ok: bad.append(s['id'])

    def footage_work():
        while True:
            try: s = footage.get_nowait()
            except queue.Empty: return
            log = store / f"{s['id']}.log"; t0 = time.time()
            if log.exists(): log.unlink()
            tmp = store / f"_{s['key']}.mp4"
            done(s, tmp, ff_slice(H, FULL, s, K, cfg, holds, tmp, log), t0, 'footage')

    def page_work(i):
        w = None
        while True:
            try: s = pages.get_nowait()
            except queue.Empty: return
            if w is None:
                w = worker_dir(job, FULL, i)
                if cache.strict: job.unchanged()
            log = store / f"{s['id']}.log"; t0 = time.time()
            if log.exists(): log.unlink()
            tmp = store / f"_{s['key']}.mp4"
            rc = run(['node', 'tools/build.mjs', f"--range={s['start']},{s['end']}"], w, log)
            if rc == 0:
                rc = run(f'npx hyperframes render --quiet{" --resolution " + a.res if a.res else ""} -o "{tmp}"', w, log)
            done(s, tmp, rc, t0, 'page')

    # Propagate worker errors. A failed thread cannot leave an old slice eligible for a join.
    from concurrent.futures import ThreadPoolExecutor
    try:
        with ThreadPoolExecutor(max_workers=1 if a.background else 2) as pool:
            for task in [pool.submit(footage_work) for _ in range(min(2, footage.qsize()))]:
                task.result()
        with ThreadPoolExecutor(max_workers=a.workers) as pool:
            for task in [pool.submit(page_work, i + 1) for i in range(min(a.workers, pages.qsize()))]:
                task.result()
    finally:
        unthrottle()
    if bad:
        sys.exit('failed slices: ' + ', '.join(sorted(bad)))
    if todo:
        print(f'rendered {len(todo)} slices in {time.time() - t00:.0f}s', flush=True)
    join(job, slices, store, FPS, cache)
    render_slices.picture_sheet(a, job)


if __name__ == '__main__':
    if '--dry' in sys.argv: main()
    else:
        with gpu_lock.held('long-form render ' + ' '.join(sys.argv[1:])[:60]): main()
