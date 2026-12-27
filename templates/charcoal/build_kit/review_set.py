#!/usr/bin/env python3
"""Everything a reviewer looks at, made once by the writer: python -B templates/charcoal/build_kit/review_set.py work/<id> A

It comes back at once and draws in the background, so go on with your preflight and your notes. It makes, in a new folder
work/<id>/review/A/set-01/ (then set-02 and so on; a finished set never changes):

  sheet-01.jpg ...      25, 60 and 95 percent of every scene
  strip-<scene>.jpg     its motion: 12 even frames of a scene that animates something, 6 of one that only plays footage. None for his
                        plain camera or plain screen: they have no design
  joins-01.jpg ...      both sides of every cut: the last frame of a scene beside the first of the next
  changed-01.jpg ...    from the second set on: every scene that changed since the set before, BEFORE beside AFTER
  cuts-01.jpg ...       and the cuts on both sides of it: the last 2 and first 2 frames, before and after
  every frame at full size (<scene>_60.png, <scene>_strip-08.jpg), and manifest.json with the exact files it shows

  ... review_set.py work/<id> A --check      where the newest set is, what to read, and whether the chapter moved on since
  ... review_set.py work/<id> A --scenes a,b   only these scenes: a finished part of a chapter that is still being written
  ... review_set.py work/<id> A --since 2    compare with set-02, the one the reviewer read, not with the newest
  ... review_set.py work/<id> A --here       draw here instead of in the background

What changed is read from the build: a scene's page, files, crop, length, words and face window (changed.py). When only
something differs that all scenes share, the drawn pictures of both sets decide.

--check never waits. It leaves with 0 (the set shows the chapter as it is now), 3 (the chapter moved on), 4 (still being
drawn) or 1 (no set). A scene that did not change since the set before is taken over from it, not drawn again, and so are the
stills and strips the writer made of exactly this state of a scene, where the fast stills are on (Windows by default).
Change a scene while the set is being drawn and it is drawn again. CLAUDE_EDIT_REVIEW_SET=0 makes the old set: stills.py --all.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import shutil
import sys
import time

import changed as ch
import job
import stills as st
from chapter_scope import is_selection, selection

CELL, STRIP_CELL, FRAMES, FEW = 1100, 640, 12, 6
IDLE, BUSY = 96, 24             # stills asked for at once: few while others wait, so that a writer's three stills stay quick
ROUNDS, REBUILD = 5, 90         # how often a scene that keeps changing is tried; seconds to wait for a build that is under way


class Moving(Exception):
    """The chapter is between two builds."""


# ---- where ----
def places(run, name):
    home = Path(run).resolve()
    if not home.is_dir() and (st.ROOT / run).is_dir():
        home = (st.ROOT / run).resolve()
    name = name.removeprefix("full-")
    project = home / ("full" if name == "full" else f"full-{name}")
    if not re.fullmatch(r"[A-Za-z0-9][\w-]*", name) or not project.is_dir():
        sys.exit(f"no chapter copy {project}")
    return home, name, project, home / "review" / name


def sets(base):
    return sorted((p for p in base.glob("set-*") if re.fullmatch(r"set-\d+", p.name) and (p / "manifest.json").is_file()), key=lambda p: int(p.name[4:]))


def manifest(folder):
    return job.load(folder / "manifest.json")


# ---- the chapter as it is built now ----
def built(project):
    """(page, rows, {scene: what it shows and where}, {file: sha256}, hosts). Raises Moving when sources and build do not match."""
    try:
        rows = st.current_slices(project)
        page, hosts = st.clocks(project)
        if [r["id"] for r in rows] != [h["id"] for h in hosts]:
            raise ValueError("the scene list does not match the built page. Rebuild.")
        hashes = selection(project)["hashes"] if is_selection(project) else {}
        state = st.shows(project, page, hosts)
        for r in rows:
            r["strip"] = 0 if r.get("ff") else FRAMES if animates((project / "compositions" / f"{r['id']}.html").read_text(encoding="utf8")) else FEW
    except (ValueError, TypeError, OSError) as error:
        raise Moving(str(error)) from error
    return page, rows, state, hashes, hosts


def animates(page):
    """Anything on the page's own timeline, or drawn by a script. Without it the scene is footage or a still picture on a plain page."""
    code = "\n".join(re.findall(r"<script\b[^>]*>(.*?)</script>", page, flags=re.S))
    return bool(re.search(r"\btl\s*\.\s*\w+\s*\(|<canvas|@keyframes|\bgetContext\b", code + page)) or len(re.findall(r"\bgsap\.\w+", code)) != 1


def settled(project, longest=REBUILD):
    end = time.time() + longest
    while True:
        try:
            return built(project)
        except Moving:
            if time.time() > end:
                raise
            time.sleep(1)


def media(project, ids):
    names = {n for i in ids for n in st.named((project / "compositions" / f"{i}.html").read_text(encoding="utf8"))}
    return {n: st.stamp(project / st.unquote(n)) for n in sorted(names)}


# ---- what a scene needs ----
def wanted(row):
    """[(file, frame of the video, label)]: its three stills, its strip, and the frames at its cuts that the strip lacks."""
    a, n = st.scene_frames(row)
    out = [(s["name"], s["time"], s["label"]) for s in st.at_places(row, st.PLACES)]
    if not row["strip"]:
        more = [st.still(row["id"], a, a, n, "first"), st.still(row["id"], a + n - 1, a, n, "last")]
    else:
        more = st.strip(row, row["strip"])
    more += [st.still(row["id"], a + min(1, n - 1), a, n, "second"), st.still(row["id"], a + max(0, n - 2), a, n, "last but one")]
    return out + [(s["name"].replace(".png", ".jpg"), s["time"], s["label"]) for s in more]


def ends(row):
    """Its first, second, last but one and last frame, out of `wanted`."""
    rest = [w for w in wanted(row) if w[0].endswith(".jpg")]
    return rest[0], rest[-2], rest[-1], rest[-3]


def link(old, new):
    try:
        os.link(old, new)                                 # both are finished pictures that nobody writes to again
    except OSError:
        shutil.copy2(old, new)


class Drawing:
    def __init__(self, project, base, only, since=None):
        self.project, self.base, self.only = project, base, only
        self.earlier = [(p, manifest(p)) for p in reversed(sets(base))]
        # What a reviewer has read is the newest finished set, not one whose drawing was stopped, and rather a whole one than a part.
        done = [x for x in self.earlier if x[1].get("state") == "ready"]
        self.old, self.before = next((x for x in done if only or not x[1].get("only")), done[0] if done else (None, {}))
        if since:
            self.old, self.before = next(((p, d) for p, d in done if int(p.name[4:]) == since), (None, None))
            if not self.old:
                sys.exit(f"no finished set-{since:02d} in {base}")
        number = max([int(p.name[4:]) for p in base.glob("set-*") if p.name[4:].isdigit()], default=0) + 1
        self.out = base / f"set-{number:02d}"
        self.began = time.time()
        self.said = st.Words(project)
        self.data = {"schema": 1, "project": project.name, "set": self.out.name, "state": "drawing", "started": time.strftime("%Y-%m-%d %H:%M:%S"),
                     "previous": self.old.name if self.old else None, "only": only, "scenes": {}, "sheets": {}, "warnings": []}
        self.pool = ThreadPoolExecutor(min(8, os.cpu_count() or 2))
        self.small, self.drawn, self.taken, self.gaps = {}, 0, 0, {}

    def save(self):
        self.data["seconds"] = round(time.time() - self.began, 1)
        job.write(self.out / "manifest.json", self.data)

    # -- the chapter --
    def look(self):
        """Read the chapter. A scene that changed loses its pictures here. Its clips are cut first: a new cut is a new picture."""
        ids = self.only or [p.stem for p in (self.project / "compositions").glob("*.html")]
        if st.missing_clips(self.project, ids):
            settled(self.project)
            st.cut_clips(self.project, ids)
        page, rows, state, self.files, hosts = settled(self.project)
        self.data["inputs"] = ch.inputs(self.project, page, hosts, rows, self.data.get("inputs") or self.before.get("inputs"))
        self.order = [r["id"] for r in rows]
        if self.only:
            if bad := [i for i in self.only if i not in state]:
                sys.exit(f"no such scene here: {', '.join(bad)}")
            rows = [r for r in rows if r["id"] in self.only]
        self.rows, scenes = rows, self.data["scenes"]
        self.own = self.writers_own()
        for row in rows:
            i = row["id"]
            if i in scenes and scenes[i]["shows"] == state[i]:
                continue
            for name in scenes.get(i, {}).get("have", []):
                (self.out / name).unlink(missing_ok=True)
                self.small.pop(name, None)
                self.gaps.pop(name, None)
            (self.out / f"strip-{i}.jpg").unlink(missing_ok=True)
            scenes[i] = {"shows": state[i], "strip": bool(row["strip"]), "have": [], "from": None}
            self.take_over(row, scenes[i])
        for gone in set(scenes) - {r["id"] for r in rows}:
            for name in scenes.pop(gone)["have"]:
                (self.out / name).unlink(missing_ok=True)
        self.data["scenes"] = {r["id"]: scenes[r["id"]] for r in rows}

    def writers_own(self):
        """{(scene, what it shows, frame): picture} of the stills the writer drew while building. stills.py notes them only
        when the scene was the same before and after, and nothing went wrong."""
        out = {}
        for note in (self.project / ".hyperframes/stills").glob(f"*/{st.DRAWN}"):
            data = job.load(note)
            for name, (scene, frame) in data.get("frames", {}).items():
                if shows := data.get("scenes", {}).get(scene):
                    out[scene, *shows, frame] = note.parent / name
        return out

    def take_over(self, row, scene):
        # A picture drawn with a warning (a file that did not load) is not trusted a second time: it is drawn again.
        was = [(p, s) for p, d in self.earlier if (s := d.get("scenes", {}).get(row["id"], {})).get("shows") == scene["shows"] and not s.get("warned")]
        for name, t, _ in wanted(row):
            mine = self.own.get((row["id"], *scene["shows"], round(t * st.FPS)))
            old = next((p for p, s in was if name in s.get("have", []) and (p / name).is_file()), None)
            if old:
                link(old / name, self.out / name)
                scene["from"] = old.name
            elif mine and mine.is_file():
                self.keep(mine, name)
                self.taken += 1
            else:
                continue
            scene["have"].append(name)

    # -- pictures --
    def missing(self, strips):
        out = []
        for row in self.rows:
            have = set(self.data["scenes"][row["id"]]["have"])
            todo = [w for w in wanted(row) if w[0] not in have and (strips or w[0].endswith(".png"))]
            if todo:
                out.append((row["id"], todo))
        return out

    def others_wait(self):
        try:
            now = st.Warm().ask("/status")
            return now["waiting"] > 0 or now["busy"] > 0
        except (OSError, ValueError, KeyError):
            return False

    def draw(self, strips):
        """Draw what is missing, a few scenes at a time. What was drawn while its scene changed is thrown away."""
        todo = self.missing(strips)
        while todo:
            room, part = BUSY if self.others_wait() else IDLE, []
            while todo and (not part or sum(len(w) for _, w in part) + len(todo[0][1]) <= room):
                part.append(todo.pop(0))
            shots, frame = {}, {}                         # one picture per moment, whatever it is used for
            for i, want in part:
                for name, t, _ in want:
                    shots.setdefault((i, t), {"scene": i, "time": t, "name": f"{i}_{round(t * st.FPS)}.png"})
            raw = self.out / ".raw"
            shutil.rmtree(raw, ignore_errors=True)
            raw.mkdir()
            result = st.take(self.project, list(shots.values()), raw)
            self.data["warnings"] = list(dict.fromkeys(self.data["warnings"] + result["warnings"]))
            for i, _ in part if result["warnings"] or result["code"] else ():
                self.data["scenes"][i]["warned"] = True
            self.data["route"] = result["route"]
            try:
                state = settled(self.project)[2]
            except Moving:
                state = {}
            for i, want in part:
                scene = self.data["scenes"][i]
                if state.get(i) != scene["shows"]:
                    continue                              # `look` starts it afresh
                for name, t, _ in want:
                    file = raw / shots[i, t]["name"]
                    if file.is_file():
                        frame[name] = self.pool.submit(self.keep, file, name)
                        scene["have"].append(name)
            for f in frame.values():
                f.result()
            self.drawn += len(frame)
            shutil.rmtree(raw, ignore_errors=True)
            for i, _ in part:
                self.strip_sheet(i)
            self.save()
            yield

    def keep(self, file, name):
        tmp = self.out / f".{name}"
        if name.endswith(".jpg"):
            from PIL import Image
            with Image.open(file) as im:                  # a strip is 12 full-size frames: as PNG a chapter would take a gigabyte
                im.convert("RGB").save(tmp, quality=95, subsampling=0)
        else:
            shutil.copyfile(file, tmp)
        os.replace(tmp, self.out / name)

    # -- sheets --
    def item(self, row, want, label=None):
        name, t, label = *want[:2], label or want[2]
        m, sec = divmod(t, 60)
        at = max(0, t - st.scene_frames(row)[0] / st.FPS)
        return {"scene": row["id"], "name": name, "said": self.said.at(t),
                "title": "  ".join((row["id"], label.replace("strip ", "frame "), f"{int(m)}:{sec:05.2f}", f"{at:.2f} s in"))}

    def make(self, items, cols, cell, name):
        thumbs = {}
        for s in items:
            thumbs[s["name"]] = self.small.setdefault(s["name"], {}).get(cell) or self.pool.submit(st.small, self.out / s["name"], cell)
            if not name.startswith("strip-"):
                self.small[s["name"]][cell] = thumbs[s["name"]]
        tmp = self.out / f".{name}"
        st.sheet(items, thumbs, cols, cell, tmp)
        os.replace(tmp, self.out / name)
        return name

    def strip_sheet(self, i):
        row, scene = next(r for r in self.rows if r["id"] == i), self.data["scenes"][i]
        frames = [w for w in wanted(row) if w[2].startswith("strip ")]
        if frames and all(w[0] in scene["have"] for w in frames) and not (self.out / f"strip-{i}.jpg").is_file():
            self.make([self.item(row, w) for w in frames], 4, STRIP_CELL, f"strip-{i}.jpg")

    def sheets(self, kind, items, cols, cell, per):
        names = [self.make(items[k:k + per], cols, cell, f"{kind}-{n + 1:02d}.jpg") for n, k in enumerate(range(0, len(items), per))]
        for old in self.out.glob(f"{kind}-*.jpg"):
            if old.name not in names:
                old.unlink()
        self.data["sheets"][kind] = names

    def gap(self, name):
        """How much a picture differs from the same one of the set before. None when one of them is not there."""
        old, new = self.old / name, self.out / name
        if name not in self.gaps:
            if not (old.is_file() and new.is_file()):
                return None
            self.gaps[name] = self.pool.submit(ch.gap, old, new)
        return self.gaps[name].result()

    def changed(self):
        """{scene: why}, by what it is built from. Where only shared things differ, or the older set does not say, by its pictures."""
        was, scenes = self.before["scenes"], self.data["scenes"]
        moved = {i for i, s in scenes.items() if was.get(i, {}).get("shows") != s["shows"]}
        # The set before showed a part of the chapter: what it left out may be unchanged, but nobody has seen it.
        self.data["unseen"] = [i for i in scenes if i not in was] if self.before.get("only") else []
        if "inputs" in self.before:
            why, shared = ch.compare(self.before["inputs"], self.data["inputs"])
            why = {i: w for i, w in why.items() if i in scenes}
            shared = shared & set(scenes) | {i for i in moved if i in was and i not in why}
        else:
            why, shared = {i: ["new"] for i in scenes if i not in was and i not in self.data["unseen"]}, {i for i in moved if i in was}
        self.data["same_look"] = []
        rows = {r["id"]: r for r in self.rows}
        for i in shared:
            gaps = [self.gap(w[0]) for w in wanted(rows[i])]
            known = [g for g in gaps if g is not None]
            if len(known) < 3:
                why[i] = ["shared style or script, and no pictures to compare"]
            elif max(known) > ch.STILL:
                why[i] = ["shared style or script"]
            else:
                self.data["same_look"].append(i)
        return {i: why[i] for i in scenes if i in why and i not in self.data["unseen"]}

    def pairs(self, changed):
        """The clearest picture of every changed scene and one more still that differs, BEFORE beside AFTER."""
        items = []
        for row in (r for r in self.rows if r["id"] in changed):
            i, all_ = row["id"], [w for w in wanted(row) if w[0] in self.data["scenes"][row["id"]]["have"]]
            if i not in self.before["scenes"]:
                show = [w for w in all_ if w[2] == "60%"]
            else:
                order = sorted(((self.gap(w[0]) or 0, w) for w in all_), key=lambda x: -x[0])
                order = [w for g, w in order if g > ch.STILL]
                show = order[:1] + [w for w in order[1:] if w[0].endswith(".png")][:1]
                if not show and all_:
                    self.data["no_difference_seen"].append(i)
            for w in sorted(show, key=lambda w: w[1]):
                items += self.pair(row, w, CELL)
        return items

    def pair(self, row, want, cell):
        """The same place in the old set and in this one."""
        from PIL import Image
        new = self.item(row, want)
        old, now = self.old / want[0], self.out / want[0]

        def before():
            return st.small(old, cell) if old.is_file() else Image.new("RGB", (cell, cell * 9 // 16), "#7a1f1f")
        after = lambda: ch.marked(before(), st.small(now, cell)) if old.is_file() else st.small(now, cell)
        return [{**new, "title": ("BEFORE  " if old.is_file() else "NOT IN THE OLD SET  ") + new["title"], "picture": before},
                {**new, "title": "AFTER  " + new["title"], "picture": after}]

    def cut_pairs(self, cuts):
        rows, items = {r["id"]: r for r in self.rows}, []
        for a, b in cuts:
            four = [(rows[a], ends(rows[a])[2]), (rows[a], ends(rows[a])[3]), (rows[b], ends(rows[b])[0]), (rows[b], ends(rows[b])[1])]
            if not all((self.out / w[0]).is_file() for _, w in four):
                continue
            both = [self.pair(r, (w[0], w[1], label), STRIP_CELL) for (r, w), label in zip(four, ("last but one", "last", "first", "second"))]
            if all(self.gap(w[0]) == 0 for _, w in four):
                items += [{**y, "title": y["title"].replace("AFTER", "AS BEFORE", 1)} for _, y in both]
            else:
                items += [x for x, _ in both] + [y for _, y in both]
        return items

    def still_sheets(self):
        have = lambda row: [w for w in wanted(row) if w[0].endswith(".png") and w[0] in self.data["scenes"][row["id"]]["have"]]
        self.sheets("sheet", [self.item(r, w) for r in self.rows for w in have(r)], 2, CELL, 4)

    def changed_sheets(self):
        if not self.before:
            return
        self.data["no_difference_seen"] = []
        why = self.changed()
        self.data["changed"], self.data["why"] = list(why), why
        self.data["gone"] = [i for i in self.before["scenes"] if i not in self.data["scenes"]] if not self.only else []
        here, before = set(self.data["scenes"]), [] if self.only or self.before.get("only") else list(self.before["scenes"])
        cuts = [c for c in ch.around(self.order, set(why), before) if here.issuperset(c)]
        self.data["neighbours"] = [i for i in self.data["scenes"] if i not in why and any(i in c for c in cuts)]
        if len(why) < len(self.rows):
            self.data["sheets"]["changed"] = ch.sheets(self.out, "changed", self.pairs(why), 2, CELL, 4)
            self.data["sheets"]["cuts"] = ch.sheets(self.out, "cuts", self.cut_pairs(cuts), 4, STRIP_CELL, 16)

    def join_sheets(self):
        """Pairs in the order of the video, two pairs in a row. The chapter's own first and last frame close the list."""
        items, order = [], self.order
        sides = {r["id"]: [self.item(r, ends(r)[0], "first frame"), self.item(r, ends(r)[3], "last frame")] for r in self.rows}
        for a, b in zip(self.rows, self.rows[1:]):
            if order.index(b["id"]) == order.index(a["id"]) + 1:
                items += [sides[a["id"]][1], sides[b["id"]][0]]
        items += [sides[self.rows[0]["id"]][0], sides[self.rows[-1]["id"]][1]]
        items = [s for s in items if (self.out / s["name"]).is_file()]
        self.sheets("joins", items, 4, STRIP_CELL, 12)

    def run(self):
        self.out.mkdir(parents=True)
        between = False
        try:
            self.look()
            ids = [r["id"] for r in self.rows]
            for w in st.heavy(self.project, ids, st.FRAMES_IN_SET):
                print(w, file=sys.stderr, flush=True)
            for n in range(ROUNDS):
                if n:
                    self.look()
                if n and not self.missing(True):
                    break
                for _ in self.draw(False):
                    pass
                self.still_sheets()
                self.save()
                print(f"stills ready: {len(self.rows)} scenes in {self.out}. Now the strips.", flush=True)
                left = len(self.missing(True))
                for _ in self.draw(True):
                    print(f"strips: {left - len(self.missing(True))} of {left} scenes, {time.time() - self.began:.0f} s", flush=True)
            for row in self.rows:
                self.strip_sheet(row["id"])               # taken over from the set before
            self.still_sheets()
            self.join_sheets()
            self.changed_sheets()
            self.data["files"], self.data["media"] = self.files, media(self.project, [r["id"] for r in self.rows])
        except Moving as error:
            between = True                                # its last look is missing, and with it the sheets of the cuts
            self.data["warnings"].append(f"the chapter was between two builds: {error}")
        finally:
            shutil.rmtree(self.out / ".raw", ignore_errors=True)
            self.pool.shutdown()
        lost = {i: [w[0] for w in want] for i, want in self.missing(True)} if hasattr(self, "rows") else {"all": []}
        self.data["sheets"]["strips"] = {i: f"strip-{i}.jpg" for i in self.data["scenes"] if (self.out / f"strip-{i}.jpg").is_file()}
        self.data["missing"] = lost
        self.data["state"] = "unfinished" if lost or between else "ready"
        self.data["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
        self.data["pictures_drawn"], self.data["pictures_from_the_writer"] = self.drawn, self.taken
        self.save()
        return self.data["state"] == "ready"


# ---- what it tells people ----
def compare(project, data):
    """Scenes of the set that look different now, and source files that changed without a build."""
    try:
        page, hosts = st.clocks(project)
        now = st.shows(project, page, hosts)
    except (OSError, ValueError):
        now = {}
    moved = [i for i, s in data["scenes"].items() if now.get(i) != s["shows"]]
    if not data.get("only"):
        moved += [i for i in now if i not in data["scenes"]]
    from edit_evidence import sha
    built_from = job.load(project / "tools/selection.json").get("hashes", {})      # a source that is in the build shows in its scenes
    now_is = lambda f: sha(project / f) if (project / f).is_file() else None
    edited = [f for f, was in data.get("files", {}).items() if f.startswith("tools/") and now_is(f) not in (was, built_from.get(f))]
    if not is_selection(project):                         # a whole build keeps no hashes of its sources
        edited += st.older_than_sources(project)
    return moved, edited


def few(names, most=12):
    return ", ".join(names[:most]) + (f" and {len(names) - most} more" if len(names) > most else "")


def report(home, name, project, base):
    busy = job.Held(base / "drawing")
    drawing = base.is_dir() and busy.path.exists() and not busy.take()
    busy.drop()
    found = sets(base)
    if not found:
        if drawing:
            print(f"DRAWING: the first set of {name} is on its way. Wait for it: job.py wait {home.name}-{name}-set")
            return 4
        print(f"NO SET: nobody made one for {name} yet. Make it: python -B templates/charcoal/build_kit/review_set.py work/{home.name} {name}")
        return 1
    folder, data = found[-1], manifest(found[-1])
    sheets, scenes = data["sheets"], data["scenes"]
    print(folder)
    plain = [i for i, s in scenes.items() if not s["strip"]]
    span = lambda kind: f"{sheets[kind][0]} to {sheets[kind][-1]}" if sheets.get(kind) else "none"
    print(f"stills   {span('sheet')} ({len(scenes)} scenes at 25, 60 and 95 percent)")
    print(f"motion   strip-<scene>.jpg ({sum((folder / f'strip-{i}.jpg').is_file() for i in scenes)} scenes)" + (f". None for his plain camera or screen: {few(plain)}" if plain else ""))
    print(f"cuts     {span('joins')} (the last frame of a scene beside the first of the next)")
    if data.get("only"):
        print(f"only a part of the chapter: {few(list(scenes))}")
    if data.get("previous") and "changed" in data:
        why, all_ = data.get("why", {}), len(data["changed"]) == len(scenes)
        print(f"changed since {data['previous']}: " + ("nothing" if not data["changed"] else "every scene. Look at the whole chapter" if all_ else
              ", ".join(i + (f" ({', '.join(why[i])})" if i in why else "") for i in data["changed"])) + (f". Gone: {few(data['gone'])}" if data.get("gone") else ""))
        if data["changed"] and not all_:
            print(f"         before and after: {span('changed')}; the cuts beside them, 2 frames on each side: {span('cuts')} (neighbours: {few(data.get('neighbours', []), 40) or 'none'})")
        if data.get("unseen"):
            print(f"         {data['previous']} showed only a part. Not in it, so read these whole: {few(data['unseen'], 40)}")
        if data.get("no_difference_seen"):
            print(f"         changed, but no picture here shows it (a movement between two frames?), look at the strip: {few(data['no_difference_seen'], 40)}")
        if data.get("same_look"):
            print(f"         something that all scenes share changed too. {len(data['same_look'])} scenes look exactly as before in every picture")
    for w in data["warnings"]:
        print(f"warning  {w}")
    if drawing and data["state"] == "drawing":
        print(f"DRAWING: {folder.name} is not complete yet. Read what is there first. Then: job.py wait {home.name}-{name}-set")
        return 4
    if data["state"] != "ready":
        what = f"{few(list(data['missing']))} could not be drawn" if data.get("missing") else "its drawing was stopped or the chapter was between two builds"
        print(f"NOT COMPLETE: {what}. Make a new set: review_set.py {home} {name}")
        return 3
    moved, edited = compare(project, data)
    if not moved and not edited:
        print(f"CURRENT: {folder.name} shows " + (f"only a part of {project.name}, these {len(scenes)} scenes, as they are now." if data.get("only") else f"{project.name} as it is now."))
        return 0
    print(f"MOVED ON: since {folder.name} the writer changed " + "; ".join(x for x in (few(moved, 40), f"{few(edited)} (not built yet)" if edited else "") if x)
          + ". The other scenes are as they are now. Go on with this set.")
    return 3


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run", help="work/<id>")
    ap.add_argument("chapter", help="the writer copy: A for work/<id>/full-A")
    ap.add_argument("--scenes", help="only these scene ids, with commas between them")
    ap.add_argument("--since", type=int, help="the number of the set to compare with, instead of the newest finished one")
    ap.add_argument("--check", action="store_true", help="what the newest set shows, and whether the chapter moved on")
    ap.add_argument("--here", action="store_true", help="draw here instead of in the background")
    a = ap.parse_args(argv)
    home, name, project, base = places(a.run, a.chapter)
    if a.check:
        return report(home, name, project, base)
    if os.environ.get("CLAUDE_EDIT_REVIEW_SET") == "0":
        return st.main([str(project), *(["--scenes", a.scenes] if a.scenes else ["--all"]), "--out", str(base)])
    if not a.here:
        try:
            built(project)
        except Moving as error:
            sys.exit(f"No review set: {error}")
        more = (["--scenes", a.scenes] if a.scenes else []) + (["--since", str(a.since)] if a.since else [])
        return job.start(f"{home.name}-{name}-set", [sys.executable, "-B", str(Path(__file__).resolve()), str(home), name, *more, "--here"])
    base.mkdir(parents=True, exist_ok=True)
    lock, end = job.Held(base / "drawing"), time.time() + 2
    while not lock.take():                                # a `--check` may be looking this very moment
        if time.time() > end:
            sys.exit(f"a set of {name} is being drawn already")
        time.sleep(.02)
    try:
        only = [x.strip() for x in a.scenes.split(",") if x.strip()] if a.scenes else None
        drawing = Drawing(project, base, only, a.since)
        good = drawing.run()
    finally:
        lock.drop()
    taken = sum(bool(s["from"]) for s in drawing.data["scenes"].values())
    print(f"{drawing.drawn} pictures drawn" + (f", {drawing.taken} taken over from the writer's own stills" if drawing.taken else "")
          + (f", {taken} scenes from {few(sorted({s['from'] for s in drawing.data['scenes'].values() if s['from']}))}" if taken else "") + f", {drawing.data['seconds']:.0f} s")
    report(home, name, project, base)
    return 0 if good else 1


if __name__ == "__main__":
    sys.path.append(str(st.ROOT / "tools"))
    import timesheet
    timesheet.start()
    sys.exit(main())
