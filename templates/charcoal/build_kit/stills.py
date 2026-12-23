#!/usr/bin/env python3
"""Stills of built scenes in a second or two, right after a build, however many people ask at once.

  python -B templates/charcoal/build_kit/stills.py work/<id>/full-A --scenes hk-open,hk-chart   25%, 60% and 95% of each scene
  python -B templates/charcoal/build_kit/stills.py work/<id>/full-A --changed                   scenes that changed since their last still
  python -B templates/charcoal/build_kit/stills.py work/<id>/full-A --strip hk-open             12 even frames of one scene: judge the motion
  python -B templates/charcoal/build_kit/stills.py work/<id>/full --at 12.5,31                  exact seconds of the video
  python -B templates/charcoal/build_kit/stills.py work/<id>/full --all                         every scene

Also: --at-pct 10,50 (other places in the scene, with --scenes, --changed or --all), --frames 8 (of a strip), --out DIR,
--cell 640 (smaller pictures on the sheets), --as-built (sources changed since the build: show the old build anyway).

Writes full-size PNGs and labelled sheets (four stills of 1100 px on each) to <project>/.hyperframes/stills/<run>/, and
prints one line per still: scene, place, second, file, what he says there with the current word in [brackets].
Read the sheets first; open a PNG when a detail needs its full size.

The pictures come from HyperFrames' own snapshot code in browsers that stay open for ten minutes after the last call. Only
the scenes asked for are on the page, on the whole video's clock with the ground and the face window. A page is opened
fresh every time, so what you see is what is on disk now. If that route is not available the ordinary `hyperframes
snapshot` runs instead and the output says so. This is the default on Windows, where it was measured. Elsewhere, and with
CLAUDE_EDIT_FAST_STILLS=0, the ordinary command always runs; =1 turns the fast route on (never run on macOS or Linux).
"""
import argparse
import hashlib
from html import unescape
import http.client
from itertools import islice, takewhile
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.parse import unquote

from chapter_scope import current_slices, is_selection

KIT = Path(__file__).resolve().parent
ROOT = KIT.parents[2]
HF = ROOT / "node_modules" / "hyperframes"
SERVER, ENGINE = KIT / "stills_server.mjs", KIT / "stills_engine.mjs"
FPS = 30
PLACES = (25, 60, 95)
HOST = re.compile(r'<div id="([\w.-]+)" class="scene" data-composition-id="\1" data-composition-src="compositions/\1\.html" [^>]*></div>')
HOST_TIME = re.compile(r'data-start="([\d.]+)" data-duration="([\d.]+)"')
KEEP_RUNS = 40


def fast():
    return os.environ.get("CLAUDE_EDIT_FAST_STILLS", "1" if sys.platform == "win32" else "0") != "0"


# ---- what to shoot ----
def clocks(project):
    page = (project / "index.html").read_text(encoding="utf8")
    rows = []
    for m in HOST.finditer(page):
        t = HOST_TIME.search(m[0])
        if t:
            rows.append({"id": m[1], "start": float(t[1]), "end": float(t[1]) + float(t[2])})
    return page, rows


def still(scene, frame, first, count, label):
    t = round(frame / FPS, 6)
    return {"scene": scene, "time": t, "local": (frame - first) / FPS, "label": label, "name": f"{scene}_{label.replace('%', '').replace(' ', '-')}.png"}


def scene_frames(row):
    a = row["frame0"] if "frame0" in row else -int(-row["start"] * FPS // 1)
    n = row["frames"] if "frames" in row else max(1, round(row["end"] * FPS) - a)
    return a, n


def at_places(row, places):
    a, n = scene_frames(row)
    out, used = [], set()
    for p in places:
        f = a + min(n - 1, int(n * p / 100))
        if f not in used:
            used.add(f)
            out.append(still(row["id"], f, a, n, f"{p:g}%"))
    return out


def strip(row, frames):
    a, n = scene_frames(row)
    k = min(frames, n)
    picks = sorted({a + round(i * (n - 1) / max(1, k - 1)) for i in range(k)})
    return [still(row["id"], f, a, n, f"strip {i + 1:02d}") for i, f in enumerate(picks)]


def at_seconds(times, rows):
    out = []
    for t in times:
        row = next((r for r in reversed(rows) if r["start"] - 1e-6 <= t < r["end"] + 1e-6), None)
        s = f"{t:.3f}".rstrip("0").rstrip(".")
        out.append({"scene": row["id"] if row else "", "time": t, "local": t - row["start"] if row else t, "label": "", "name": f"{row['id'] + '_' if row else ''}at-{s}s.png"})
    return out


# ---- which scenes changed since their last still ----
def stamp(path):
    try:
        s = path.stat()
        return [s.st_size, s.st_mtime_ns]
    except OSError:
        return None


def fingerprints(project, page, rows, only=None):
    """The scene's own page, the pictures and clips it names, its length, the face window over it and what every scene shares.
    Its place in the video is left out: a pause added earlier moves a scene without changing it."""
    moves = []                                            # the window's steps: second (None when not a number), text, length, what it sets
    for x in page.splitlines():
        if x.lstrip().startswith("tl.") and "#ground" not in x:
            t = re.search(r",\s*([\d.]+)\);$", x)
            body = x[:t.start()] if t else x
            run = re.search(r"\bduration: ?([\d.]+)", body)
            what = body.split("{", 1)
            moves.append((float(t[1]) if t else None, body, float(run[1]) if run else 0, what[0] + ",".join(re.findall(r"(\w+):", what[-1]))))
    shared = HOST.sub("", page)
    shared = re.sub(r'<pre id="ground">.*?</pre>', "", shared, flags=re.S)
    shared = re.sub(r"^\s*(//|tl\.|main\.).*$", "", shared, flags=re.M)
    shared = re.sub(r"<!--.*?-->", "", shared, flags=re.S)
    shared = re.sub(r'data-(duration|media-start)="[\d.]+"', "", shared)
    media, out = {}, {}

    def files(text):
        names = sorted({*re.findall(r"(?:assets|writer-clips)/[\w./%@+~-]+", text),
                        *(unescape(n) for n in re.findall(r"""["'(]((?:assets|writer-clips)/[^"'<>\n?#]*?)["')]""", text))})      # names with spaces too
        for n in names:
            if n not in media:
                media[n] = stamp(project / unquote(n))
        return [[n, media[n]] for n in names]

    shared = hashlib.sha256(json.dumps([shared, files(shared), [m[1] for m in moves if m[0] is None]]).encode("utf8")).hexdigest()
    moves = sorted((m for m in moves if m[0] is not None), key=lambda m: m[0])
    before, moving, k = {}, [], 0
    for row in sorted(rows, key=lambda r: r["start"]):
        a, b = row["start"], row["end"]
        while k < len(moves) and moves[k][0] <= a + 1e-3:
            before[moves[k][3]] = moves[k]
            moving.append(moves[k])
            k += 1
        moving = [m for m in moving if m[0] + m[2] > a + 1e-3]
        if only is not None and row["id"] not in only:
            continue
        text = (project / "compositions" / f"{row['id']}.html").read_text(encoding="utf8")
        # a step that is still moving when the scene begins counts with its place, a finished one only with its result
        during = [[round(m[0] - a, 2), m[1]] for m in moving + list(takewhile(lambda m: m[0] < b - 1e-3, islice(moves, k, None)))]
        raw = json.dumps([text, round(b - a, 2), sorted(m[1] for m in before.values()), during, files(text), shared])
        out[row["id"]] = hashlib.sha256(raw.encode("utf8")).hexdigest()
    return {r["id"]: out[r["id"]] for r in rows if r["id"] in out}


def last_file(project, scene):
    return project / ".hyperframes" / "stills" / "last" / f"{scene}.txt"


def remember(project, prints, scenes):
    for s in scenes:
        path = last_file(project, s)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(f".{os.getpid()}")
        tmp.write_text(prints[s], encoding="ascii")
        os.replace(tmp, path)


def changed(project, prints):
    def old(s):
        try:
            return last_file(project, s).read_text(encoding="ascii")
        except OSError:
            return None
    return [s for s in prints if prints[s] != old(s)]


# ---- what he says there ----
class Words:
    def __init__(self, project):
        try:
            rows = json.loads((project / "assets" / "words.json").read_bytes())
            self.rows = [(str(r[0]), float(r[1]), float(r[2])) if isinstance(r, list) else (str(r.get("word", r.get("text"))), float(r["start"]), float(r["end"])) for r in rows]
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError):
            self.rows = []

    def at(self, t, around=6):
        if not self.rows:
            return ""
        i = max((k for k, r in enumerate(self.rows) if r[1] <= t + 1e-6), default=None)
        if i is None:
            return ""
        out = [w for w, *_ in self.rows[max(0, i - around):i + around + 1]]
        k = i - max(0, i - around)
        if t <= self.rows[i][2] + 0.25:
            out[k] = f"[{out[k]}]"
        else:
            out[k] += " [pause]"
        return " ".join(out)


# ---- the warm route ----
class Unavailable(Exception):
    pass


def server_key():
    pkg = (HF / "package.json").stat()
    env = sorted((k, v) for k, v in os.environ.items() if k.startswith(("CLAUDE_EDIT_STILLS_", "PRODUCER_", "HYPERFRAMES_")))
    raw = [str(ROOT), pkg.st_size, pkg.st_mtime_ns, SERVER.read_text(encoding="utf8"), ENGINE.read_text(encoding="utf8"), env]
    return hashlib.sha256(json.dumps(raw).encode("utf8")).hexdigest()[:16]


class Warm:
    def __init__(self):
        self.home = Path(tempfile.gettempdir()) / "claude-edit-stills"
        self.home.mkdir(parents=True, exist_ok=True)
        self.state = self.home / f"{server_key()}.json"

    def where(self):
        try:
            return json.loads(self.state.read_bytes())
        except (OSError, ValueError):
            return None

    def call(self, method, path, body=None, at=None, timeout=5):
        at = at or self.where()
        if not at:
            raise OSError("not running")
        c = http.client.HTTPConnection("127.0.0.1", at["port"], timeout=timeout)
        try:
            c.request(method, path, body=body, headers={"x-stills": at["token"]})
            r = c.getresponse()
            if r.status != 200:
                raise OSError(f"answer {r.status}")
        except (OSError, http.client.HTTPException) as e:
            c.close()
            raise OSError(str(e)) from e
        return c, r

    def ask(self, path, at=None):
        c, r = self.call("GET", path, at=at)
        try:
            return json.loads(r.read())
        finally:
            c.close()

    def alive(self):
        at = self.where()
        try:
            return at if at and self.ask("/status", at) else None
        except (OSError, ValueError):
            return None

    def start(self):
        """One starter at a time; the others wait for what it starts."""
        end = time.time() + 25
        lock = self.state.with_suffix(".lock")
        while time.time() < end:
            if at := self.alive():
                return at
            try:
                os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            except FileExistsError:
                try:
                    if time.time() - lock.stat().st_mtime > 20:
                        lock.unlink()
                except OSError:
                    pass
                time.sleep(0.05)
                continue
            except PermissionError:                       # Windows, while another caller removes it
                time.sleep(0.05)
                continue
            try:
                if at := self.alive():
                    return at
                self.state.unlink(missing_ok=True)
                cache = self.home / "frames"
                cache.mkdir(exist_ok=True)
                env = {**os.environ, "CLAUDE_EDIT_STILLS_CACHE": str(cache)}
                flags = {"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
                with open(self.state.with_suffix(".log"), "wb") as log:
                    p = subprocess.Popen(["node", str(SERVER), str(self.state)], cwd=ROOT, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log, **flags)
                while time.time() < end:
                    if at := self.where():
                        return at
                    if p.poll() is not None:
                        raise Unavailable(f"the still server ended at once (see {self.state.with_suffix('.log')})")
                    time.sleep(0.02)
            finally:
                lock.unlink(missing_ok=True)
        raise Unavailable("the still server did not start")

    def shoot(self, project, stills, out, whole, got):
        """Yields the server's messages; got(name, file) as each picture is on disk."""
        at = self.start()
        body = json.dumps({"project": str(project), "out": str(out), "whole": whole, "stills": [{"time": s["time"], "name": s["name"]} for s in stills]})
        c, r = self.call("POST", "/shoot", body, at, timeout=240)
        rest = full_speed(at["pid"])
        try:
            while True:
                line = r.readline()
                if not line:
                    raise OSError("the still server stopped")
                m = json.loads(line)
                if m.get("done"):
                    return
                if "file" in m:
                    got(m["name"], Path(m["file"]))
                yield m
        except (http.client.HTTPException, ValueError) as e:
            raise OSError(str(e)) from e
        finally:
            rest()
            c.close()


def full_speed(pid):
    """Windows parks the helpers of a program without a window on the efficiency cores. Keep the browsers off them, as renders do."""
    try:
        sys.path.insert(0, str(ROOT / "tools"))
        import qos_watch
        return qos_watch.start(pid)
    except ImportError:
        return lambda: None
    finally:
        sys.path.remove(str(ROOT / "tools"))


def ordinary(project, stills, out, got):
    """`hyperframes snapshot`, as before. Returns its warnings."""
    part = Path(tempfile.mkdtemp(prefix=".part-", dir=out))
    try:
        stills = sorted(stills, key=lambda s: s["time"])
        cmd = ["node", str(HF / "bin" / "hyperframes.mjs"), "snapshot", str(project), "--no-end", "--at", ",".join(f"{s['time']:.6f}".rstrip("0").rstrip(".") for s in stills), "-o", str(part)]
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf8", errors="replace")
        for i, s in enumerate(stills):
            found = list(part.glob(f"frame-{i:02d}-at-*.png"))
            if len(found) == 1:
                got(s["name"], found[0])
        text = p.stdout + p.stderr
        notes = [x.strip() for x in text.splitlines() if "⚠" in x and "GPU" not in x]
        if p.returncode:
            notes.append(text.strip()[-600:])
        return notes, p.returncode
    finally:
        shutil.rmtree(part, ignore_errors=True)


# ---- sheets ----
def font(size):
    from PIL import ImageFont
    for name in ("segoeui.ttf", "arial.ttf", "Arial.ttf", "/System/Library/Fonts/Helvetica.ttc", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def small(path, cell):
    from PIL import Image
    with Image.open(path) as im:
        im = im.convert("RGB")
        return im.resize((cell, max(1, round(im.height * cell / im.width))), Image.LANCZOS, reducing_gap=3.0)


def fit(draw, text, face, width):
    if draw.textlength(text, font=face) <= width:
        return text
    while text and draw.textlength(text + "…", font=face) > width:
        text = text[:-1]
    return text + "…"


def sheet(items, thumbs, cols, cell, path):
    """items: stills with 'title' and 'said'."""
    from PIL import Image, ImageDraw
    pics = [thumbs[s["name"]].result() for s in items]
    h = max(p.height for p in pics)
    big, sub, gap = font(26 if cell >= 900 else 20), font(24 if cell >= 900 else 17), 12
    strip_h = 72 if cell >= 900 else 54
    cols = min(cols, len(items))
    rows = -(-len(items) // cols)
    page = Image.new("RGB", (cols * cell + (cols - 1) * gap, rows * (h + strip_h) + (rows - 1) * gap), "#3a3f4a")
    draw = ImageDraw.Draw(page)
    for i, (s, p) in enumerate(zip(items, pics)):
        x, y = (i % cols) * (cell + gap), (i // cols) * (h + strip_h + gap)
        page.paste(p, (x, y))
        draw.text((x + 10, y + h + 4), fit(draw, s["title"], big, cell - 20), font=big, fill="white")
        if s["said"]:
            draw.text((x + 10, y + h + strip_h // 2 + 1), fit(draw, s["said"], sub, cell - 20), font=sub, fill="#ffd9a0")
    page.save(path, quality=88)
    return path


def run_folder(project):
    base = project / ".hyperframes" / "stills"
    base.mkdir(parents=True, exist_ok=True)
    runs = sorted((d for d in base.iterdir() if d.is_dir() and re.fullmatch(r"\d{8}-\d{6}-\w+", d.name)), key=lambda d: d.name)
    for d in runs[:-KEEP_RUNS]:
        shutil.rmtree(d, ignore_errors=True)
    return Path(tempfile.mkdtemp(prefix=time.strftime("%Y%m%d-%H%M%S-"), dir=base))


def take(project, stills, out, whole=False, on=lambda s, file: None, fallback=True):
    """Fills out/ with one PNG per still ({"time": seconds, "name": file name}). Returns {route, warnings, failed, code, why}."""
    names = {s["name"]: s for s in stills}
    done, warnings, note, code = {}, [], "", 0

    def got(name, file):
        dest = out / name
        os.replace(file, dest)
        try:
            file.parent.rmdir()
        except OSError:
            pass
        done[name] = dest
        on(names[name], dest)

    def missing():
        return [s for s in stills if s["name"] not in done]

    if not fast():
        note = "the fast route is off here (CLAUDE_EDIT_FAST_STILLS)"
    else:
        for attempt in range(2):
            why = ""
            try:
                for m in Warm().shoot(project, missing(), out, whole, got):
                    why = m.get("why") or m.get("fatal") or why
                    warnings += m.get("warnings", []) + [f"script error on the page: {e}" for e in m.get("errors", [])] + [f"did not load: {f}" for f in m.get("missing", [])]
                    code = code or int(bool(m.get("unread")))
            except (OSError, Unavailable) as e:
                why = str(e)
            if not missing():
                break
            note = why or "no answer"
            if "browser could be started" in note or "HyperFrames" in note or "hooks" in note:
                break
    route = "fast"
    if missing() and fallback:
        route = "ordinary command"
        print(f"Using the ordinary HyperFrames command for {len(missing())} still(s): {note}", file=sys.stderr)
        more, rc = ordinary(project, missing(), out, got)
        warnings += more
        code = code or rc
    return {"route": route, "warnings": list(dict.fromkeys(warnings)), "failed": [s["name"] for s in missing()], "code": code, "why": note}


def older_than_sources(project):
    """A whole build carries no hashes of its sources, so go by the dates. Chapter builds are checked by content."""
    built = (project / "index.html").stat().st_mtime
    names = [*project.glob("tools/sections/*.mjs"), *(project / "tools" / n for n in ("build.mjs", "kit.mjs", "local.mjs", "video.json", "retime.json", "holds.json")), project / "assets" / "words.json"]
    return [str(f.relative_to(project)).replace("\\", "/") for f in names if f.is_file() and f.stat().st_mtime > built + 2]


def numbers(text, what, low, high):
    try:
        out = [float(x) for x in text.split(",")]
    except ValueError:
        out = []
    if not out or not all(low <= x <= high for x in out):
        sys.exit(f"{what} takes numbers from {low:g} to {high:g} with commas between them")
    return list(dict.fromkeys(out))


def missing_clips(project, scenes):
    """Clips of his camera or screen these scenes show that were never cut. preflight.py cuts them; before it, stills showed an empty frame."""
    pages = [project / "compositions" / f"{s}.html" for s in scenes if s]
    names = {n for p in pages if p.is_file() for n in re.findall(r"""["'(]((?:assets/clips|writer-clips)/[^"'<>\n?#)]+\.mp4)""", p.read_text(encoding="utf8", errors="replace"))}
    return sorted(n for n in names if not (project / n).is_file())


def cut_clips(project, scenes):
    if not missing_clips(project, scenes):
        return
    from preflight import clip_command
    try:
        r = subprocess.run([str(x) for x in clip_command(project, set(scenes))], cwd=project, capture_output=True, text=True, encoding="utf-8", errors="replace")
        said = "" if r.returncode == 0 else ((r.stdout + r.stderr).strip().splitlines() or ["no reason given"])[-1]
    except (OSError, ValueError) as error:
        said = str(error)
    if left := missing_clips(project, scenes):
        print(f"note: not cut yet, so empty in these stills: {', '.join(left[:4])}. {said}", file=sys.stderr)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", nargs="?", help="a built project folder: work/<id>/full or a writer copy full-X (work/<id> means its full/)")
    what = ap.add_mutually_exclusive_group()
    what.add_argument("--scenes", help="scene ids with commas between them")
    what.add_argument("--changed", action="store_true", help="only scenes that changed since their last still")
    what.add_argument("--all", action="store_true", help="every scene")
    what.add_argument("--strip", help="one scene (or several): its motion as evenly spaced frames on one sheet")
    what.add_argument("--at", help="exact seconds of the video")
    what.add_argument("--warm", action="store_true", help="only open the browser, so the first stills are quick too")
    what.add_argument("--stop", action="store_true", help="close the browsers now instead of after ten idle minutes")
    ap.add_argument("--at-pct", help="places in each scene, in percent (default 25,60,95)")
    ap.add_argument("--frames", type=int, default=12, help="frames of a strip, 2 to 24 (default 12)")
    ap.add_argument("--out", type=Path, help="write here (default <project>/.hyperframes/stills/<run>/)")
    ap.add_argument("--cell", type=int, help="width of a still on the sheets (default 1100, strips 640)")
    ap.add_argument("--as-built", action="store_true", help="show the last build even when its sources changed since")
    a = ap.parse_args(argv)
    t0 = time.time()
    if a.stop:
        w = Warm()
        try:
            w.ask("/stop")
        except OSError:
            pass
        return 0
    if a.warm:
        try:
            Warm().start()
        except Unavailable as e:
            print(e, file=sys.stderr)
        return 0
    if not a.project:
        ap.error("name a project folder")
    if not (a.scenes or a.changed or a.all or a.strip or a.at):
        ap.error("choose --scenes, --changed, --all, --strip or --at")
    if a.at_pct and (a.at or a.strip):
        ap.error("--at-pct goes with --scenes, --changed or --all")
    if not 2 <= a.frames <= 24 or a.cell is not None and not 200 <= a.cell <= 1920:
        ap.error("--frames is 2 to 24, --cell is 200 to 1920")

    project = Path(a.project).resolve()
    if not (project / "index.html").is_file() and (project / "full" / "index.html").is_file():
        project = project / "full"
    if not (project / "index.html").is_file():
        sys.exit(f"no built page in {project}. Run node tools/build.mjs there first.")
    page, hosts = clocks(project)
    try:
        rows = current_slices(project)
    except (ValueError, TypeError, OSError) as error:
        rows = None
        if a.as_built or a.at and not hosts:
            print(f"note: {error} These stills show the page as it was last built.", file=sys.stderr)
        else:
            sys.exit(f"No stills: {error} (--as-built shows the last build anyway.)")
    if rows is None or len(rows) != len(hosts) or any(r["id"] != h["id"] or abs(r["start"] - h["start"]) > 0.05 for r, h in zip(rows, hosts)):
        if rows is not None and hosts and not a.as_built:
            sys.exit("No stills: the scene list or its times do not match the built page. Rebuild. (--as-built shows the page anyway.)")
        rows = hosts
    by_id = {r["id"]: r for r in rows}
    if hosts and not a.as_built and not is_selection(project) and (newer := older_than_sources(project)):
        print(f"note: {', '.join(newer[:4])}{' and more' if len(newer) > 4 else ''} changed after the last build. These stills show that build. Rebuild to see the change.", file=sys.stderr)

    def pick(text):
        ids = [x.strip() for x in text.split(",") if x.strip()]
        if bad := [x for x in ids if x not in by_id]:
            sys.exit(f"no such scene here: {', '.join(bad)}")
        return sorted(dict.fromkeys(ids), key=list(by_id).index)

    places = numbers(a.at_pct, "--at-pct", 0, 100) if a.at_pct else PLACES
    skipped = 0
    if a.at:
        stills = at_seconds(numbers(a.at, "--at", 0, 1e6), rows)
    elif a.strip:
        stills = [s for i in pick(a.strip) for s in strip(by_id[i], a.frames)]
    else:
        ids = pick(a.scenes) if a.scenes else changed(project, fingerprints(project, page, rows)) if a.changed else list(by_id)
        skipped = len(by_id) - len(ids)
        if not ids:
            print("No scene changed since its last still." if a.changed else "No scenes in this page.")
            return 0
        stills = [s for i in ids for s in at_places(by_id[i], places)]
    stills = list({s["name"]: s for s in stills}.values())

    cut_clips(project, list(dict.fromkeys(s["scene"] for s in stills if s["scene"])))
    # Whose stills count as looked at: a reviewer's own --out folder and a single second do not hide a scene from --changed.
    seen = {s["scene"] for s in stills} - {""} if not a.at and (a.changed or not a.out) else set()
    prints = fingerprints(project, page, rows, seen) if seen else {}

    said = Words(project)
    for s in stills:
        s["said"] = said.at(s["time"])
        m, sec = divmod(s["time"], 60)
        s["title"] = "  ".join(x for x in (s["scene"] or "whole page", s["label"].replace("strip ", "frame "), f"{int(m)}:{sec:05.2f}", f"{s['local']:.2f} s in" if s["scene"] else "") if x)
    out = a.out.resolve() if a.out else run_folder(project)
    out.mkdir(parents=True, exist_ok=True)
    cell = a.cell or (640 if a.strip else 1100)
    cols = max(1, min(6, 2560 // cell))
    per = cols * (max(1, 1500 // (cell * 9 // 16 + 60)) if not a.strip else 99)
    with ThreadPoolExecutor(min(8, os.cpu_count() or 2)) as pool:
        thumbs = {}
        result = take(project, stills, out, on=lambda s, file: thumbs.__setitem__(s["name"], pool.submit(small, file, cell)))
        made = [s for s in stills if s["name"] in thumbs]
        groups = [[s for s in made if s["scene"] == i] for i in dict.fromkeys(s["scene"] for s in made)] if a.strip else [made[i:i + per] for i in range(0, len(made), per)]
        for old in out.glob("sheet-*.jpg") if a.out else ():
            old.unlink()
        sheets = list(pool.map(lambda x: sheet(x[1], thumbs, cols, cell, out / (f"strip-{x[1][0]['scene']}.jpg" if a.strip else f"sheet-{x[0] + 1:02d}.jpg")), enumerate(groups))) if made else []

    # Remember a scene only when all its stills are there and it did not change while they were made.
    if made and prints:
        now_page, _ = clocks(project)
        try:
            now = fingerprints(project, now_page, rows, seen)
        except OSError:
            now = {}
        lost = {s["scene"] for s in stills if s["name"] in result["failed"]}
        remember(project, prints, [i for i in dict.fromkeys(s["scene"] for s in made) if i and i not in lost and now.get(i) == prints[i]])

    print(f"{out}")
    for s in made:
        print(f"{s['scene'] or '-':<12} {s['label'].replace('strip ', '#') or 'at':>4} {s['time']:>9.3f}s  {s['name']}" + (f'  "{s["said"]}"' if s["said"] else ""))
    for p in sheets:
        print(f"sheet {p}")
    for w in result["warnings"]:
        print(f"warning: {w}", file=sys.stderr)
    if result["failed"]:
        print(f"MISSING: {', '.join(result['failed'])}", file=sys.stderr)
    print(f"{len(made)} of {len(stills)} stills, {len({s['scene'] for s in made})} scene(s)" + (f", {skipped} unchanged" if a.changed else "") + f", {time.time() - t0:.1f} s, {result['route']}")
    return 1 if result["failed"] or result["code"] else 0


if __name__ == "__main__":
    sys.path.append(str(Path(__file__).resolve().parents[3] / "tools"))
    import timesheet
    timesheet.start()
    sys.exit(main())
