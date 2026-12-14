"""Realize a hand-directed sound pass on approved local slices, with no model or network calls.

python -B tools/sound_design.py stage work/<id>/v2/editorial < choices.json
python -B tools/sound_design.py compose work/<id>/v2/editorial [--write] < choices.json
python -B tools/sound_design.py inspect work/<id>/v2/editorial
python -B tools/sound_design.py palette [name ...]

The editor chooses events, textures, dynamics and silences. Timing, trim, level, word clearance,
source rotation and picture binding are mechanical. Empty space stays empty. No keyword substitution.
The Sky/Blueprint adapter uses the same placement and checks on its baked action cues.
"""
import argparse
import contextlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import wave

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sound_mix as sm
import sound_solve as ss

SR = sm.SR
ROOT = Path(__file__).resolve().parents[1]
OPTIONS = {"until", "offset_ms", "trim_db", "stressed_word", "requested_by"}
FIELDS = {"name", "why", "job", "event_id", *OPTIONS}


def number(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{label} must be a finite number")
    return float(value)


def text(value, label):
    if not isinstance(value, str) or not value.strip() or "\n" in value or "\r" in value:
        raise ValueError(f"{label} must be a nonempty line")
    return value.strip()


def read_json(path, default=None):
    if not path.is_file():
        return default
    return json.loads(path.read_text(encoding="utf-8-sig"))


def slice_samples(name, folder, *, with_channels=False):
    """Bind local copies to the actually approved slice, not just its filename."""
    master = Path(sm.SFX) / f"{name}.wav"
    path = folder / master.name
    if not path.is_file() or not master.is_file():
        raise ValueError(f"missing {name}.wav in the palette or project")
    if name in ss.SHORTS_SFX:
        sm.check_precut(master, ss.SHORTS_SFX[name])
    if path.resolve() != master.resolve() and sm.file_hash(path) != sm.file_hash(master):
        raise ValueError(f"{name}.wav differs from the approved palette")
    with wave.open(str(path), "rb") as w:
        if w.getframerate() != SR or w.getsampwidth() != 2 or w.getnchannels() not in (1, 2):
            raise ValueError(f"{name} needs the approved 48 kHz PCM16 slice")
        frames = w.getnframes()
        channels = w.getnchannels()
        pcm = np.frombuffer(w.readframes(frames), "<i2")
    if len(pcm) != frames * channels or frames < SR // 200 or not pcm.any():
        raise ValueError(f"{name} is truncated or silent")
    # Same equal-power mono sum as sm.decode() on our stereo float output.
    channels_pcm = pcm.reshape(-1, channels).astype(float) / 32768
    mono = channels_pcm.sum(axis=1) / math.sqrt(channels)
    return (mono, channels_pcm) if with_channels else mono


def bursts(x):
    """Find distinct attacks in a pre-cut count run. No stretching or new ticks."""
    n = SR // 200
    rms = np.sqrt((x[:len(x) // n * n].reshape(-1, n) ** 2).mean(axis=1))
    on = rms >= rms.max() * 10 ** (-16 / 20)
    return [int(i) * 5 for i in np.flatnonzero(on & ~np.r_[False, on[:-1]])]


def count_crop(x, span_ms):
    """Pick intact consecutive ticks. Align the first within the sync window and the last to the value."""
    hits = bursts(x)
    choices = []
    for i, first in enumerate(hits):
        for j in range(i + 1, len(hits)):
            last = hits[j]
            delay = min(80, max(0, span_ms - (last - first)))
            error = abs(last - first + delay - span_ms)
            if error <= 20:
                # Prefer exact sync, then the longest uninterrupted run with an early first hit.
                choices.append(((error, i - j, delay, -j), i, j, delay))
    if not choices:
        raise ValueError("count run does not fit the animation, choose a closer slice or leave it silent")
    _, i, j, delay = min(choices)
    start = max(0, hits[i] - 5)
    end = min(len(x) / SR * 1000, hits[j + 1] - 5 if j + 1 < len(hits) else 1e9)
    return start, end, hits[i], delay, delay + hits[j] - hits[i]


def overlap_delay(voice, x, t):
    """Compare the same transient at allowed 5ms offsets. Favour an early hit unless it masks more voice."""
    # Use the first 100ms of the attack, with louder parts of the cue contributing more weight.
    energy = x[:SR // 10] ** 2
    if not energy.any():
        return 20
    w = energy / energy.sum()
    scores = []
    for delay in range(0, 81, 5):
        left = round((t + delay / 1000) * SR)
        seg = voice[left:left + len(w)]
        if len(seg) != len(w):
            continue
        rms = np.sqrt((seg ** 2 * w).sum())
        # Tiny differences are not worth a perceived late action.
        scores.append((max(-45.0, float(sm.db(rms))) + abs(delay - 20) * .065, delay))
    return min(scores)[1] if scores else 0


def band_summary(x):
    # Sum short overlapping spectra so head/tail transients keep their weight.
    n = 2048
    padded = np.pad(x, (n // 2, n))
    windows = np.lib.stride_tricks.sliding_window_view(padded, n)[::n // 2]
    power = (np.abs(np.fft.rfft(windows * np.hanning(n))) ** 2).sum(axis=0)
    hz = np.fft.rfftfreq(n, 1 / SR)
    total = max(1e-16, float(power.sum()))
    return {"below_200hz_pct": round(100 * float(power[hz < 200].sum()) / total, 1),
            "centroid_hz": round(float((power * hz).sum()) / total)}


def word_for(words, t):
    for w in words:
        if w["start"] - .08 <= t < w["end"]:
            return str(w.get("text", "")).strip(".,?!;: ") or None
    return None


def cue(row, event, voice, ref, words, folder, palette, *, look=False):
    eid = text(row.get("event_id"), "event_id")
    unknown = row.keys() - FIELDS
    if unknown:
        raise ValueError(f"{eid} unsupported fields {sorted(unknown)}")
    t = number(event["t"], "time")
    if t <= 0 or t >= len(voice) / SR:
        raise ValueError(f"{eid} requires a visible event after frame zero inside the narration")
    name = text(row.get("name"), "name")
    s = palette.get(name)
    if not s or s.get("maybe"):
        raise ValueError(f"{eid} needs a vetted palette name, got {name!r}")
    request = row.get("requested_by")
    if s.get("tier") == "special" or request is not None:
        request = text(request, f"{eid} requested_by naming Chase's request")
    why = text(row.get("why"), "why")
    job = text(row.get("job"), "job")
    if job not in ss.UNDER:
        raise ValueError(f"{eid} job must be main, structure or detail")
    trim = number(row.get("trim_db", 0), "trim_db")
    if trim > 0:
        raise ValueError(f"{eid} trim_db can attenuate only")
    x, channels = slice_samples(name, folder, with_channels=True)
    atk = round(sm.attack(x) * 1000)
    start, end = 0, len(x) * 1000 / SR
    delay = row.get("offset_ms")
    if delay is not None and not 0 <= number(delay, "offset_ms") <= 80:
        raise ValueError(f"{eid} offset_ms must be 0 to 80")
    until = row.get("until")
    span = None if until is None else round((number(until, "until") - t) * 1000)
    if span is not None and span <= 0:
        raise ValueError(f"{eid} until must follow its event")
    ticks = None
    if name in ss.FAMILY["count"]:
        if span is None:
            raise ValueError(f"{eid} count needs until at the final value")
        if delay is not None:
            raise ValueError(f"{eid} count run uses until to calculate its offset")
        start, end, atk, delay, ticks = count_crop(x, span)
    elif name in ss.FAMILY["type"]:
        if span is None:
            raise ValueError(f"{eid} typing needs until at the last visible character")
        start = atk
        delay = delay or 0
        if delay > 40 or end - start + delay < span - 40:
            raise ValueError(f"{eid} typing must cover first to last key within 40ms")
    elif delay is None:
        delay = overlap_delay(voice, x[round(atk * SR / 1000):], t)
    at = round(t + (delay - (atk - start)) / 1000, 3)
    if at < 0:
        raise ValueError(f"{eid} slice needs more preroll than this opening allows")
    if until is not None and ticks is None:
        end = min(end, start + round((until - at) * 1000))
    left, right = round(start / 1000 * SR), round(end / 1000 * SR)
    a = round(atk / 1000 * SR)
    if right - a < SR // 200:
        raise ValueError(f"{eid} trim cuts off the attack")
    attack = at + (a - left) / SR
    # Measure against what actually plays, including the fade if an action ends mid-slice.
    y, stereo = x[left:right].copy(), channels[left:right].copy()
    fade = 0
    if right < len(x) or name in ss.FAMILY["type"]:
        fade = min(.05 if name in ss.FAMILY["type"] else .012, (right - a) / SR / 3)
        samples = round(SR * fade)
        taper = np.linspace(1, 0, samples)
        y[-samples:] *= taper
        stereo[-samples:] *= taper[:, None]
    level = float(sm.db(np.sqrt(np.mean(y[a-left:a-left + SR//4]**2))))
    local, _, _ = ss.voice_level(voice, attack)
    db = ref if local is None or local < ref - ss.GAP_UNDER_REF else local
    word = row.get("stressed_word") or ss.stressed(event)
    if not word:
        nearby = word_for(words, attack)
        word = nearby if nearby and nearby.lower() not in ss.STOP_WORDS else None
    if word:
        word = text(word, "stressed_word")
    under = ss.UNDER[job] + (ss.STRESS_DROP if word else 0) - trim
    # Protect each channel as well as mono playback. Partial cancellation can hide a hot channel.
    peak = float(sm.db(max(np.abs(y).max(), np.abs(stereo).max())))
    gain_db = min(db - under - level, ss.PEAK_CAP_DB - peak)
    gain = math.floor(10 ** (gain_db / 20) * 1e7) / 1e7
    if gain <= 0:
        raise ValueError(f"{eid} trim mutes the cue, omit this event instead")
    result = {"event_id": eid, "t": t, "event": event["what"], "job": job,
              "file": f"{name}.wav" if look else f"assets/sfx/{name}.wav",
              "gain": gain, "at": at, "media_start": left / SR, "dur": (right - left) / SR,
              "stressed_word": word, "placement": f"{job}: {why}",
              "meter": {"attack_ms": round(1000 * (attack - t)), "voice_db": round(db, 1),
                        "voice_reference_used": db == ref, "below_voice_db": round(db - level - gain_db, 1),
                        "peak_dbfs": round(peak + gain_db, 1), **band_summary(y)}}
    if fade:
        result["fade_out"] = round(fade, 6)
    if ticks is not None:
        result["meter"]["last_tick"] = round(t + ticks / 1000, 3)
    if request:
        result["requested_by"] = request
    return result


def direct(rows, events, voice_path, words, folder, *, look=False):
    if not isinstance(rows, list):
        raise ValueError("cues must be a list")
    voice = sm.decode(voice_path)
    ref = sm.voice_reference(voice)
    palette = sm.palette()["sounds"]
    cues = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("each cue must be an object")
        event_id = text(row.get("event_id"), "event_id")
        if event_id not in events:
            raise ValueError(f"unknown event {event_id}")
        cues.append(cue(row, events[event_id], voice, ref, words, folder, palette, look=look))
    return sorted(cues, key=lambda c: c["t"])


def layout_silences(plan, events, cues, brief, prior):
    """Leave proof audible and carry specific speech decisions across unrelated edits."""
    moves = {e["event_id"]: e for e, _ in ss.structure_events(plan, events)}
    selected = {c["event_id"]: c for c in cues}
    requested = brief.get("protect_speech", {})
    if not isinstance(requested, dict) or requested.keys() - moves.keys():
        raise ValueError("protect_speech must map current takeover event IDs to listening reasons")
    if requested.keys() & selected.keys():
        raise ValueError("a takeover cannot have both a cue and protect_speech")
    reasons = {key: text(reason, f"protect_speech {key}") for key, reason in requested.items()}
    if "edits" in brief:
        for note in sm.quiet_events(prior, plan):
            if note["protect"] == "speech" and note["event_id"] not in selected:
                reasons.setdefault(note["event_id"], note["why"])
    spans = ss.proof_spans(plan)
    quiet = []
    for eid, event in moves.items():
        t = event["t"]
        if eid in selected:
            if Path(selected[eid]["file"]).stem not in ss.MOVES:
                raise ValueError(f"{eid} graphic takeover needs an approved move")
            continue
        if any(a <= t < b for a, b in spans):
            protect, why = "proof", "Keep the evidence audible. Review this switch with Chase."
        elif eid in reasons:
            protect, why = "speech", reasons[eid]
        elif not cues:
            continue  # the whole track already has an explicit empty_reason
        elif any(abs(c["t"] - t) < ss.GAP - 1e-9 for c in cues):
            protect, why = "spacing", "Another cue is within the minimum spacing."
        else:
            raise ValueError(f"{eid} graphic takeover needs a layout cue")
        quiet.append({"event_id": eid, "t": t, "protect": protect, "why": why})
    return quiet


def kit_candidate(project, brief, *, selection_folder=None):
    """Exact choices only. An edit list retains every unmentioned cue byte-for-byte as data."""
    project = Path(project).resolve()
    if not isinstance(brief, dict) or brief.keys() - {"edits", "cues", "empty_reason", "base_sha256", "protect_speech"}:
        raise ValueError("expected {cues: [...]} or {edits: [...], base_sha256: ...}")
    if ("cues" in brief) == ("edits" in brief):
        raise ValueError("provide either cues or edits")
    rev = sm.picture_rev(project)
    plan = sm.plan_of(project)
    events = ss.load_events(project, plan)
    by_id = {e["event_id"]: e for e in events}
    planned = [e["event_id"] for beat in plan.get("beats", [])
               for e in [beat.get("anchor"), *(beat.get("sub_anchors") or []), *(beat.get("actions") or [])]
               if isinstance(e, dict) and e.get("event_id")]
    if len(by_id) != len(events) or len(set(planned)) != len(planned):
        raise ValueError("plan has duplicated event IDs")
    if set(by_id) != set(planned):
        raise ValueError("planned event is missing timing or differs from events.json, inspect the current picture")
    prior = read_json(project / "sound.json")
    rows, fixed = brief.get("cues"), []
    if "edits" in brief:
        if not prior or prior.get("picture_rev") != rev:
            raise ValueError("a sound-only revision needs an existing sheet on the current picture")
        rows = brief["edits"]
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            raise ValueError("edits must list cue choices or event_id/drop pairs")
        old = {c["event_id"]: c for c in prior["cues"]}
        if len(old) != len(prior["cues"]):
            raise ValueError("existing sheet has more than one cue on an event")
        for row in rows:
            if "drop" in row and (row["drop"] is not True or set(row) != {"event_id", "drop"}
                                  or row["event_id"] not in old):
                raise ValueError("drop needs just the existing event_id and drop: true")
        keys = {r["event_id"] for r in rows}
        if len(keys) != len(rows):
            raise ValueError("conflicting edits to the same event")
        fixed = [c for k, c in old.items() if k not in keys]
        rows = [r for r in rows if not r.get("drop")]
    words = read_json(project.parents[1] / "words.json", [])
    folder = project / "assets" / "sfx"
    voice = Path(sm.voice_of(project)).resolve()
    if not voice.is_relative_to(project) or not voice.is_file():
        raise ValueError("voice must exist inside the approved project")
    placed = direct(rows, by_id, voice, words, selection_folder or folder)
    cues = sorted(fixed + placed, key=lambda c: c["t"])
    for c in fixed:
        eid, path = c["event_id"], Path(c["file"])
        if eid not in by_id or abs(c["t"] - by_id[eid]["t"]) > .001:
            raise ValueError(f"unchanged cue {eid} moved, review before revising")
        if path.as_posix() != f"assets/sfx/{path.stem}.wav":
            raise ValueError(f"unsupported existing cue path {path}")
        slice_samples(path.stem, folder)
    sheet = {"version": 1, "picture_rev": rev, "cues": cues}
    if not cues:
        sheet["empty_reason"] = text(brief.get("empty_reason"), "empty_reason")
    quiet = layout_silences(plan, events, cues, brief, prior)
    if quiet:
        sheet["silences"] = quiet
    return sheet


def approved_kit(project):
    """Use the common resume checks, including picture bytes, sources and current approval."""
    from cut_binding import require_review
    import edit_evidence as ev
    import project as state
    project = Path(project).resolve()
    home = project.parents[1]
    if (project.parent.name != "v2" or project.parents[2] != ROOT / "work"
            or project.name != "editorial" or home != state.project_home(ROOT, home.name)):
        raise ValueError("write only to this checkout's live work/<id>/v2/editorial")
    pic = ev.latest(home)
    if not pic or pic["source"] != "current" or ev.approval_of(home, pic) != "approved":
        raise ValueError("current picture approval required before sound")
    require_review(home)
    status, issues = state.inspect_picture(home, project, pic, "kit", True)
    if status != "verified":
        raise ValueError("approved picture is no longer current: " + ", ".join(issues[:3]))
    return pic["file_sha256"]


def local_stage_path(path):
    """Never follow a link from a copied kit into another workspace."""
    if path.is_symlink() or path.resolve() != path or (path.is_file() and path.stat().st_nlink != 1):
        raise ValueError(f"refusing linked sound path {path}")


def stage(project, brief):
    """Copy just the requested approved WAVs. A collision never replaces an existing file."""
    from edit_files import exclusive
    project = Path(os.path.abspath(project))
    local_stage_path(project)
    approved_kit(project)
    lock = project.parents[1] / "beat" / "sound.lock"
    folder, source = project / "assets/sfx", Path(sm.SFX)
    path = project / "sound.json"
    for p in (lock, folder, path, source):
        local_stage_path(p)
    with exclusive(lock):
        # Validate the choices against the vetted library first. Retained rows in
        # an edit still have to pass against their actual kit files.
        sheet = kit_candidate(project, brief, selection_folder=source)
        if brief.get("base_sha256") != (sm.file_hash(path) if path.exists() else None):
            raise ValueError("sheet changed or already exists, inspect it and supply its base_sha256")
        checked = [dict(c, file=Path(c["file"]).name) for c in sheet["cues"]]
        with contextlib.redirect_stdout(sys.stderr):
            if sm.check_sheet(source, candidate=dict(sheet, cues=checked), plan=sm.plan_of(project)):
                raise ValueError("candidate did not pass placement checks")
        selected = {r["event_id"] for r in brief.get("cues", brief.get("edits")) if not r.get("drop")}
        names = sorted({c["file"] for c in checked if c["event_id"] in selected})
        pending, existing = {}, []
        for name in names:
            src, dst = source / name, folder / name
            local_stage_path(src)
            local_stage_path(dst)
            data = src.read_bytes()
            if dst.exists():
                if not dst.is_file() or dst.read_bytes() != data:
                    raise ValueError(f"preserving different file {dst}, inspect the existing sound")
                existing.append(name)
            else:
                pending[name] = data
        # Check the entire batch before creating a file. Exclusive creation also
        # protects a new hand edit made between the preflight and the copy.
        if pending:
            folder.mkdir(exist_ok=True)
            for name, data in pending.items():
                dst = folder / name
                local_stage_path(dst)
                with dst.open("xb") as wav:
                    wav.write(data)
        return {"copied": list(pending), "existing": existing}


def commit_sheet(project, brief, sheet, expected_picture):
    """Publish a checked candidate atomically. Never clobber a revision made during the pass."""
    from edit_files import exclusive, write_text
    project = Path(project).resolve()
    path = project / "sound.json"
    with exclusive(project.parents[1] / "beat" / "sound.lock"):
        if sm.picture_rev(project) != sheet["picture_rev"] or approved_kit(project) != expected_picture:
            raise ValueError("picture changed during the sound pass")
        base = sm.file_hash(path) if path.exists() else None
        if brief.get("base_sha256") != base:
            raise ValueError("sheet changed or already exists, inspect it and supply its base_sha256")
        for c in sheet["cues"]:
            if sm.file_hash(project / c["file"]) != sm.file_hash(Path(sm.SFX) / Path(c["file"]).name):
                raise ValueError(f"slice changed before publishing {c['file']}")
        write_text(path, json.dumps(sheet, indent=1, ensure_ascii=False, allow_nan=False) + "\n")


def compose(project, brief, write=False):
    project = Path(project).resolve()
    before = approved_kit(project) if write else None
    sheet = kit_candidate(project, brief)
    with contextlib.redirect_stdout(sys.stderr):
        if sm.check_sheet(project, candidate=sheet) or sm.check_mix(project, candidate=sheet):
            raise ValueError("candidate did not pass placement and mix checks")
    if write:
        commit_sheet(project, brief, sheet, before)
    return sheet


def look_stem(spec, dst, *, voice_path=None):
    """SOUNDS rows for Sky and Blueprint. The player still consumes sound.txt and cues.wav."""
    src = Path(spec.WORDS).resolve()
    plan = read_json(src.with_name("beats.json"), {})
    if not spec.SOUNDS:
        raise ValueError("an action pass needs cues, keep the voice-only review for intentional silence")
    if "cta_start" not in plan:
        raise ValueError("supply cta_start (null only if there is no CTA) in the source beats.json")
    rows, events = [], {}
    for i, value in enumerate(spec.SOUNDS):
        if not isinstance(value, (tuple, list)) or len(value) not in (4, 5):
            raise ValueError("SOUNDS requires (t, name, job, action[, options])")
        t, name, job, why = value[:4]
        options = value[4] if len(value) == 5 else {}
        if not isinstance(options, dict) or options.keys() - OPTIONS:
            raise ValueError("unknown action option")
        eid = f"action-{i + 1}"
        events[eid] = {"event_id": eid, "what": why, "t": t}
        rows.append({"event_id": eid, "name": name, "job": job, "why": why, **options})
    folder = Path(sm.SFX)
    plan = {**plan, "duration": spec.END, "sound_actions": list(events.values())}
    voice = Path(voice_path) if voice_path is not None else Path(dst).parent / "voice.m4a"
    cues = direct(rows, events, voice, read_json(src), folder, look=True)
    if sm.check_sheet(folder, candidate={"version": 1, "cues": cues}, plan=plan):
        raise ValueError("sound pass failed, fix the cited action before opening the player")
    args, fc = sm.cue_graph(cues, folder)
    with tempfile.TemporaryDirectory(dir=Path(dst).parent) as d:
        track = Path(d) / "cues.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", *args, "-filter_complex", fc + ";[m]apad[pad]",
                        "-map", "[pad]", "-t", str(spec.END), "-ar", str(SR), "-c:a", "pcm_s24le", str(track)], check=True)
        if sm.report_mix(cues, spec.END, sm.lufs(voice) - sm.lufs(track)):
            raise ValueError("sound pass outside the house loudness band")
        os.replace(track, dst)
    return [f"{c['t']:6.2f} {Path(c['file']).stem:22s} {c['job']:6s} voice {c['meter']['voice_db']:6.1f} dB  ({c['event']})"
            for c in cues]


def inspect_sheet(project):
    """Mechanical evidence including the measured attack and the nearest spoken word, never a listening verdict."""
    project = Path(project).resolve()
    words = read_json(project.parents[1] / "words.json", [])
    track = sm.decode(sm.voice_of(project))
    sheet = sm.sheet_of(project)
    path = project / "sound.json"
    report = {"base_sha256": sm.file_hash(path) if path.is_file() else None,
              "voice_reference_db": round(sm.voice_reference(track), 1), "cues": []}
    for c in sheet["cues"]:
        rel = Path(c["file"])
        if rel.as_posix() != f"assets/sfx/{rel.stem}.wav":
            raise ValueError(f"unsupported cue path {rel}")
        x, channels = slice_samples(rel.stem, project / "assets" / "sfx", with_channels=True)
        start = round(c.get("media_start", 0) * SR)
        stop = start + round(c["dur"] * SR)
        y, stereo = x[start:stop] * c["gain"], channels[start:stop] * c["gain"]
        samples = round(c.get("fade_out", 0) * SR)
        if samples:
            taper = np.linspace(1, 0, samples)
            y[-samples:] *= taper
            stereo[-samples:] *= taper[:, None]
        hit = c["at"] + sm.attack(y)
        local, _, _ = ss.voice_level(track, hit)
        report["cues"].append({"event_id": c["event_id"], "name": rel.stem, "t": c["t"],
                               "offset_ms": round(1000 * (hit - c["t"])), "word": word_for(words, hit),
                               "below_voice_db": None if local is None else round(local - sm.level(y), 1),
                               "peak_dbfs": round(float(sm.db(max(abs(y).max(), abs(stereo).max()))), 1),
                               "end": round(c["at"] + len(y) / SR, 3), **band_summary(y)})
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("stage", help="copy selected vetted slices from stdin choices after approval").add_argument("project", type=Path)
    composer = sub.add_parser("compose", help="stdin JSON choices, emits measured sheet after preflight")
    composer.add_argument("project", type=Path)
    composer.add_argument("--write", action="store_true", help="atomically publish after approval and checks")
    sub.add_parser("inspect", help="measure current local sheet").add_argument("project", type=Path)
    sub.add_parser("palette", help="measure approved slices").add_argument("names", nargs="*")
    args = ap.parse_args(argv)
    try:
        if args.cmd in {"stage", "compose"}:
            brief = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
            result = stage(args.project, brief) if args.cmd == "stage" else compose(args.project, brief, args.write)
        elif args.cmd == "inspect":
            result = inspect_sheet(args.project)
        else:
            palette = sm.palette()["sounds"]
            result = {}
            # The two optional downloads are licensed for local use only. Explicit
            # requests still fail if missing, as do missing bundled sounds.
            manifest = Path(sm.SFX) / "fetch.json"
            optional = ({n for row in read_json(manifest)["files"] for n in row["sounds"]}
                        if manifest.is_file() else set())
            for name in args.names or sorted(palette):
                if not args.names and name in optional and not (Path(sm.SFX) / f"{name}.wav").is_file():
                    continue
                if name not in palette:
                    raise ValueError(f"unknown sound {name}")
                x = slice_samples(name, Path(sm.SFX))
                result[name] = {"tier": palette[name]["tier"], "s": round(len(x) / SR, 3),
                                "attack_ms": round(sm.attack(x) * 1000), **band_summary(x)}
                if palette[name].get("collection") == "shorts-sfx/01":
                    result[name].update(family=palette[name]["family"], use=palette[name]["use"])
        print(json.dumps(result, indent=1, allow_nan=False))
        return 0
    except (OSError, TypeError, ValueError, KeyError, subprocess.CalledProcessError, wave.Error) as exc:
        print(f"FAIL {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
