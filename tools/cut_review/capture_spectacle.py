"""Record the beats player's opening show (spectacle-player.js) to an mp4, frame exact.

  python tools/cut_review/capture_spectacle.py "http://localhost:4750/?capture" out.mp4 [--size 1920x1080] [--fps 30]
  python tools/cut_review/capture_spectacle.py "http://localhost:4750/?capture" stills/ --stills 1.0,2.5,4.4

Start the player first (`python -B tools/beat_review_v2/server.py work/<id>/v2/<look>`); `?capture` makes the page
prepare the show without playing it. For long-form add `&skin=wide` and `--size 1920x1080`. It opens the page in
headless Chrome (Edge when Chrome is missing; plain Chromium cannot play the H.264 camera copies), waits for the camera
frames, then draws the show one frame at a time and screenshots it. It changes nothing in the project.
"""
import argparse
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("url"); ap.add_argument("out")
    ap.add_argument("--size", default="1920x1080"); ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--stills", help="comma-separated times: write PNG stills there instead of a video")
    a = ap.parse_args()
    W, H = map(int, a.size.lower().split("x"))
    with sync_playwright() as p:
        b = None
        for ch in ("chrome", "msedge"):
            try:
                b = p.chromium.launch(channel=ch, headless=True); break
            except Exception:
                continue
        if not b:
            sys.exit("needs Chrome or Edge installed")
        pg = b.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)
        pg.goto(a.url); pg.wait_for_function("window.Spectacle && window.__spectacle", timeout=30000)
        pg.evaluate("Spectacle.whenThumbs(60000)")
        n = pg.evaluate("Spectacle.thumbs.list.filter(Boolean).length"); print(f"camera frames: {n}", flush=True)
        pg.evaluate("Spectacle.mount(window.__spectacle.model())")
        if a.stills:
            out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
            for t in [float(x) for x in a.stills.split(",")]:
                pg.evaluate(f"Spectacle.seek({t})"); pg.screenshot(path=str(out / f"t{t:05.2f}.png"))
            print(f"stills in {out}"); b.close(); return
        dur = pg.evaluate("Spectacle.DUR"); frames = int(round(dur * a.fps))
        ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(a.fps), "-c:v", "mjpeg", "-i", "-",
                               "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p", "-movflags", "+faststart", a.out],
                              stdin=subprocess.PIPE)
        for i in range(frames):
            pg.evaluate(f"Spectacle.seek({i / a.fps})")
            ff.stdin.write(pg.screenshot(type="jpeg", quality=93))
            if i % 60 == 0:
                print(f"{i}/{frames}", flush=True)
        ff.stdin.close(); ff.wait(); b.close()
        print(f"wrote {a.out} ({frames} frames)")


if __name__ == "__main__":
    main()
