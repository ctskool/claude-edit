"""Look for useful picture events and compare vetted slices under the actual words.

Read only. A spot test is an isolated rehearsal, never a replacement for compose,
a complete sheet check, the player or a listening decision. See docs/v3/sound.md.
"""

import argparse
import ast
import json
import math
from pathlib import Path
import re
from secrets import SystemRandom
import subprocess
import sys
import tempfile
import wave

import numpy as np
from scipy.signal import butter, sosfilt

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sound_design as sd
import sound_mix as sm
import sound_solve as ss

SR = sm.SR
FRAME = SR // 30
# Start one decibel below the measured job level for a timed run. Explicit trims win.
# Pin the setting in new instructions. Existing sheets and look specs keep their original gain.
RUN_TRIM_DB = -1
TIMED_RUNS = frozenset(ss.FAMILY["type"] + ss.FAMILY["count"])
TITLE = re.compile(r"(?:^|[-_#. ])(?:head|headline|title|heading|caption|label)\d*(?:$|[-_. ])", re.IGNORECASE)


def event_declarations(project):
    """Read literal tables in module order, without importing a project's code."""
    path = project / "tools_local" / "owners.py"
    if not path.exists():
        return {}, set()
    owners, earlier = {}, set()
    for node in ast.parse(path.read_text(encoding="utf-8-sig")).body:
        if isinstance(node, ast.Assign):
            targets = node.targets
        elif isinstance(node, ast.AnnAssign) and node.value:
            targets = [node.target]
        else:
            continue
        if not any(isinstance(t, ast.Name) and t.id == "EVENT_BINDS" for t in targets):
            continue
        earlier.update(owners)
        owners = ast.literal_eval(node.value)
        if not isinstance(owners, dict):
            raise ValueError("expected a literal dictionary")
    return owners, earlier.difference(owners)


def layout_starts(plan):
    """Planned takeover frame, independent of any later word or title in its beat."""
    return {
        b["anchor"]["event_id"]: sd.number(b["start"], "layout start")
        for b, _ in sm.graphic_switches(plan)
        if b.get("anchor")
    }


def layout_hint(event):
    """For an instantaneous cut, show the intersection of the two legal attack windows."""
    if "layout_s" not in event:
        return ""
    start = event["layout_s"]
    lag = round((event["t"] - start) * 1000)
    if lag == 0:
        return ""
    lo, hi = max(0, -lag), min(80, 80 - lag)
    trial = str(lo) if lo == hi else f"{lo} to {hi}"
    note = f"if immediate, try offset_ms {trial}" if lo <= hi else "no offset fits an immediate cut"
    return f"layout {start:.3f}s, marker {lag:+d}ms, {note}. Verify the visible change."


def check_layout_attack(cue, mono, start):
    """Estimate attack from the cropped source before any tail fade, ignoring stored meter values."""
    left = round((cue.get("media_start") or 0) * SR)
    right = left + round((cue.get("dur") or 30) * SR)
    x = mono[left:right]
    if len(x) < SR // 200 or not x.any():
        return None
    at_ms = round(cue["at"] * 1000)
    return round(at_ms + 1000 * (sm.attack(x) - start))


def map_events(project):
    """Use actual selector bindings. A heading's label may describe a much later action."""
    plan = sm.plan_of(project)
    if project.name in {"sky", "blueprint", "prism"} or "duration" not in plan:
        raise ValueError("map needs a built kit. For Sky, Blueprint or Prism inspect the animation and use t.")
    events = ss.load_events(project, plan)
    source = sd.read_json(project / "events.json", {})
    bindings = [e for e in source.get("events", []) if e.get("kind") in {"anchor", "sub_anchor", "action"}]
    by_id = {e["event_id"]: e for e in bindings}
    planned = [
        (e["event_id"], b["id"], kind)
        for b in plan["beats"]
        for kind, group in (
            ("anchor", [b["anchor"]]),
            ("action", b.get("actions")),
            ("sub_anchor", b.get("sub_anchors")),
        )
        for e in group or []
    ]
    identities = {eid: (beat, kind) for eid, beat, kind in planned}
    if (
        len(planned) != len(identities)
        or len(events) != len(planned)
        or len(by_id) != len(bindings)
        or (bindings and identities.keys() != by_id.keys())
        or any(identities[e["event_id"]] != (e["beat_id"], e["kind"]) for e in events)
        or (source.get("html_sha256") and sm.file_hash(project / "index.html") != source["html_sha256"])
    ):
        raise ValueError("missing, duplicate or stale event data. Check the current kit build")
    try:
        owners, shadowed = event_declarations(project)
    except (ValueError, SyntaxError) as err:
        raise ValueError("check the literal EVENT_BINDS table in tools_local/owners.py") from err
    switches = layout_starts(plan)
    rows = []
    for e in events:
        bound = by_id.get(e["event_id"], {})
        target = str(bound.get("target") or "")
        note = []
        eid = e["event_id"]
        bind = owners.get(eid)
        if eid in shadowed and not target:
            raise ValueError(f"{eid} was overwritten by a later EVENT_BINDS table in tools_local/owners.py")
        if eid in owners:
            if not isinstance(bind, (tuple, list)) or len(bind) < 2:
                raise ValueError(f"check the EVENT_BINDS row for {eid}")
            if bound and (
                (bind[0], bind[1]) != (bound.get("owner"), target)
                or (len(bind) >= 3 and bind[2] != bound.get("expect"))
            ):
                raise ValueError(f"stale binding for {eid}, check the last EVENT_BINDS table and current build")
        # The rendered event table owns the selector. Only compare explicit entries.
        if not target.strip():
            note.append("check binding")
        if bound and abs(sd.number(bound.get("t"), "bound time") - e["t"]) > 0.001:
            raise ValueError(f"stale event {e['event_id']}, check the current build")
        if eid in switches:
            note.append("layout")
            e = {**e, "layout_s": switches[eid]}
        if TITLE.search(target) or e.get("expect") == "present":
            note.append("check actual action")
        if target == "#face" or "punch-in" in e["what"].lower() or "crop for entire beat" in e["what"]:
            note.append("camera")
        if plan.get("cta_start") is not None and e["t"] >= plan["cta_start"]:
            note.append("CTA")
        if any(a <= e["t"] < b for a, b in ss.proof_spans(plan)):
            note.append("proof")
        rows.append({**e, "target": target, "review": note})
    return rows


def read_pcm(path):
    args = [
        "ffmpeg",
        "-v",
        "error",
        "-nostdin",
        "-i",
        str(path),
        "-map",
        "0:a:0",
        "-ac",
        "2",
        "-ar",
        str(SR),
        "-f",
        "f32le",
        "-",
    ]
    data = subprocess.run(args, check=True, capture_output=True).stdout
    return np.frombuffer(data, dtype="<f4").reshape(-1, 2).astype(float)


def motion(x, first, *, end_sample=None):
    """Rolling RMS across the entire audible slice, including tails and stereo differences."""
    energy = np.mean(x**2, axis=1)
    size = min(SR // 4, len(x) - first)
    if size < 1 or not energy.any():
        raise ValueError("empty attack window")
    sums = np.cumsum(np.r_[0.0, energy])
    windows = sums[size:] - sums[:-size]
    peak = int(windows.argmax())
    short = min(len(x), SR // 100)
    envelope = sums[short:] - sums[:-short]
    strongest = int(envelope.argmax())
    last = int(np.flatnonzero(envelope >= envelope.max() * 0.01)[-1]) + short
    rise = 10 * math.log10(max(windows[peak], 1e-18) / max(windows[first], 1e-18))
    result = {
        "strongest_10ms_from_attack_ms": round((strongest - first) * 1000 / SR),
        "strongest_center_ms": round((strongest + short / 2) * 1000 / SR, 3),
        "window_ms": round(size * 1000 / SR, 1),
        "rise_db": round(rise, 1),
        "strongest_window_from_attack_ms": round((peak - first) * 1000 / SR),
        "tail_below_minus20_ms": round((len(x) - last) * 1000 / SR),
    }
    if end_sample is not None:
        # The real movement can stop before the first sound or after the file.
        # Measure both channels after cropping, level and fades. Never retime a take here.
        stop = max(0, min(len(x), end_sample))
        p95 = int(np.searchsorted(sums, 0.95 * sums[-1]))
        result.update(
            energy_after_pct=round(100 * float((sums[-1] - sums[stop]) / sums[-1]), 1),
            energy_95_from_end_ms=round((p95 - end_sample) * 1000 / SR),
        )
    return result


def sample(cue, name):
    """Use the production graph for exact crop, stereo, level and fades."""
    args, graph = sm.cue_graph([{**cue, "file": name + ".wav", "at": 0}], sm.SFX)
    data = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-nostdin",
            *args,
            "-filter_complex",
            graph,
            "-map",
            "[m]",
            "-ar",
            str(SR),
            "-ac",
            "2",
            "-f",
            "f32le",
            "-",
        ],
        check=True,
        capture_output=True,
    ).stdout
    return np.frombuffer(data, dtype="<f4").reshape(-1, 2).astype(float)


def focus_choice(row, event, x, cue, target):
    """Put the center of the strongest 10 ms near the specified visible catch.

    This is an audition proposal. Retain the ordinary cue controls and all timing
    limits. For a truncated take the crest can change, so remeasure after fitting.
    """
    name = row["name"]
    if name in ss.FAMILY["type"] + ss.FAMILY["count"] or "offset_ms" in row:
        raise ValueError("focus_s is for one gesture without a fixed offset, typing or count")
    t = event["t"]
    if target < t or (row.get("until") is not None and target >= row["until"]):
        raise ValueError("focus_s needs a visible point within the gesture")
    first = round((t + cue["meter"]["attack_ms"] / 1000 - cue["at"]) * SR)
    delta = motion(x, max(0, first))["strongest_center_ms"] - first * 1000 / SR
    delay = max(0, min(80, round((target - t) * 1000 - delta)))
    return dict(row, offset_ms=delay)


def tick_times(samples, left_ms, right_ms, play_ms):
    """Keep the burst grid of the approved recording. The crop can remove one or more ticks."""
    return [round(play_ms + t - left_ms) for t in sd.bursts(samples) if left_ms <= t < right_ms]


def starting_level(name, options):
    """Return explicit launch settings for a fresh run. Preserve any hand trim, including zero."""
    result = dict(options)
    if name in TIMED_RUNS:
        result.setdefault("trim_db", RUN_TRIM_DB)
    return result


def draft(brief):
    """Print ordinary authoring data, without touching a project or changing the production mixer."""
    if not isinstance(brief, dict):
        raise ValueError("use a new brief with cues or actions")
    look = "actions" in brief
    key = "actions" if look else "cues"
    allowed = {key} if look else {key, "protect_speech", "empty_reason"}
    if brief.keys() - allowed or not isinstance(brief.get(key), list):
        raise ValueError("draft is for a new brief only, never a sheet, revision or digest")
    rows = []
    for src in brief[key]:
        if look:
            if not isinstance(src, (list, tuple)) or len(src) not in (4, 5):
                raise ValueError("use [time, name, job, why, optional settings]")
            name = sd.text(src[1], "name")
            opts = src[4] if len(src) == 5 else {}
            if not isinstance(opts, dict) or opts.keys() - sd.OPTIONS:
                raise ValueError("unknown action option")
        else:
            if not isinstance(src, dict) or src.keys() - sd.FIELDS:
                raise ValueError("expected a new kit choice")
            name = sd.text(src.get("name"), "name")
            opts = src
        if "trim_db" in opts and sd.number(opts["trim_db"], "trim_db") > 0:
            raise ValueError("trim_db can attenuate only")
        if name in TIMED_RUNS and sd.number(opts.get("until"), "until") <= 0:
            raise ValueError("give the absolute end of this run in until")
        settings = starting_level(name, opts)
        if look:
            rows.append([*src[:4], settings] if settings or len(src) == 5 else list(src))
        else:
            rows.append(settings)
    return {**brief, key: rows}


def runs(kind, start, end, *, timing=False, ticks=None):
    """Preflight run length against the recorded takes. Never change a picture or stretch audio."""
    start, end = sd.number(start, "start"), sd.number(end, "end")
    span_ms = round((end - start) * 1000)
    if start <= 0 or span_ms < 5 or kind not in {"count", "typing"}:
        raise ValueError("give count or typing and two increasing clock times after frame zero")
    if ticks is not None and (kind != "count" or type(ticks) is not int or ticks < 2):
        raise ValueError("use --ticks with a count and at least two visible steps")
    result = []
    for name in ss.FAMILY["count" if kind == "count" else "type"]:
        x, channels = sd.slice_samples(name, Path(sm.SFX), with_channels=True)
        if kind == "count":
            try:
                left, right, attack, offset, last = sd.count_crop(x, span_ms)
            except ValueError:
                continue
            beats = tick_times(x, left, right, offset - (attack - left))
            if ticks is not None and len(beats) != ticks:
                continue
            result.append({"name": name, "first_ms": offset, "last_ms": last, "ticks": len(beats)})
            if timing:
                result[-1]["ticks_ms"] = beats
        else:
            attack = round(sm.attack(x) * 1000)
            take_ms = len(x) * 1000 / SR - attack
            # Mirror the production 40 ms end tolerance and no more than 40 ms of delay.
            first = max(0, math.ceil(span_ms - 40 - take_ms))
            if first <= 40:
                result.append({"name": name, "min_offset_ms": first, "available_ms": round(take_ms)})
                if timing:
                    # The recording can fit on paper but have no audible keys for most of its tail.
                    length = max(1, round((span_ms - first) * SR / 1000))
                    i = round(attack * SR / 1000)
                    crop = channels[i : i + length]
                    tail = motion(crop, 0)["tail_below_minus20_ms"]
                    result[-1]["raw_quiet_end_ms"] = tail + round((length - len(crop)) * 1000 / SR)
    return result


def picture_clock(picture):
    """Allow packet timestamp rounding in older Sky files. Reject drift and missing frames."""
    stream = next((s for s in sm.probe(picture)["streams"] if s["codec_type"] == "video"), None)
    if not stream or stream["r_frame_rate"] != "30/1":
        raise ValueError("use a 30 fps review")
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "packet=pts_time",
        "-of",
        "json",
        str(picture),
    ]
    packets = json.loads(subprocess.run(cmd, check=True, capture_output=True).stdout)["packets"]
    times = sorted(float(p["pts_time"]) for p in packets)
    if (
        not times
        or any(not math.isfinite(t) or abs(t - i / 30) > 1 / 120 for i, t in enumerate(times))
        or abs(float(stream["duration"]) - len(times) / 30) > 1 / 30
    ):
        raise ValueError("check the 30 fps review clock for missing frames or drift")
    return stream, len(times)


def matching_voice(picture, voice, lo, hi):
    """Require positive evidence of the same phrase on the same clock."""
    heard = sm.decode(picture)[lo:hi].astype(float)
    dry = voice[lo:hi].astype(float)
    n = min(len(heard), len(dry))
    a, b = heard[:n], dry[:n]
    corr = float(np.sum(a * b) / max(1e-12, np.linalg.norm(a) * np.linalg.norm(b)))
    if not math.isfinite(corr) or corr < 0.60:
        raise ValueError("could not verify matching narration at this time. Check the cut and the clean voice")
    return corr


def trace(picture, start, end, box, project=None):
    """Measure whole-frame timestamps of local pixel changes. No event selection."""
    start, end = sd.number(start, "start"), sd.number(end, "end")
    if not 0 <= start < end or end - start > 8:
        raise ValueError("select up to eight seconds around one action")
    left, top, right, bottom = [sd.number(x, "box") for x in box]
    if not 0 <= left < right <= 1 or not 0 <= top < bottom <= 1:
        raise ValueError("box is left top right bottom, in fractions of the frame")
    if project is not None:
        project = project.resolve()
        src = Path(sm.voice_of(project)).resolve()
        if not src.is_relative_to(project):
            raise ValueError("use the composition's clean voice")
        transcript = project.parents[1] / "words.json"
        before = {p: sm.file_hash(p) for p in (picture, src, transcript)}
    s, frames = picture_clock(picture)
    if end > frames / 30 + 0.000001:
        raise ValueError("select a span inside a 30 fps picture")
    x0, y0 = int(left * s["width"]), int(top * s["height"])
    width, height = int(right * s["width"]) - x0, int(bottom * s["height"]) - y0
    if min(width, height) < 4:
        raise ValueError("select at least four pixels in each direction")
    a, b = max(0, math.ceil(start * 30 - 0.001) - 1), math.ceil(end * 30 - 0.001)
    if b - a < 2:
        raise ValueError("need at least two frames")
    seek = max(0, a // 30 - 1)
    # Pool change over a small crop, not the face, caption and graphic together.
    vf = (
        f"fps=30:start_time=0,trim=start_frame={a - seek * 30}:end_frame={b - seek * 30},"
        f"crop={width}:{height}:{x0}:{y0}:exact=1,scale=144:144:flags=area"
    )
    raw = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-nostdin",
            "-ss",
            str(seek),
            "-i",
            str(picture),
            "-map",
            "0:v:0",
            "-vf",
            vf,
            "-fps_mode",
            "passthrough",
            "-pix_fmt",
            "rgb24",
            "-f",
            "rawvideo",
            "-",
        ],
        check=True,
        capture_output=True,
    ).stdout
    if len(raw) != (b - a) * 144 * 144 * 3:
        raise ValueError("frame count mismatch, check the review clock")
    pixels = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 144, 144, 3)
    # Discard tiny codec fluctuations. The absolute number is only meaningful within this box.
    delta = np.abs(np.diff(pixels.astype(np.int16), axis=0)).max(axis=-1)
    change = np.maximum(delta - 8, 0).mean(axis=(1, 2))
    rows = [
        {"frame": a + i + 1, "t": round((a + i + 1) / 30, 6), "change": round(float(x), 4)}
        for i, x in enumerate(change)
    ]
    if project is not None:
        voice = sm.decode(src)
        if abs(frames * FRAME - len(voice)) > SR // 10:
            raise ValueError("the picture and clean voice have different lengths")
        # Include adjacent words for correlation even when the action is in a pause.
        matching_voice(picture, voice, max(0, a * FRAME - SR), b * FRAME + SR)
        narrow = small(read_pcm(src))
        words = sd.read_json(transcript)
        half = SR // 100
        for row in rows:
            mid = row["frame"] * FRAME
            band = narrow[mid - half : mid + half]
            row["voice_dbfs"] = (
                round(10 * math.log10(1e-12 + float(np.mean(band**2))), 1) if len(band) == 2 * half else None
            )
            row["word"] = next(
                (str(x.get("text", "")).strip() for x in words if x["start"] <= row["t"] < x["end"]), ""
            )
        if any(sm.file_hash(p) != h for p, h in before.items()):
            raise ValueError("the cut changed during the trace")
    return rows


def small(x):
    """A deliberately narrow mono stress test. No claim about a specific speaker."""
    sos = butter(2, (250, 6500), btype="bandpass", fs=SR, output="sos")
    return sosfilt(sos, x.mean(axis=1))


def speech_bins(x, offset=0):
    """Narrow mono power in 20 ms blocks on the composition grid."""
    width = SR // 50
    y = np.pad(small(x), (offset % width, 0))
    return np.mean(y[: len(y) // width * width].reshape(-1, width) ** 2, axis=1)


def word_levels(words, voice_power, effects, offset=0, *, untimed=None):
    """Prioritize words for replay. A ratio cannot establish intelligibility."""
    width = SR // 50
    bed = np.zeros(len(voice_power))
    pos = offset // width
    # Let the bandpass decay and measure every touched block, including a partial end.
    added = speech_bins(np.pad(effects, ((0, width), (0, 0))), offset)
    n = min(len(added), len(bed) - pos)
    if n <= 0:
        return []
    bed[pos : pos + n] = added[:n]
    voiced = voice_power > 10 ** (ss.VOICED_DB / 10)
    rows = []
    for w in words:
        start, end = (sd.number(w[f], f) for f in ("start", "end"))
        a, b = (max(0, min(len(bed), math.ceil(t * 50 - 0.5))) for t in (start, end))
        if b <= a:
            # A zero-length transcript entry can still be an audible connecting word.
            # Give a replay hint within 200 ms of a cue. Never infer a duration or a ratio.
            if (
                untimed is not None
                and 0 <= start < len(bed) / 50
                and np.any(bed[max(0, a - 10) : a + 10] >= 1e-7)
            ):
                untimed.append({"word": str(w.get("text", "")).strip(), "t": start})
            continue
        if b <= pos or a >= pos + n:
            continue
        active = voiced[a:b]
        level = bed[a:b] * active
        if not active.any() or level.max() < 1e-7:
            continue
        ref = voice_power[a:b][active].sum()
        # A brief strike can disappear in a long word average. Keep the reference the same
        # for both rankings so a near-silent breath cannot win on a tiny denominator.
        peak = float(level.max()) * int(active.sum())
        rows.append(
            {
                "word": str(w.get("text", "")).strip(),
                "t": (a + int(level.argmax()) + 0.5) / 50,
                "voiced_ms": int(active.sum()) * 20,
                "effect_minus_voice_db": round(10 * math.log10(float(level.sum() / ref)), 1),
                "burst_over_mean_voice_db": round(10 * math.log10(peak / ref), 1),
            }
        )
    return sorted(rows, key=lambda r: -r["effect_minus_voice_db"])


def brief_contacts(rows):
    """Up to two words that a whole-word shortlist would have missed."""
    by_burst = sorted(rows, key=lambda r: -r["burst_over_mean_voice_db"])
    return [r for r in by_burst[:6] if r not in rows[:6]][:2]


def review_words(project, sheet=None, *, untimed=None, layouts=None):
    """Check the full pass against the transcript without making a new master."""
    project = project.resolve()
    voice = Path(sm.voice_of(project)).resolve()
    if not voice.is_relative_to(project):
        raise ValueError("use the composition's clean voice")
    transcript = project.parents[1] / "words.json"
    before = {p: sm.file_hash(p) for p in (voice, transcript)}
    words = sd.read_json(transcript)
    if not words:
        raise ValueError("no timed words. Listen through the whole edit")
    if project.name in {"sky", "blueprint", "prism"}:
        if sheet is not None:
            raise ValueError("look audio uses its own current cue stem")
        manifest = project / "engine.json"
        before[manifest] = sm.file_hash(manifest)
        data = sd.read_json(manifest)
        if not isinstance(data, dict) or not isinstance(data.get("audio_inputs"), dict):
            raise ValueError("look needs current voice and cue hashes")
        inputs = data["audio_inputs"]
        fx = (project / "assets/cues.wav").resolve()
        for p in (voice, fx):
            rel = p.relative_to(project).as_posix()
            if sm.file_hash(p) != inputs.get(rel):
                raise ValueError("stale look audio, check the current review")
            before[p] = inputs[rel]
        effects = read_pcm(fx)
    else:
        path = sheet if sheet is not None else project / "sound.json"
        before[path] = sm.file_hash(path)
        candidate = sd.read_json(path)
        if not isinstance(candidate, dict) or sm.check_sheet(project, candidate=candidate):
            raise ValueError("check the current kit sheet")
        if not candidate["cues"]:
            return []
        starts = layout_starts(sm.plan_of(project)) if layouts is not None else {}
        for cue in candidate["cues"]:
            rel = Path(cue["file"])
            if rel.as_posix() != f"assets/sfx/{rel.stem}.wav":
                raise ValueError("use local kit slices")
            src = project / rel
            before[src] = sm.file_hash(src)
            pcm = sd.slice_samples(rel.stem, src.parent)
            eid = cue["event_id"]
            if eid in starts and rel.stem in ss.MOVES:
                start = starts[eid]
                layouts.append(
                    dict(event_id=eid, layout_s=start, attack_ms=check_layout_attack(cue, pcm, start))
                )
        args, graph = sm.cue_graph(candidate["cues"], project)
        raw = subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-nostdin",
                *args,
                "-filter_complex",
                graph,
                "-map",
                "[m]",
                "-ar",
                str(SR),
                "-ac",
                "2",
                "-f",
                "f32le",
                "-",
            ],
            capture_output=True,
            check=True,
        ).stdout
        effects = np.frombuffer(raw, dtype="<f4").reshape(-1, 2)
    speech = read_pcm(voice)
    if project.name in {"sky", "blueprint", "prism"} and abs(len(speech) - len(effects)) > SR // 10:
        raise ValueError("cue stem and voice run on different clocks")
    rows = word_levels(words, speech_bins(speech), effects, untimed=untimed)
    if any(sm.file_hash(p) != h for p, h in before.items()):
        raise ValueError("the edit changed during the check")
    return rows


def balance(x, v):
    """Local pads of energy over the same 40ms, without mistaking a pause for speech."""
    n = min(len(x), len(v))
    x, v = x[:n], v[:n]
    if n == 0:
        raise ValueError("no matching voice")

    def power(y):
        return np.mean(y * y, axis=1) if y.ndim == 2 else y * y

    def db(p):
        return 10 * np.log10(1e-15 + p)

    def roll(y):
        m = min(n, SR // 25)
        cs = np.cumsum(np.r_[0.0, power(y)])
        return db((cs[m:] - cs[:-m])[:: SR // 200] / m)

    width = small(x)
    voice, cue = roll(v), roll(x)
    overlap = (voice > ss.VOICED_DB) & (cue >= cue.max() - 20.0)
    near = np.where(overlap, cue - voice, -np.inf)
    result = {"narrow_change_db": round(float(db(np.mean(width**2)) - db(np.mean(power(x)))), 1)}
    if overlap.any():
        i = int(near.argmax())
        result.update(closest_voiced_ms=i * 5, relative_db=round(float(near[i]), 1))
    return result


def write_reel(path, pieces, channels, gain):
    with wave.open(str(path), "wb") as f:
        f.setparams((channels, 2, SR, 0, "NONE", ""))
        for piece in pieces:
            f.writeframes(np.rint(piece * gain * 32767).astype("<i2").tobytes())


def quiet_edge(v, guess, direction, words):
    """Extend to a pause, using both the words and the actual recording."""
    limit = len(v) // FRAME
    first = max(0, min(limit, guess))
    cand = range(first, min(limit, first + 52) + 1) if direction > 0 else range(first, max(-1, first - 53), -1)

    def cost(i):
        if i in (0, limit):
            return -78.0 + abs(first - i) * 0.32
        t = i / 30
        # ASR words can touch or overlap. Reward real gaps and actual punctuation.
        cut = any(w["start"] + 0.025 < t < w["end"] - 0.025 for w in words)
        pause = any(
            w["end"] - 0.025 <= t < w["end"] + 0.25
            and str(w.get("text", "")).rstrip().endswith((".", ",", "?", "!"))
            for w in words
        )
        x = v[i * FRAME - 720 : i * FRAME + 720]
        loudness = max(-60.0, float(sm.db(np.sqrt(np.mean(x * x)))))
        return loudness + abs(first - i) * 0.32 + 22 * cut - 14 * pause

    return min(cand, key=cost) * FRAME


def video_reel(picture, out, lo, hi, count, voice, gap):
    """Repeat the actual shot for the dry voice and each isolated choice at the same clock."""
    from finish import check_timing

    stream, source_frames = picture_clock(picture)
    if abs(float(stream["duration"]) - len(voice) / SR) > 0.1 or hi > source_frames * FRAME:
        raise ValueError("use this cut's 30 fps review with matching voice")
    corr = matching_voice(picture, voice, lo, hi)
    frames = (hi - lo) // FRAME
    gap_frames = gap // FRAME
    total = frames * count + gap_frames * (count - 1)
    dst = out / "compare.mp4"
    # Seek slightly early then discard by timestamp, keeping the original frame grid.
    seek = max(0, lo // SR - 1)
    vf = (
        f"fps=30:start_time=0,trim=start_frame={lo // FRAME - 30 * seek}:end_frame={hi // FRAME - 30 * seek},"
        f"setpts=PTS-STARTPTS,scale=432:-2,tpad=stop={gap_frames}:stop_mode=clone,"
        f"loop=loop={count - 1}:size={frames + gap_frames}:start=0,trim=end_frame={total},setpts=N/(30*TB)"
    )
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-nostdin",
            "-n",
            "-ss",
            str(seek),
            "-i",
            str(picture),
            "-i",
            str(out / "listen.wav"),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-vf",
            vf,
            "-pix_fmt",
            "yuv420p",
            "-c:v",
            "libx264",
            "-crf",
            "18",
            "-preset",
            "veryfast",
            "-c:a",
            "aac",
            "-b:a",
            "224k",
            "-movie_timescale",
            "48000",
            "-movflags",
            "+faststart",
            str(dst),
        ],
        check=True,
    )
    encoded = sm.probe(dst)["streams"]
    if int(encoded[0]["nb_frames"]) != total or check_timing(dst)["end_samples"] != total * FRAME:
        raise ValueError("rehearsal picture and audio clocks disagree")
    return {"voice_correlation": round(corr, 3), "frames": total, "file": dst.name}


def match_gains(plans, realize):
    """Change only the onset or only the tail. Reproduce the quieter gain through normal trim_db."""
    same = {
        (row["name"], row["job"], row.get("trim_db", 0), row.get("stressed_word"), row.get("requested_by"))
        for row, _, _ in plans
    }
    if len(same) != 1 or len(plans) < 2:
        raise ValueError("fixed gain needs at least two takes of one recording with the same role and options")
    starts = {c["at"] for _, c, _ in plans}
    lengths = {(c["dur"], c.get("fade_out")) for _, c, _ in plans}
    changed_fields = int(len(starts) > 1) + int(len(lengths) > 1)
    if changed_fields != 1 or len({c["media_start"] for _, c, _ in plans}) != 1:
        raise ValueError("for fixed gain, change just the offset or just the tail of one identical slice")
    gains = [c["gain"] for _, c, _ in plans]
    goal = min(gains)
    for i, (row, cue, target) in enumerate(plans):
        if cue["gain"] == goal:
            continue
        # sd.cue quantizes gain and may cap peaks. Resolve attenuation through that same code.
        hi = row.get("trim_db", 0)
        lo = hi - 200
        attempt = hi + 20 * math.log10((goal + 5e-8) / (cue["gain"] + 5e-8))
        for _ in range(52):
            revised = dict(row, trim_db=attempt)
            try:
                result = realize(revised)
            except ValueError as exc:
                if not str(exc).endswith("trim mutes the cue, omit this event instead"):
                    raise
                lo = attempt
            else:
                if result["gain"] == goal:
                    keys = ("at", "media_start", "dur", "fade_out", "file", "stressed_word")
                    if any(result.get(k) != cue.get(k) for k in keys):
                        raise ValueError("cue changed while matching levels")
                    plans[i] = revised, result, target
                    break
                if result["gain"] > goal:
                    hi = attempt
                else:
                    lo = attempt
            attempt = (lo + hi) / 2
        else:
            raise ValueError("cannot reproduce a shared gain. Check the chosen slice and trim.")
    return {
        "variable": "timing" if len(starts) > 1 else "tail",
        "natural_gains": gains,
        "gain": goal,
        "spread_db": round(20 * math.log10(max(gains) / goal), 3),
    }


def write_guides(out, clips, parts, lo, trim):
    """Hear the actual edited effect alone, then the unchanged mix. One safe solo gain for all takes."""
    dry = clips[0]
    solos = []
    for mix, (x, info) in zip(clips[1:], parts, strict=True):
        i = round(info["cue"]["at"] * SR) - lo
        solos.append(mix[i : i + len(x)] - dry[i : i + len(x)])
    peak = max(float(abs(s).max()) for s in solos) * trim
    if peak <= 0:
        raise ValueError("silent slice in the guide")
    scale = min(10 ** (6 / 20), 0.94 / peak)
    lead = np.zeros((round(0.2 * SR), 2))
    gap = np.zeros((round(0.4 * SR), 2))
    rows = []
    for k, (solo, mix) in enumerate(zip(solos, clips[1:], strict=True), 1):
        name = f"guide-{k:02d}.wav"
        write_reel(out / name, (lead, solo * scale, gap, mix), 2, trim)
        rows.append(dict(file=name, take=k, mix_sample=len(lead) + len(solo) + len(gap)))
    return dict(solo_gain_db=round(20 * math.log10(scale), 3), files=rows)


def audition(project, spec, destination, picture=None, *, blind=False, fixed_gain=False, guide=False):
    if blind and guide:
        raise ValueError("a guide reveals the blind choices. Use a separate rehearsal.")
    project, destination = project.resolve(), destination.resolve()
    if len(project.parents) < 2 or destination.exists() or destination.is_relative_to(project.parents[1]):
        raise ValueError("use a new folder outside the edit")
    if not isinstance(spec, dict) or spec.keys() - {
        "event_id",
        "t",
        "job",
        "why",
        "options",
        "choices",
        "motion_end_s",
    }:
        raise ValueError("expected event_id or t, job, why, choices and optional options or motion_end_s")
    kit = project.name not in {"sky", "blueprint", "prism"}
    voice_path = Path(sm.voice_of(project)).resolve()
    if not voice_path.is_relative_to(project):
        raise ValueError("voice must be local to the composition")
    voice_hash = sm.file_hash(voice_path)
    inputs = [
        path
        for path in (
            project / "index.html",
            project / "plan.json",
            project / "events.json",
            project / "tools_local/owners.py",
            project.parents[1] / "beats.json",
            project.parents[1] / "words.json",
            Path(sm.SFX) / "sfx.json",
            picture,
        )
        if path
    ]

    def digest(path):
        return sm.file_hash(path) if path.is_file() else None

    bindings = {p: digest(p) for p in inputs}
    voice, stereo = sm.decode(voice_path), read_pcm(voice_path)
    speech_power = speech_bins(stereo)
    ref = sm.voice_reference(voice)
    words = sd.read_json(project.parents[1] / "words.json", [])
    if kit:
        if "t" in spec:
            raise ValueError("kit takes an exact event_id, never a free time")
        matches = [e for e in map_events(project) if e["event_id"] == spec.get("event_id")]
        if len(matches) != 1:
            raise ValueError("select one known event_id on the built kit")
        event = matches[0]
        if "check binding" in event["review"]:
            raise ValueError("check this event's binding on the built kit")
        if "camera" in event["review"]:
            raise ValueError("camera changes stay silent")
        plan = sm.plan_of(project)
    else:
        if "event_id" in spec:
            raise ValueError("expected a built kit or the Sky/Blueprint/Prism folder and a verified t")
        event = {"event_id": "study", "what": spec["why"], "t": sd.number(spec["t"], "t"), "review": []}
        plan = sd.read_json(project.parents[1] / "beats.json")
    if not isinstance(plan, dict) or "cta_start" not in plan:
        raise ValueError("check the CTA in the source timeline")
    end = min(len(stereo) / SR, sd.number(plan.get("duration", len(stereo) / SR), "duration"))
    cta = plan["cta_start"]
    if cta is not None:
        if not 0 <= sd.number(cta, "CTA") <= end + 0.1:
            raise ValueError("check the CTA against the current duration")
        end = min(end, cta)
    choices = spec.get("choices")
    options = spec.get("options", {})
    if not isinstance(options, dict) or options.keys() - sd.OPTIONS:
        raise ValueError("invalid shared cue options")
    if not isinstance(choices, list) or not 1 <= len(choices) <= 12:
        raise ValueError("give 1 to 12 choices per reel")
    palette = sm.palette()["sounds"]
    parts = []
    t = event["t"]
    stop = None
    if "motion_end_s" in spec:
        stop = sd.number(spec["motion_end_s"], "motion_end_s")
        if not t < stop <= end:
            raise ValueError("motion_end_s must follow the action and lie within the working timeline")

    def realize(row):
        return sd.cue(row, event, voice, ref, words, Path(sm.SFX), palette, look=not kit)

    plans = []
    for choice in choices:
        item = {"name": choice} if isinstance(choice, str) else choice
        if not isinstance(item, dict) or item.keys() - ({"name", "focus_s", "job", "why"} | sd.OPTIONS):
            raise ValueError("choice needs a name and optional job, reason or cue controls")
        row = {"event_id": event["event_id"], "job": spec["job"], "why": spec["why"], **options, **item}
        target = sd.number(row.pop("focus_s"), "focus_s") if "focus_s" in row else None
        name = sd.text(row.get("name"), "name")
        row["name"] = name
        row = starting_level(name, row)
        if name not in palette or palette[name].get("maybe") or name in {"whoosh-a", "whoosh-c"}:
            raise ValueError("choose a current vetted sound, excluding the retired rumble moves")
        path = Path(sm.SFX) / (name + ".wav")
        bindings.setdefault(path, digest(path))
        if "layout" in event["review"] and name not in ss.MOVES:
            raise ValueError("layout needs an approved move")
        cue = realize(row)
        if target is not None:
            if target >= end or any(start <= target < stop for start, stop in ss.proof_spans(plan)):
                raise ValueError("focus_s conflicts with CTA, proof or end")
            row = focus_choice(row, event, sample(cue, name), cue, target)
            cue = realize(row)
        plans.append((row, cue, target))
    control = match_gains(plans, realize) if fixed_gain else None
    for row, cue, target in plans:
        name = row["name"]
        a, b = cue["at"], cue["at"] + cue["dur"]
        if (
            t >= end
            or b > end + 1e-9
            or any(min(t, a) < stop and max(t, b) > start for start, stop in ss.proof_spans(plan))
        ):
            raise ValueError("event or tail conflicts with CTA, proof or end")
        if any(
            beat.get("layout") == "full-face" and min(t, a) < beat["end"] and b > beat["start"]
            for beat in plan.get("beats", [])
        ):
            raise ValueError("sound reaches a full-face shot")
        x = sample(cue, name)
        first = round((t + cue["meter"]["attack_ms"] / 1000 - a) * SR)
        end_sample = None if stop is None else round(stop * SR) - round(a * SR)
        shape = motion(x, max(first, 0), end_sample=end_sample)
        if stop is not None:
            shape["motion_end_s"] = stop
        if name in ss.FAMILY["count"]:
            left = round(cue["media_start"] * 1000)
            shape["ticks_ms"] = tick_times(
                sd.slice_samples(name, Path(sm.SFX)), left, left + cue["dur"] * 1000, (a - t) * 1000
            )
        frame = round(a * SR)
        shape.update(balance(x, stereo[frame : frame + len(x)]))
        shape["untimed"] = []
        shape["words"] = word_levels(words, speech_power, x, frame, untimed=shape["untimed"])
        if "closest_voiced_ms" in shape:
            shape["closest_near_word"] = sd.word_for(words, a + shape["closest_voiced_ms"] / 1000)
        center = a + shape["strongest_center_ms"] / 1000
        shape.update(
            strongest_near_word=sd.word_for(words, center),
            strongest_s=round(center - min(len(x) / SR, 0.010) / 2, 3),
            center_s=round(center, 4),
        )
        if target is not None:
            shape.update(focus_s=target, miss_ms=round((center - target) * 1000))
        if "layout_s" in event and name in ss.MOVES:
            shape["from_layout_ms"] = round(1000 * (t - event["layout_s"]) + cue["meter"]["attack_ms"])
        info = {"choice": row, "cue": cue, "shape": shape}
        if not kit:
            controls = {k: v for k, v in row.items() if k in sd.OPTIONS}
            info["action"] = [t, name, row["job"], row["why"], controls]
        parts.append((x, info))
    lo = quiet_edge(voice, math.floor((min([t] + [c["cue"]["at"] for _, c in parts]) - 0.75) * 30), -1, words)
    last = max(round(c["cue"]["at"] * SR) + len(x) for x, c in parts)
    if stop is not None:
        last = max(last, round(stop * SR))
    hi = quiet_edge(voice, math.ceil((last + SR * 0.75) / FRAME), 1, words)
    if hi < last:
        hi = math.ceil(last / FRAME) * FRAME
    if hi > len(stereo):
        stereo = np.pad(stereo, ((0, hi - len(stereo)), (0, 0)))
    dry = stereo[lo:hi].copy()
    clips = [dry]
    for x, info in parts:
        take = dry.copy()
        i = round(info["cue"]["at"] * SR) - lo
        take[i : i + len(x)] += x
        clips.append(take)
    gap = np.zeros((8 * FRAME, 2))
    for c in clips:
        c[:240] *= np.linspace(0.0, 1.0, 240)[:, None]
        c[-240:] *= np.linspace(1.0, 0.0, 240)[:, None]
    order = list(range(len(clips)))
    if blind:
        # Repeat one identical take. Disagreement on it is a reason to withhold a preference.
        rng = SystemRandom()
        order.append(rng.choice(order))
        rng.shuffle(order)
    pieces = [x for i in order for x in (clips[i], gap)][:-1]
    limited = [small(c) for c in pieces]
    trim = min(1.0, 0.94 / max(float(abs(c).max()) for c in clips + limited))
    step = (len(dry) + len(gap)) / SR
    report = {
        "purpose": "Private spot test. Voice first. Listen to the complete mix in the player.",
        "event": event,
        "voice_sha256": voice_hash,
        "source_start": lo / SR,
        "source_end": hi / SR,
        "shared_gain": trim,
        "takes": [dict(info, reel_s=round(order.index(i) * step, 4)) for i, (_, info) in enumerate(parts, 1)],
    }
    if control:
        report["fixed_gain"] = control
    if blind:
        report["purpose"] = (
            "Private blind test with one repeat. A take of 0 is voice only. Other numbers start at 1."
        )
        report["blind"] = [
            {"take": k, "reel_s": round(i * step, 4), "file": f"{i + 1:02d}.wav"} for i, k in enumerate(order)
        ]
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        out = Path(tmp) / "spot"
        out.mkdir()
        write_reel(out / "listen.wav", pieces, 2, trim)
        write_reel(out / "narrow.wav", limited, 1, trim)
        if guide:
            report["guide"] = write_guides(out, clips, parts, lo, trim)
        for trial in report.get("blind", []):
            write_reel(out / trial["file"], [clips[trial["take"]]], 2, trim)
        if picture:
            report["video"] = video_reel(picture, out, lo, hi, len(order), voice, len(gap))
            report["video"]["sha256"] = bindings[picture]
        if sm.file_hash(voice_path) != voice_hash or any(digest(p) != h for p, h in bindings.items()):
            raise ValueError("source changed during comparison")
        (out / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf8")
        out.rename(destination)
    return report


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("draft", help="pin the selected level in a new kit or look brief from stdin")
    sub.add_parser("peak", help="locate the highest peak for replay in an encoded Short").add_argument(
        "master", type=Path
    )
    sub.add_parser("map").add_argument("project", type=Path)
    review = sub.add_parser("words", help="find words to replay in a checked sheet or current look stem")
    review.add_argument("project", type=Path)
    review.add_argument("--sheet", type=Path, help="a private kit alternative on this same picture")
    tr = sub.add_parser("trace", help="see local changes in a 30 fps shot")
    tr.add_argument("picture", type=Path)
    tr.add_argument("start", type=float)
    tr.add_argument("end", type=float)
    tr.add_argument("--box", type=float, nargs=4, required=True, metavar=("LEFT", "TOP", "RIGHT", "BOTTOM"))
    tr.add_argument(
        "--voice", type=Path, metavar="PROJECT", help="also show verified clean voice levels at each frame"
    )
    fit = sub.add_parser("runs", help="find count or typing slices that can fit the actual length")
    fit.add_argument("kind", choices=["count", "typing"])
    fit.add_argument("start", type=float)
    fit.add_argument("end", type=float)
    fit.add_argument("--ticks", type=int, help="require this many count steps after cropping")
    listen = sub.add_parser("listen")
    listen.add_argument("project", type=Path)
    listen.add_argument("destination", type=Path)
    listen.add_argument("--picture", type=Path, help="repeat the same 30 fps review shot with each take")
    listen.add_argument(
        "--fixed-gain",
        action="store_true",
        help="hold one recording at its quietest proposed gain. Vary timing or tail alone.",
    )
    order = listen.add_mutually_exclusive_group()
    order.add_argument(
        "--blind", action="store_true", help="shuffle the choices and clean voice with one hidden repeat"
    )
    order.add_argument(
        "--guide",
        action="store_true",
        help="also play each edited effect alone before its actual mix in a separate WAV",
    )
    args = ap.parse_args()
    try:
        if args.command == "peak":
            import sound_audition as au

            seconds = au.peak_time(args.master)
            lu, peak = au.loudness(args.master)
            print(f"Replay near {seconds:.3f} s from audio start. Meter {peak:.1f} dBTP, {lu:.1f} LUFS.")
            print("Compare speech and cues at that point. Recheck the encoded mix with check-media.")
        elif args.command == "draft":
            brief = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
            print(json.dumps(draft(brief), indent=2, allow_nan=False))
        elif args.command == "trace":
            rows = trace(args.picture, args.start, args.end, args.box, args.voice)
            scale = max(0.001, max(r["change"] for r in rows))
            if args.voice:
                print("Frame        Time   Change     Voice    Timed word       Relative change in the box")
            for r in rows:
                bar = "#" * round(36 * r["change"] / scale)
                extra = ""
                if args.voice:
                    db = r["voice_dbfs"]
                    value = "-" if db is None else ("<-60" if db < -60 else f"{db:.1f}")
                    extra = f"{value:>6}     {r['word'][:16]:16} "
                print(f"{r['frame']:5d}  {r['t']:9.4f}s  {r['change']:7.3f}  {extra}{bar}")
            if args.voice:
                print(
                    "Voice is dBFS in narrow mono for 20 ms centered on the frame time. Listen for quiet syllables."
                )
            print("Inspect the action. A cut, drift or occlusion also changes pixels.")
        elif args.command == "runs":
            rows = runs(args.kind, args.start, args.end, timing=True, ticks=args.ticks)
            if rows:
                job = "detail" if args.kind == "typing" else "main"
                print(f"First listen for a new {args.kind} run: {job}, trim_db {RUN_TRIM_DB}, until {args.end}.")
            for row in rows:
                if args.kind == "typing":
                    print(
                        f"{row['name']:24}  available {row['available_ms']}ms  "
                        f"minimum offset {row['min_offset_ms']}ms  "
                        f"quiet end ~{row['raw_quiet_end_ms']}ms at that offset before fade"
                    )
                else:
                    print(
                        f"{row['name']:24}  {row['ticks']} ticks  first +{row['first_ms']}ms  "
                        f"last {args.start + row['last_ms'] / 1000:.3f}s"
                    )
                    print("  Ticks (ms from first visible change)", *row["ticks_ms"])
            print(
                "Use until and check audible ends under speech."
                if rows
                else "No take fits. Keep the gesture silent and note the gap."
            )
        elif args.command == "words":
            untimed, layouts = [], []
            rows = review_words(args.project, args.sheet, untimed=untimed, layouts=layouts)
            for entry in layouts:
                ms = entry["attack_ms"]
                if ms is None or not 0 <= ms <= 80:
                    timing = "unclear" if ms is None else f"{ms:+d}ms"
                    print(
                        f"{entry['event_id']} move {timing} from planned layout at {entry['layout_s']:.3f}s."
                        " Check the visible change and the marker."
                    )
            if rows:
                print("Replay the words with the strongest effect levels relative to speech in narrow mono.")
                for r in rows[:6]:
                    print(
                        f"{r['t']:7.2f}s  {r['effect_minus_voice_db']:+5.1f} dB  "
                        f"{r['voiced_ms']:4d} ms voiced  {r['word']}"
                    )
                if extras := brief_contacts(rows):
                    print("Also replay these contacts. A short burst can hide in a long word average.")
                    for r in extras:
                        print(f"{r['t']:7.2f}s  {r['word']}")
                print("Short words and transcript drift can mislead. Listen before changing anything.")
            else:
                print("No measured word overlap. Listen through the cut to check.")
            if untimed:
                print("No usable time span for these words near effects. Replay them without a level estimate.")
                for item in untimed:
                    print(f"{item['t']:7.3f}s  {item['word']}")
        elif args.command == "map":
            rows = map_events(args.project)
            for e in rows:
                print(
                    f"{e['t']:7.3f}  {e['event_id']:12}  {e['expect'] or '?':8} {e['target']:21} "
                    f"{e['what']}  {', '.join(e['review'])}"
                )
                if hint := layout_hint(e):
                    print(f"          {hint}")
            if rows and all(e["review"] for e in rows):
                print("Check the opening and payoff in motion. No clearly bound non-layout action found.")
        else:
            report = audition(
                args.project,
                json.loads(sys.stdin.buffer.read().decode("utf-8-sig")),
                args.destination,
                args.picture,
                blind=args.blind,
                fixed_gain=args.fixed_gain,
                guide=args.guide,
            )
            if args.blind:
                print(
                    "Clean voice and choices shuffled together with one hidden repeat.",
                    args.destination / "listen.wav",
                )
                print(
                    "Starts", "  ".join(f"{i} at {r['reel_s']:.2f}s" for i, r in enumerate(report["blind"], 1))
                )
                print("Also saved numbered WAVs in that order at the same level. Ties are fine.")
                print("After listening, see blind in report.json for the order.")
                return 0
            if control := report.get("fixed_gain"):
                print("Voice first. Then each choice at the same gain.", args.destination / "listen.wav")
                print(
                    f"Comparing {control['variable']}. Removed {control['spread_db']:.3f} dB of gain spread using trim only."
                )
            else:
                print("Voice first. Then each choice at its intended gain.", args.destination / "listen.wav")
                variants = {}
                for take in report["takes"]:
                    row = take["choice"]
                    key = row["name"], row["job"], row.get("trim_db", 0)
                    variants.setdefault(key, set()).add(take["cue"]["gain"])
                for (name, _, _), gains in variants.items():
                    if len(gains) > 1:
                        print(f"{name} plays at different gains. Use --fixed-gain to isolate timing or tail.")
            if guide := report.get("guide"):
                print(
                    f"guide-*.wav plays each effect alone at {guide['solo_gain_db']:+.2f} dB, then in context at mix level."
                )
            for r in report["takes"]:
                c, m = r["cue"], r["shape"]
                if r["choice"]["name"] in TIMED_RUNS:
                    print("  Run choice", json.dumps(r.get("action", r["choice"]), allow_nan=False))
                miss = f"  focus error {m['miss_ms']:+d}ms" if "miss_ms" in m else ""
                if "from_layout_ms" in m:
                    miss += f"  planned layout {m['from_layout_ms']:+d}ms"
                word = m["words"][0] if m["words"] else None
                replay = f"  replay {word['word']} ({word['effect_minus_voice_db']:+.1f}dB)" if word else ""
                tail = (
                    f"  quiet tail {m['tail_below_minus20_ms']}ms"
                    if r["choice"]["name"] in ss.FAMILY["type"]
                    else ""
                )
                print(
                    f"{r['reel_s']:6.2f}s  {r['choice']['name']:24}  "
                    f"attack {c['meter']['attack_ms']}ms  strongest center {m['center_s']}s near "
                    f"{m['strongest_near_word'] or '-'}  rise {m['rise_db']:+.1f}dB  "
                    f"narrow {m['narrow_change_db']:+.1f}dB  closest {m.get('closest_near_word') or '-'}{miss}{tail}{replay}"
                )
                for item in m["untimed"]:
                    print(f"  Also replay {item['word']} near {item['t']:.3f}s. No usable word duration.")
                if "energy_after_pct" in m:
                    print(
                        f"  {m['energy_after_pct']}% of the effect energy follows the movement."
                        f" 95% reached {m['energy_95_from_end_ms']:+d}ms from its end. Listen for a natural tail."
                    )
        return 0
    except (ValueError, KeyError, TypeError, OSError, subprocess.CalledProcessError, wave.Error) as exc:
        print(f"FAIL {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
