#!/usr/bin/env python3
"""Prepare corrections for his saved notes while he is still watching a long-form review.

  python -B tools/note_drafts.py wait work/<id>                     in the background while the video is open: prints what to do next
  python -B tools/note_drafts.py stopped work/<id> <note>           the agent `wait` told you to stop has ended: its section is free again
  python -B tools/note_drafts.py jobs work/<id>                     where every note stands
  python -B tools/note_drafts.py collect work/<id> --go "<his words>"   after he has finished: bring in what still fits his notes

For the agent on one note (its JOB.md has these lines filled in):
  python -B tools/note_drafts.py run work/<id> <note> -- <command>  every build, still and check, out of the video's way
  python -B tools/note_drafts.py asset work/<id> <note> media/x.mp4 a clip or picture of the video this copy does not have yet
  python -B tools/note_drafts.py done work/<id> <note> --note "<what changed>"
  python -B tools/note_drafts.py question work/<id> <note> "<one short question>"     the note can be read two ways
  python -B tools/note_drafts.py leave work/<id> <note> "<why>"     a cut change, a shared helper: work for after he submits
Also: release (put a job back), clean (remove the copies of finished rounds).

A saved note is not permission. A draft is work in a separate copy of one section (work/<id>/full-note*). The video he
watches, its project, its notes and its approvals are only read. Nothing is rendered, loaded in the player or approved here,
and nothing reaches full/ before `collect`, which needs his own go-ahead in his words. A draft counts for one note with
exactly the words it had: changed words mean a new job, a note he takes back means the draft is thrown away. An agent that was
still writing then keeps its section held until `stopped`: it may save once more, and the next draft would sit in the same file.
While the video is open these programs run at low priority, on Windows also on the processor's slow cores if it has them, two at a time,
and draw in software, so the graphics card stays with his video.

State and jobs: work/<id>/note-drafts/. CLAUDE_EDIT_NOTE_DRAFTS=0 turns all of it off: notes are then worked on after he
submits, as before. That is also what happens to every note this tool is unsure about.
"""
import argparse
import contextlib
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "templates/charcoal/build_kit"
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tools/beat_review"), str(KIT)]
import edit_evidence as evidence
from edit_files import exclusive, write_json, write_text
from ledger import note_ledger, shown_note

SWITCH = "CLAUDE_EDIT_NOTE_DRAFTS"
FOLDER, MARKER = "note-drafts", "v2/editorial/longform.json"
FPS = 30
LAG = 45                    # frames: he presses pause a moment after he sees it
AT_ONCE = 2                 # programs of all drafts together while he watches
RATE = 250_000_000          # bytes a second for copies while he watches
TRACKS = ("face.mp4", "voice.m4a")
WORKING, KEPT = ("waiting", "drafting"), ("drafted",)
SAYS_NOTHING = {"this", "that", "here", "it", "the", "is", "a", "bad", "weird", "wrong", "fix", "change", "redo", "no", "nope", "hmm", "hm",
                "ugh", "why", "what", "wtf", "huh", "not", "good", "like", "dont", "i", "again", "please"}
# These draw on the graphics card, load the player or write to the real project.
NOT_FROM_A_DRAFT = re.compile(r"(?:render_slices(?:_x264)?|to_player|after_cut|new_project|writers|storyboard|face_track|long_warm|"
                              r"long_evidence|scene_still|server|rawcut|clicks|deliver|run|approval|final|autofinal|prefinal|project|ahead|note_drafts|chapter_done)\.py\b"
                              r"|\bhyperframes\.mjs\b", re.I)
KEEP_FREE = 20_000_000_000  # bytes that stay free on his disk: he may be recording


class Stop(Exception):
    """Nothing to do here, in plain words. Exit code 3."""


def on():
    return os.environ.get(SWITCH) != "0"


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def text_id(note):
    """The words and the place he put them on. The same words on another picture are another note."""
    return hashlib.sha256(json.dumps([note["text"], note.get("frame"), note["picture_sha"]], ensure_ascii=False).encode("utf8")).hexdigest()[:16]


def home_of(path):
    path = Path(path).absolute()
    if path.parent.name == "v2":
        path = path.parents[1]
    if path.resolve() != path or not (path / "full").is_dir():
        raise Stop(f"no long-form project in {path}")
    if not (path / MARKER).is_file():
        raise Stop("no long-form review in the player yet, so there is nothing to prepare")
    return path


# ---- what he wrote, read only ----
def stamps(home):
    """When any of these moves there may be something to do. Dates only: the player replaces its files, and an open file would make it try again."""
    out = []
    for rel in ("notes.jsonl", "dropped_notes.json", "beat/current.json", "beat/last_attempt.json", "beat/approvals/active.json", "beat/rounds/head.json", "beat/rounds/frozen.json",
                f"{FOLDER}/state.json"):                             # a finished draft frees its section for the next note
        try:
            s = os.stat(home / rel)
            out.append((s.st_size, s.st_mtime_ns))
        except OSError:
            out.append(None)
    return out


def his_notes(home, pic):
    """{id: note} as the player shows them now, by the player's own rules. A half-written line raises: the caller then changes nothing."""
    path = home / "notes.jsonl"
    if not path.is_file():
        return {}
    text = path.read_text(encoding="utf-8-sig")
    ledger = note_ledger(home / "v2/editorial", home / "beat")
    rows = [shown_note(home / "beat", json.loads(line), ledger, pic["file_sha256"]) for line in text.splitlines() if line.strip()]
    return {n["id"]: n for n in rows}


def approved(home, pic):
    return evidence.object_at(home / "beat/approvals/active.json").get("file_sha256") == pic["file_sha256"]


# ---- our own state ----
def folder(home):
    return home / FOLDER


def fresh(pic, round_):
    return {"schema": 1, "round": round_, "picture": pic["file_sha256"], "revision": pic["composition_rev"], "opened": now(),
            "notes": {}, "copies": {}, "thrown": [], "held": {}, "submitted": None, "reports": []}


@contextlib.contextmanager
def state(home, pic=None):
    """The one place the state is read and written. Saved only when the block ends well."""
    where = folder(home)
    with exclusive(where / ".lock", timeout=600):
        data = evidence.object_at(where / "state.json")
        before = json.dumps(data, sort_keys=True)
        if not data and pic:
            data = fresh(pic, 1)
        yield data
        if json.dumps(data, sort_keys=True) != before:
            write_json(where / "state.json", data)


def entry(data, note_id):
    if note_id not in data.get("notes", {}):
        raise Stop(f"no draft job for note {note_id}")
    return data["notes"][note_id]


def throw(data, note_id, why):
    row = data["notes"].pop(note_id)
    data["thrown"].append({"note": note_id, "text": row["text"], "text_id": row["text_id"], "was": row["state"], "why": why, "at": now(),
                           "started": row.get("started"), "drafted": row.get("drafted")})
    return row


def hold(data, note_id, row, why):
    """Its agent may still save in the copy. Nothing starts in that section and nothing comes out of it until the lead says the agent has ended."""
    data.setdefault("held", {})[note_id] = {"section": row["section"], "text": row["text"], "why": why, "at": now()}


def held(data, section):
    return [i for i, h in data.get("held", {}).items() if h["section"] == section]


def throw_changed(data, his):
    """Throw out every draft whose note no longer says what it answers. Returns [("stop", note id, text)] for the agents still at work."""
    told = []
    for note_id in list(data["notes"]):
        row, note = data["notes"][note_id], his.get(note_id)
        if row["state"] == "used":                          # already in full/: the report names it
            continue
        if note is None or note["closed"]:
            why = "he took the note back"
        elif text_id(note) != row["text_id"]:
            why = "he changed the note"
        else:
            continue
        if row["state"] == "drafting":
            told.append(("stop", note_id, why[0].upper() + why[1:] + "."))
            hold(data, note_id, row, why)
        throw(data, note_id, why)
    return told


def stopped(home, note_id):
    """The lead's word that this agent has ended. Returns (its section, the notes that still hold it)."""
    with state(home) as data:
        if note_id not in data.get("held", {}):
            raise Stop(f"nothing waits for the agent of note {note_id}")
        section = data["held"].pop(note_id)["section"]
        for t in data["thrown"]:
            if t["note"] == note_id and t["was"] == "drafting":
                t["ended"] = now()
        return section, held(data, section)


def confirm(home, note_id):
    rel = home.relative_to(ROOT).as_posix() if home.is_relative_to(ROOT) else home.as_posix()
    return f"python -B tools/note_drafts.py stopped {rel} {note_id}"


# ---- where a note sits ----
def places(home):
    """Scenes of the build he watches: [{id, frame0, frames, section}]."""
    tools = home / "full/tools"
    rows = evidence.read(tools / "slices.json", [])
    retime = evidence.read(tools / "retime.json", []) or []
    mapped = lambda t: t + sum(add for at, add in retime if t > at + 1e-6)          # as to_player.py: written times -> today's
    sections = [(mapped(s["start"]), s["file"]) for s in evidence.object_at(tools / "sections.json").get("sections", [])]
    if not rows or not sections:
        raise Stop("the build has no scene list")
    out = []
    for row in rows:
        mine = [name for start, name in sections if start <= row["frame0"] / FPS + .05]
        out.append({"id": row["id"], "frame0": row["frame0"], "frames": row["frames"], "section": mine[-1] if mine else sections[0][1]})
    return out


def scenes_at(rows, frame):
    """The scene on screen, and the one before it when he paused just after a cut."""
    i = next((i for i, r in enumerate(rows) if r["frame0"] <= frame < r["frame0"] + r["frames"]), None)
    if i is None:
        return []
    before = [rows[i - 1]] if i and frame - rows[i]["frame0"] < LAG else []
    return [rows[i], *before]


def clock(frame):
    return f"{int(frame / FPS) // 60}:{int(frame / FPS) % 60:02d}"


def unclear(text):
    """Only what no reader could act on. Everything else is for the agent, who can still ask."""
    words = re.findall(r"[a-z0-9]+", text.lower().replace("'", ""))
    return not [w for w in words if w not in SAYS_NOTHING]


# ---- out of his way ----
def slow_cores():
    """The processor's slow cores on a machine with two kinds, else []. His video keeps every fast one."""
    if os.name != "nt":
        return []
    import ctypes
    import struct
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    need = ctypes.c_ulong()
    k.GetSystemCpuSetInformation(None, 0, ctypes.byref(need), None, 0)
    buf = ctypes.create_string_buffer(need.value)
    if not need.value or not k.GetSystemCpuSetInformation(buf, need, ctypes.byref(need), None, 0):
        return []
    kinds, at = {}, 0
    while at + 24 <= need.value:
        size, kind = struct.unpack_from("<II", buf, at)
        if not size:
            break
        if kind == 0:
            _, group, cpu, _, _, _, speed = struct.unpack_from("<IHBBBBB", buf, at + 8)
            if group:
                return []           # more than 64 threads: one mask cannot name them
            kinds.setdefault(speed, []).append(cpu)
        at += size
    return sorted(kinds[min(kinds)]) if len(kinds) > 1 and len(kinds[min(kinds)]) >= 4 else []


def step_aside():
    """This process and everything it starts. A machine that refuses keeps normal scheduling: slower for him, never wrong."""
    try:
        if os.name != "nt":
            os.setpriority(os.PRIO_PROCESS, 0, 10)
            return
        import psutil
        me = psutil.Process()
        me.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
        me.ionice(psutil.IOPRIO_LOW)
        cores = slow_cores()
        if cores:
            me.cpu_affinity(cores)
    except (ImportError, OSError, AttributeError, ValueError) as error:
        print(f"note drafts could not lower their priority: {error}", file=sys.stderr)
    except Exception as error:                              # psutil has its own error family
        print(f"note drafts could not lower their priority: {type(error).__name__}", file=sys.stderr)


def quiet_env():
    """Software drawing for the still server and the page check, a still server of their own, one browser and one encode at a time."""
    return dict(os.environ, CLAUDE_EDIT_STILLS_GPU="software", CLAUDE_EDIT_STILLS_NOTES="1", PRODUCER_BROWSER_GPU_MODE="software",
                CLAUDE_EDIT_LAYOUT_LANES="2", CLAUDE_EDIT_CLIP_WORKERS="1", CLAUDE_EDIT_CHECK_FAST_CORES="0", CLAUDE_EDIT_FOOTAGE_PROXY="0")


def command(args, cwd, env=None, log=None):
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    run = subprocess.run([str(a) for a in args], cwd=cwd, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf8", errors="replace", **flags)
    if log:
        write_text(log, run.stdout + run.stderr)
    return run


def copy_file(src, dst, slowly=True):
    """Bytes of our own. Never a second name for a file of the video he is watching."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    started, done = time.monotonic(), 0
    with src.open("rb") as a, dst.open("wb") as b:
        while part := a.read(4 << 20):
            b.write(part)
            done += len(part)
            if slowly and done > 32 << 20:
                time.sleep(max(0, done / RATE - (time.monotonic() - started)))
    s = src.stat()
    os.utime(dst, ns=(s.st_atime_ns, s.st_mtime_ns))
    if dst.stat().st_size != s.st_size:
        raise ValueError(f"{src.name} changed while it was copied")
    return dst


# ---- the copy ----
def tracks(home):
    """One private copy of his face and voice for all drafts of this version. The drafts link to it, not to full/."""
    out = {}
    for name in TRACKS:
        src = home / "full/assets" / name
        if src.is_file():
            s = src.stat()
            dst = folder(home) / "tracks" / f"{s.st_size}-{s.st_mtime_ns}" / name
            if not dst.is_file():
                part = dst.with_suffix(".part")
                copy_file(src, part)
                os.replace(part, dst)
            out[name] = dst
    return out


def shown_media(project, section, scenes):
    """The clips and stills the section's built pages load, and the clips of the cut already made for them."""
    from assemble_chapters import Artwork, read_at_build
    art, clips = Artwork(), set()
    for scene in scenes:
        page = (project / "compositions" / f"{scene}.html").read_text(encoding="utf8")
        art.feed(page)
        clips |= set(re.findall(r"assets/clips/([\w.-]+)\.mp4", page))
    art.close()
    return art.files | read_at_build(project, (project / "tools/sections" / f"{section}.mjs").read_text(encoding="utf8")), clips


def scene_facts(project, rows, clips, moves=False):
    """{scene: all that decides its picture}: its page, how its footage is cropped and placed, its clips. `moves` adds the camera window's
    steps while it is on screen. A copy names its clips in another folder, and the two cache keys follow that name, so none of these count."""
    here = lambda x: json.loads(json.dumps(x).replace("writer-clips/", "assets/clips/"))
    steps = []
    if moves:
        for line in (project / "index.html").read_text(encoding="utf8").splitlines():
            when = re.search(r",\s*([\d.]+)\);\s*$", line)
            if when and line.lstrip().startswith("tl.") and "#ground" not in line:
                steps.append((float(when[1]), line.strip()))
    out = {}
    for row in rows:
        page = here((project / "compositions" / f"{row['id']}.html").read_text(encoding="utf8"))
        mine = [here(c) for c in clips if c.get("footage") == row["id"] or c["file"] in page or here(c)["file"] in page]
        during = [x for t, x in steps if row["start"] - 1e-3 <= t < row["end"] - 1e-3]
        facts = {k: v for k, v in row.items() if k != "key"}
        if isinstance(facts.get("pg"), dict):
            facts["pg"] = {k: v for k, v in facts["pg"].items() if k != "pkey"}
        out[row["id"]] = evidence.digest([page, facts, sorted(mine, key=lambda c: c["id"]), during])
    return out


def copy_facts(slot, moves=False):
    from chapter_scope import selection
    data = selection(slot)                                  # raises when the pages are not the ones these sources build
    return scene_facts(slot, data["slices"], data["clips"], moves)


def base_facts(home, name):
    return folder(home) / "copies" / f"{name}.scenes.json"


def build(slot, section, env=None):
    return command(["node", "tools/build.mjs", f"--sections={section.partition('-')[0]}"], slot, env)


def make_copy(home, data, section, rows):
    """A chapter copy as writers.py makes it, with only what this section shows. It must build the very pages he is watching."""
    import writers
    scenes = [r["id"] for r in rows if r["section"] == section]
    media, clips = shown_media(home / "full", section, scenes)
    name = f"note{section.partition('-')[0]}-{data['picture'][:6]}"
    slot = home / f"full-{name}"
    if slot.exists():                                       # an earlier attempt that did not finish
        remove_copy(home, name)

    def stage(source, dest, _):
        for kind in ("media", "stills", "clips"):
            (dest / kind).mkdir(parents=True, exist_ok=True)
        for path in source.rglob("*"):
            rel = path.relative_to(source).as_posix()
            if (not path.is_file() or rel.startswith("clips/") or ".before-" in path.name or path.name == "face.cut.mp4" or rel in TRACKS
                    or rel.startswith("media/") and rel not in media):
                continue
            copy_file(path, dest / rel)
        for track, path in tracks(home).items():
            writers.transfer(path, dest / track, True)
        for clip in clips:
            for path in (source / "clips" / f"{clip}.mp4", source / "clips" / f"{clip}.json"):
                if path.is_file():
                    copy_file(path, dest.parent / "writer-clips" / path.name)

    full = home / "full"
    paths = [full / "assets" / m for m in media] + [full / "assets/clips" / f"{c}.mp4" for c in clips] + [full / "assets" / t for t in TRACKS]
    need = sum(p.stat().st_size for p in paths if p.is_file())
    if shutil.disk_usage(home).free - need < KEEP_FREE:
        raise ValueError("too little free disk space for a copy")
    started = time.monotonic()
    try:
        writers.prepare(home, [f"{name}={section}"], copy_assets=False, stage=stage)
        copied = time.monotonic() - started
        run = build(slot, section)
        if run.returncode:
            raise ValueError(f"the copy of {section} does not build: {(run.stderr or run.stdout).strip()[-300:]}")
        tools = full / "tools"
        his = scene_facts(full, [r for r in evidence.read(tools / "slices.json", []) if r["id"] in scenes], evidence.read(tools / "clips.json", []))
        if copy_facts(slot) != his:
            raise ValueError(f"the copy of {section} does not build the scenes he is watching")
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        with contextlib.suppress(OSError):                  # it is no use to anyone, and it is large
            remove_copy(home, name)
        raise
    base = folder(home) / "copies" / f"{name}.mjs"
    base.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(slot / "tools/sections" / f"{section}.mjs", base)
    write_json(base_facts(home, name), copy_facts(slot, moves=True))
    data["copies"][section] = {"name": name, "made": now(), "copy_seconds": round(copied, 1), "seconds": round(time.monotonic() - started, 1), "order": [],
                               "files": files_of(full, slot)}
    return slot


def stamp(path):
    try:
        s = path.stat()
        return [s.st_size, s.st_mtime_ns]
    except OSError:
        return None


def files_of(full, slot):
    """What the copy has from full/ as it is: artwork and the whole video's tools. Not what a build writes, not the section, not his tracks."""
    out = {}
    for path in [*(slot / "tools").rglob("*"), *(slot / "assets").rglob("*")]:
        rel = path.relative_to(slot).as_posix()
        if path.is_file() and not rel.startswith("tools/sections/") and rel.removeprefix("assets/") not in TRACKS and stamp(path) == stamp(full / rel):
            out[rel] = stamp(path)
    return out


def same_file(a, b):
    return b.is_file() and a.stat().st_size == b.stat().st_size and (stamp(a) == stamp(b) or a.read_bytes() == b.read_bytes())


def put_back(home, data, section, keep):
    """An agent that ended without a draft may have changed more than the section file: a picture of the video, a picture of a finished
    draft, a shared tool. Each is again what it was. A file that is no longer the same in full/ stays, and the checks refuse it as before."""
    copy, full = data["copies"][section], home / "full"
    slot, right = home / f"full-{copy['name']}", {}
    if any("assets" not in data["notes"][i] for i in keep):   # finished by an earlier version of this tool: its pictures are only in the copy
        return
    for rel, was in copy.get("files", {}).items():
        if stamp(full / rel) == was:
            right[rel] = full / rel
    for note_id in keep:
        for rel in data["notes"][note_id]["assets"]:
            right[f"assets/{rel}"] = folder(home) / data["notes"][note_id]["job"] / "assets" / rel
    for rel, src in right.items():
        if not same_file(src, slot / rel):
            copy_file(src, slot / rel)
            os.utime(slot / rel)                            # newer than the last check, so that one no longer counts


def remove_copy(home, name):
    slot = home / f"full-{name}"
    if not re.fullmatch(r"note\d+-[0-9a-f]{6}", name) or slot.resolve() != slot or slot.parent != home:
        raise ValueError(f"not a draft copy: {slot}")
    if slot.exists():
        shutil.rmtree(slot)


def section_file(home, data, section):
    return home / f"full-{data['copies'][section]['name']}" / "tools/sections" / f"{section}.mjs"


def merge(current, before, after):
    """One draft's change on top of `current`. None when it touches the same lines as what is there."""
    if current == before:
        return after
    if after == before:
        return current
    with tempfile.TemporaryDirectory() as tmp:
        files = []
        for name, body in (("current", current), ("before", before), ("after", after)):
            files.append(Path(tmp) / name)
            files[-1].write_bytes(body.replace(b"\r\n", b"\n"))      # an editor may have changed every line ending
        try:
            flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
            run = subprocess.run(["git", "merge-file", "-p", *map(str, files)], capture_output=True, **flags)
        except OSError:
            return None
        if run.returncode:
            return None
        return run.stdout.replace(b"\n", b"\r\n") if b"\r\n" in current else run.stdout


def compose(home, data, section, keep):
    """(the section with only these drafts in it, the drafts that no longer fit). Order is the order they were made in."""
    body = (folder(home) / "copies" / f"{data['copies'][section]['name']}.mjs").read_bytes()
    lost = []
    for note_id in data["copies"][section]["order"]:
        if note_id not in keep:
            continue
        job = folder(home) / data["notes"][note_id]["job"]
        result = merge(body, (job / "before.mjs").read_bytes(), (job / "after.mjs").read_bytes())
        if result is None:
            lost.append(note_id)
        else:
            body = result
    return body, lost


def kept(data, section):
    return [i for i in data["copies"][section]["order"] if data["notes"].get(i, {}).get("state") in KEPT]


# ---- the job ----
def frames_of(video, frames, out):
    """Pictures of the review itself, so "before" is what he saw. One thread, no browser."""
    names = {}
    for label, frame in frames:
        path = out / f"{label}.jpg"
        flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
        subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-threads", "1", "-ss", f"{max(0, frame - .5) / FPS:.6f}", "-i", str(video), "-map", "0:v:0",
                        "-frames:v", "1", "-q:v", "3", str(path)], check=True, stdin=subprocess.DEVNULL, **flags)
        if not path.is_file():
            raise ValueError(f"no picture at frame {frame} of the review")
        names[label] = path
    return names


def write_job(home, data, note, spots, pic):
    from stills import Words
    row = data["notes"][note["id"]]
    section, scene, name = row["section"], spots[0], data["copies"][row["section"]]["name"]
    slot, job = home / f"full-{name}", folder(home) / row["job"]
    (job / "before").mkdir(parents=True, exist_ok=True)
    body, lost = compose(home, data, section, kept(data, section))
    for note_id in lost:                                    # built on lines of a draft that is gone: that note gets a new job
        again = data["notes"][note_id]
        again.update(state="waiting", drafted=None)
        data["copies"][section]["order"].remove(note_id)
    body, _ = compose(home, data, section, kept(data, section))
    put_back(home, data, section, kept(data, section))
    if section_file(home, data, section).read_bytes() != body:
        section_file(home, data, section).write_bytes(body)
    (job / "before.mjs").write_bytes(body)
    video = home / "beat/stitched" / pic["stitched"] / "review.mp4"
    wanted = [("his-pause", note["frame"])]
    for r in spots:
        wanted += [(f"{r['id']}-{p}", r["frame0"] + min(r["frames"] - 1, int(r["frames"] * p / 100))) for p in (25, 60, 95)]
    pictures = frames_of(video, wanted, job / "before")
    words, lines = Words(home / "full"), body.decode("utf8").splitlines()
    says = lambda r: " ".join(w for w, a, b in words.rows if r["frame0"] / FPS <= a < (r["frame0"] + r["frames"]) / FPS)
    line_of = lambda r: next((i for i, x in enumerate(lines, 1) if re.search(rf"""["'`]{re.escape(r['id'])}["'`]""", x)), None)
    where = "\n".join(
        f"- `{r['id']}`{' (on screen when he paused)' if r is scene else ' (ended just before he paused: he may mean this one)'}: "
        f"{clock(r['frame0'])}, frames {r['frame0']} to {r['frame0'] + r['frames'] - 1}"
        + (f", in another section (`{r['section']}`): `leave` the note if this is the one" if r["section"] != section else f", first named on line {line_of(r)}" if line_of(r) else "")
        + f". He says: \"{says(r)}\"" for r in spots)
    rel = home.relative_to(ROOT).as_posix() if home.is_relative_to(ROOT) else home.as_posix()
    tool, run = f"python -B tools/note_drafts.py", f"python -B tools/note_drafts.py run {rel} {note['id']} --"
    copy, others = f"{rel}/full-{name}", [i for i in kept(data, section)]
    ids = ",".join(r["id"] for r in spots if r["section"] == section)
    beside = f"The file already holds the finished drafts for {len(others)} other note(s) of his. Leave their lines alone." if others else ""
    write_text(job / "JOB.md", f"""# One note, prepared while he is still watching

He saved this note on {rel} ({pic['composition_rev']}). He has not finished, so this is a draft in a copy. He may still change or delete the note.

**His note, word for word, at {clock(note['frame'])} (frame {note['frame']}, on the word "{note.get('word') or ''}"):**

> {note['text'].replace(chr(10), chr(10) + '> ')}

## Where

{where}

Source: `{copy}/tools/sections/{section}.mjs`. {beside}
Pictures of the video he is watching: {', '.join(f'`{p.relative_to(ROOT).as_posix() if p.is_relative_to(ROOT) else p.as_posix()}`' for p in pictures.values())}

## Do

1. Read `templates/charcoal/build_kit/BUILD-BRIEF.md` and `{rel}/BUILD-BRIEF.md` if you have not. Look at the pictures above first.
2. Make the smallest change that does what he said, in that one section file. The same fault elsewhere in this section: fix it too. In another section: name the scenes in your report, change nothing there. New pictures or clips get new names under `{copy}/assets/`.
3. Build, look, check. Every command goes through `run`, which keeps it away from his video:

```bash
{run} node tools/build.mjs --sections={section.partition('-')[0]}
{run} python -B templates/charcoal/build_kit/preflight.py {rel} --writer {name}        # also cuts new clips: a still made before it can show the old crop
{run} python -B templates/charcoal/build_kit/stills.py {copy} --scenes {ids}        # and --strip SCENE for anything that moves
```

4. Look at the changed scenes and at the cut on each side of them. Then hand it in:

```bash
{tool} done {rel} {note['id']} --note "<what changed, in one line>"
```

- The note can be read two ways: `{tool} question {rel} {note['id']} "<one short question>"`. He is asked when he has finished, not now.
- It needs a change to the cut, to `kit.mjs`, `local.mjs` or another section, or it breaks real footage or a number in `facts.json`: `{tool} leave {rel} {note['id']} "<why>"`.
- A clip or picture this copy does not have: `{tool} asset {rel} {note['id']} media/<name>.mp4`.

Write only in `{copy}/`. Never in `{rel}/full/`, `v2/`, `beat/`, `out/` or `raw/`, never render a movie, never load the player, and do not tell him about it.
When a command answers that the note changed or is gone, stop: the lead has a new job or none.

Report in under 120 words: what changed, scene ids, on-screen words that are not his, the same fault in other sections, anything you doubt.
""")
    row.update(state="drafting", started=now(), scenes=[r["id"] for r in spots])


# ---- keeping up with him ----
def poll(home, start=True):
    """Compare his notes with ours and do what follows. Returns [(what, note id, text)] for the lead. start=False begins no new job."""
    pic = evidence.latest(home)
    if not pic:
        raise Stop("no review picture yet")
    his = his_notes(home, pic)                              # raises before anything is touched
    told = []
    with state(home, pic) as data:
        if data["picture"] != pic["file_sha256"]:
            for note_id in [i for i, r in data["notes"].items() if r["state"] in (*WORKING, *KEPT)]:
                if data["notes"][note_id]["state"] == "drafting":
                    told.append(("stop", note_id, "A new version is in the player."))
                throw(data, note_id, "a new version is in the player")
            write_json(folder(home) / f"round-{data['round']}.json", data)
            following = fresh(pic, data["round"] + 1)
            data.clear()
            data.update(following)
        told += throw_changed(data, his)
        if data["submitted"]:
            return told                                     # what he adds now belongs to the next round
        if approved(home, pic):
            return told
        fresh_notes = [n for n in his.values() if n["id"] not in data["notes"] and not n["closed"] and not n["older_picture"]]
        rows = places(home) if fresh_notes or any(r["state"] == "waiting" for r in data["notes"].values()) else []
        for note in fresh_notes:
            row = data["notes"][note["id"]] = {"text": note["text"], "text_id": text_id(note), "frame": note.get("frame"), "saved": note.get("created"), "seen": now(), "state": "waiting"}
            tries = sum(t["note"] == note["id"] for t in data["thrown"]) + 1
            row["job"] = f"jobs/r{data['round']}-{note['id']}" + (f"-{tries}" if tries > 1 else "")
            spots = scenes_at(rows, note["frame"]) if note.get("scope") == "frame" else []
            if note.get("scope") == "sound":
                row.update(state="left", why="a sound note: it has its own route")
            elif not spots:
                row.update(state="left", why="it is about the whole video")
            elif note["picture_sha"] != pic["file_sha256"]:         # carried over from an earlier round: its place is on that video's clock
                row.update(state="left", why="he left it on an earlier version, so its place in this one is not certain")
            elif unclear(note["text"]):
                row.update(state="question", question=f"At {clock(note['frame'])} you wrote \"{note['text']}\". What should change there?")
                told.append(("question", note["id"], row["question"]))
            else:
                row["section"] = spots[0]["section"]
        if not start:
            return told
        # one agent at a time in a section: its notes share one file. One that was told to stop counts until the lead says it has ended
        for note_id, row in list(data["notes"].items()):
            if row["state"] != "waiting" or note_id in data.get("held", {}) or held(data, row["section"]) or any(r["state"] == "drafting" and r.get("section") == row["section"] for r in data["notes"].values()):
                continue
            try:
                issue = moved_on(home, data, row["section"])
                if issue:
                    raise ValueError(issue)
                if row["section"] not in data["copies"]:
                    make_copy(home, data, row["section"], rows)
                write_job(home, data, his[note_id], scenes_at(rows, row["frame"]), pic)
                told.append(("draft", note_id, str(folder(home) / row["job"] / "JOB.md")))
            except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
                row.update(state="left", why=f"no safe copy: {str(error)[:300]}")
                told.append(("left", note_id, row["why"]))
    return told


def moved_on(home, data, section):
    """Why this section cannot be drafted, or None: the sources must be the ones the review was made from."""
    copy = data["copies"].get(section)
    if copy:
        base = folder(home) / "copies" / f"{copy['name']}.mjs"
        if evidence.sha(base) != evidence.sha(home / "full/tools/sections" / f"{section}.mjs"):
            return f"{section} changed in full/ since the draft copy was made"
        return None
    marker = evidence.object_at(home / MARKER)
    if marker.get("composition_rev") != data["revision"] or marker.get("sources") != evidence.long_sources(home):
        return "the sources in full/ are no longer the ones of the video he is watching"
    return None


def current(home, data, note_id):
    """The entry, if his note still says what the draft answers. Else Stop."""
    row = data.get("notes", {}).get(note_id)
    if row is None:
        gone = [t for t in data.get("thrown", []) if t["note"] == note_id]
        raise Stop(f"Stop work on {note_id}: {gone[-1]['why'] if gone else 'there is no job for it'}. Change nothing more.")
    if note_id in data.get("held", {}):                     # a new job under the same name, or one that was put back: not this agent's
        raise Stop(f"Stop work on {note_id}: {data['held'][note_id]['why']}. Change nothing more. The lead confirms with `stopped` when this agent has ended.")
    note = his_notes(home, {"file_sha256": data["picture"]}).get(note_id)
    if note is None or note["closed"]:
        raise Stop(f"Stop work on {note_id}: he took the note back. Change nothing more.")
    if text_id(note) != row["text_id"]:
        raise Stop(f"Stop work on {note_id}: he changed the note. A new job follows.")
    if evidence.latest(home).get("file_sha256") != data["picture"]:
        raise Stop(f"Stop work on {note_id}: a new version is in the player.")
    return row


def shared_changes(home, slot):
    """Files of the whole video that are not the same in this copy: a draft may only change its own section."""
    import writers
    names = [n for n in writers.SHARED if n not in writers.TRACKS] + ["tools/kit.mjs", "tools/build.mjs"]
    return [n for n in names if writers.fingerprint(slot / n) != writers.fingerprint(home / "full" / n)]


def changed_scenes(home, slot):
    was = evidence.object_at(base_facts(home, slot.name[5:]))
    return sorted(s for s, facts in copy_facts(slot, moves=True).items() if facts != was.get(s))


def finish(home, note_id, said):
    """Take a draft only when it is built, looked at and checked, and only its own section moved."""
    import long_warm
    import stills
    from chapter_scope import current_slices
    with state(home) as data:
        row = current(home, data, note_id)
        if row["state"] != "drafting":
            raise Stop(f"note {note_id} is not being worked on (it is {row['state']})")
        section, name = row["section"], data["copies"][row["section"]]["name"]
        slot, job = home / f"full-{name}", folder(home) / row["job"]
        after = section_file(home, data, section).read_bytes()
        if shared := shared_changes(home, slot):
            raise Stop(f"{', '.join(shared)} belongs to the whole video and is not the same as in full/. Put it back, or use `leave`.")
        scenes = changed_scenes(home, slot)                 # raises when it was not built after the last edit
        if after == (job / "before.mjs").read_bytes() or not scenes:
            raise Stop("no scene is different from before. Change it, or use `leave` or `question`.")
        passed, why = long_warm.checked(home, f"full-{name}")
        if not passed:
            raise Stop(f"the check of the whole section is missing: {why}. Run preflight.py --writer {name} through `run`.")
        report = max((evidence.object_at(p) for p in (home / "checks").glob("preflight-*/preflight.json")),
                     key=lambda r: r.get("started_at", "") if Path(r.get("project", "")).name == slot.name and not r.get("scenes") else "")
        broken = [f for f in (report.get("scene_times") or {}).get("fix", []) if any(re.search(rf"(?<![\w-]){re.escape(s)}(?![\w-])", f) for s in scenes)]
        if broken:
            raise Stop("the check found: " + "; ".join(broken))
        page, clocks = stills.clocks(slot)
        unseen = stills.changed(slot, stills.fingerprints(slot, page, current_slices(slot), set(scenes)))
        if unseen:
            raise Stop(f"nobody has looked at {', '.join(unseen)} since the last change. Run stills.py --scenes {','.join(unseen)} through `run`.")
        # its own pictures too: a later agent works in the same copy
        art, _ = shown_media(slot, section, [r["id"] for r in current_slices(slot)])
        own = sorted(m for m in art if (slot / "assets" / m).is_file() and not same_file(slot / "assets" / m, home / "full/assets" / m))
        for rel in own:
            copy_file(slot / "assets" / rel, job / "assets" / rel)
        (job / "after.mjs").write_bytes(after)
        row.update(state="drafted", drafted=now(), changed=scenes, said=said, assets=own)
        data["copies"][section]["order"] = [i for i in data["copies"][section]["order"] if i != note_id] + [note_id]
    return scenes


def set_aside(home, note_id, state_, **fields):
    with state(home) as data:
        row = current(home, data, note_id)
        if row["state"] == "used":
            raise Stop(f"note {note_id} is already in the video")
        section = row.get("section")
        if state_ == "waiting" and not section:
            raise Stop(f"note {note_id} has no scene to draft in: work on it after he submits")
        if state_ == "waiting" and row["state"] == "drafting":
            hold(data, note_id, row, "the job was put back")
        if section in data["copies"]:
            data["copies"][section]["order"] = [i for i in data["copies"][section]["order"] if i != note_id]
        row.update(state=state_, **fields)


def run(home, note_id, args):
    if not args:
        raise Stop("no command after --")
    for arg in args:
        if found := NOT_FROM_A_DRAFT.search(arg):
            raise Stop(f"{found[0]} is not for a draft: it renders, writes to the real project or shows him something")
    data = evidence.object_at(folder(home) / "state.json")
    row = current(home, data, note_id)
    slot = home / f"full-{data['copies'][row['section']]['name']}"
    cwd = slot if args[0] == "node" else ROOT
    if data.get("submitted"):                               # he has finished watching
        return subprocess.run(args, cwd=cwd).returncode
    step_aside()
    while True:
        for i in range(AT_ONCE):
            slot_lock = exclusive(folder(home) / f".run-{i}", timeout=0)
            try:
                slot_lock.__enter__()
            except TimeoutError:
                continue
            try:
                return subprocess.run(args, cwd=cwd, env=quiet_env()).returncode
            finally:
                slot_lock.__exit__(None, None, None)
        time.sleep(.3)


def bring_asset(home, note_id, rel):
    parts = rel.replace("\\", "/").split("/")
    if len(parts) < 2 or parts[0] not in ("media", "stills") or any(p in ("", ".", "..") or ":" in p for p in parts):
        raise Stop("name a file as media/<name>.mp4 or stills/<name>.webp")
    data = evidence.object_at(folder(home) / "state.json")
    row = current(home, data, note_id)
    src = home / "full/assets" / "/".join(parts)
    dst = home / f"full-{data['copies'][row['section']]['name']}" / "assets" / "/".join(parts)
    if not src.is_file():
        raise Stop(f"the video has no {rel}")
    if not dst.exists():
        step_aside()
        copy_file(src, dst)
    return dst


# ---- after he has finished ----
def approval_stop(data):
    """Drafts brought in before his click are in the sources, and the final is made only from the ones he approved."""
    used = {i: r for i, r in data["notes"].items() if r["state"] == "used"}
    text = "he approved this version as it is. No draft goes in."
    if used:
        text += " Already in full/ from before his click: " + "; ".join(
            f"{i} ({r['section']}" + (f", as it was: {r['before']}/" if r.get("before") else "") + ")" for i, r in used.items()) + ". Take them out again before the final."
    return Stop(text)


def collect(home, words):
    """Bring in the finished drafts whose note still stands, by the ordinary route for a chapter copy. Safe to run again."""
    import assemble_chapters
    import gpu_lock
    import long_warm
    if not words.strip():
        raise Stop("give his go-ahead in his own words: --go \"<his words>\"")
    pic = evidence.latest(home)
    poll(home, start=False)                                 # a job begun here would reach no agent, and would hold back its whole section
    with state(home, pic) as data:                          # a block of its own: which notes belong to this round stays fixed when what follows stops
        if approved(home, pic):
            raise approval_stop(data)
        his = his_notes(home, pic)
        if not data["submitted"]:
            data["submitted"] = {"at": now(), "words": words.strip(),
                                 "notes": {i: text_id(n) for i, n in his.items() if not n["closed"] and not n["older_picture"] and n.get("scope") != "sound"}}
    with state(home, pic) as data:
        if approved(home, pic):
            raise approval_stop(data)
        his = his_notes(home, pic)
        throw_changed(data, his)                            # what goes in is decided by his notes as they are now
        frozen = data["submitted"]["notes"]
        holder = gpu_lock.owner()
        if holder and home.name in str(holder.get("who", "")):
            raise Stop(f"a render of this video is running ({holder.get('who')}). Stop it first, then run this again.")
        failed, again = {}, {}
        for section, copy in data["copies"].items():
            mine = [i for i, r in data["notes"].items() if r.get("section") == section]
            if any(data["notes"][i]["state"] == "drafting" for i in mine):
                continue                                    # its agent is still writing in this file
            if held(data, section):
                continue                                    # an agent that was told to stop may be
            ready = [i for i in kept(data, section) if frozen.get(i) == data["notes"][i]["text_id"]]
            if not ready:
                continue
            try:
                issue = moved_on(home, data, section)
                if issue:
                    raise ValueError(issue)
                body, lost = compose(home, data, section, ready)
                for note_id in lost:
                    throw(data, note_id, "it was built on a draft for a note that is gone")
                ready = [i for i in ready if i not in lost]
                if not ready:
                    continue
                target, slot = section_file(home, data, section), home / f"full-{copy['name']}"
                put_back(home, data, section, ready)
                shared = shared_changes(home, slot)
                if shared:                                  # the lead changed the whole video since: the draft must hold on top of that
                    import writers
                    writers.sync(home, [copy["name"]])
                    if left := shared_changes(home, slot):
                        raise ValueError(f"{', '.join(left)} changed in full/ since this was drafted")
                # or something was taken out, or the last check of this state did not pass: build and check it again
                if shared or target.read_bytes() != body or not long_warm.checked(home, slot.name)[0]:
                    target.write_bytes(body)
                    done = build(slot, section)
                    if done.returncode == 0:
                        done = command([sys.executable, "-B", KIT / "preflight.py", home, "--writer", copy["name"]], ROOT, log=folder(home) / f"recheck-{copy['name']}.log")
                    if done.returncode:
                        raise ValueError(f"what is left of the drafts does not pass its check (note-drafts/recheck-{copy['name']}.log)")
                # the check can take minutes: his decision and his notes once more, just before it goes in
                if approved(home, pic):
                    break
                try:
                    his = his_notes(home, pic)
                except (json.JSONDecodeError, PermissionError):
                    again.update((i, "his notes were being saved at that moment: run collect again") for i in ready)
                    continue
                throw_changed(data, his)
                if any(i not in data["notes"] for i in ready):
                    again.update((i, "he changed another note of this section meanwhile: run collect again") for i in ready if i in data["notes"])
                    continue
                files, history = assemble_chapters.integrate(home, [copy["name"]])
                shutil.copyfile(home / "full/tools/sections" / f"{section}.mjs", folder(home) / "copies" / f"{copy['name']}.mjs")
                write_json(base_facts(home, copy["name"]), copy_facts(slot, moves=True))
                copy["order"] = []
                for note_id in ready:
                    data["notes"][note_id].update(state="used", used=now(), files=files, before=history.name if history else None)
            except (OSError, ValueError, KeyError, TypeError) as error:
                for note_id in ready:
                    if note_id in data["notes"]:
                        failed[note_id] = str(error)[:300]
        with contextlib.suppress(OSError, ValueError):      # caught him saving: the notes as read before that
            his = his_notes(home, pic)
            throw_changed(data, his)
        report = summary(home, data, his, failed, again)
        data["reports"].append({"at": now(), **report})
        late = approval_stop(data) if approved(home, pic) else None      # raised only when what went in is on record
    write_json(folder(home) / "report.json", report)
    if late:
        raise late
    return report


def since(row, note):
    """What he did to a note after its draft was brought in, or None. A round that is done with it closes it too: that is no change."""
    if note is None or note["dropped"]:
        return "he took the note back"
    return f"he changed the note, it now says \"{note['text']}\"" if text_id(note) != row["text_id"] else None


def summary(home, data, his, failed=(), again=()):
    frozen = (data["submitted"] or {}).get("notes", {})
    rows = data["notes"]
    pick = lambda *states: {i: r for i, r in rows.items() if r["state"] in states and i not in failed}
    known, again = set(rows), dict(again)
    waits = lambda i, r: again.get(i) or (f"held for {', '.join(held(data, r['section']))}" if held(data, r["section"]) else "")
    return {
        "used": [{"note": i, "text": r["text"], "scenes": r["changed"], "said": r["said"]} for i, r in pick("used").items() if not since(r, his.get(i))],
        "undo": [{"note": i, "text": r["text"], "scenes": r["changed"], "said": r["said"], "why": since(r, his.get(i)), "section": r["section"], "before": r.get("before")}
                 for i, r in pick("used").items() if since(r, his.get(i))],
        "held": [{"note": i, "text": h["text"], "section": h["section"], "why": h["why"], "confirm": confirm(home, i),
                  "drafts": [n for n, r in pick("drafted").items() if r["section"] == h["section"]]} for i, h in data.get("held", {}).items()],
        "thrown_away": data["thrown"],
        "still_working": [{"note": i, "text": r["text"], "since": r["started"]} for i, r in pick("drafting").items()],
        "waits_for_it": [{"note": i, "text": r["text"], "why": waits(i, r)} for i, r in pick("drafted").items() if i in frozen],
        "ask_him": [{"note": i, "question": r["question"]} for i, r in pick("question").items()],
        "do_now": [{"note": i, "text": r["text"], "why": r.get("why") or "nobody had started"} for i, r in pick("left", "waiting").items()]
                  + [{"note": i, "text": rows[i]["text"], "why": why} for i, why in dict(failed).items()]
                  + [{"note": i, "text": his[i]["text"], "why": "he changed it after its draft went in: his new words"}
                     for i, r in pick("used").items() if i in his and not his[i]["dropped"] and text_id(his[i]) != r["text_id"]]
                  + [{"note": i, "text": his[i]["text"], "why": "it was never prepared"} for i in frozen if i not in known and i in his and not his[i]["closed"]],
        "next_round": [i for i, n in his.items() if frozen and i not in frozen and not n["closed"] and not n["older_picture"] and n.get("scope") != "sound"],
    }


def tell(home, report):
    rel = home.relative_to(ROOT).as_posix() if home.is_relative_to(ROOT) else home.as_posix()
    line = lambda r: f"  {r['note']}  \"{r['text'][:90]}\""
    if report["used"]:
        print("Brought in:")
        for r in report["used"]:
            print(f"{line(r)}\n      {', '.join(r['scenes'])}. {r['said']}")
    if report["undo"]:
        print("Brought in, but he took the note back or changed it since. Undo it in full/, if that is not done yet:")
        for r in report["undo"]:
            print(f"{line(r)}: {r['why']}\n      {', '.join(r['scenes'])}. {r['said']}" + (f" {r['section']} as it was before all drafts: {r['before']}/" if r["before"] else ""))
    if report["held"]:
        print("Held, because an agent that was told to stop may still be writing there:")
        for r in report["held"]:
            print(f"{line(r)}: {r['why']}. When its agent has ended: {r['confirm']}"
                  + (f"\n      Then run collect again for {', '.join(r['drafts'])} in {r['section']}, or do them by hand" if r["drafts"] else ""))
    for key, title in (("thrown_away", "Thrown away"), ("do_now", "Still to do by hand"), ("still_working", "Still being drafted (run collect again when it is done)"),
                       ("waits_for_it", "Finished, but not brought in: its section is still being worked on")):
        if report[key]:
            print(title + ":")
            for r in report[key]:
                print(line(r) + (f": {r['why']}" if r.get("why") else "") + (". Tell its agent to stop" if r.get("was") == "drafting" and not r.get("ended") else ""))
    if report["ask_him"]:
        print("Ask him now, in one message:")
        for r in report["ask_him"]:
            print(f"  {r['note']}  {r['question']}")
    if report["next_round"]:
        print(f"Saved after his go-ahead, for the next round: {', '.join(report['next_round'])}")
    if report["used"]:
        scenes = ",".join(sorted({s for r in report["used"] for s in r["scenes"]}))
        print(f"""The usual route from here. Nothing was rendered, shown or approved:
  cd {rel}/full && node tools/build.mjs
  python -B {KIT.relative_to(ROOT).as_posix()}/preflight.py {rel}
  python -B {KIT.relative_to(ROOT).as_posix()}/stills.py {rel}/full --scenes {scenes}      # and the cut on each side
  then the next review render, to_player.py and his link""")


def wait(home, timeout, every=2.0, settle=1.0):
    """Sleep until there is something for the lead. The player's files are opened only after they changed and then stood still."""
    end, seen, moved, unread = time.monotonic() + timeout, None, 0.0, 0
    first = True
    while True:
        latest = stamps(home)
        if latest != seen:
            seen, moved = latest, time.monotonic()
        if moved is not None and (first or time.monotonic() - moved >= settle):
            try:
                told = poll(home)
                first, moved, unread = False, None, 0
            except (json.JSONDecodeError, PermissionError):  # caught him saving
                told, moved, unread = [], time.monotonic(), unread + 1
                if unread > 20:
                    raise
            if told:
                return told
            data = evidence.object_at(folder(home) / "state.json")
            if data.get("submitted"):
                raise Stop("he has finished: no more drafts for this version")
            if approved(home, evidence.latest(home)):
                raise Stop("he approved this version: no more drafts")
        if time.monotonic() >= end:
            return []
        time.sleep(min(every, max(0, end - time.monotonic())))


def clean(home):
    """Remove copies of earlier versions and of a round that is finished. Records and jobs stay."""
    removed = []
    with state(home) as data:
        busy = any(r["state"] in (*WORKING, *KEPT) for r in data.get("notes", {}).values()) or data.get("held")     # an agent may still write there
        keep = {c["name"] for c in data.get("copies", {}).values()} if busy or not data.get("submitted") else set()
        for path in sorted(home.glob("full-note*")):
            name = path.name[5:]
            if re.fullmatch(r"note\d+-[0-9a-f]{6}", name) and name not in keep:
                remove_copy(home, name)
                removed.append(path.name)
        if not keep and (folder(home) / "tracks").is_dir():
            shutil.rmtree(folder(home) / "tracks")
            removed.append("tracks")
        if not keep:
            data["copies"] = {}
    return removed


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    rest = argv[argv.index("--") + 1:] if "--" in argv else []
    argv = argv[:argv.index("--")] if "--" in argv else argv
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["wait", "jobs", "run", "asset", "done", "question", "leave", "release", "stopped", "collect", "clean"])
    parser.add_argument("project")
    parser.add_argument("note", nargs="?")
    parser.add_argument("text", nargs="?")
    parser.add_argument("--go", default="", help="his go-ahead, in his words")
    parser.add_argument("--note", dest="said", default="", help="what changed, in one line")
    parser.add_argument("--timeout", type=float, default=8 * 3600)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not on():
        print(f"Note drafts are off ({SWITCH}=0). Work on his notes after he submits.")
        return 3
    try:
        home = home_of(args.project)
        if args.command not in ("wait", "jobs", "collect", "clean") and not args.note:
            parser.error("which note?")
        if args.command == "wait":
            step_aside()
            told = wait(home, args.timeout)
            holds = evidence.object_at(folder(home) / "state.json").get("held", {})
            told = [(w, i, f"{t} Tell its agent to stop." + (f" When it has ended: {confirm(home, i)}" if i in holds else "")) if w == "stop" else (w, i, t) for w, i, t in told]
            if args.json:
                print(json.dumps([dict(zip(("do", "note", "text"), t)) for t in told], ensure_ascii=False))
                return 0 if told else 1
            for what, note_id, text in told:
                print({"draft": f"DRAFT {note_id}: give one agent this prompt: Do the note job in {text}. Editor root {ROOT}.",
                       "stop": f"STOP {note_id}: {text}",
                       "question": f"LATER {note_id}: {text} Ask when he has finished, not now.",
                       "left": f"BY HAND {note_id}: {text}"}[what])
            for i in [i for i in holds if ("stop", i) not in [t[:2] for t in told]]:
                print(f"STILL HELD {holds[i]['section']}: when the agent of {i} has ended: {confirm(home, i)}")
            print("Start `wait` again." if told else "Nothing new before the timeout.")
            return 0 if told else 1
        if args.command == "jobs":
            data = evidence.object_at(folder(home) / "state.json")
            print(json.dumps(data, indent=1, ensure_ascii=False) if args.json else "\n".join(
                f"{i}  {r['state']:9} {r.get('section', ''):14} {r['text'][:80]}" + (f"  ({r.get('why') or r.get('question')})" if r.get("why") or r.get("question") else "")
                for i, r in data.get("notes", {}).items()) or "no notes yet")
            for i, h in {} if args.json else data.get("held", {}).items():
                print(f"held: {h['section']}, {h['why']} ({i}). When its agent has ended: {confirm(home, i)}")
        elif args.command == "run":
            return run(home, args.note, rest)
        elif args.command == "asset":
            print(bring_asset(home, args.note, args.text or ""))
        elif args.command == "done":
            if not args.said.strip():
                raise Stop("say what changed: --note \"...\"")
            print("Draft kept. Changed scenes: " + (", ".join(finish(home, args.note, args.said.strip())) or "none"))
        elif args.command == "question":
            question = " ".join((args.text or "").split())
            if not question.endswith("?") or len(question) > 200:
                raise Stop("one short question that ends with a question mark, 200 characters at most")
            set_aside(home, args.note, "question", question=question)
            print("Kept for when he has finished.")
        elif args.command == "leave":
            if not (args.text or "").strip():
                raise Stop("say why")
            set_aside(home, args.note, "left", why=args.text.strip())
            print("Left for after he submits.")
        elif args.command == "release":
            set_aside(home, args.note, "waiting", started=None)
            if args.note in evidence.object_at(folder(home) / "state.json").get("held", {}):
                print(f"Back in line. When its agent has ended: {confirm(home, args.note)}. Then `wait` hands it out again.")
            else:
                print("Back in line. `wait` hands it out again.")
        elif args.command == "stopped":
            section, left = stopped(home, args.note)
            if left:
                print(f"{section} is still held. When these agents have ended too:\n" + "\n".join(f"  {confirm(home, i)}" for i in left))
            elif evidence.object_at(folder(home) / "state.json").get("submitted"):
                print(f"{section} is free again. Run collect again.")
            else:
                print(f"{section} is free again. `wait` hands out what waits there.")
        elif args.command == "collect":
            report = collect(home, args.go)
            print(json.dumps(report, indent=1, ensure_ascii=False)) if args.json else tell(home, report)
        else:
            print("Removed: " + (", ".join(clean(home)) or "nothing"))
        return 0
    except Stop as error:
        print(error)
        return 3
    except (OSError, ValueError, KeyError, TypeError) as error:
        after = ("Finished drafts may already be in full/. Run the same collect again: it goes on where it stopped." if args.command == "collect"
                 else "Nothing of his was changed. Work on this note after he submits.")
        print(f"Note drafts stopped: {error}. {after}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):                 # his words may hold any sign, and a job that cannot be printed reaches no agent
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf8", errors="replace")
    import timesheet
    timesheet.start()
    sys.exit(main())
