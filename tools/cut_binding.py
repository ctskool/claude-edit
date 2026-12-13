"""A cut is a choice about this recording, transcript and timeline. Preserve legacy cuts in place."""
from math import isfinite
from pathlib import Path

from edit_evidence import digest, object_at, read, sha
from edit_files import media_revision


def v3(directory):
    cfg = object_at(Path(directory).parent / "run.json").get("editor", {})
    if not isinstance(cfg, dict):
        raise ValueError("run.json needs a valid editor configuration")
    return cfg.get("version") == 3


def word_id(words, session=None):
    """Bind repeated takes to their source order, without invalidating corrected word times."""
    tokens = [row[0] for row in words]
    # A moved line can be verbatim identical to the take it trades places with.
    # Keep existing straight-through transcript IDs and tie new indices to the
    # actual pieces whenever this session has been rearranged.
    if session and any("first" in f for f in session["files"]):
        return digest([tokens, layout_id(session)])[:24]
    return digest(tokens)[:24]


def validate_drops(words, drops, duration, *, require_id=False, session=None):
    if not isinstance(drops, dict):
        raise ValueError("drops.json must be an object")
    if "transcript" in drops or require_id and (drops.get("words") or drops.get("secs")):
        if drops.get("transcript") != word_id(words, session):
            raise ValueError("drops.json belongs to a different or unconfirmed transcript. Re-read the indexed "
                             "words.txt and reselect the takes. Copy its transcript ID after checking each range.")
    for field in ("words", "secs"):
        rows = drops.get(field, [])
        if not isinstance(rows, list):
            raise ValueError(f"drops.json {field} must be a list of ranges")
        for row in rows:
            if not isinstance(row, list) or len(row) != 2:
                raise ValueError(f"drops.json {field} needs [first, last] pairs")
            a, b = row
            if field == "words":
                if type(a) is not int or type(b) is not int or not 0 <= a <= b < len(words):
                    raise ValueError(f"drops.json word range {row!r} outside 0..{len(words)-1}")
            elif (not all(type(x) in (int, float) and isfinite(x) for x in row)
                  or not 0 <= a < b <= duration + 0.001):
                raise ValueError(f"drops.json seconds {row!r} outside 0..{duration:.3f}")


def stamp(file):
    stat = Path(file).stat()
    return [stat.st_size, stat.st_mtime_ns]


def source_stamps(session, *, legacy=False):
    """Old sessions keep their two-field stamps. New sessions also track file identity and samples."""
    paths = {row["path"] for frame in session.get("files", []) for row in (frame, frame.get("camera") or {})
             if row.get("path")}
    inspect = stamp if legacy else media_revision
    return {file: inspect(file) for file in sorted(paths)}


def layout_id(session):
    """A frame denotes a source frame, independent of camera or lip sync adjustments."""
    rows = [[f["path"], session.get("media_stamps", {}).get(f["path"]),
             f.get("first", 0), f["start_frame"], f["frames"]] for f in session["files"]]
    return digest([session["fps"], session["frames"], rows, session.get("audio_hashes")])


def moved_review(review, old, new, shift):
    """Move the human additions and removals with their source, without transferring consent."""
    if not review or review.get("layout") != layout_id(old):
        return None

    def remap(rows):
        return [[max(a, lo) + delta, min(b, hi) + delta] for lo, hi, delta in shift
                for a, b in rows if a < hi and b > lo]

    notes = []
    for n in review.get("notes", []):
        for lo, hi, delta in shift:
            if lo <= n["f"] < hi:
                notes.append(dict(n, f=n["f"] + delta))
                break
    return {"layout": layout_id(new), "approved": None, "fps": new["fps"],
            "auto": remap(review["auto"]), "keeps": remap(review["keeps"]),
            "general": review.get("general", ""), "notes": sorted(notes, key=lambda n: n["f"])}


def audio_hashes(directory):
    return {name: sha(Path(directory) / name) for name in ("a48.wav", "a16.wav")}


def valid_piece(path, record):
    """A derived segment can be replaced without a detectable timestamp change."""
    p = Path(path)
    return (isinstance(record, dict) and p.is_file() and not p.is_symlink()
            and p.resolve() == p.absolute() and p.stat().st_size > 0
            and record.get("stamp") == stamp(p) and record.get("sha256") == sha(p))


def inputs(directory, *, verify=False):
    """Cheap freshness check, independent of notes and reasons. No scan of the raw 4K footage."""
    d = Path(directory)
    drops = object_at(d / "drops.json")
    session = object_at(d / "session.json")
    words = read(d / "words.json")
    if not session or not words:
        raise ValueError("current session and transcript required")
    stamps = session.get("media_stamps")
    if stamps is not None:
        legacy = isinstance(stamps, dict) and all(isinstance(s, list) and len(s) == 2 for s in stamps.values())
        if stamps != source_stamps(session, legacy=legacy):
            raise ValueError("recording changed on disk. Restore the original or re-check the session and transcript.")
    if verify and "audio_hashes" in session and session["audio_hashes"] != audio_hashes(d):
        raise ValueError("the session audio changed. Restore or rebuild the session before re-cutting.")
    return digest({"session": session, "words": words,
                   "words_out": drops.get("words", []), "seconds_out": drops.get("secs", []),
                   "wav": stamp(d / "a48.wav"),
                   "guide": stamp(d / "a16.wav") if (d / "a16.wav").exists() else None})


def detail_id(cut_words, joins):
    return digest([cut_words, joins])


def machine_cut(directory, edl):
    """A second listen needs the original indexed words, even when its keeps have changed."""
    d = Path(directory)
    auto = object_at(d / "edl.auto.json")
    words = read(d / "cut_words.auto.json")
    joins = read(d / "cuts.auto.json")
    review = object_at(d / "cut_review.json")
    if (not auto.get("keeps") or auto.get("reviewed") or auto.get("fps") != edl.get("fps")
            or auto.get("inputs") != edl["inputs"] or not isinstance(words, list)
            or not isinstance(joins, list) or auto.get("timings") != detail_id(words, joins)
            or review.get("auto") != auto["keeps"] or review.get("inputs") != edl["inputs"]
            or (edl.get("machine") and edl["machine"] != digest(auto))):
        raise ValueError("automatic cut backup missing or changed. Run rawcut.py cut and verify before reviewing.")
    return auto["keeps"], words, joins


def validate_cut(directory, edl, *, verify=False):
    d = Path(directory)
    if not isinstance(edl, dict) or not edl.get("keeps"):
        raise ValueError("no usable cut. Check edl.json and run rawcut.py cut.")
    if v3(d) and not edl.get("inputs"):
        raise ValueError("cut not bound to this transcript. Review the takes and run rawcut.py cut.")
    if edl.get("inputs") and edl.get("reviewed"):
        machine_cut(d, edl)
    if (edl.get("inputs") or "timings" in edl) and edl.get("timings") != detail_id(
            read(d / "cut_words.json"), read(d / "cuts.json")):
        raise ValueError("cut words or joins changed. Check the transcript and regenerate the cut.")
    if "inputs" in edl and edl["inputs"] != inputs(directory, verify=verify):
        raise ValueError("recording, transcript or drops changed. Recheck takes and run rawcut.py cut and verify.")


def approval_matches(edl, review):
    return bool(edl.get("reviewed") and review.get("approved") and review.get("keeps")
                and edl.get("keeps") == review["keeps"] and edl.get("inputs") == review.get("inputs"))


def record_output(file):
    before = media_revision(file)
    value = sha(file)
    if before != media_revision(file):
        raise ValueError("cut output changed while checking its contents")
    return {"stamp": before[:2], "revision": before[2], "sha256": value}


def expected_outputs(session, keeps):
    takes = session.get("files")
    if not takes:
        return None
    selected = [take for take in takes
                if any(take["start_frame"] < b and take["start_frame"] + take["frames"] > a for a, b in keeps)]
    if not selected:
        raise ValueError("no recording overlaps this cut")
    return {"cut.mp4", "cam_cut.mp4"} if all(take.get("camera") for take in selected) else {"cut.mp4"}


def current_render(directory, edl, rendered, *, verify=False):
    """Readiness and status share this check. An interrupted pair cannot masquerade as complete."""
    d = Path(directory)
    try:
        if (not edl or not rendered or not edl.get("keeps") or rendered.get("keeps") != edl["keeps"]
                or rendered.get("inputs") != edl.get("inputs") or not (d / "cut.mp4").stat().st_size):
            return False
        if "inputs" not in edl:
            return not v3(d)
        validate_cut(d, edl, verify=verify)
        files = rendered.get("outputs")
        if not isinstance(files, dict) or set(files) not in ({"cut.mp4"}, {"cut.mp4", "cam_cut.mp4"}):
            return False
        expected = expected_outputs(object_at(d / "session.json"), edl["keeps"])
        if expected and set(files) != expected:
            return False
        if (d / "cam_cut.mp4").exists() != ("cam_cut.mp4" in files):
            return False
        for name, record in files.items():
            path = d / name
            if (not isinstance(record, dict) or len(str(record.get("sha256", ""))) != 64
                    or path.resolve().parent != d.resolve() or not path.stat().st_size):
                return False
            if (verify or record.get("stamp") != stamp(path)
                    or (record.get("revision") and record["revision"] != media_revision(path)[2])):
                if sha(path) != record["sha256"]:
                    return False
        return True
    except (OSError, ValueError, KeyError, TypeError):
        return False


def require_review(home, *, verify=False):
    """A project made from OBS footage needs an actual approved render before final approval."""
    raw = Path(home) / "raw"
    if not any((raw / name).is_file() for name in (
            "session.json", "words.json", "edl.json", "cut_review.json", "rendered.json", "cut.mp4")):
        return check_active_project(Path(home), verify=verify)
    if not v3(raw) and not object_at(raw / "edl.json").get("inputs"):
        return
    edl, review = object_at(raw / "edl.json"), object_at(raw / "cut_review.json")
    rendered = object_at(raw / "rendered.json")
    if (not approval_matches(edl, review) or not edl.get("inputs") or not rendered.get("reviewed")
            or rendered.get("draft") or not current_render(raw, edl, rendered, verify=verify)):
        raise ValueError("the current cut must be approved in the cut player and rendered before picture approval")
    check_active_project(Path(home), verify=verify)


def decision_id(directory):
    """The precise machine cut and saved human edits a chat message can refer to."""
    d = Path(directory)
    edl = object_at(d / "edl.json")
    if not edl.get("keeps"):
        return None
    return digest([edl, object_at(d / "cut_review.json")])


def review_sources(project):
    """Only reproducible inputs available both in the working cut and a frozen build.

    A draft and an approved cut with identical media and timings are interchangeable for
    rendering. Permission to deliver remains separate. Never copy an approval into a kit.
    """
    p = Path(project)
    home = p.parents[1]
    cfg = object_at(home / "run.json").get("editor", {})
    if cfg.get("version") != 3 or cfg.get("format") != "short":
        return None
    raw = home / "raw"
    media = {}
    for name in ("metadata.json", "beats.json", "words.json", "raw/cut_words.json"):
        if (home / name).is_file():
            media[name] = sha(home / name)
    voice = p / "assets/voice.m4a"
    if voice.resolve() != voice.absolute() or not voice.is_file() or not voice.stat().st_size:
        raise ValueError("the current short needs its own prepared voice")
    media["voice_sha256"] = sha(voice)
    rendered = object_at(raw / "rendered.json")
    if rendered:
        media["cut"] = {"keeps": rendered["keeps"], "files": {
            name: row["sha256"] for name, row in rendered.get("outputs", {}).items()}}
    elif any((raw / f).exists() for f in ("session.json", "edl.json", "cut_review.json", "cut.mp4")):
        raise ValueError("the cut render has no complete record. Finish the cut first.")
    return media


def check_prepared(project, marker, *, verify=False, four_k=False):
    """A fresh recording under an old picture must not inherit that picture's approval."""
    p = Path(project).resolve()
    home = p.parents[1]
    now = review_sources(p)
    prior = marker.get("review_sources", marker.get("sources", {}).get("review_sources"))
    if now != prior:
        raise ValueError("the cut, voice or timing changed. Check prep and rebuild this short before review.")
    if now is None or "cut" not in now:
        return
    prep = object_at(home / "assets/prep.json")
    if prep.get("schema") != 2 or not prep.get("input_id"):
        raise ValueError("this short needs verified prep. Run prep_source.py with the required --needed stage.")
    inputs = {Path(key).name: value for key, value in prep.get("inputs", {}).items()}
    expected = dict(now["cut"]["files"])
    if not prep["args"].get("camera"):
        expected.pop("cam_cut.mp4", None)
    expected["cut_words.json"] = now.get("raw/cut_words.json")
    if not expected["cut_words.json"] or any(inputs.get(key) != h for key, h in expected.items()):
        raise ValueError("the approved cut differs from the prepared footage. Re-run prep and check beat timing.")

    def valid(name, *, support=False):
        record = prep.get("support" if support else "outputs", {}).get(name, {})
        if (record.get("input_id") != prep["input_id"] or not record.get("sha256")
                or prep.get("relink", {}).get(name)):
            raise ValueError(f"{name} is not prepared for this cut. Run prep_source.py for the required stage.")
        return record["sha256"]

    if valid("voice.m4a") != now["voice_sha256"]:
        raise ValueError("the project's voice does not belong to this cut")
    if now.get("metadata.json") != valid("metadata.json", support=True):
        raise ValueError("prepared framing or duration changed. Re-check prep.")
    custom = "render_inputs" in marker
    if custom:
        face = marker["render_inputs"].get("assets/face.mp4")
        if not face or not any(valid(name) == face for name in ("face_half_4k.mp4", "face_half.mp4")
                               if name in prep["outputs"]):
            raise ValueError("the custom camera does not belong to the prepared cut")
    else:
        sources = marker.get("shared", {}).get("files", {})
        for name in ("face_half.mp4", "face_full.mp4"):
            rel = "assets/" + name
            if name == "face_full.mp4" and rel not in sources:
                continue
            if sources.get(rel) != valid(name):
                raise ValueError(f"{name} does not match prep. Check framing and rebuild.")
    if four_k and not custom and valid("face_half_4k.mp4") != sha(home / "assets/face_half_4k.mp4"):
        raise ValueError("the 4K camera swap differs from this cut's preparation")
    if verify and not prep["args"].get("no_retime"):
        if valid("face_map.json", support=True) != sha(home / "face_map.json"):
            raise ValueError("the camera timing map changed since preparation")


def check_active_project(home, *, verify=False):
    from edit_evidence import latest
    cfg = object_at(home / "run.json").get("editor", {})
    if cfg.get("version") != 3 or cfg.get("format") != "short":
        return
    pic = latest(home)
    if not pic:
        return
    from project import current_style
    p = home / "v2" / current_style(home, object_at(home / "run.json"), pic)
    marker = object_at(p / ("engine.json" if (p / "engine.json").exists() else "ownership.json"))
    check_prepared(p, marker, verify=verify)
    if "engine" not in marker and "render_inputs" not in marker:
        stitch = object_at(home / "beat/stitched" / pic["stitched"] / "stitch.json")
        if stitch.get("voice_sha256") != marker["review_sources"]["voice_sha256"]:
            raise ValueError("the audio heard in review differs from the prepared voice. Re-stitch and review.")
