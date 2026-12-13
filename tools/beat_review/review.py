"""Rounds, notes, waivers and approval state for the picture Chase reviews. PLAN-V2-BEAT-REVIEW.md Workstream D.

project is always a path to v2/editorial. Everything is about the review profile's newest stitched picture, failed or not: a picture that failed is still shown, and only cannot be approved
until each FAIL is fixed or waived. UNVERIFIED items are counted and shown and block nothing, because a review picture's best status is UNVERIFIED. A check that never ran is not an item: it blocks.

notes.jsonl, waivers.json and dropped_notes.json sit beside fixture.json, never in v2/editorial, where a new file stales the build. Rounds sit in the store: beat/rounds/NNNN.json, one snapshot each, with file bytes
in beat/rounds/blobs/<sha256>, so a round costs only what it changed. A round is what go_back restores: sources, plan, lock, ownership map, and which picture is the newest.
A note closes only when a round says it did it, and only while that round is on the head's line. What a round did not do stays open and holds approval until a later round does it or Chase drops it.
Importable, for server.py. Nothing here renders except native_beat and the check approve starts in its own process.
"""
import json, math, os, shutil, subprocess, sys, tempfile, threading, time, uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path[:0] = [str(HERE), str(ROOT / "tools" / "beat_check"), str(ROOT / "tools" / "beat_render"), str(ROOT / "tools")]
import look_player
import edit_evidence as evidence
import round_files
import review_marks
from ledger import history, note_ledger, shown_note, source_reports, source_rows, pending_source
from edit_files import exclusive, write_text
import output as checks
import ownership
import sound_mix
import store
from common import sha

PROFILE = "review"
RUN = ROOT / "tools" / "beat_render" / "run.py"
SKIP = (".hyperframes/", "renders/", "snaps", "verification/", "tools_local/_bak/", "tools_local/__pycache__/", "skies/")  # what no picture reads (skies/: sky recolours, looks/sky/skies.py)
HOME = ("beats.json", "facts.json", "metadata.json", "words.json")  # the build and the copy check read these, two levels up
NATIVE_WORKERS = 1
NATIVE_SECONDS = 600
UNWAIVABLE = "this finding names no frames, so it can only be fixed"
NOT_SAID = "the round did not say what happened to this note"
NO_NOTES = {"done": set(), "held": {}, "undone": set(), "dropped": set()}
writing = threading.Lock()
words_cache = {}


def home_of(project):
    return Path(project).resolve().parents[1]


def root_of(project, *, create=True):
    root = store.root_of(project)
    return store.open_store(root) if create else store.checked_root(root)


def rounds_dir(root):
    path = Path(root) / "rounds"
    path.mkdir(exist_ok=True)
    return path


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%S")


# ---- the picture


def composition(project):
    """What says this index.html is the composition of a picture: a kit build's ownership map, or a hand-built look's engine.json (blueprint, sky: tools/look_player.py).
    None once the project has moved on from it."""
    return ownership.load(project) or look_player.composition(project)


def picture(project):
    """The newest stitched picture, as the store names it. A copied store keeps old absolute paths in its entries, so the file comes from the folder name."""
    root = root_of(project, create=False)
    current = evidence.latest(home_of(project))
    if not current:
        return None
    path = round_files.local(root / "stitched" / current["stitched"] / f"{PROFILE}.mp4")
    return {**current, "file": str(path), "status": current.get("status") or "UNVERIFIED"}


def picture_named(root, picture_sha):
    """Any picture this store holds, by its file hash: what a note binds to. None if it never existed."""
    if not isinstance(picture_sha, str) or len(picture_sha) != 64 or set(picture_sha) - set("0123456789abcdef"):
        return None
    current = evidence.latest(Path(root).parent)
    matches = []
    for folder in (Path(root) / "stitched").glob(f"{PROFILE}-{picture_sha[:16]}*"):
        record = evidence.object_at(round_files.local(folder / "stitch.json"))
        if record.get("file_sha256") != picture_sha:
            continue
        match = {"file": str(round_files.local(folder / f"{PROFILE}.mp4")), "file_sha256": picture_sha,
                 "composition_rev": record["composition_rev"], "lock_revision": record["lock_revision"], "stitched": folder.name}
        if current.get("file_sha256") == picture_sha:
            if current["stitched"] == folder.name and evidence.binds(match, current, active=True):
                return match
        else:
            matches.append(match)
    if len(matches) > 1:
        raise ValueError("more than one earlier timeline has those picture bytes. Reload the current picture.")
    return matches[0] if matches else None


def stitched_beats(root, name):
    return store.read_json(Path(root) / "stitched" / name / "stitch.json", {}).get("beats", [])


# ---- findings


def finding(check, message, frames=()):
    frames = sorted(frames)
    tail = "-".join(map(str, frames)) if frames else sha(message)[:8]
    return {"id": f"{check}:{tail}", "check": check, "message": message[:400], "frames": frames}


def output_findings(report):
    """Every FAIL in an output report. Rows with frames can be waived. Damage to the file or its store cannot."""
    rows = []
    cs = report.get("checks", {})
    for name, c in cs.items():
        if c.get("status") == "FAIL" and name not in ("O4", "O5", "O6"):
            rows += [finding(name, str(p)) for p in c.get("problems", []) or [f"{name} failed"]]
    if "O4" in cs:
        rows += [finding("O4", str(p)) for p in cs["O4"].get("problems", [])]
        scan = cs["O4"].get("flash", {})
        rows += [finding("O4.flash", f"flash at frames {r.get('frames') or [r['frame']]}", r.get("frames") or [r["frame"]]) for r in scan.get("flashes", [])]
        rows += [finding("O4.double_cut", f"double cut at frames {r['frames']}, changes {r['diffs']}", r["frames"]) for r in scan.get("double_cuts", [])]
    if "O5" in cs:
        rows += [finding("O5.sample", f"frame {r['frame']} differs from its reference: {json.dumps({k: v for k, v in r.items() if k != 'frame'})}", [r["frame"]]) for r in cs["O5"].get("failed", [])]
        rows += [finding("O5.clip", f"frame {f} looks clipped and no reference clears it", [f]) for f in cs["O5"].get("clip_suspects_uncleared", [])]
    if cs.get("O6", {}).get("status") == "FAIL":
        rows += [finding(f"O6.{r.get('check')}", json.dumps(r, ensure_ascii=False)) for r in cs["O6"].get("blocking", [])]
    return rows


LONGFORM = "longform.json"   # written by templates/charcoal/build_kit/to_player.py: a long-form load, approved in the player, finalled by Claude


def kind_of(project):
    """look (blueprint, sky: hand-built, one whole render), longform (charcoal 16:9, to_player.py) or kit (an ivory short)."""
    if look_player.marker(project):
        return "look"
    if (Path(project) / LONGFORM).is_file():
        return "longform"
    return "kit"


def silent_look(project, root, pic):
    """A look picture with no sound cues in it yet. Its load records the cue count from sound.txt (look_player.load); an older load is
    read from sound.txt, and a sound.txt newer than the picture cannot say, so that counts as not silent."""
    report = store.read_json(Path(root) / "checks" / pic["composition_rev"][:16] / f"look-{pic['file_sha256'][:16]}.json") or {}
    if "cues" in report:
        return report["cues"] == 0
    baked = baked_view(project)
    return baked is None or (not baked["cues"] and not baked["stale"])


def findings_of(project, root, pic, *, unverified_items=None):
    """(findings, unverified counts) for a picture, read from its check reports. Waivers apply as they stand now, so a click takes effect without a new check."""
    if project and kind_of(project) == "longform":  # no beat checks for a long-form load: the layout gate and the outside still review ran before he saw it
        return [], {}
    if project and look_player.marker(project):  # a hand-built look has one report, and nothing in it can be waived
        report = store.read_json(Path(root) / "checks" / pic["composition_rev"][:16] / f"look-{pic['file_sha256'][:16]}.json")
        rows = [finding("look", "this picture was not loaded by the spec's `player` command")] if report is None else [finding("look", p) for p in report["problems"]]
        return [{**r, "waived": False, "waivable": False} for r in rows], {}
    keys = {b["beat_id"]: b["key"] for b in stitched_beats(root, pic["stitched"])}
    waivers = checks.waivers_of(project, root)
    output = store.read_json(Path(root) / "checks" / pic["composition_rev"][:16] / f"output-{pic['file_sha256'][:16]}.json")
    sources = source_reports(root, pic)
    events, source = source_rows(sources)
    rows, counts = [], pending_source(events, source)
    if output is None:
        rows.append(finding("output", "the output check has not run on this picture"))
    else:
        rows += output_findings(output)
        rows += [{**finding(w["check"], f"waived: {w['why']}", w["frames"]), "already": True} for w in output.get("waived", [])]
        counts.update({name: 1 for name, c in output.get("checks", {}).items() if c["status"] == "UNVERIFIED"})
    if not sources:
        rows.append(finding("source", "the source check has not run on this picture"))
    for e in events.values():
        if e["status"] == "FAIL":
            rows.append(finding(f"source.{e['event_id']}", f"{e['event_id']}: {'; '.join(e.get('problems', []))}", [e["frame"]] if e.get("frame") is not None else []))
        elif (e["status"] == "UNVERIFIED" and unverified_items is not None
              and type(e.get("frame")) is int and e["frame"] >= 0):
            message = "; ".join(e.get("problems", [])) or e.get("kind", "source")
            unverified_items.append({"id": e["event_id"], "frame": e["frame"], "message": message[:400]})
    for f in source.values():
        if f["status"] == "FAIL":
            rows.append(finding(f"source.{f['check']}", f["message"]))
    seen = {}
    for row in rows:
        already = row.pop("already", False)
        waived = already or seen.get(row["id"], {}).get("waived", False) or checks.waiver_for(row["check"], row["frames"], waivers, keys, {**pic, "profile": PROFILE}) is not None
        seen[row["id"]] = {**row, "waived": waived, "waivable": bool(row["frames"])}
    return list(seen.values()), counts


def blocking(project, root, pic):
    """What stops this picture being approved. A run can fail a picture on grounds no report holds, such as a touched beat invalidate missed, and that fails closed."""
    rows, _ = findings_of(project, root, pic)
    return blocking_rows(rows, pic)


def blocking_rows(rows, pic):
    left = [f for f in rows if not f["waived"]]
    if pic.get("status") == "FAIL" and not rows:
        left.append(finding("run", "the run failed this picture and no check report says why: see beat/changes"))
    return left


# ---- notes


def notes_path(project):
    return home_of(project) / "notes.jsonl"


def read_notes(project):
    path = notes_path(project)
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf8").splitlines() if line.strip()]


def words_of(project):
    path = home_of(project) / "raw" / "cut_words.json"
    if path not in words_cache:
        words_cache[path] = store.read_json(path, [])
    return words_cache[path]


def nearest_word(words, t):
    """Rows are [text, start, end, id]. The word being said at t, or the nearest one."""
    if not words:
        return None
    return min(words, key=lambda w: 0 if w[1] <= t <= w[2] else min(abs(t - w[1]), abs(t - w[2])))


def still_of(root, picture_sha, frame):
    return Path(root) / "stills" / picture_sha[:16] / f"{frame}.jpg"


def start_still(video, frame, out):
    """Decodes this frame of the render by frame number, in its own process, so the note returns at once. A timestamp could land on a neighbour."""
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-map", "0:v:0", "-vf", f"select=eq(n\\,{frame})", "-fps_mode", "passthrough", "-frames:v", "1", "-q:v", "3", str(out)],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def _note_intent(note):
    """Compare only what the viewer sent. A retry may arrive after a round or a new sheet."""
    scope = note.get("scope", "frame")
    intent = [(note.get("text") or "").strip(), scope, note.get("picture_sha")]
    if scope != "video":
        intent.append(note.get("frame"))
    if scope == "sound":
        intent.extend([note.get("cue_index"), note.get("sheet_identity")])
    return sha(intent)


def add_note(project, note):
    """One append per browser submission. Legacy callers may omit request_id."""
    request = note.get("request_id")
    if request is not None and (not isinstance(request, str) or not request.strip() or len(request) > 128):
        raise ValueError("invalid note request ID")
    if not isinstance(note.get("text"), str):
        raise ValueError("a note needs text")
    root = root_of(project)
    with writing, exclusive(home_of(project) / ".review-servers" / "notes.lock"):
        path = notes_path(project)
        prior = path.read_bytes().decode("utf8") if path.is_file() else ""
        if request is not None:
            for line in reversed(prior.splitlines()):
                if not line.strip():
                    continue
                stored = json.loads(line)
                if stored.get("request_id") != request:
                    continue
                if _note_intent(note) != _note_intent(stored):
                    raise RuntimeError("This request ID belongs to a different note. No change saved.")
                # A retry must not clear a later approval or resurrect a dropped/closed note.
                shown = notes_shown(project, root, picture(project), sound_view(project))
                return next(n for n in shown if n["id"] == stored["id"])
        return _append_note(project, note, root, prior)


def _append_note(project, note, root, prior):
    """Bind to the picture. A note on an older picture is kept and flagged."""
    text, scope, frame, picture_sha = (note.get("text") or "").strip(), note.get("scope", "frame"), note.get("frame"), note.get("picture_sha")
    if not text:
        raise ValueError("a note needs text")
    if scope not in ("frame", "video", "sound"):
        raise ValueError(f"unknown scope {scope}")
    pic = picture_named(root, picture_sha or "")
    if pic is None:
        raise ValueError(f"no picture {str(picture_sha)[:16]} in this store")
    lock = store.read_json(root / "stitched" / pic["stitched"] / "beats.lock.json", {})
    row = {"id": uuid.uuid4().hex[:12], "text": text, "scope": scope, "frame": None, "time": None, "word_id": None, "word": None, "beat_id": None, "still": None,
           "picture_sha": picture_sha, "composition_rev": pic["composition_rev"], "lock_revision": pic["lock_revision"], "older_picture": picture(project)["file_sha256"] != picture_sha, "created": now()}
    if scope == "sound":
        sound = sound_view(project)
        index = note.get("cue_index")
        if not isinstance(index, int) or isinstance(index, bool) or not 0 <= index < len(sound["cues"]):
            raise ValueError("sound note needs a cue_index from this sheet")
        if not sound.get("identity") or note.get("sheet_identity") != sound["identity"]:
            raise ValueError("the sound sheet changed; reload it before leaving a note")
        cue = sound["cues"][index]
        row.update(cue_index=index, cue_time=cue["t"], cue_name=cue["name"], sheet_identity=sound["identity"])
    if scope in ("frame", "sound"):
        if not isinstance(frame, int) or isinstance(frame, bool) or not 0 <= frame < lock["total_frames"]:
            raise ValueError(f"frame {frame} is not in this picture")
        t = frame / lock["fps"]
        word = nearest_word(words_of(project), t)
        still = still_of(root, picture_sha, frame)
        row.update(frame=frame, time=round(t, 3), word_id=word[3] if word else None, word=word[0] if word else None, still=str(still.relative_to(root)),
                   beat_id=next(b["beat_id"] for b in lock["beats"] if b["start_frame"] <= frame < b["end_frame"]))
        if not still.is_file():
            start_still(pic["file"], frame, still)
    if note.get("request_id") is not None:
        row["request_id"] = note["request_id"]
    if prior and not prior.endswith("\n"):
        prior += "\n"
    write_text(notes_path(project), prior + json.dumps(row, ensure_ascii=False) + "\n", durable=True)
    if scope != "sound" and store.read_json(approval.approvals(root) / "active.json", {}).get("file_sha256") == picture_sha:
        approval.clear(root)  # he is still changing it. The record stands, so approving again needs no second render
    return shown_note(root, row, NO_NOTES, None)


def dropped_path(project):
    return home_of(project) / "dropped_notes.json"


def open_notes(project, root, pic):
    """Notes a round still owes on this picture, which hold approval. One on an older picture is flagged and no round picks it up, so it cannot hold approval forever."""
    ledger = note_ledger(project, root)
    rows = [shown_note(root, n, ledger, pic["file_sha256"]) for n in read_notes(project)]
    return [n for n in rows if n.get("scope") != "sound" and not n["closed"] and not n["older_picture"]]


def notes_shown(project, root, pic, sound):
    """Every note as the player shows it. Sound notes also say whether they were left on an older picture or sheet."""
    ledger = note_ledger(project, root)
    notes = [shown_note(root, n, ledger, pic["file_sha256"] if pic else None) for n in read_notes(project)]
    for note in notes:
        if note.get("scope") == "sound":
            note.update(older_picture=bool(pic and note["picture_sha"] != pic["file_sha256"]),
                        older_sheet=note.get("sheet_identity") != sound.get("identity"))
    return notes


def sound_notes(project, *, sound=None):
    """Open sound notes, including ones left on an older picture or sheet.
    Never through state(): state() asks approval.status, which asks autofinal.sound_ready, which asks this (an endless loop once an approved kit short has a sheet)."""
    project = Path(project).resolve()
    if sound is None:
        sound = sound_view(project)
    notes = notes_shown(project, store.root_of(project), picture(project), sound)
    return [n for n in notes if n.get("scope") == "sound" and not n["closed"]]


def close_sound(project, done=(), not_done=None):
    """Record only the listed sound outcomes. No picture round, freeze or snapshot."""
    done, not_done = list(done), dict(not_done or {})
    with writing, exclusive(home_of(project) / ".review-servers" / "notes.lock"):
        ids = {n["id"] for n in sound_notes(project)}
        if set(done) & set(not_done):
            raise ValueError("a note cannot be both done and not done")
        if (set(done) | set(not_done)) - ids:
            raise ValueError("only open sound notes can close in a sound round")
        if any(not str(why).strip() for why in not_done.values()):
            raise ValueError("a note left undone needs a reason")
        record = {"done": done, "not_done": not_done, "created": now()}
        path = home_of(project) / "sound_rounds.json"
        store.write_json(path, evidence.read(path, []) + [record])
    return record


def drop_note(project, note_id):
    """Chase takes a note back. By his click only. It stays in notes.jsonl as evidence, and no round owes it any more."""
    if not any(n["id"] == note_id for n in read_notes(project)):
        raise ValueError(f"no note {note_id}")
    path = dropped_path(project)
    with writing, exclusive(home_of(project) / ".review-servers" / "notes.lock"):
        store.write_json(path, evidence.read(path, []) + [{"id": note_id, "by": "chase", "created": now()}])
    return {"id": note_id, "dropped": True}


def freeze(project, adopt=()):
    with exclusive(root_of(project) / ".rounds.lock"):
        return _freeze(project, adopt)


def _freeze(project, adopt=()):
    """The one acknowledged set for a round: every open note on the newest picture, plus any an earlier round left undone. A note added after this waits for the next round, and by then it is on an older picture, so it is flagged.
    adopt includes flagged ids only after Chase asks for them. A resumed freeze after rendering keeps the existing set. Takes the first round's snapshot if there is none, because this is the last moment the sources are still that picture."""
    root = root_of(project)
    pic = picture(project)
    if pic is None:
        raise ValueError("no picture yet")
    if not all_rounds(root):
        _close_round(project)
    frozen = evidence.read(rounds_dir(root) / "frozen.json")
    if frozen and frozen.get("style", Path(project).name) != Path(project).name:
        raise ValueError("the open note round belongs to another style")
    ledger = note_ledger(project, root)
    rows = [n for n in (shown_note(root, n, ledger, pic["file_sha256"]) for n in read_notes(project)) if n.get("scope") != "sound" and not n["closed"]]
    adopt = set(adopt)
    unknown = adopt - {n["id"] for n in rows}
    if unknown:
        raise ValueError(f"cannot adopt unknown or closed notes: {sorted(unknown)[:4]}")
    if frozen and frozen["picture_sha"] != pic["file_sha256"]:
        if adopt - set(frozen["note_ids"]):
            raise ValueError("this round already rendered: close it before adopting more notes")
        ids = set(frozen["note_ids"])
        return {"notes_rev": frozen["notes_rev"], "notes": [n for n in rows if n["id"] in ids], "flagged": [n for n in rows if n["id"] not in ids]}
    notes = [n for n in rows if not n["older_picture"] or n["id"] in adopt]
    flagged = [n for n in rows if n["older_picture"] and n["id"] not in adopt]
    rev = sha({"picture": pic["file_sha256"], "notes": [n["id"] for n in notes]})[:16]
    adopted = sorted(adopt | set((frozen or {}).get("adopted_note_ids", [])))
    store.write_json(rounds_dir(root) / "frozen.json", {"style": Path(project).name, "notes_rev": rev, "note_ids": [n["id"] for n in notes], "adopted_note_ids": adopted, "picture_sha": pic["file_sha256"], "created": now()})
    if notes:
        approval.clear(root)
    return {"notes_rev": rev, "notes": notes, "flagged": flagged}


# ---- rounds


def files_of(project):
    """Everything a build or a picture reads: name in a round to file. Files two levels up go under home/."""
    project = Path(project).resolve()
    rows = {rel: project / rel for rel in ownership.project_files(project) if not rel.startswith(SKIP)}
    rows.update({f"home/{name}": home_of(project) / name for name in HOME if (home_of(project) / name).is_file()})
    return rows


def snapshot(project, root):
    """Hashes every file and keeps the bytes of any not held yet. Real copies, so a later write to the project cannot reach a round."""
    blobs = round_files.local(rounds_dir(root) / "blobs")
    blobs.mkdir(exist_ok=True)
    manifest = {}
    for rel, path in files_of(project).items():
        if round_files.destination(project, rel, HOME) != round_files.local(path):
            raise ValueError(f"foreign path in snapshot: {rel}")
        h = manifest[rel] = sound_mix.file_hash(path)
        if not round_files.local(blobs / h).is_file() or sound_mix.file_hash(blobs / h) != h:
            tmp = blobs / f"{h}.{uuid.uuid4().hex}"
            shutil.copyfile(path, tmp)
            if sound_mix.file_hash(tmp) != h:
                tmp.unlink()
                raise ValueError(f"{rel} moved while it was being kept")
            os.replace(tmp, blobs / h)
    return manifest


def restore(project, root, manifest):
    """Makes the project these exact files. Returns what it wrote and what it removed. Refuses before touching anything if a byte is missing."""
    with round_files.replacement(project, root, manifest, files_of(project), HOME) as result:
        return result


def all_rounds(root):
    return list(history(root)[0].values())


def head_of(root):
    rounds, n = history(root)
    return rounds.get(n)


def set_head(root, n):
    store.write_json(rounds_dir(root) / "head.json", {"n": n})


def changed_since(root, stitched, base):
    """Beats whose segment differs from the base picture's, in beat order. No base means nothing to compare."""
    if not base:
        return []
    old = {b["beat_id"]: b["key"] for b in stitched_beats(root, base)}
    return [b["beat_id"] for b in stitched_beats(root, stitched) if old.get(b["beat_id"]) != b["key"]]


def public_round(r):
    return {k: r.get(k) for k in ("n", "parent", "picture_sha", "changed_beats", "notes_rev", "composition_rev", "lock_revision", "status", "created")}


def close_round(project, done=(), not_done=None):
    root = root_of(project)
    with exclusive(root / ".rounds.lock"):
        return _close_round(project, done, not_done)


def _close_round(project, done=(), not_done=None):
    """Snapshots this round after a change. Refuses unless the project is the newest picture, because a round that does not rebuild its picture is no restore point.
    done is the frozen note ids this round did, and not_done maps the ones it did not to why. A frozen note it names in neither stays open too: only a round's word closes a note.
    Returns the round. Closing again with nothing new returns the same one."""
    project = Path(project).resolve()
    root = root_of(project)
    pic = picture(project)
    if pic is None:
        raise ValueError("no picture yet")
    m = composition(project)
    if m is None or m["composition_rev"] != pic["composition_rev"]:
        raise ValueError("the project is not the newest picture: run run.py change first (a hand-built look: its spec's `player` command)")
    head = head_of(root)
    if head and head.get("style", project.name) != project.name:
        head = None
    frozen = evidence.read(rounds_dir(root) / "frozen.json")
    if frozen and frozen.get("style", Path(project).name) != Path(project).name:
        raise ValueError("the open note round belongs to another style")
    done, not_done, ids = list(done), dict(not_done or {}), frozen["note_ids"] if frozen else []
    strays = [i for i in [*done, *not_done] if i not in ids]
    if strays:
        raise ValueError(f"not in this round's frozen notes: {strays[:4]}")
    if (head and head["picture_sha"] == pic["file_sha256"] and head["composition_rev"] == pic["composition_rev"]
            and head["lock_revision"] == pic["lock_revision"] and not frozen):
        return public_round(head)
    if set(done) & set(not_done):
        raise ValueError(f"a note cannot be both done and not done: {sorted(set(done) & set(not_done))[:4]}")
    if any(not str(why).strip() for why in not_done.values()):
        raise ValueError("a note left undone needs a reason")
    not_done = {**{i: NOT_SAID for i in ids if i not in done}, **not_done}
    entry = store.read_json(root / ("last_attempt.json" if pic["source"] == "last_attempt" else "current.json"))[PROFILE]
    n = max((r["n"] for r in all_rounds(root)), default=-1) + 1
    if n > 9999:
        raise ValueError("no free four-digit review round number")
    record = {"n": n, "parent": head["n"] if head else None, "picture_sha": pic["file_sha256"], "composition_rev": pic["composition_rev"], "lock_revision": pic["lock_revision"],
              "stitched": pic["stitched"], "source": pic["source"], "entry": {**entry, "file": pic["file"]}, "status": pic["status"],
              "changed_beats": changed_since(root, pic["stitched"], head["stitched"] if head else None),
              "notes_rev": frozen["notes_rev"] if frozen else None, "note_ids": done, "not_done": not_done, "adopted_note_ids": (frozen or {}).get("adopted_note_ids", []), "manifest": snapshot(project, root), "created": now()}
    record.update(schema=3, style=project.name, manifest_digest=evidence.digest(record["manifest"]))
    if picture(project) != pic:
        raise ValueError("the picture changed while saving this round. Check before retrying.")
    store.write_json(rounds_dir(root) / f"{n:04d}.json", record)
    set_head(root, n)
    (rounds_dir(root) / "frozen.json").unlink(missing_ok=True)
    if open_notes(project, root, pic):
        approval.clear(root)
    else:
        approval.clear_unless(root, pic["file_sha256"])
    return public_round(record)


def go_back(project, n):
    if type(n) is not int or n < 0:
        raise ValueError("use a non-negative round number")
    project = round_files.local(project)
    with exclusive(root_of(project) / ".rounds.lock"):
        return _go_back(project, n)


def _go_back(project, n):
    """A real restore: sources, plan, beat map, ownership map and the picture, so the next change builds from that round. Rounds after it stay, and what was here is kept in rounds/left-*.json.
    Takes the store's run lock, so it cannot land under a render. After it, run.py change renders 0 and stitches the same file. Clears approval."""
    project = Path(project).resolve()
    root = root_of(project)
    round_ = history(root)[0].get(n)
    if round_ is None:
        raise ValueError(f"no round {n}")
    if round_.get("n") != n:
        raise ValueError("the round and its file name disagree")
    video = round_files.confirm_round(project, root, round_)
    if not video.is_file() or sound_mix.file_hash(video) != round_["picture_sha"]:
        raise ValueError(f"round {n}'s picture is gone or changed: {video}")
    store.lock(root)
    try:
        before = snapshot(project, root)
        left = {"created": now(), "style": project.name, "head": (head_of(root) or {}).get("n"),
                "manifest": before, "manifest_digest": evidence.digest(before)}
        store.write_json(rounds_dir(root) / f"left-{uuid.uuid4().hex[:12]}.json", left)
        pointers = [root / "current.json", root / "last_attempt.json", rounds_dir(root) / "head.json",
                    rounds_dir(root) / "frozen.json"]
        previous = {path: evidence.read(path) for path in pointers}
        with round_files.replacement(project, root, round_["manifest"], files_of(project), HOME) as changes:
            wrote, removed = changes
            try:
                attempts = dict(previous[pointers[1]] or {})
                attempts.pop(PROFILE, None)
                entry = {**round_["entry"], "file": str(video)}
                if round_["source"] == "last_attempt":
                    attempts[PROFILE] = entry
                else:
                    store.write_json(pointers[0], {**(previous[pointers[0]] or {}), PROFILE: entry})
                store.write_json(pointers[1], attempts)
                set_head(root, n)
                pointers[3].unlink(missing_ok=True)
                approval.clear(root)
            except BaseException:
                for path, data in previous.items():
                    if data is None:
                        path.unlink(missing_ok=True)
                    else:
                        store.write_json(path, data)
                raise
    finally:
        store.unlock(root)
    return {"n": n, "picture_sha": round_["picture_sha"], "composition_rev": round_["composition_rev"], "wrote": wrote, "removed": removed}


# ---- waivers


def waive(project, finding_id, why):
    """Writes one waiver. By Chase's click only: nothing else may call this. The waiver names the segments its frames sit in, so an edit to those beats brings the finding back.
    It names its composition and profile too: O4 may hold for a final of this composition, whose keys differ by profile. An O5.sample waiver names only this rendered file. tools/beat_check/output.py waiver_for."""
    root = root_of(project)
    pic = picture(project)
    if pic is None:
        raise ValueError("no picture yet")
    if not (why or "").strip():
        raise ValueError("a waiver needs a reason")
    row = next((f for f in findings_of(project, root, pic)[0] if f["id"] == finding_id), None)
    if row is None:
        raise ValueError(f"no finding {finding_id} on this picture")
    if not row["frames"]:
        raise ValueError(UNWAIVABLE)
    if row["waived"]:
        raise ValueError(f"{finding_id} is already waived")
    beats = stitched_beats(root, pic["stitched"])
    keys = {b["beat_id"]: b["key"] for b in beats if any(b["start_frame"] <= f < b["end_frame"] for f in row["frames"])}
    waiver = {"check": row["check"], "frames": row["frames"], "why": why.strip(), "by": "chase", "picture_sha": pic["file_sha256"], "composition_rev": pic["composition_rev"], "profile": PROFILE, "keys": keys, "created": now()}
    path = home_of(project) / "waivers.json"
    with writing, exclusive(home_of(project) / ".review-servers" / "waivers.lock"):
        if picture(project) != pic:
            raise ValueError("the picture changed before the waiver was saved")
        store.write_json(path, evidence.read(path, []) + [waiver])
    return waiver


# ---- state


def baked_view(project):
    """A look project (sky, blueprint: look_player's marker) mixes its SOUNDS into the picture itself; its build lists them in
    sound.txt ("  t name job voice -21.0 dB  (why)"). Shown as baked: no listening preview, the picture already carries them.
    V3 checks the bound audio bytes. The timestamp fallback is for legacy markers only."""
    txt = Path(project) / "sound.txt"
    marker = look_player.marker(project)
    if not marker or not txt.is_file():
        return None
    cues = []
    for line in txt.read_text(encoding="utf-8").splitlines():
        parts = line.split(None, 6)
        if len(parts) == 7 and parts[3] == "voice":
            cues.append({"index": len(cues), "t": float(parts[0]), "name": parts[1], "job": parts[2], "event": parts[6].strip("()"), "gain_db": None})
    pic = picture(project)
    if "audio_inputs" in marker:
        # A revision can return to a byte-identical historical review, whose timestamp stays old.
        stale = (not pic or not Path(pic["file"]).is_file() or pic["composition_rev"] != marker["composition_rev"]
                 or look_player.composition(project, verify=False) != marker)
    else:
        stale = bool(pic) and txt.stat().st_mtime > Path(pic["file"]).stat().st_mtime
    for cue in cues:
        cue["stale"] = stale
    return {"present": True, "baked": True, "identity": sha({"cues": cues, "picture": pic["file_sha256"] if pic else None}), "cues": cues, "stale": stale}


def sound_view(project):
    """Sheet cues at t (not the attack offset at), with stale's revision/event rules."""
    if not (Path(project) / "sound.json").is_file():
        return baked_view(project) or {"present": False, "identity": None, "cues": []}
    try:
        sheet_bytes = (Path(project) / "sound.json").read_bytes()
        sheet = json.loads(sheet_bytes)
        if (not isinstance(sheet, dict) or not isinstance(sheet.get("cues"), list)
                or any(not isinstance(cue, dict) for cue in sheet["cues"])):
            raise ValueError("sound.json needs a list of cues")
        identity, error = None, None
        try:
            identity = sha(sound_mix.sound_identity(project, sheet_bytes=sheet_bytes))
        except (ValueError, KeyError, TypeError, OSError) as e:
            error = str(e)  # keep the cues visible even when one of their files is missing
        changed = sheet.get("picture_rev") != sound_mix.picture_rev(project)
        plan = sound_mix.plan_of(project)
        events = sound_mix.events_of(plan)
        cues = []
        for i, cue in enumerate(sheet["cues"]):
            eid = cue.get("event_id", "missing")
            unconfirmed = events.get(eid) is None
            moved = not unconfirmed and abs(float(events[eid]) - cue["t"]) > .001
            gain = float(cue["gain"])
            cues.append({**cue, "index": i, "name": Path(cue["file"]).stem,
                         "gain_db": round(20 * math.log10(gain), 1) if gain > 0 else None,
                         "stale": changed or moved or unconfirmed})
        result = {"present": True, "identity": identity, "cues": cues, "stale": changed}
        if sheet.get("silences") is not None:
            result["silences"] = sound_mix.quiet_events(sheet, plan)
        if not cues and not str(sheet.get("empty_reason") or "").strip():
            error = "an intentionally silent cue track needs empty_reason"
        if error:
            result["error"] = error
        return result
    except (ValueError, KeyError, TypeError, OSError) as e:
        return {"present": True, "identity": None, "cues": [], "error": str(e)}


def sound_preview(project, picture_sha, sheet_identity, *, voice_only=False):
    """Listen to the delivery master on the reviewed pixels. No picture-store writes."""
    import finish
    import listening
    from sound_audition import video_fingerprint

    project = Path(project).resolve()

    def inputs():
        pic = picture(project)
        if (not pic or pic.get("file_sha256") != picture_sha
                or sound_mix.file_hash(pic["file"]) != picture_sha
                or sha(sound_mix.sound_identity(project)) != sheet_identity):
            raise ValueError("picture or sound sheet changed; request a new listening preview")
        return pic["file"], listening.inputs(project, picture_sha, None if voice_only else sheet_identity)

    src, binding = inputs()
    target = listening.target(project, binding, create=True)
    if listening.read(target, binding):
        return str(target)

    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        audio, movie = Path(tmp) / "mix.wav", Path(tmp) / "preview.mp4"
        local, reference = listening.snapshot(project, src, binding, tmp)
        if voice_only:
            sound_mix.mix(str(local), str(audio), voice_only=True)
        else:
            sound_mix.mix(str(local), str(audio))
        finish.loudnorm(audio, movie, picture=reference)
        finish.check_timing(movie)
        if video_fingerprint(reference) != video_fingerprint(movie):
            raise ValueError("timed video packets changed in the listening preview")
        try:
            if inputs() != (src, binding):
                raise ValueError("different voice or timing")
        except (OSError, ValueError) as exc:
            raise ValueError("picture or sound sheet changed during the preview build; try again") from exc
        listening.save(target, binding, audio, movie)
    return str(target)


def state(project):
    """Everything the player shows. Reads only."""
    project = Path(project).resolve()
    root = store.root_of(project)
    pic = picture(project)  # validates store paths without creating the store
    head = head_of(root)
    rounds = all_rounds(root)
    lock = store.read_json(root / "stitched" / pic["stitched"] / "beats.lock.json", {}) if pic else store.read_json(project / "beats.lock.json", {})
    items = []
    if pic:
        rows, unverified = findings_of(project, root, pic, unverified_items=items)
        base = head["stitched"] if head and head["picture_sha"] != pic["file_sha256"] else next((r["stitched"] for r in rounds if head and r["n"] == head["parent"]), None)
        changed = set(changed_since(root, pic["stitched"], base))
    else:
        rows, unverified, changed = [], {}, set()
    say = {b["id"]: b for b in store.read_json(project / "plan.json", {}).get("beats", [])}
    fps = lock.get("fps")
    beats = [{"id": b["beat_id"], "start_frame": b["start_frame"], "end_frame": b["end_frame"], "start": round(b["start_frame"] / fps, 3), "end": round(b["end_frame"] / fps, 3),
              "script": say.get(b["beat_id"], {}).get("say", ""), "layout": b["layout"], "changed": b["beat_id"] in changed} for b in lock.get("beats", [])]
    sound = sound_view(project)
    if pic and sound.get("identity") and not any(sound.get(k) for k in ("baked", "stale", "error")):
        import listening
        try:
            binding = listening.inputs(project, pic["file_sha256"], sound["identity"])
            sound["listening"] = {"mix": sha(binding), "voice": sha({**binding, "sound": None})}
        except (OSError, ValueError, KeyError, TypeError) as exc:
            sound["error"] = f"Listening input unavailable: {exc}"
    notes = notes_shown(project, root, pic, sound)
    decision = approval.status(project)
    if picture(project) != pic:
        raise ValueError("the review changed during inspection, reload the player")
    return {"picture": {k: pic[k] for k in ("file", "file_sha256", "composition_rev", "lock_revision", "status", "source")} if pic else None,
            "approvable": bool(pic) and not blocking_rows(rows, pic), "findings": rows, "unverified": unverified,
            "unverified_items": sorted(items, key=lambda item: item["frame"]),
            "fps": fps, "frames": lock.get("total_frames"), "beats": beats,
            "highlights": review_marks.read(root, pic, lock.get("total_frames"), fps),
            "rounds": [public_round(r) for r in rounds], "head": head["n"] if head else None,
            "notes": notes, "sound": sound, "approval": decision}


# ---- approval


def approve(project, picture_sha, *, expected_sound=None, expected_mix=None):
    """Starts the approval check in its own process and returns its state. Refuses a picture that is not the newest, that does not match the project, or that has a FAIL not fixed or waived."""
    return approval.start(project, picture_sha, expected_sound=expected_sound, expected_mix=expected_mix)


def approval_status(project):
    return approval.status(project)


def reconcile(project, picture_sha, why):
    """Chase's call on differing regions the method could not call. By his click only. Added to the agreed list, because the record's RECONCILED result needs a way to be written."""
    return approval.reconcile(project, picture_sha, why)


# ---- one beat at native size


def native_beat(project, beat_id):
    """That beat at native size, with no sound. Renders in its own store, work/<id>/beat-native, at the final profile, so the review picture and its store are never read or written.
    Waits for the render, and asking again for the same composition returns the same file at once. One run per store, so server.py should call this off its request thread and one beat at a time."""
    project = Path(project).resolve()
    if look_player.marker(project):
        raise ValueError("no native-size beat for a hand-built look yet: the review picture is the whole render at 1080")
    native = home_of(project) / "beat-native"
    m = ownership.load(project)
    held = store.read_json(native / "held.json", {})
    known = held.get(f"{m['composition_rev'] if m else None}:{beat_id}")
    if known and Path(known).is_file():
        return known
    command = [sys.executable, str(RUN), "draft", str(project), "--profile", "final", "--workers", str(NATIVE_WORKERS), "--store", str(native), "--only", beat_id, "--no-queue"]  # he is waiting on it: never behind a 4K final
    r = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding="utf8", errors="replace", timeout=NATIVE_SECONDS)
    if r.returncode not in (0, 3):
        raise ValueError(f"the native render of {beat_id} exited {r.returncode}: {r.stdout[-400:]}")
    done = store.read_json(sorted((native / "changes").glob("*.json"))[-1])
    if m:
        store.write_json(native / "held.json", {**held, f"{m['composition_rev']}:{beat_id}": done["segments"][beat_id]})
    return done["segments"][beat_id]


import approval  # needs what is above: approval.py imports this module for its findings
