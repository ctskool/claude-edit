"""Cut review page: Chase listens to the tight cut and moves joins by ear, before any picture is rendered.

  python tools/cut_review/server.py work/<id>/raw [--no-render] [--port 0]  (share the entire printed URL)

Needs rawcut.py session, transcribe and cut to have run in that folder. The page plays the cut's sound straight from
a48.wav through the current keeps, so a moved join is heard at once and nothing is encoded while he works. Approve
writes his keeps as the cut (core.apply) and starts `rawcut.py render`, which cuts the screen take and the camera
file from them in one pass. State and files: core.py.

While he listens, the server renders the machine's cut in the background (`rawcut.py render --draft --low`, log in
draft.log): cut.mp4 and cam_cut.mp4 as a draft, and the pieces they are joined from in _pieces. His Approve stops
that render if it is still going and starts the real one, which re-uses every piece his changes did not touch.
--no-draft turns the background render off. After the draft, the pieces of the joins he moves are made ahead too
(`rawcut.py pieces`, log in ahead.log), so his Approve mostly has to join.
"""
import argparse
import json
import os
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.cut_review import core  # noqa: E402
from tools.review_server import discard_rejected_post, launch  # noqa: E402

HERE = Path(__file__).resolve().parent
RAWCUT = HERE.parent / "rawcut.py"


class StaleCut(ValueError):
    pass


AHEAD_QUIET = 12.0     # seconds without a moved join before its pieces are made


def cut_revision(directory):
    # Detect rawcut re-cutting this project or another tool editing its ledger.
    stamps = []
    for name in ("session.json", "a48.wav", "words.json", "drops.json", "edl.json", "cut_review.json",
                 "cut_words.json", "cuts.json", "edl.auto.json", "cut_words.auto.json", "cuts.auto.json"):
        try:
            stat = os.stat(os.path.join(directory, name))
            stamps.append((stat.st_mtime_ns, stat.st_size, stat.st_ino))
        except FileNotFoundError:
            stamps.append(None)
    return stamps


class Review:
    def __init__(self, d, render=True, draft=True, show=True):
        self.d = str(Path(d).resolve()); self.lock = threading.RLock(); self.v = 1; self.auto_render = render; self.show = show
        self.draft = None; self.draft_log = None
        self.closed = False
        self.revision = cut_revision(self.d)
        self.st = core.load_state(self.d); self.A = core.open_audio(self.d)
        self.words = core.rawcut.load(self.d, "words.json", [])
        self.peaks = core.peaks(self.A)
        self.check_revision()
        self.proc = None; self.render = {"state": "idle", "secs": 0, "note": ""}
        S = self.st["S"]; self.video = [dict(v, ready=False) for v in core.video_sources(S)]

        def make():                                                  # the small camera copies, kept between runs
            try:
                core.videos(self.d, S, lambda k: [v.update(ready=True) for v in self.video if v["vid"] == k])
            except Exception as e:
                print(f"camera copies failed: {e}", flush=True)
            else:
                if any("camera" in f for f in S["files"]) and not self.closed:   # where his camera froze: camera-drops.json, what it said in camera_check.log
                    kit = HERE.parents[1] / "templates/charcoal/build_kit/camera_check.py"
                    with open(os.path.join(self.d, "camera_check.log"), "w", encoding="utf-8") as log:
                        subprocess.Popen([sys.executable, "-B", str(kit), str(Path(self.d).parent)], stdout=log, stderr=subprocess.STDOUT,
                                         env=dict(os.environ, PYTHONIOENCODING="utf-8"))
            if render and draft:                                      # after the copies, so the two do not fight for the encoder
                self.start_draft()
                self.keep_ahead()
        self.changed = time.time(); self.made = None                 # his last change of a join, and the joins made ahead
        threading.Thread(target=make, daemon=True).start()

    def keep_ahead(self, quiet=AHEAD_QUIET, every=2.0):
        """Once the draft is there, make the pieces of the joins he has moved so far (`rawcut.py pieces`), each time he has
        left them alone for `quiet` seconds. His Approve then only has to join.
        On by default on Windows, off elsewhere unless RAWCUT_AHEAD=1; 0 turns it off."""
        while os.environ.get("RAWCUT_AHEAD", "1" if sys.platform == "win32" else "0") != "0" and not self.closed:
            time.sleep(every)
            with self.lock:
                if self.closed or self.proc or self.st["approved"] or time.time() - self.changed < quiet:
                    continue
                if self.draft and self.draft.poll() is None:
                    continue
                keeps = self.st["keeps"]
                if keeps == self.made or (self.made is None and keeps == self.st["auto"]):
                    continue                                          # the draft render made the machine's joins
                if self.revision != cut_revision(self.d):
                    return
                self.stop_draft()
                self.made = [row[:] for row in keeps]
                self.draft_log = open(os.path.join(self.d, "ahead.log"), "a", encoding="utf-8")
                self.draft = subprocess.Popen([sys.executable, str(RAWCUT), "pieces", self.d],
                                              stdout=self.draft_log, stderr=subprocess.STDOUT)

    def start_draft(self):
        """The machine's cut, rendered while he listens: nothing to do when the files on disk already are this cut."""
        E = core.rawcut.load(self.d, "edl.json"); done = core.rawcut.load(self.d, "rendered.json")
        with self.lock:
            if self.closed or self.proc or self.draft or self.revision != cut_revision(self.d):
                return
            if core.cut_binding.current_render(self.d, E, done):
                return
            self.draft_log = open(os.path.join(self.d, "draft.log"), "w", encoding="utf-8")
            self.draft = subprocess.Popen([sys.executable, str(RAWCUT), "render", self.d, "--draft", "--low"],
                                          stdout=self.draft_log, stderr=subprocess.STDOUT)

    def check_revision(self):
        if self.closed or cut_revision(self.d) != self.revision:
            raise StaleCut("The cut changed on disk. Restart this project's cut server before reviewing.")

    def close(self):
        with self.lock:
            self.closed = True
            self.stop_draft()
            self.stop_render()

    def stop_draft(self):
        p, self.draft = self.draft, None
        if p and p.poll() is None:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True) if os.name == "nt" else p.kill()
            p.wait()
        if self.draft_log:
            self.draft_log.close(); self.draft_log = None

    def state(self):
        st = self.st; S = st["S"]; kept = set(st["base_words"])
        return {"id": Path(self.d).parent.name, "fps": st["fps"], "sr": core.SR, "frames": S["frames"], "v": self.v,
                "files": [{"start_frame": f["start_frame"], "frames": f["frames"], "camera": "camera" in f} for f in S["files"]],
                "auto": st["auto"], "keeps": st["keeps"], "approved": st["approved"], "carried": st["carried"],
                "words": [[w[0], w[1], w[2], int(i in kept)] for i, w in enumerate(self.words)],
                "auto_joins": {k: {"big": c.get("big", False), "runon": bool(c.get("runon"))} for k, c in st["auto_joins"].items()},
                "notes": st["notes"], "general": st["general"], "auto_render": self.auto_render, "render": self.status(),
                "show": self.show, "drops": core.rawcut.load(self.d, "drops.json", {}),
                "video": [{"ready": v["ready"], "lag": v["lag"], "vid": v["vid"], "first": v["first"], "delay": v.get("delay", 0)}
                          for v in self.video]}

    def put(self, body, approve=False):
        """One ordered change. An old tab cannot overwrite the latest keeps."""
        with self.lock, core.exclusive(Path(self.d) / ".cut-review.lock"):
            self.check_revision()
            if type(body.get("v")) is not int or body["v"] != self.v:
                raise StaleCut("This cut was edited in another tab. Reload to see the latest version.")
            st = dict(self.st)
            if "keeps" in body:
                keeps = core.norm(body["keeps"], st["S"])
                if not keeps:
                    raise ValueError("nothing kept")
                if keeps != st["keeps"]:
                    st["keeps"] = keeps
                    self.changed = time.time()
                    st["approved"] = None
                    st["approved_chat"] = None
            if "notes" in body:
                st["notes"] = [{"f": int(n["f"]), "text": str(n["text"])[:2000]} for n in body["notes"]]
            if "general" in body:
                st["general"] = str(body["general"])[:8000]
            if approve and st["approved"]:
                raise StaleCut("Already approved. Reload to check progress.")
            if approve:
                result = core.apply(self.d, st)
                result["approved"] = st["approved"]
            else:
                core.save_draft(self.d, st)
                result = {"keeps": st["keeps"]}
            self.st = st
            self.v += 1
            self.revision = cut_revision(self.d)
            if approve and self.auto_render:
                self.start_render()
            return {**result, "v": self.v}

    def start_render(self):
        self.stop_draft(); self.stop_render()
        log = open(os.path.join(self.d, "render.log"), "w", encoding="utf-8")
        self.proc = subprocess.Popen([sys.executable, str(RAWCUT), "render", self.d], stdout=log, stderr=subprocess.STDOUT)
        self.render = {"state": "running", "t0": time.time(), "secs": 0, "note": ""}
        proc = self.proc

        def wait():
            rc = proc.wait(); log.close()
            if self.proc is not proc:                                 # replaced by a newer approval
                return
            tail = open(os.path.join(self.d, "render.log"), encoding="utf-8", errors="replace").read().strip().splitlines()[-3:]
            bad = rc != 0 or any("MISMATCH" in x for x in tail)
            self.render = {"state": "failed" if bad else "done", "secs": round(time.time() - self.render["t0"]),
                           "note": " | ".join(tail)}
        threading.Thread(target=wait, daemon=True).start()

    def stop_render(self):
        if self.proc and self.proc.poll() is None:                    # a second approval: the first render is stale
            p, self.proc = self.proc, None
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True) if os.name == "nt" else p.kill()

    def status(self):
        r = dict(self.render)
        if r["state"] == "running":
            r["secs"] = round(time.time() - r["t0"])
        r.pop("t0", None)
        return r


def make_handler(R):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send(self, body, kind="application/json", code=200):
            if not isinstance(body, (bytes, bytearray)):
                body = json.dumps(body).encode()
            self.send_response(code); self.send_header("Content-Type", kind); self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store"); self.end_headers(); self.wfile.write(body)

        def send_range(self, path, kind):
            size = os.path.getsize(path); a, b = 0, size - 1; rng = self.headers.get("Range", "")
            if rng.startswith("bytes="):
                x, _, y = rng[6:].partition("-")
                a = int(x) if x else max(0, size - int(y)); b = min(size - 1, int(y)) if x and y else size - 1
            self.send_response(206 if rng else 200); self.send_header("Content-Type", kind); self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(b - a + 1))
            if rng:
                self.send_header("Content-Range", f"bytes {a}-{b}/{size}")
            self.end_headers()
            with open(path, "rb") as f:
                f.seek(a); left = b - a + 1
                while left > 0:
                    chunk = f.read(min(1 << 20, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk); left -= len(chunk)

        def review_error(self):
            try:
                with R.lock:
                    R.check_revision()
            except StaleCut as exc:
                return str(exc)
            return None

        def do_GET(self):
            u = urlsplit(self.path); q = {k: v[0] for k, v in parse_qs(u.query).items()}
            try:
                if u.path in ("/", "/index.html"):
                    return self.send((HERE / "index.html").read_bytes(), "text/html; charset=utf-8")
                if u.path == "/state":
                    with R.lock:
                        R.check_revision()
                        state = R.state()
                    return self.send(state)
                if u.path == "/peaks":
                    return self.send(R.peaks, "application/octet-stream")
                if u.path == "/status":
                    with R.lock:
                        R.check_revision()
                        status = {"v": R.v, "render": R.status(), "approved": R.st["approved"], "video": [v["ready"] for v in R.video]}
                    return self.send(status)
                if u.path.startswith("/video/"):
                    k = int(u.path.rsplit("/", 1)[1])
                    R.check_revision()
                    source = next((v for v in R.video if v["vid"] == k), None)
                    if not source or not source["ready"] or not core.video_current(R.d, source):
                        return self.send({"error": "not ready"}, code=404)
                    return self.send_range(core.video_path(R.d, k), "video/mp4")
                if u.path in ("/pcm", "/raw"):
                    a, n = max(0, int(q["from"])), max(0, min(int(q["n"]), core.SR * 30))
                    if u.path == "/raw":                              # the uncut session, to hear what a join removed
                        c = R.A[a:a + n]; body = c.tobytes() + bytes((n - len(c)) * 2 * R.A.shape[1])
                    else:
                        with R.lock:
                            R.check_revision()
                            if int(q.get("v", R.v)) != R.v:
                                return self.send({"error": "stale"}, code=409)
                            keeps = R.st["keeps"]
                        body = core.cut_pcm(R.A, keeps, R.st["fps"], a, n)
                    return self.send(body, "application/octet-stream")
                self.send({"error": "not found"}, code=404)
            except StaleCut as e:
                self.send({"error": str(e)}, code=409)
            except (ConnectionError, BrokenPipeError):
                pass
            except Exception as e:
                self.send({"error": str(e)}, code=400)

        def do_POST(self):
            try:
                if self.path not in ("/save", "/approve"):
                    discard_rejected_post(self)
                    return self.send({"error": "not found"}, code=404)
                length = int(self.headers.get("Content-Length", 0))
                if not 0 < length <= 1024 * 1024:
                    raise ValueError("JSON body required, maximum 1 MiB")
                body = json.loads(self.rfile.read(length))
                if not isinstance(body, dict):
                    raise ValueError("expected an object")
                return self.send(R.put(body, approve=self.path == "/approve"))
            except StaleCut as e:
                self.send({"error": str(e)}, code=409)
            except Exception as e:
                self.send({"error": str(e)}, code=400)
    return H


def serve(directory, port=None, **options):
    review = None

    def create():
        nonlocal review
        review = Review(directory, **options)
        return make_handler(review)

    def close():
        if review is not None:
            review.close()

    with launch("cut", directory, create, port, options, release=close) as session:
        details = "already running"
        if review is not None:
            st = review.st
            details = (f"cut {core.cut_samples(st['keeps'], st['fps']) / core.SR:.1f}s, "
                       f"{len(st['keeps']) - 1} joins")
        print(f"{session.url} | {Path(directory).resolve()} | {details}", flush=True)
        session.wait()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dir")
    ap.add_argument("--port", type=int, help="Default: PORT or a free local port.")
    ap.add_argument("--no-render", action="store_true", help="Approve writes the cut but does not start the render")
    ap.add_argument("--no-draft", action="store_true", help="do not render the machine's cut in the background while he listens")
    ap.add_argument("--no-show", action="store_true", help="disable the optional review intro when supported")
    a = ap.parse_args()
    try:
        serve(a.dir, port=a.port, render=not a.no_render, draft=not a.no_draft, show=not a.no_show)
    except (ValueError, RuntimeError, OSError) as exc:
        ap.error(str(exc))
