#!/usr/bin/env python3
"""Everything between his Approve on the cut and a checked long-form project, in one command.

  python -B templates/charcoal/build_kit/after_cut.py work/<id>
  python -B templates/charcoal/build_kit/after_cut.py work/<id> --no-preflight     stop after the rebuild
  python -B templates/charcoal/build_kit/after_cut.py work/<id> --only A,C         preflight for these copies only

What runs, overlapping wherever one step does not need the other:
  render     raw/cut.mp4 and raw/cam_cut.mp4 (waits for the review page's render when that one is running)
  verify     rawcut.py verify, beside the render: it reads the sound, not the picture
  clock      words.json and retime.json in full/, then the writer copies, then every build and join check. This needs no
             picture, so a cue on words he cut is reported seconds after his click, not after the render
  media      new_project.py --refresh-media: face track, voice, media_rev
  rebuild    the copies again with the new media, their clips, and preflight.py as it is
  footage    after all of that, on its own in the background: footage.py --prepare, so looking at clips is quick

Run it again at any time: finished steps are recognised by what they made (work/<id>/after-cut/state.json) and skipped.
It never edits a section. It stops with exit 3 where somebody has to decide: a cue on words that are gone, a join no
scene change covers, a writer's own change to a shared file, a frame count that is off. Exit 1 is a failed command.

The end of the output, also in after-cut/scenes.json, names the scenes whose words, footage or timing changed. Every
other scene shows the same recorded frames as before under the same page, its beats within one frame; it only sits elsewhere.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import difflib
import hashlib
import json
from fractions import Fraction
import math
from pathlib import Path
import re
import subprocess
import sys
import threading
import time

KIT = Path(__file__).resolve().parent
ROOT = KIT.parents[2]
sys.path[:0] = [str(KIT), str(ROOT / "tools")]

import cut_binding
from edit_evidence import digest, object_at, read, sha
from edit_files import exclusive, write_json
import new_project
import preflight
import writers

FPS = 30
PY = [sys.executable, "-B"]


class Decide(Exception):
    """Something a person has to settle. Never guessed here."""


class Log:
    """One line per step, with its own seconds and the seconds since the start."""
    def __init__(self, folder):
        self.t0 = time.time(); self.folder = folder; self.lock = threading.Lock(); self.rows = []

    def line(self, name, text, secs=None):
        with self.lock:
            took = f"{secs:6.1f} s" if secs is not None else " " * 8
            print(f"[{time.time() - self.t0:6.1f} s] {name:<14}{took}  {text}", flush=True)
            if secs is not None:
                self.rows.append({"step": name, "seconds": round(secs, 1), "end": round(time.time() - self.t0, 1), "note": text})

    def run(self, name, cmd, cwd=ROOT, ok=(0,)):
        """(exit code, output). The whole output is kept in after-cut/<step>.log."""
        r = subprocess.run([str(c) for c in cmd], cwd=cwd, capture_output=True, text=True, encoding="utf8", errors="replace")
        out = r.stdout + r.stderr
        file = self.folder / (re.sub(r"[^\w.-]+", "-", name) + ".log")
        file.write_text(out, encoding="utf8")
        if r.returncode not in ok:
            raise RuntimeError(f"{name} failed (exit {r.returncode}). {last(out)}\n    whole log: {file}")
        return r.returncode, out


def last(text, n=3):
    return " | ".join(x.strip() for x in text.strip().splitlines()[-n:])


# ---------- the scenes before and after ----------

def rows_of(project):
    """The scenes of the last build: the full or pilot map, or a writer copy's selection."""
    data = read(project / "tools" / ("selection.json" if (project / ".writer.json").is_file() else "slices.json"), None)
    if isinstance(data, dict):
        data = data.get("slices")
    return data if isinstance(data, list) else []


def clips_of(project):
    data = (object_at(project / "tools/selection.json").get("clips") if (project / ".writer.json").is_file()
            else read(project / "tools/clips.json", []))
    return data if isinstance(data, list) else []


def snapshot(project):
    """What a build shows: its scenes, each page by content, and its clips."""
    scenes = {}
    for row in rows_of(project):
        page = project / "compositions" / (row["id"] + ".html")
        scenes[row["id"]] = {"frame0": row["frame0"], "frames": row["frames"], "page": sha(page) if page.is_file() else None}
    return {"scenes": scenes, "clips": {c["id"]: [c["start"], c["end"]] for c in clips_of(project)}}


def footage(keeps, fps, frame0, frames):
    """The recorded frames under a scene: [[where in the scene, session frame, length], ...] in recorded frames."""
    fps = Fraction(str(fps)); a, b = Fraction(frame0, FPS) * fps, Fraction(frame0 + frames, FPS) * fps
    at, out = 0, []
    for s, e in keeps:
        x, y = max(a, at), min(b, at + e - s)
        if x < y:
            part = [x - a, s + x - at, y - x]
            if out and out[-1][1] + out[-1][2] == part[1]:            # two keeps that touch are one stretch
                out[-1][2] += part[2]
            else:
                out.append(part)
        at += e - s
    return [[float(v) for v in row] for row in out]


def spoken(words, frame0, frames):
    a, b = frame0 / FPS, (frame0 + frames) / FPS
    return [w[0] for w in words if a <= w[1] < b]


NUMBER = re.compile(r"-?\d+(?:\.\d+)?")


def shift(old, new):
    """The largest change of any number in a page whose text is otherwise the same, or None. A page holds its beats in
    seconds, so under a frame (1/30) nothing in it lands on another frame by more than one."""
    if NUMBER.split(old) != NUMBER.split(new):
        return None
    return max((abs(float(a) - float(b)) for a, b in zip(NUMBER.findall(old), NUMBER.findall(new))), default=0.)


def changed_scenes(before, after, old, new, pages=lambda name: None):
    """{scene: [reasons]} and the number that are untouched. old, new: {keeps, fps, words}, or old None when unknown.
    pages(scene): its page before and after as text, or None when it was not kept."""
    out, same = {}, 0
    for name, row in after["scenes"].items():
        was = before["scenes"].get(name); why = []
        if was is None:
            out[name] = ["not in the build before this cut"]
            continue
        if old is None:
            out[name] = ["no record of the cut it was built on"]
            continue
        a, b = spoken(old["words"], was["frame0"], was["frames"]), spoken(new["words"], row["frame0"], row["frames"])
        if a != b:
            for op, i, j, k, m in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
                if op != "equal":
                    why.append("words: " + " ".join(([f'"{" ".join(a[i:j])}" gone'] if j > i else [])
                                                    + ([f'"{" ".join(b[k:m])}" new'] if m > k else [])))
        if row["frames"] != was["frames"]:
            why.append(f"{row['frames'] - was['frames']:+d} frames (now {row['frames'] / FPS:.1f} s)")
        elif footage(old["keeps"], old["fps"], was["frame0"], was["frames"]) != footage(new["keeps"], new["fps"], row["frame0"], row["frames"]):
            why.append("a join in or at the edge of it moved")
        if row["page"] != was["page"] and not why:
            by = shift(*pages(name)) if pages(name) else None
            if by is None or by >= 1 / FPS:
                why.append("its page changed" + (f": a beat in it moved by {by:.2f} s" if by is not None else ""))
        end, was_end = (row["frame0"] + row["frames"]) / FPS, (was["frame0"] + was["frames"]) / FPS
        for clip, (_, stop) in after["clips"].items():
            prior = before["clips"].get(clip)
            if (clip == name or clip.startswith(name + "-")) and prior and prior[1] >= was_end - 1.5 / FPS and stop < end - 1.5 / FPS:
                why.append(f"clip {clip} now ends {end - stop:.2f} s before the scene: blank footage")
        if why:
            out[name] = why
        else:
            same += 1
    return out, same


def at_new_joins(lines, old, new, near=1.5):
    """The verify lines within near seconds of a join the old cut did not have. The rest he has already heard."""
    if old is None:
        return list(lines)
    pairs = lambda K: [(a[1], b[0]) for a, b in zip(K, K[1:])]
    had, at, times = set(pairs(old["keeps"])), 0, []
    for (s, e), join in zip(new["keeps"], pairs(new["keeps"])):
        at += e - s
        if join not in had:
            times.append(at / float(new["fps"]))
    when = [(x, re.search(r"\bat\s+([\d.]+)s", x)) for x in lines]
    return [x for x, m in when if m is None or any(abs(float(m[1]) - t) <= near for t in times)]


# ---------- the steps ----------

class AfterCut:
    def __init__(self, home, log, only=None, checks=True):
        self.lock = threading.Lock()
        self.home = home; self.raw = home / "raw"; self.full = home / "full"; self.log = log
        self.folder = home / "after-cut"; self.file = self.folder / "state.json"; self.checks = checks; self.only = only
        self.edl = object_at(self.raw / "edl.json"); self.review = object_at(self.raw / "cut_review.json")
        if not self.edl.get("keeps") or not cut_binding.approval_matches(self.edl, self.review):
            raise Decide("he has not approved this cut (raw/edl.json and raw/cut_review.json do not hold the same approved joins)")
        cut_binding.validate_cut(self.raw, self.edl)
        self.cut = digest([self.edl["keeps"], self.edl["inputs"], self.edl["timings"]])
        # full-note*: corrections prepared for the version before this cut (tools/note_drafts.py). They are never carried over.
        self.names = sorted(p.name[5:] for p in home.glob("full-*") if (p / ".writer.json").is_file() and not re.match(r"full-note\d", p.name))
        if only and set(only) - set(self.names) - {"full"}:
            raise Decide(f"no copy named {', '.join(sorted(set(only) - set(self.names) - {'full'}))}")
        self.projects = {n: home / f"full-{n}" for n in self.names}
        # full/ is checked when it has been built before: whole, or the pilot at its front
        self.partial = False
        if rows_of(self.full):
            self.projects["full"] = self.full
            row = rows_of(self.full)[-1]
            self.partial = row["frame0"] + row["frames"] < self.sections_end() - 1
        self.state = self.open_state()

    def sections_end(self):
        """The frame the last built video ended on, on the clock full/ has right now."""
        end = object_at(self.full / "tools/video.json").get("end0", 0) + sum(r[1] for r in read(self.full / "tools/retime.json", []) or [])
        return math.floor(end * FPS + .5)

    def open_state(self):
        prior = object_at(self.file)
        if prior.get("cut") == self.cut:
            self.partial = prior["partial"]
            return prior
        words = read(self.full / "assets/words.json", [])
        c0 = object_at(self.full / "tools/cut0.json")
        # Which cut the project shows right now: the one of the last run, or the draft it was started on. When its clock
        # was moved some other way (retime.json filled, no record here) nothing is known, and every scene gets named.
        old = None
        if prior.get("clock") and digest(words) == prior.get("words"):
            old = {"keeps": prior["keeps"], "fps": prior["fps"], "words": words}
        elif not prior and c0.get("keeps") and read(self.full / "tools/retime.json", None) == []:
            old = {"keeps": c0["keeps"], "fps": c0["fps"], "words": words}
        label = "draft" if not c0.get("reviewed") and not prior else f"cut{len(prior.get('labels', [])) + 1}"
        while any((self.full / "assets").glob(f"*.before-{label}.*")):
            label += "x"
        state = {"cut": self.cut, "keeps": self.edl["keeps"], "fps": self.edl["fps"], "partial": self.partial, "label": label,
                 "labels": [*prior.get("labels", []), label], "old": old, "checked": {},
                 "words": digest(read(self.raw / "cut_words.json")),
                 "before": {n: snapshot(p) for n, p in self.projects.items()}}
        for n, p in self.projects.items():                            # the pages themselves, to see how far a beat moved
            aside = self.folder / "before" / n; aside.mkdir(parents=True, exist_ok=True)
            for f in aside.glob("*.html"):
                f.unlink()
            for scene in state["before"][n]["scenes"]:
                page = p / "compositions" / (scene + ".html")
                if page.is_file():
                    (aside / page.name).write_bytes(page.read_bytes())
        write_json(self.file, state)
        return state

    def keep(self, **rows):
        with self.lock:                                               # verify runs beside the other steps
            self.state.update(rows); write_json(self.file, self.state)

    def rendered(self):
        done = object_at(self.raw / "rendered.json")
        return bool(done.get("reviewed") and not done.get("draft") and cut_binding.current_render(self.raw, self.edl, done))

    def render(self):
        t = time.time()
        if self.rendered():
            return self.log.line("render", "already there", 0)
        lock = self.raw / ".cut-render.lock"
        page_until = (self.raw / "cut_review.json").stat().st_mtime + 15       # the page starts its own on his click
        waited = False
        while True:
            try:
                with exclusive(lock, timeout=0):
                    free = True
            except TimeoutError:
                free = False
            if free and self.rendered():
                return self.log.line("render", "by the review page" if waited else "already there", time.time() - t)
            if free and time.time() > page_until:
                break
            if not free and not waited:
                waited = True; self.log.line("render", "running (the review page or another command); waiting for it")
            time.sleep(.5)
        out = self.log.run("render", [*PY, ROOT / "tools/rawcut.py", "render", self.raw])[1]
        if not self.rendered():
            raise RuntimeError("the render ended without a complete cut. Read after-cut/render.log")
        self.log.line("render", last(out, 1), time.time() - t)

    def verify(self):
        t = time.time()
        if self.state.get("verified"):
            return self.log.line("verify", self.state["verified"], 0)
        out = self.log.run("verify", [*PY, ROOT / "tools/rawcut.py", "verify", self.raw])[1]
        found = [x.strip() for x in out.splitlines() if re.match(r"(MISSING|EXTRA|CHANGED|PAUSE|REPEAT|RUN-ON)\b", x)]
        mine = at_new_joins(found, self.state["old"], {"keeps": self.edl["keeps"], "fps": self.edl["fps"]})
        text = (f"{len(found)} line(s) in after-cut/verify.log, {len(mine)} of them at a join the listen changed" if found else "same words heard")
        text += "".join(f"\n        {x}" for x in mine)
        self.keep(verified=text)
        self.log.line("verify", text, time.time() - t)

    def clock(self):
        """The new words and times in full/, without its picture. The old tracks step aside first, so nothing can be
        built or rendered with a face track that belongs to another cut."""
        t = time.time(); assets = self.full / "assets"
        if self.state.get("clock") and digest(read(assets / "words.json")) == self.state["words"]:
            return self.log.line("clock", "already there", 0)
        for name in ("face.json", "face.mp4", "voice.m4a", "words.json"):
            f = assets / name; aside = f.with_name(f"{f.stem}.before-{self.state['label']}{f.suffix}")
            if f.exists() and not aside.exists():
                f.rename(aside)
        (assets / "words.json").write_bytes((self.raw / "cut_words.json").read_bytes())
        rows = new_project.retime(self.home, self.full)
        if rows is None:
            raise Decide("full/tools/cut0.json is missing, so the times cannot be moved by themselves. Fill tools/retime.json by hand (README.md)")
        cfg = object_at(self.full / "tools/video.json")
        end = cfg.get("dialogueEnd0", cfg["end0"]) + sum(r[1] for r in rows)
        if abs(end - self.edl["dur"]) > 1 / FPS + 1e-6:
            raise Decide(f"the moved sections end at {end:.3f} s, the cut at {self.edl['dur']} s. Check cut0.json and end0 in video.json")
        self.keep(clock=True)
        self.log.line("clock", f"{len(rows)} place(s) moved, {sum(r[1] for r in rows):+.2f} s in all", time.time() - t)

    def sync(self):
        t = time.time()
        if not self.names:
            return
        try:
            files = writers.sync(self.home, self.names)
        except ValueError as e:
            raise Decide(f"writer copies: {e}")
        self.log.line("sync", ", ".join(f"{n}: {len(f)} file(s)" for n, f in files.items()), time.time() - t)

    def build_one(self, name):
        project = self.projects[name]; cmd = ["node", "tools/build.mjs"]
        if name != "full":
            stems = object_at(project / ".writer.json").get("sections", {})
            ids = [s.partition("-")[0] for s in stems if (project / "tools/sections" / f"{s}.mjs").is_file()]
            if not ids:
                return name, None
            cmd.append("--sections=" + ",".join(ids))
        elif self.partial:
            cmd.append("--partial")
        try:
            self.log.run(f"build-{name}", cmd, cwd=project)
        except RuntimeError as e:
            text = (self.folder / f"build-{name}.log").read_text("utf8")
            gone = re.search(r"^Error: cue not found: (.*)$", text, re.M)
            if not gone:                                              # node prints the reason above its stack
                why = re.search(r"^\w*Error: .*$", text, re.M)
                return name, f"{why[0]}\n        whole log: after-cut/build-{name}.log" if why else str(e)
            where = re.search(r"/sections/([^/\n]+\.mjs:\d+)", text)
            note = f'{where[1] if where else project.name}: the cue "{gone[1]}" is on words he cut. Move that beat to words that are still there'
            # the build stops at the first one; the cue check lists them all
            more = self.log.run(f"cues-{name}", ["node", "tools/cuecheck.mjs"], cwd=project, ok=range(256))[1]
            lines = [x.strip() for x in more.splitlines() if " MISSING " in x]
            return name, note + "".join(f"\n        {x}" for x in lines)
        return name, None

    def build(self, when):
        t = time.time()
        with ThreadPoolExecutor(6) as ex:
            bad = [f"[{n}] {text}" for n, text in ex.map(self.build_one, self.projects) if text]
        if bad:
            raise Decide("\n    ".join(bad))
        self.log.line(when, f"{', '.join(self.projects) or 'nothing built yet'}", time.time() - t)

    def joins(self):
        t = time.time(); found = []
        for name, project in self.projects.items():
            if not rows_of(project):
                continue
            scope = ["--partial"] if name == "full" and self.partial else [] if name == "full" else ["--writer", name]
            code, out = self.log.run(f"joins-{name}", [*PY, KIT / "joins_check.py", self.home, *scope], ok=(0, 1, 2))
            if code == 2:
                raise Decide(f"[{name}] {last(out, 1)}")
            if code:
                found += [f"[{name}] {x.strip()}" for x in out.splitlines() if x.startswith("  ")]
        self.log.line("joins", f"{len(found)} finding(s)" if found else "clean", time.time() - t)
        return found

    def media(self):
        t = time.time(); face = self.full / "assets/face.mp4"
        cut = object_at(self.raw / "rendered.json")["outputs"]
        want = {"cut": {k: v["sha256"] for k, v in cut.items()}, "crop": object_at(self.full / "tools/video.json")["face"]["crop"]}
        if self.state.get("media") and face.is_file() and (self.full / "assets/voice.m4a").is_file() and self.state["media"] == dict(want, face=cut_binding.stamp(face)):
            return self.log.line("media", "already there", 0)
        face.unlink(missing_ok=True)                                  # half made, or of an earlier render of this cut
        out = self.log.run("media", [*PY, KIT / "new_project.py", self.home.name, "--refresh-media", "--work", self.home.parent])[1]
        if "MISMATCH" in out or "DOES NOT MATCH" in out:
            raise Decide("the new tracks do not fit the cut: " + next(x for x in out.splitlines() if "M" in x and "MATCH" in x))
        self.keep(media=dict(want, face=cut_binding.stamp(face)))
        self.log.line("media", next((x for x in out.splitlines() if x.startswith("face.mp4")), "face, voice, words"), time.time() - t)

    def preflight(self):
        bad = []
        for name, project in self.projects.items():
            if self.only and name not in self.only or not rows_of(project):
                continue
            t = time.time(); now = digest({str(k): v for k, v in preflight.inputs(self.home, project).items()})
            done = self.state["checked"].get(name)
            if done and done["inputs"] == now:
                code, text = done["exit"], done["text"] + " (unchanged since)"
            else:
                scope = ["--partial"] if name == "full" and self.partial else [] if name == "full" else ["--writer", name]
                code, out = self.log.run(f"preflight-{name}", [*PY, KIT / "preflight.py", self.home, *scope], ok=(0, 1, 4))
                text = last(out, 1)
                if code != 4:
                    self.state["checked"][name] = {"inputs": digest({str(k): v for k, v in preflight.inputs(self.home, project).items()}),
                                                   "exit": code, "text": text}
                    self.keep()
            self.log.line(f"preflight {name}", {0: "clean", 1: "findings to read", 4: "INCOMPLETE"}[code] + f": {text}", time.time() - t)
            if code:
                bad.append(f"[{name}] preflight {'has findings' if code == 1 else 'could not finish'}: after-cut/preflight-{name}.log")
        return bad

    def scenes(self):
        new = {"keeps": self.edl["keeps"], "fps": self.edl["fps"], "words": read(self.raw / "cut_words.json")}
        eye, same = {}, 0
        for name, project in self.projects.items():
            before = self.state["before"].get(name) or {"scenes": {}, "clips": {}}

            def pages(scene, name=name, project=project):
                pair = [self.folder / "before" / name / (scene + ".html"), project / "compositions" / (scene + ".html")]
                return [f.read_text("utf8") for f in pair] if all(f.is_file() for f in pair) else None
            rows, n = changed_scenes(before, snapshot(project), self.state["old"], new, pages)
            for scene, why in rows.items():
                eye.setdefault(scene, {"in": [], "why": why})["in"].append(name)
            same += n
        write_json(self.folder / "scenes.json", {"cut": self.cut, "look_at": eye, "unchanged": same})
        return eye, same

    def report(self):
        eye, same = self.scenes()
        print(f"\nLook at {len(eye)} scene(s). {same} show the same page (beats within a frame) over the same recorded frames.", flush=True)
        for scene, row in eye.items():
            print(f"  {scene:<22} {', '.join(row['in']):<8} {'; '.join(row['why'])}", flush=True)

    def go(self):
        """The slow half (render, verify) and the quick half (clock, builds, joins) side by side, then what needs both."""
        with ThreadPoolExecutor(2) as ex:
            slow = [ex.submit(self.render), ex.submit(self.verify)]
            stop, found = None, []
            try:
                self.clock(); self.sync(); self.build("build"); found = self.joins(); self.report()
            except Decide as e:                                       # the render goes on: it is needed whatever he decides
                stop = e; self.log.line("DECIDE", str(e))
            slow[0].result()
            if (self.full / "tools/video.json").is_file() and self.state.get("clock"):
                self.media()
            slow[1].result()
        if stop:
            raise stop
        self.sync(); self.build("rebuild")
        if self.checks:
            found += self.preflight()
        write_json(self.folder / "times.json", self.log.rows)
        return found


def footage_ahead(home):
    """footage.py --prepare on its own: nobody waits for it, it gives way to renders, and nothing here depends on it."""
    try:
        flags = {"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.BELOW_NORMAL_PRIORITY_CLASS} \
            if sys.platform == "win32" else {"start_new_session": True}
        with open(home / "after-cut/footage.log", "wb") as log:
            subprocess.Popen([*PY, str(KIT / "footage.py"), str(home), "--prepare"], cwd=ROOT, stdin=subprocess.DEVNULL, stdout=log, stderr=log, **flags)
    except Exception as e:                                            # noqa: BLE001 - a convenience never stops the hand-off
        print(f"note: the small copies of the footage are not being made ({e})", file=sys.stderr)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("home", type=Path)
    p.add_argument("--no-preflight", action="store_true")
    p.add_argument("--only", default="", help="preflight only these copies, e.g. A,C or full")
    a = p.parse_args(argv)
    home = a.home.resolve(); folder = home / "after-cut"
    if not (home / "full/tools/video.json").is_file():
        print(f"{home} has no long-form project yet: run new_project.py first", file=sys.stderr)
        return 2
    folder.mkdir(exist_ok=True); log = Log(folder); run = None
    try:
        with exclusive(folder / ".lock", timeout=0):
            run = AfterCut(home, log, [x for x in a.only.split(",") if x], not a.no_preflight)
            found = run.go()
            eye = object_at(folder / "scenes.json").get("look_at", {})
    except TimeoutError as e:
        print(f"after_cut is already running for this project ({e})", file=sys.stderr)
        return 2
    except Decide as e:
        if run:                                                       # the writers go on while somebody decides
            footage_ahead(home)
        print(f"\nSTOPPED, somebody has to decide:\n    {e}\nThen run the same command again; what is finished stays.", flush=True)
        return 3
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as e:
        print(f"\nFAILED: {e}\nNothing after this step ran. The same command continues from here.", file=sys.stderr, flush=True)
        return 1
    footage_ahead(home)
    if run.state.get("verified"):
        print(f"\nWords heard in the approved cut: {run.state['verified']}", flush=True)
    if found:
        print("\nTo settle:\n    " + "\n    ".join(found), flush=True)
    print(f"\n{'Ready apart from the lines above' if found else 'Ready'} after {time.time() - log.t0:.0f} s. "
          f"Stills of the {len(eye)} scene(s) above, then the pilot render.", flush=True)
    return 3 if found else 0


if __name__ == "__main__":
    import timesheet
    timesheet.start()
    sys.exit(main())
