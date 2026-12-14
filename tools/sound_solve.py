"""Voice levels, envelope limits and event timing for the local sound designer."""

import json
import re
from pathlib import Path

import numpy as np

import sound_mix as sm

SR = sm.SR
GAP = 1.2            # check_sheet's minimum spacing
LEAD = 0.02          # the attack lands this long after the event (rule 14: 0 to 0.08 s)
UNDER = {"main": 9.0, "structure": 11.0, "detail": 13.0}
STRESS_DROP = 2.0    # rule 5; the approved sheets used 2 dB (older) or 3 dB (newer)
PEAK_CAP_DB = -8.0
VOICED_DB = -45.0    # a 20 ms voice frame above this counts as voiced (the approved sheets' own wording)
GAP_UNDER_REF = 10.0  # a window this far under voice_ref is a gap or a quiet syllable: level against the reference instead (the 1127 sheets' rule)
STOP_WORDS = set("a an and the it its it's is are was this that these those to of in on at for so but or if as by we you i he she they will can do does".split())
TYPE_SPAN = 1.4
TRIM = {"bell": 1.25, "switch": 1.0}

MOVES = [  # 0.4 moves (2026-11-02) interleaved with the earshot 1.0 real-recording moves (2026-11-30), so both rotate in
    "whoosh-d", "es-whoosh-fast-r1", "es-swish-blade", "es-swipe-hand-r1", "es-whoosh-fast-tight",
    "es-whoosh-stick-r1", "es-swipe-flick", "es-whoosh-send-r1", "es-swish-cane", "es-swish-fast-r2",
    "es-swipe-cloth", "es-whoosh-fast-r2", "es-swish-zing", "es-swipe-hand-r2", "es-swish-flick",
    "es-whoosh-stick-r2", "es-swish-stick", "es-whoosh-send-r2", "es-swish-soft", "es-whoosh-fast-crisp",
    "es-whoosh-fast-heavy", "es-whoosh-fast-reverse", "es-whoosh-fast-whistle", "es-whoosh-fast-sleeve"]
FAMILY = {
    "move": MOVES,
    "pop": ["es-pop-1", "pop-2", "pop", "es-pop-0", "es-pop-3", "metal-pop", "es-pop-4", "es-fit-pop-mouth-plop", "es-pop-mouth-r2", "pop-soft"],
    "knock": ["es-knock-wood", "es-knock-plastic", "es-knock-snap"],
    "type": ["typing", "typing-c", "typing-d", "typing-b", "typing-es-mech", "typing-es-laptop"],
    "strike": ["pencil-a", "pencil-b"],
    "ui": ["ui-tick-b", "ui-tick-c", "ui-tick-a"],
    "click": ["click-b", "click", "es-click-snap", "es-fit-click-floss-lid", "es-click-cursor-r1", "es-click-cursor-r2"],
    "list": ["lighter"],
    "bell": ["bell", "es-bell-desk"],
    "switch": ["switch"],
    "snap": ["snip"],
    # count-up runs Chase passed 2026-11-30: dense ticks easing out, the last one on the final value. The 8-tick run
    # (0.57 s) is for short count-ups, the 12-tick runs (0.9 s) for longer ones
    "count": ["es-count-key-12", "es-count-switch-12", "es-count-key-8"],
}


def _include_shorts_sfx():
    """Keep the palette as the sole list of Volume 01 IDs and their uses."""
    if not (Path(sm.SFX) / "sfx.json").is_file():
        return {}
    recordings = {}
    families = {"knock", "click", "switch", "key", "type", "count", "move",
                "paper", "mark", "camera", "pop", "ui", "amount"}
    for name, entry in sm.palette()["sounds"].items():
        if entry.get("collection") != "shorts-sfx/01":
            continue
        if entry.get("tier") != "default" or entry.get("maybe"):
            continue
        family = entry["family"]
        if (family not in families or not re.fullmatch(r"iv1-[a-z0-9-]+", name)
                or entry["file"] != name + ".wav" or not entry.get("precut")
                or not re.fullmatch(r"[0-9a-f]{64}", entry.get("sha256", ""))):
            raise ValueError(f"invalid Shorts SFX entry {name!r}")
        # Append in place. MOVES must include every eligible layout cue too.
        FAMILY.setdefault(family, []).append(name)
        recordings[name] = entry
    return recordings


SHORTS_SFX = _include_shorts_sfx()


def voice_level(voice, land):
    """The voice over the cue's first 250 ms: RMS of its voiced 20 ms frames. (dB or None, voiced frames, frames)"""
    n = int(SR * 0.02)
    a = int(round(land * SR))
    seg = voice[a : a + 12 * n]
    k = len(seg) // n
    if k == 0:
        return None, 0, 0
    frames = seg[: k * n].reshape(k, n)
    power = (frames.astype(np.float64) ** 2).mean(1)
    voiced = sm.db(np.sqrt(power)) > VOICED_DB
    if not voiced.any():
        return None, 0, k
    return float(sm.db(np.sqrt(power[voiced].mean()))), int(voiced.sum()), k


def load_events(root, plan):
    """Anchors, sub-anchors and actions in time order, timed by plan.json (what check-sheet reads)."""
    times = sm.events_of(plan)
    beat_of, rows = {}, []
    for b in plan.get("beats", []):
        for kind, items in (("anchor", [b.get("anchor")]), ("sub_anchor", b.get("sub_anchors") or []), ("action", b.get("actions") or [])):
            for e in items:
                if isinstance(e, dict) and e.get("event_id"):
                    beat_of[e["event_id"]] = b["id"]
                    rows.append({"event_id": e["event_id"], "beat_id": b["id"], "kind": kind, "what": e.get("what") or "", "expect": e.get("expect") or ("change" if kind == "action" else "appear"), "word": None, "word_start": None})
    path = Path(root) / "events.json"
    if path.is_file():
        listed = [e for e in json.loads(path.read_text(encoding="utf8")).get("events", []) if e.get("kind") in ("anchor", "sub_anchor", "action")]
        if listed and all(e["event_id"] in times for e in listed):
            rows = [{"event_id": e["event_id"], "beat_id": e.get("beat_id") or beat_of.get(e["event_id"]), "kind": e["kind"], "what": e.get("what") or "", "expect": e.get("expect"), "word": e.get("word"), "word_start": e.get("word_start")} for e in listed]
    out = []
    for e in rows:
        t = times.get(e["event_id"])
        if t is not None:
            out.append(dict(e, t=float(t)))
    return sorted(out, key=lambda e: (e["t"], e["event_id"]))


def proof_spans(plan):
    spans = []
    for b in plan.get("beats", []):
        s = b.get("proof_span")
        if s:
            spans.append((s["start"], s["end"]) if isinstance(s, dict) else (s[0], s[1]))
    return spans


def structure_events(plan, events):
    """The layout switches that bring a graphic in: (event, why). Frame 0, graphic-to-graphic, graphic leaving and the CTA are silent."""
    anchor = {e["beat_id"]: e for e in events if e["kind"] == "anchor"}
    cta = plan.get("cta_start")
    out = []
    for beat, why in sm.graphic_switches(plan):
        e = anchor.get(beat["id"])
        if not e or e["t"] <= 0 or (cta is not None and e["t"] >= cta):
            continue
        out.append((e, why))
    return out


def stressed(e):
    if e.get("word") and e.get("word_start") is not None and abs(float(e["word_start"]) - e["t"]) <= 0.1:
        word = re.sub(r"^[^\w$]+|[^\w%]+$", "", str(e["word"]))
        return word if word and word.lower() not in STOP_WORDS else None
    return None
