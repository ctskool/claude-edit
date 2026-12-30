"""Read-only replay routes for a single, already scoped V3 player.

The review and final jobs never import a renderer or wait for it. Build a small
montage once per verified delivery, only while someone is using the player.
"""
import logging
import os
from pathlib import Path
import re
import threading
import time
from urllib.parse import parse_qs

HERE = Path(__file__).resolve().parent
JS = "core chrome sceneData panels inspector timeline agents overlay menus end".split()
HEX = r"[0-9a-f]{64}"
STATIC = {
    "bridge.js": "text/javascript; charset=utf-8",
    "player.js": "text/javascript; charset=utf-8",
    "editor.css": "text/css; charset=utf-8",
}
LOG = logging.getLogger(__name__)


def stamp(path):
    s = path.stat()
    return s.st_size, s.st_mtime_ns, s.st_ctime_ns, s.st_ino


def dependencies(project, home, approvals, tag, spec, ev):
    """Evict the in-memory preview if its review or soundtrack is revised in place."""
    files = [approvals / "active.json", approvals / (tag + ".json"),
             home / "waivers.json", home / "fixture.json", project / "sound.txt",
             project / "sound.json", project / "assets" / "voice.m4a",
             project / "assets" / "cues.wav", project / "engine.json",
             project / "longform.json", home / "beats.json", home / "words.json",
             home / "raw" / "cut_words.json", home / "raw" / "edl.json"]
    if (project / "engine.json").is_file():
        files.append(ev.local_spec(project, ev.object_at(project / "engine.json")))
    if spec == "4k30":
        files.append(home / "assets" / "face_half_4k.mp4")
    return [stamp(f) if f.is_file() else None for f in files]


def active(project, picture):
    """Light checks for polling and media ranges. Deep verification runs on the worker."""
    from tools import edit_evidence as ev
    from tools.edit_files import media_revision
    home = project.parents[1]
    pic = ev.latest(home)
    if not pic or pic["file_sha256"] != picture or pic.get("status") == "FAIL":
        return None
    if ev.approval_of(home, pic) != "approved":
        return None
    tag = picture[:16]
    approvals = home / "beat" / "approvals"
    if (approvals / ("running-" + tag + ".json")).exists():
        return None
    path = approvals / ("final-" + tag + ".json")
    rec = ev.object_at(path)
    if rec.get("stage") != "done" or rec.get("schema") != 3:
        return None
    cfg, out = rec.get("inputs"), rec.get("output")
    if (not ev.binds(cfg, pic, active=True) or cfg.get("style") != project.name
            or cfg.get("spec") != rec.get("spec") or not isinstance(out, dict)
            or not re.fullmatch(HEX, out.get("sha256") or "")):
        return None
    long = (project / "longform.json").is_file()
    if long and cfg.get("scope") != "full":
        return None
    kind = "long" if long else "look" if (project / "engine.json").is_file() else "kit"
    file = ev.recorded_file(project, rec, long=long)
    if file.resolve() != file or out.get("name") != file.name or not file.is_file():
        return None
    mark = media_revision(file)
    if mark[0] <= 0 or mark[0] != out.get("size"):
        return None
    key = ev.digest([pic, cfg, out, mark, stamp(path),
                     dependencies(project, home, approvals, tag, rec.get("spec"), ev)])
    return {"picture": pic, "key": key, "file": file, "kind": kind, "sha": out["sha256"]}


def verify(project, delivery):
    from tools import project as projects
    from tools import edit_evidence as ev
    info = projects.current_output(project.parents[1], project, delivery["picture"],
                                   delivery["kind"], verify=True)
    if info.get("file") == str(delivery["file"]) and info.get("status") == "verified":
        return "current"
    # An old baked look can lose the intermediate WAV after delivery. Offer a
    # manual viewing of the exact bytes originally approved, never a replacement build.
    pic = delivery["picture"]
    if (info.get("status") == "stale_inputs" and delivery["kind"] == "look"
            and delivery["sha"] == pic["file_sha256"] and pic["source"] == "current"):
        rec = ev.object_at(project.parents[1] / "beat/approvals" / ("final-"+delivery["sha"][:16]+".json"))
        expected = dict(rec["inputs"])
        stem = project/"assets/cues.wav"
        if (expected.pop("cue_stem",None) and not stem.exists() and not stem.is_symlink()
                and ev.inputs(project,delivery["sha"],rec["spec"]) == expected
                and ev.check_output(delivery["file"],rec["output"],True) == "verified"):
            return "archive"
    raise ValueError("The final no longer matches the approved edit.")


def body(handler, data, mime):
    handler.send_response(200)
    handler.send_header("Content-Type", mime)
    handler.send_header("Content-Length", str(len(data)))
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.end_headers()
    if handler.command != "HEAD":
        handler.wfile.write(data)


class Replay:
    def __init__(self, project, api):
        self.project = Path(project).resolve()
        self.api = api
        self.lock = threading.Lock()
        self.job = None

    def current(self, picture):
        try:
            return active(self.project, picture)
        except (OSError, RuntimeError, ValueError, TypeError, KeyError, AttributeError):
            return None

    def prepare(self, entry):
        try:
            from . import build
            delivery = entry["delivery"]
            access = verify(self.project, delivery)
            state = self.api.state(self.project)
            picture, decision = state.get("picture") or {}, state.get("approval") or {}
            if (decision.get("state") != "approved" or decision.get("next")
                    or any(not n.get("closed") and not n.get("older_picture") for n in state.get("notes", []))
                    or any(picture.get(k) != delivery["picture"][k]
                           for k in ("file_sha256", "composition_rev", "lock_revision"))):
                raise ValueError("The current review changed.")
            if delivery["kind"] == "long":
                if (decision.get("record") or {}).get("scope") != "full":
                    raise ValueError("The full episode has not been approved.")
            else:
                final = decision.get("final") or {}
                if final.get("stage") != "done" or (final.get("output") or {}).get("sha256") != delivery["sha"]:
                    raise ValueError("The approved sound or picture changed.")
            data, intro = build.prepare(self.project, delivery["file"], state)
            if self.current(picture["file_sha256"]) != delivery:
                raise ValueError("The final changed while preparing the replay.")
            with self.lock:
                entry.update(phase="ready", data=data, intro=intro, access=access)
        except Exception:
            LOG.exception("Edit Replay unavailable. Review and delivery are unaffected.")
            with self.lock:
                entry.update(phase="error", failed=time.monotonic())

    def status(self, picture, prepare=False, retry=False):
        item = self.current(picture)
        if not item:
            return {"phase": "unavailable"}
        with self.lock:
            job = self.job
            if job and job["delivery"] != item:
                if job["phase"] == "preparing":
                    return {"phase": "waiting", "key": item["key"]}
                self.job = job = None
            if job and retry and job["phase"] == "error" and time.monotonic()-job["failed"] > 1:
                self.job = job = None
            if not job and prepare:
                self.job = job = {"delivery": item, "phase": "preparing"}
                threading.Thread(target=self.prepare, args=(job,), daemon=True, name="Edit Replay").start()
            return {"phase": job["phase"] if job else "available", "key": item["key"],
                    "access": job.get("access") if job else None, "sha": item["sha"]}

    def asset(self, key):
        with self.lock:
            job = self.job
            if not job or job["phase"] != "ready" or job["delivery"]["key"] != key:
                return None
            delivery = job["delivery"]
        if delivery != self.current(delivery["picture"]["file_sha256"]):
            return None
        return job

    def get(self, handler, route, query):
        if os.environ.get("CLAUDE_EDIT_REPLAY") == "0":
            if route == "bridge.js":
                return body(handler, b"", STATIC[route])
            return handler.send_error(404)
        if route in STATIC:
            return handler.send_file(HERE / route, STATIC[route])
        if route == "renderer.js":
            return body(handler, b"\n".join((HERE / (n+".js")).read_bytes() for n in JS),
                        "text/javascript; charset=utf-8")
        if re.fullmatch(r"fonts/(?:inter|jetbrains-mono)-[4-8]00\.woff2", route):
            return handler.send_file(HERE / route, "font/woff2")
        if m := re.fullmatch("status/("+HEX+")", route):
            q = parse_qs(query)
            build = handler.command == "GET" and q.get("prepare") == ["1"]
            return handler.json(self.status(m[1], build, build and q.get("retry") == ["1"]))
        if m := re.fullmatch("("+HEX+r")/(index\.html|project\.json|intro\.mp4|master\.mp4)", route):
            job = self.asset(m[1])
            if not job:
                return handler.json({"error": "This replay is no longer current."}, 410)
            if m[2] == "master.mp4":
                return handler.send_file(job["delivery"]["file"], "video/mp4")
            if m[2] == "index.html":
                return handler.send_file(HERE / "index.html", "text/html; charset=utf-8")
            if m[2] == "intro.mp4":
                return body(handler, job["intro"], "video/mp4")
            return body(handler, job["data"], "application/json; charset=utf-8")
        return handler.send_error(404)
