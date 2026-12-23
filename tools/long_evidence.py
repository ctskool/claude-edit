"""Bind a charcoal review to its render, then its full approval to one final.

No GPU work or web server here. The player writes its ordinary, immutable approval.
Only for an explicit answer in chat on the current full cut:
  python -B tools/long_evidence.py approve-chat work/<id> --picture <full SHA256> --quote "<Chase's words>"
"""
import argparse
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

if __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from edit_evidence import (FIELDS, REVISION, approval_of, binds, digest, inside, latest, long_build_sources, long_sources, object_at,
                           output_record, read, sha)
from edit_files import exclusive, media_revision, process_alive, write_json
from cut_binding import require_review, v3
import file_proof
from long_art import KIT, Artwork
import long_build
import long_keys

FINAL = re.compile("final" + REVISION)
MARKER = "v2/editorial/longform.json"
CANDIDATES = "slices/candidates"
FORMAT = {"width": 3840, "height": 2160, "fps": 30}
SPECS = ("width", "height", "fps", "frames")


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def run_dir(run):
    home = Path(run).absolute()
    if home.resolve() != home or not (home / "full/tools/video.json").is_file() or (home / "bundle.json").exists():
        raise ValueError("use a local, working charcoal project")
    for rel in ("beat/approvals", "beat/stitched", "v2/editorial", "slices", "out", "full/tools", "full/assets"):
        inside(home, rel)
    return home


def revision(rev):
    if not re.fullmatch(r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]*", rev):
        raise ValueError("use a revision name, not a path")
    if rev.lower().startswith("final") and not FINAL.fullmatch(rev):
        raise ValueError("use --rev final or a new revision such as --rev final_r2")
    return rev


def default_rev(parser, args):
    if not args.rev and not getattr(args, "candidate", False):
        parser.error("the following arguments are required: --rev")
    args.rev = args.rev or "4k-candidate"
    if getattr(args, "candidate", False) and not args.res:
        args.res = "4k"


def probe(mp4):
    """One main video and one audio track. Count actual packets rather than trusting the container duration."""
    from fractions import Fraction
    import subprocess
    data = subprocess.run(["ffprobe", "-v", "error", "-count_packets", "-show_entries",
                           "stream=codec_type,width,height,nb_read_packets,r_frame_rate,avg_frame_rate,duration",
                           "-of", "json", str(mp4)], check=True, text=True, capture_output=True)
    streams = json.loads(data.stdout)["streams"]
    video = [s for s in streams if s["codec_type"] == "video"]
    audio = [s for s in streams if s["codec_type"] == "audio"]
    if len(video) != 1 or len(audio) != 1 or int(audio[0]["nb_read_packets"]) < 1:
        raise ValueError("the render needs one video track and one voice track")
    v = video[0]
    rate = Fraction(v["r_frame_rate"])
    frames = int(v["nb_read_packets"])
    if rate.denominator != 1 or rate <= 0 or Fraction(v["avg_frame_rate"]) != rate:
        raise ValueError("review and delivery need a constant whole frame rate")
    if abs(float(audio[0]["duration"]) - frames / rate) > .12:
        raise ValueError("the voice and picture do not span the same cut")
    return {"width": v["width"], "height": v["height"], "fps": int(rate), "frames": frames}


def timeline(home, edge="end0"):
    """Same end, retime and whole-frame rounding as kit.mjs / build.mjs."""
    tools = home / "full/tools"
    cfg = object_at(tools / "video.json")
    end = cfg[edge]
    fps = cfg.get("fps", 30)
    end = end + sum(add for at, add in read(tools / "retime.json", []) if end > at + 1e-6)
    return math.floor(end * fps + .5), fps


def slice_frames(slices):
    total = 0
    for s in slices:
        if (s.get("frame0", total) != total or type(s["frames"]) is not int or s["frames"] <= 0
                or not re.fullmatch(r"[a-zA-Z0-9_-]+", s["key"])
                or not re.fullmatch(r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]*", s["id"])):
            raise ValueError(f"unsafe or discontinuous slice at frame {total}")
        total += s["frames"]
    if not total:
        raise ValueError("no slices in this build")
    return total


def media(home, cached=None):
    """The cut and authored assets. Generated clips change resolution on a 4K warm-up.
    Rehash a changed file even on quick checks. With no cache, read every input byte.
    """
    files = [home / "raw" / name for name in (
        "cut.mp4", "cam_cut.mp4", "cut_words.json", "rendered.json", "edit.txt", "edl.json")]
    assets = home / "full/assets"
    if v3(home / "raw"):
        # Only live cards belong to the current cut. The kit keeps earlier card pages too.
        for row in read(home / "full/tools/slices.json", []):
            card = (row.get("ff") or {}).get("card")
            if card:
                page = inside(home / "full", card["html"])
                if not page.is_file():
                    raise ValueError("missing layout for a footage card")
                files.append(page)
    files.extend(p for p in assets.rglob("*") if not p.is_relative_to(assets / "clips")
                 and ".before-" not in p.name and p.name != "face.cut.mp4")
    records = {}
    rendered = object_at(home / "raw/rendered.json").get("outputs") or {}
    for path in files:
        if not path.is_file():
            continue
        rel = path.relative_to(home).as_posix()
        inside(home, rel)
        old = (cached or {}).get(rel) or {}
        size, modified, revision = media_revision(path)
        cut = (rendered.get(path.name) or {}) if path.parent == home / "raw" else {}
        if (cached is not None and cut.get("stamp") == [size, modified]
                and cut.get("revision") == revision and cut.get("sha256")):
            records[rel] = {"name": path.name, "size": size, "mtime_ns": modified,
                            "revision": revision, "sha256": cut["sha256"]}
        elif (old.get("size") == size and old.get("mtime_ns") == modified
              and old.get("revision") == revision and old.get("sha256")):
            records[rel] = old
        else:
            for wait in (0, .2, 1, 3, None):
                record = output_record(path)
                now = media_revision(path)
                if now == [size, modified, revision]:
                    break
                # The page check gives its working copy a second name for this file, and Windows dates that as a change
                # too. Size and saved time stay. Read every byte again until nothing touched the file during a whole read.
                if wait is None or now[:2] != [size, modified]:
                    raise ValueError(f"Media changed while checking {rel}")
                time.sleep(wait)
                size, modified, revision = media_revision(path)
            records[rel] = dict(record, revision=revision)
    return records


def media_hashes(records):
    return {rel: r["sha256"] for rel, r in records.items()}


def media_hash(records):
    return digest(media_hashes(records))


def raw_time(t, holds):
    """Project clock to source clock, as in the generated clip recipe."""
    adjustment = 0
    for at, change in sorted(holds):
        if t >= at + adjustment + change - 1e-6:
            adjustment += change
        elif t > at + adjustment + min(change, 0):
            return at
        else:
            break
    return t - adjustment


# `-ss t` then fps=30 puts a picture that comes more than half an output frame after t on the SECOND output frame.
LATE = .0155


def on_picture(t, fps):
    """The second to seek to so the first output frame has a picture.

    A scene starts on any millisecond. In a 30 fps recording the next picture can be up to 33 ms later: past half a
    frame, a card or a window showed no footage on its first frame and its first
    picture twice. Seek to just before that picture instead: the same picture, one frame earlier. In a 60 fps
    recording the next picture is never that late.
    """
    if fps >= 59:
        return t
    up = math.ceil(t * fps - 1e-3) / fps
    return round(up - .004, 4) if up - t > LATE else t


def footage_start(ff, holds, fps):
    """Where ffmpeg seeks for a footage slice. A plain full-frame shot already begins on its first picture."""
    t = raw_time(ff.get("t0", 0), holds)
    return on_picture(t, fps) if ff.get("card") or ff.get("win") else t


def empty_starts(home, slices):
    """Slices whose first frame would have no footage, by arithmetic, before anything renders."""
    tools = home / "full/tools"
    holds, fps = read(tools / "holds.json", []), long_keys.fps_of(home)
    late = lambda t: fps < 59 and math.ceil(t * fps - 1e-3) / fps - t > LATE
    return [s["id"] for s in slices if (s.get("ff") or {}).get("card") or (s.get("ff") or {}).get("win")
            if late(footage_start(s["ff"], holds, fps))]


def bind_cache(home, records, slices, *, previous=None, legacy=None, shell=None, moving=None):
    """Scope V3's cache to the bytes behind a filename as well as the build's recipe.
    Editorial text and voice changes have no effect on standalone footage or browser backgrounds.
    With `shell` (long_keys.shell of this build) a slice whose inputs can all be named gets a key of just those.
    The wide key stays an accepted alternative, so slices rendered before this still count.
    """
    if not v3(home / "raw"):
        return {}
    hashes = media_hashes(records)
    raw = {key: hashes.get("raw/" + name) for key, name in (("screen", "cut.mp4"), ("cam", "cam_cut.mp4"))}
    face = hashes.get("full/assets/face.mp4")
    tools = home / "full/tools"
    clips = read(tools / "clips.json", [])
    holds = read(tools / "holds.json", [])
    framing = object_at(tools / "video.json").get("face", {})
    stage = {name: sha(tools / name) for name in ("build.mjs", "kit.mjs") if (tools / name).is_file()}
    art = Artwork(home, hashes, stage, previous)
    # Other engine settings than the kit's are another picture too.
    own, kit = home / "full/hyperframes.json", KIT / "project/hyperframes.json"
    if own.is_file() and kit.is_file() and sha(own) != sha(kit):
        stage = stage | {"hyperframes.json": sha(own)}
    fps = long_keys.fps_of(home)
    clip_start = lambda c: on_picture(raw_time(c["start"], holds), fps)
    narrow = None
    if shell and not long_keys.off():
        narrow = long_keys.Narrow(home, hashes, raw, face, framing, shell, moving=moving)
    for s in slices:
        ff = s.get("ff") or {}
        pg = s.get("pg") or {}
        sources = []
        if ff:
            # Same HTML and duration can point at a different moment in the same camera file.
            sources.append([ff.get("src"), raw.get(ff.get("src")), footage_start(ff, holds, fps),
                            ff.get("crop"), ff.get("h")])
        alternatives = ()
        if not ff or ff.get("card"):
            own = [c for c in clips if c["id"].startswith(s["id"] + "-")]
            token, alternatives = art.key(s["id"], own) if pg and not ff else (art.whole, ())
            sources.append(token)
            if pg:
                sources.append(stage)
            for clip in own:
                # In a card slice the clip only stands in for stills: ffmpeg lays the footage in from `ff`.
                sources.append([clip, raw.get(clip["src"]), clip_start(clip) if pg else raw_time(clip["start"], holds),
                                raw_time(clip["end"], holds)])
            card = ff.get("card")
            if card:
                card["assets"] = art.whole or ""
                sources.append([card, hashes.get("full/" + card["html"])])
        page, count = pg.get("pkey"), len(sources)
        if page and any(sources):
            pg["pkey"] = digest([page, sources])[:16]
        # A camera move requires a new composite, but the browser's background remains reusable.
        if ff.get("win") or pg.get("win") or pg.get("moves"):
            sources.append([face, s.get("frame0"), ff.get("win") or pg.get("win"),
                            framing.get("radius"), framing.get("ring")])
        elif not (pg or ff):
            sources.append(face)
        if any(sources):
            original = s["key"]
            s["key"] = digest([original, sources])[:16]
            if legacy is not None and alternatives:
                # Keep the old key on a verified hit. All non-art inputs remain identical.
                legacy[s["key"]] = [(digest([original, [token, *sources[1:]]])[:16],
                                     digest([page, [token, *sources[1:count]]])[:16] if page else None)
                                    for token in alternatives]
        if narrow is not None:
            try:
                key, page = narrow.key(s, clips, lambda r: footage_start(r, holds, fps) if r is ff else clip_start(r))
            except long_keys.Unproven as why:
                narrow.why[s["id"]] = str(why)
                continue
            wide = (s["key"], pg.get("pkey"))
            if legacy is not None:
                legacy[key] = [wide, *legacy.pop(s["key"], [])]
            s["key"] = key
            if page:
                pg["pkey"] = page
    if narrow is not None and narrow.why:
        shown = list(narrow.why.items())
        print(f"{len(shown)} slices keep the wide cache key: " + ", ".join(f"{i} ({why})" for i, why in shown[:6])
              + (" ..." if len(shown) > 6 else ""), flush=True)
    return {k: v for k, v in raw.items() if v}


def segments_ready(home):
    """The player's beats come from full/tools/segments.json, and it is part of the sources a review is bound to.
    Added after the render it makes that review stale, so a full review asks for it in its first second."""
    path = home / "full/tools/segments.json"
    try:
        rows = read(path)
    except ValueError:
        rows = ()
    spoken = home / "raw/edit.txt"
    first = re.search(r"^\[\s*([\d.]+)\]", spoken.read_text("utf8"), re.M) if spoken.is_file() else None
    if rows is None:
        why = "is missing"
    elif (not isinstance(rows, list) or not rows
          or not all(isinstance(r, list) and len(r) in (2, 3) and type(r[0]) in (int, float) and isinstance(r[1], str) for r in rows)
          or any(a[0] >= b[0] for a, b in zip(rows, rows[1:]))):
        why = 'is not [[start, "name"], ...] in time order'
    elif first and rows[0][0] - .01 > float(first[1]):
        why = f"starts at {rows[0][0]} s, after the first spoken line ({first[1]} s)"
    else:
        return
    raise ValueError(f"full/tools/segments.json {why}. The player needs it, and adding it after this render would make the "
                     "review stale. Write it first, or pass --sentences for one beat per sentence.")


def source_issue(home, record, verify=False):
    if not record.get("sources") or record["sources"] != long_sources(home):
        return "Chapter, document, timing or voice inputs changed since rendering"
    assets = record.get("media") or {}
    if not assets or media_hash(assets) != media_hash(media(home, None if verify else assets)):
        return "Cut, footage or authored assets changed since rendering"
    return None


def binding(marker):
    """The scope and beat map matter even when every video and audio packet matches."""
    return digest({k: marker[k] for k in (
        "scope", "composition_rev", "sources", "render_sha256", "plan_sha256", "beats_sha256", *SPECS)}
        | {"media": media_hash(marker["media"])})


def review_issue(home, pic, marker, verify=False):
    if marker.get("schema") != 3:
        return "Legacy review has no bound scope or render inputs. Preserve its history and review a fresh render."
    if not binds(marker, pic, active=True) or marker.get("scope") not in ("pilot", "full"):
        return "Player load does not match this review"
    if marker["lock_revision"] != binding(marker):
        return "Player scope or review identity changed"
    if marker["scope"] == "full" and (marker["frames"], marker["fps"]) != timeline(home):
        return "Full review does not cover today's cut"
    folder = inside(home / "beat/stitched", pic["stitched"])
    for path, expected in ((folder / "beats.lock.json", marker["beats_sha256"]),
                           (home / "v2/editorial/plan.json", marker["plan_sha256"])):
        if not path.is_file() or digest(read(path)) != expected:
            return "Player beat map or plan changed"
    stitch = object_at(folder / "stitch.json")
    if not binds(stitch, pic, active=True) or stitch.get("file") != "review.mp4":
        return "Player stitch no longer matches this review"
    beats = object_at(folder / "beats.lock.json")["beats"]
    expected = [{k: b[k] for k in ("beat_id", "start_frame", "end_frame")}
                | {"key": f"{pic['composition_rev']}-{b['beat_id']}"} for b in beats]
    if stitch.get("beats") != expected:
        return "Player stitch timing differs from the review lock"
    return source_issue(home, marker, verify)


def full_review(home, verify=False):
    """Called before chat acceptance, before a final build and again at publication."""
    pic = latest(home)
    marker = object_at(home / MARKER)
    if not pic or pic["source"] != "current" or pic["status"] == "FAIL" or marker.get("scope") != "full":
        raise ValueError("a current, full review is required. A pilot or an old unscoped load cannot authorize a final")
    require_review(home, verify=True)
    if (marker.get("width"), marker.get("height"), marker.get("fps")) != (1920, 1080, 30):
        raise ValueError("a 4K30 final needs the matching 1080p30 review")
    issue = review_issue(home, pic, marker, verify)
    if issue:
        raise ValueError(issue)
    video = inside(home / "beat/stitched", pic["stitched"]) / "review.mp4"
    if not video.is_file() or (verify and sha(video) != pic["file_sha256"]):
        raise ValueError("current review media missing or changed")
    from project import cut_state, open_items
    if cut_state(home) in ("changed", "waiting", "approved_waiting_render"):
        raise ValueError("cut changed or still awaiting approval/render")
    notes = open_items(home, pic)
    if any(notes[k] for k in ("picture", "sound", "frozen")):
        raise ValueError("current review has open notes")
    return pic, marker


def heavy_files(home, pic=None):
    """What the checks of a final read. warm() looks at these side by side, then every check asks as before."""
    yield from (home / "raw" / name for name in ("cam_cut.mp4", "cut.mp4", "a48.wav", "a16.wav"))
    for rel in object_at(home / MARKER).get("media") or {}:
        yield home / rel
    if pic:
        yield home / "beat/stitched" / pic["stitched"] / "review.mp4"


def maker(backend):
    """The programs behind a candidate. A changed editor or ffmpeg makes its own join again."""
    import subprocess
    tools = Path(__file__).resolve().parent
    kit = tools.parent / "templates/charcoal/build_kit"
    files = [tools / f"{n}.py" for n in ("long_evidence", "long_cache", "edit_evidence", "edit_files", "file_proof", "finish")]
    files += [kit / "render_slices.py", kit / "render_slices_x264.py"]
    ffmpeg = subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True, check=True).stdout
    return digest({"backend": backend, "ffmpeg": ffmpeg, "files": {f.name: sha(f) for f in files if f.is_file()}})


def candidates_on():
    """A final joined before the answer: on by default on Windows, where it was measured, off elsewhere unless set to 1."""
    return os.environ.get("CLAUDE_EDIT_FINAL_CANDIDATE", "1" if sys.platform == "win32" else "0") != "0"


def candidate_records(home):
    """Every intact candidate record, newest first. A half-written or edited one is no candidate."""
    root = home / CANDIDATES
    if not root.is_dir() or root.resolve() != root.absolute():
        return []
    found = []
    for path in root.glob("*/candidate.json"):
        try:
            data = object_at(path)
        except (OSError, ValueError):
            continue
        seal = data.pop("digest", None)
        if data.get("schema") == 1 and seal == digest(data) and path.parent.resolve() == path.parent.absolute():
            found.append((path.stat().st_mtime_ns, path.parent, data))
    return [(folder, data) for _, folder, data in sorted(found, key=lambda x: x[0], reverse=True)]


def drop_candidate(folder):
    """The receipt goes first, so an interrupted removal leaves nothing that looks usable. What is left goes next time."""
    try:
        for name in ("candidate.json", "candidate.mp4"):
            (folder / name).unlink(missing_ok=True)
        folder.rmdir()
    except OSError:
        print(f"could not remove the used candidate {folder}", flush=True)


def drop_candidates(home, keep=None):
    root = home / CANDIDATES
    if root.is_dir() and root.resolve() == root.absolute():
        for folder in list(root.iterdir()):
            if folder != keep and folder.is_dir():
                drop_candidate(folder)


def drop_unfinished_joins(folder):
    """A stopped join leaves its staging folder with up to a whole 4K movie in it. Only the holder of the render lock
    joins, so whatever is here before a join belongs to nobody. A file an orphaned ffmpeg still writes goes next time."""
    import shutil
    for left in folder.glob(".join-*"):
        if left.is_dir() and left.resolve() == left.absolute():
            shutil.rmtree(left, ignore_errors=True)


def consent(home, pic):
    tag = pic["file_sha256"][:16]
    approval = home / f"beat/approvals/{tag}.json"
    record = object_at(approval)
    if approval_of(home, pic) != "approved" or record.get("result") != "APPROVED":
        raise ValueError("this full review needs Chase's active player click or explicit chat approval")
    return sha(approval)


def approve_chat(home, picture, quote):
    """Manual transcription only. Never infer approval from a transcript, event or timing state."""
    if not quote.strip():
        raise ValueError("record Chase's actual words approving this full picture")
    with exclusive(home / "beat/.long.lock"):
        pic, marker = full_review(home, verify=True)
        if pic["file_sha256"] != picture:
            raise ValueError("provide the current full picture SHA-256")
        folder = home / "beat/approvals"
        folder.mkdir(exist_ok=True)
        path = folder / f"{picture[:16]}.json"
        if path.exists():
            consent(home, pic)  # No replacement or silent reactivation of a historical decision.
            return
        record = {"approved_file_sha256": picture, "composition_rev": pic["composition_rev"],
                  "lock_revision": pic["lock_revision"], "result": "APPROVED", "created": now(),
                  "scope": "full", "method": {"how": "Chase approved this full picture in chat", "quote": quote}}
        if (pic, marker) != full_review(home):
            raise ValueError("review changed while recording approval")
        with tempfile.TemporaryDirectory(dir=folder) as staging:
            tmp = Path(staging) / path.name
            write_json(tmp, record)
            os.link(tmp, path)  # immutable, also safe against a concurrent click
        write_json(folder / "active.json", {k: pic[k] for k in FIELDS} | {"approved": now()})


def final_issue(home, pic, final, verify=False):
    """Return a status consumed by project.current_output. It separately checks the output file hash."""
    rev = final.get("revision", "")
    expected = f"out/{home.name}-{rev}.mp4"
    output = final.get("output") or {}
    ident = final.get("inputs") or {}
    marker = object_at(home / MARKER)
    if (final.get("schema") != 3 or not FINAL.fullmatch(rev) or final.get("file") != expected or final.get("spec") != "4k30"
            or any(output.get(k) != v for k, v in FORMAT.items()) or output.get("frames") != marker.get("frames")
            or not binds(ident, pic, active=True) or ident.get("scope") != "full"
            or ident.get("style") != "editorial" or ident.get("spec") != "4k30"):
        return "wrong_output"
    try:
        accepted = consent(home, pic)
    except ValueError:
        return "historical"
    if (marker.get("scope") != "full" or final.get("sources") != marker.get("sources")
            or review_issue(home, pic, marker, verify)):
        return "stale_sources"
    if (ident.get("approval_sha256") != accepted or ident.get("media") != media_hashes(marker["media"])
            or ident.get("slices_sha256") != digest(final.get("slices"))):
        return "stale_inputs"
    chapters = home / "out" / f"{home.name}-{rev}-chapters.txt"
    if not chapters.is_file() or sha(chapters) != final.get("chapters_sha256"):
        return "changed"
    return None


class Render:
    """One foreground render or speculative cache fill. A final is a separate, guarded publish."""

    def __init__(self, home, args, backend):
        self.home = home
        self.rev = revision(args.rev)
        self.final = bool(FINAL.fullmatch(self.rev))
        self.partial = args.partial
        self.dry = args.dry
        self.sentences = getattr(args, "sentences", False)
        self.backend = backend
        self.res = args.res
        self.candidate = bool(getattr(args, "candidate", False))
        self.carry = file_proof.Carry()
        self.out = home / "out" / f"{home.name}-{self.rev}.mp4"
        self.chapters = self.out.with_name(self.out.stem + "-chapters.txt")
        self.sidecar = self.out.with_name(self.out.stem + "-render.json")
        self.receipt = None
        self.workers = []
        self.built = self.shell = None
        self.moving = {}
        if self.final and (self.res != "4k" or self.partial):
            raise ValueError("a final must cover the whole cut at --res 4k")
        if self.candidate and (self.final or self.res != "4k"):
            raise ValueError("--candidate prepares a final before the answer: use it with --res 4k and no --rev final")

    def __enter__(self):
        self.authored = long_build_sources(self.home)
        if self.dry:
            return self
        if not (self.final or self.partial or self.sentences or self.rev.lower().startswith("pilot")) and v3(self.home / "raw"):
            segments_ready(self.home)
        if self.candidate:
            self._start_candidate()
            return self
        if any(p.exists() for p in (self.out, self.chapters, self.sidecar)):
            suffix = "use a new --rev"
            if self.final:
                n = 2
                while any(self.out.parent.glob(f"{self.home.name}-final_r{n}.*")) or any(
                        self.out.parent.glob(f"{self.home.name}-final_r{n}-*")):
                    n += 1
                suffix = f"use --rev final_r{n} --res 4k"
            raise FileExistsError(f"preserving existing {self.rev} output or sidecar, {suffix}")
        if self.final:
            file_proof.warm(heavy_files(self.home, latest(self.home)))
            self.pic, self.marker = full_review(self.home)
            self.approved = consent(self.home, self.pic)
            self._check_approval(verify=True)
            tag = self.pic["file_sha256"][:16]
            self.receipt = self.home / f"beat/approvals/final-{tag}.json"
            self.state = {"schema": 3, "stage": "rendering", "pid": os.getpid(), "started": now(),
                          "revision": self.rev, "spec": "4k30", "renderer": self.backend,
                          "file": self.out.relative_to(self.home).as_posix(), "sources": self.marker["sources"],
                          "inputs": {k: self.pic[k] for k in FIELDS} | {
                              "scope": "full", "spec": "4k30", "style": "editorial",
                              "approval_sha256": self.approved, "media": media_hashes(self.marker["media"])}}
            with exclusive(self.home / "beat/.long.lock"):
                if self.receipt.exists():
                    last = object_at(self.receipt)
                    if last.get("stage") not in ("done", "error") and process_alive(last.get("pid")) is not False:
                        raise ValueError("another final is still rendering. Check project status")
                    archive = self.receipt.parent / "archive"
                    archive.mkdir(exist_ok=True)
                    os.link(self.receipt, archive / f"final-{tag}-{uuid.uuid4().hex}.json")
                write_json(self.receipt, self.state)
        return self

    def _start_candidate(self):
        """Bind to the full review in the player. Without one there is nothing a final could match: warm the slices only."""
        self.why = None
        try:
            if self.partial:
                raise ValueError("a pilot has no final")
            if not candidates_on():
                raise ValueError("the final is not joined ahead here (CLAUDE_EDIT_FINAL_CANDIDATE)")
            file_proof.warm(heavy_files(self.home, latest(self.home)))
            self.pic, self.marker = full_review(self.home, verify=True)
        except ValueError as exc:
            self.why = str(exc)

    def worker(self, number):
        # Keep the project-relative ../raw and ../docs paths without reusing or deleting a user's w1/ folder.
        folder = tempfile.TemporaryDirectory(prefix=f".worker-{number}-", dir=self.home, ignore_cleanup_errors=True)
        self.workers.append(folder)
        return Path(folder.name)

    def __exit__(self, exc_type, exc, tb):
        self.carry.close()
        for folder in self.workers:
            long_build.unlink(folder.name)
            folder.cleanup()
        if self.receipt is not None and self.state["stage"] != "done":
            write_json(self.receipt, self.state | {"stage": "error", "finished": now(),
                                                   "why": str(exc or "render stopped before publication")})

    def _private(self, number):
        folder = self.worker(number)
        long_build.snapshot(self.home / "full", folder)
        return folder

    def build(self):
        """Today's page, built in a private folder and handed back in whole files. Returns its slices.

        A check reading full/ at the same time never sees an emptied compositions folder, and a build that
        changes nothing writes nothing. Falls back to building in place, as before, and says so."""
        full = self.home / "full"
        args = ["--partial"] if self.partial else []
        try:
            folder = self._private("build")
            before = {name: sha(path) for name, path in long_build.files(folder).items()}
            # The page around a designed scene comes from the same tools. Built beside the first build, not after it.
            scene = twin = None
            # The software renderer can also send footage through the browser, so its slices keep the wide key.
            wanted = self.backend == "nvenc" and not long_keys.off() and v3(self.home / "raw")
            if wanted:
                scene = long_build.reel_scene(read(full / "tools/slices.json", []))
                twin = self._private("reel") if scene else None
            with ThreadPoolExecutor(1) as pool:
                page = pool.submit(long_build.reel_page, twin, scene) if twin else None
                done = long_build.node(folder, *args)
                page = page.result() if page else None
            if done.returncode:
                raise ValueError((done.stderr or done.stdout)[-1500:])
            slices = read(folder / "tools/slices.json")
            now = long_build.reel_scene(slices)
            if wanted and now and page is None:
                twin = twin or self._private("reel")
                page = long_build.reel_page(twin, now)
            moving = {}
            # Those scenes are drawn from this page by render_slices.py unless its batch is switched off.
            if twin and page and os.environ.get("RENDER_SLICES_MOVE_REEL", "1" if sys.platform == "win32" else "0") != "0":
                moving = long_build.moving_pages(twin, slices)
            with long_build.lock(self.home):
                long_build.hand_back(folder, full, before)
            self.built = folder
        except (OSError, ValueError, subprocess.SubprocessError) as why:
            done = long_build.node(full, *args)
            if done.returncode:
                raise ValueError("the full build failed, nothing rendered:\n" + (done.stderr or done.stdout)[-1500:]) from None
            print(f"built in full/ itself, not in a private folder ({str(why).strip().splitlines()[-1][:160]})", flush=True)
            return read(full / "tools/slices.json")
        if wanted and page:
            try:
                self.shell = long_keys.shell(page, self.home, full)
                self.moving = {sid: long_keys.moving_shell(text, full) for sid, text in moving.items()}
            except (long_keys.Unproven, OSError, ValueError) as why:
                print(f"every slice keeps the wide cache key: {why}", flush=True)
        return slices

    def unchanged(self):
        """The browser is about to copy the artwork. It must still be the artwork the keys were made from."""
        if media_hash(media(self.home, self.record["media"])) != media_hash(self.record["media"]):
            raise ValueError("artwork changed since this render started. Run it again.")

    def prepare(self, slices, fps):
        """After build, before expensive capture. Partial, draft and pre-render passes are never finals."""
        total = slice_frames(slices)
        if self.res not in ("", "4k"):
            raise ValueError("use 1080p (default) or --res 4k")
        if not self.partial and (total, fps) != timeline(self.home):
            raise ValueError("slices do not cover today's cut. Use --partial only for a pilot")
        if self.final and not self.dry:
            self._check_approval()
        previous = object_at(self.home / MARKER).get("media")
        if not isinstance(previous, dict) or not all(isinstance(r, dict) and isinstance(r.get("sha256"), str)
                                                    for r in previous.values()):
            previous = {}
        self.record = {"schema": 3, "revision": self.rev, "renderer": self.backend,
                       "scope": "pilot" if self.partial or self.rev.lower().startswith("pilot") else "full",
                       "frames": total, "fps": fps, "width": 3840 if self.res else 1920,
                       "height": 2160 if self.res else 1080, "sources": long_sources(self.home, before=self.authored),
                       "media": media(self.home, previous)}
        self.legacy_keys = {}
        old_art = media_hashes(previous)
        self.raw = bind_cache(self.home, self.record["media"], slices, previous=old_art, legacy=self.legacy_keys,
                              shell=self.shell, moving=self.moving)
        late = empty_starts(self.home, slices)
        if late:
            raise ValueError("no footage on the first frame of " + ", ".join(late[:8]) + ". Check these start times.")
        if self.final and not self.dry and total != self.marker["frames"]:
            raise ValueError("the final and review frame counts differ")

    def reuse(self, cache, row):
        """Both cache generations require the normal resolution, frame and byte proof."""
        path = cache.store / (row["key"] + ".mp4")
        row["mp4"] = path
        if cache.hit(path, row["frames"]):
            return True
        for key, page in self.legacy_keys.get(row["key"], ()):
            other = cache.store / (key + ".mp4")
            if cache.hit(other, row["frames"]):
                if self.shell and not self.dry:
                    try:
                        cache.adopt(other, path)
                        other, key = path, row["key"]
                    except (OSError, ValueError):
                        pass        # it is still found under the earlier name
                row["mp4"], row["key"] = other, key
                if page:
                    row["pg"]["pkey"] = page
                return True
        return False

    def cached_page(self, cache, row):
        candidates = [row["pg"]["pkey"], *(p for _, p in self.legacy_keys.get(row["key"], ()))]
        for page in candidates:
            found = cache.cached_page(page, row["frames"])
            if found:
                row["pg"]["pkey"] = page
                return found
        return None

    def clip_env(self, scale):
        records = self.record["media"]
        revisions = {}
        for src, name in (("cam", "cam_cut.mp4"), ("screen", "cut.mp4")):
            if src in self.raw:
                rec = records["raw/" + name]
                revisions[src] = [rec["size"], rec["mtime_ns"], rec["revision"]]
        return {**os.environ, "CLIP_SCALE": str(scale), "CLAUDE_EDIT_RAW_HASHES": json.dumps(self.raw),
                "CLAUDE_EDIT_RAW_REVISIONS": json.dumps(revisions)}

    def _check_approval(self, verify=False):
        if (self.pic, self.marker) != full_review(self.home, verify) or consent(self.home, self.pic) != self.approved:
            raise ValueError("full review or approval changed during the render")

    def _candidate_key(self, slices):
        """All that a final is made of and all that it answers to. Any difference is a different final."""
        return {"review": {k: self.pic[k] for k in FIELDS}, "binding": binding(self.marker), "scope": self.marker["scope"],
                "sources": self.record["sources"], "media_sha256": media_hash(self.record["media"]),
                "slices": [[s["key"], s["frames"], s["sha256"]] for s in slices],
                "specs": {k: self.record[k] for k in SPECS}, "maker": maker(self.backend)}

    def _candidate_fits(self):
        """The full review still describes exactly what was just built."""
        if (self.pic, self.marker) != (latest(self.home), object_at(self.home / MARKER)):
            return "the review in the player changed"
        if (self.record["sources"], media_hash(self.record["media"])) != (self.marker["sources"], media_hash(self.marker["media"])):
            return "the project changed since the review was loaded"
        return source_issue(self.home, self.record)

    def ready(self, slices):
        """An intact candidate made from exactly these slices, sources, sound, tools and review, else None.
        It carries no permission: publish() asks for the approval as it does after a fresh join.
        """
        rows = candidate_records(self.home)
        if not rows or not candidates_on():
            return None
        key = self._candidate_key(slices)
        for folder, data in rows:
            video = folder / "candidate.mp4"
            if data.get("key") == key:
                output = data["output"]
                if (video.is_file() and video.stat().st_size == output["size"] and sha(video) == output["sha256"]
                        and all(output[k] == self.record[k] for k in SPECS)):
                    return folder, data
                print(f"candidate {folder.name} is damaged: joining again", flush=True)
        return None

    def keep_candidate(self, video, measured, slices, loudness):
        """The finished, measured join waits outside out/ under no final's name. The receipt is written last."""
        if any(measured[k] != self.record[k] for k in SPECS):
            raise ValueError(f"joined video has the wrong size, rate or frame count: {measured}")
        output = output_record(video) | measured | {"name": "candidate.mp4"}
        with exclusive(self.home / "beat/.long.lock"):
            issue = self._candidate_fits()
            if issue:
                raise ValueError(f"candidate not kept: {issue}")
            folder = self.home / CANDIDATES / f"{self.pic['file_sha256'][:16]}-{uuid.uuid4().hex[:8]}"
            folder.mkdir(parents=True)
            self.carry.add(video)
            os.replace(video, folder / "candidate.mp4")
            self.carry.close()
            data = {"schema": 1, "created": now(), "key": self._candidate_key(slices), "output": output,
                    "loudness": loudness, "audio_clock": self.record.get("audio_clock")}
            write_json(folder / "candidate.json", data | {"digest": digest(data)})
            drop_candidates(self.home, keep=folder)
        return folder

    def publish(self, video, chapters, measured, slices, loudness):
        """Publish only a checked join, with no replacing rename and a receipt written last."""
        if any(measured[k] != self.record[k] for k in SPECS):
            raise ValueError(f"joined video has the wrong size, rate or frame count: {measured}")
        output = output_record(video) | measured
        self.carry.add(video)
        receipt = self.record | {"file_sha256": output["sha256"]}
        if self.final:
            self.state["inputs"]["slices_sha256"] = digest(slices)
            done = self.state | {"stage": "done", "finished": now(), "output": output, "slices": slices,
                                 "chapters_sha256": sha(chapters), "loudness": loudness}
        else:
            write_json(video.parent / self.sidecar.name, receipt)
        with exclusive(self.home / "beat/.long.lock"):
            issue = source_issue(self.home, self.record)
            if issue:
                raise ValueError(issue)
            if self.final:
                self._check_approval(verify=True)
                if sha(self.home / "beat/stitched" / self.pic["stitched"] / "review.mp4") != self.pic["file_sha256"]:
                    raise ValueError("review file changed during the render")
            links = []
            try:
                for target in [self.out, self.chapters] + ([] if self.final else [self.sidecar]):
                    source = video.parent / target.name
                    os.link(source, target)
                    links.append((source, target))
                if self.final:
                    write_json(self.receipt, done)
                    self.state = done
            except BaseException:
                for source, target in links:
                    if target.exists() and source.samefile(target):
                        target.unlink()
                raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["approve-chat"])
    parser.add_argument("run")
    parser.add_argument("--picture", required=True, help="the current full picture SHA-256")
    parser.add_argument("--quote", required=True, help="Chase's actual approval words, never a summary or guess")
    args = parser.parse_args()
    try:
        approve_chat(run_dir(args.run), args.picture, args.quote)
        print("Full approval recorded. No render started.")
    except (OSError, KeyError, ValueError) as exc:
        sys.exit(str(exc))


if __name__ == "__main__":
    main()
