"""Rank candidate intervals, keeping speech, screen change and visual similarity separate."""

import math
import re
import unicodedata

from .pictures import HZ


def token(value):
    return re.sub(r"[^\w+#$%]", "", unicodedata.normalize("NFKC", value).casefold())


def phrases(words, query):
    """Prefer literal runs. Retain ordered terms close together as explicitly weaker leads."""
    needle = list(filter(None, map(token, query.split())))
    if not needle:
        raise ValueError("give a spoken phrase")
    tokens = [token(row[0]) for row in words]
    for start, first in enumerate(tokens):
        if first != needle[0]:
            continue
        j = start + 1
        for i, value in enumerate(needle[1:]):
            while j < len(tokens) and j - start - i <= 4 and tokens[j] != value:
                j += 1
            if j >= len(tokens) or j - start - i > 4:
                break
            j += 1
        else:
            yield start, j, j - start == len(needle)


def passages(clock, words, query, context, near):
    """Locate phrases only within one retained span. Share eligibility with passage-only scanning."""
    fps = clock.fps
    near_f = None if near is None else math.floor(near * fps)
    for i, j, exact in phrases(words, query):
        a = math.floor(words[i][1] * fps + 1e-5)
        b = max(a + 1, math.ceil(words[j - 1][2] * fps - 1e-5))
        for span in clock.spans:
            if not (span.source <= a < b <= span.end):
                continue
            if near_f is None or abs(span.cut + a - span.source - near_f) <= max(1, round(context * fps)):
                yield span, a, b, i, j, exact
            break


def validate(clock, limit, context, near):
    if not 1 <= limit <= 100 or not math.isfinite(context) or not 0 <= context <= 120:
        raise ValueError("limit is 1..100, context is 0..120 seconds")
    if near is not None and (not math.isfinite(near) or not 0 <= near * clock.fps < clock.duration):
        raise ValueError("near must be inside the active timeline")


def windows(clock, words, queries, context, near):
    """Half-open sample offsets on the recorded picture. Include one prior and two later samples."""
    radius = round(context * clock.fps)
    intervals = []
    for query in queries:
        for span, a, b, *_ in passages(clock, words, query, context, near):
            take = clock.files[span.take]
            delay = take.get("pic_delay", 0)
            lo = span.locate(max(a - radius, span.source)) / clock.fps + delay
            hi = span.locate(min(b + radius, span.end)) / clock.fps + delay
            if hi > 0:
                intervals.append((span.take, max(0, math.floor(lo * HZ) - 1), math.ceil(hi * HZ) + 2))
    merged = []
    for i, lo, hi in sorted(intervals):
        if merged and merged[-1][0] == i and lo <= merged[-1][2] + 1:
            merged[-1] = (i, merged[-1][1], max(merged[-1][2], hi))
        else:
            merged.append((i, lo, hi))
    return merged


def visual(clock, span, data, offset=0):
    """Sample centers on original recording time. Never import a change across a cut."""
    if isinstance(data, dict):
        for first, part in data.items():
            yield from visual(clock, span, part, first)
        return
    changes, focus, similar = data
    t = clock.files[span.take]
    fps = clock.fps
    delay = t.get("pic_delay", 0)
    first = max(0, math.floor((span.local / fps + delay) * HZ) - 1 - offset)
    last = min(
        len(changes), math.ceil(((span.local + span.end - span.source) / fps + delay) * HZ) + 1 - offset
    )
    for index in range(first, last):
        f = span.source + round(((index + offset) / HZ - delay) * fps) - span.local
        if not span.source <= f < span.end:
            continue
        delta = float(changes[index]) if f - round(fps / HZ) >= span.source else 0
        settled = None
        if index + 2 < len(changes) and f + math.ceil(fps * 2 / HZ) < span.end:
            settled = bool(max(changes[index + 1 : index + 3]) < 0.018)
        yield (f, delta, focus[index], settled, float(similar[index]) if len(similar) else None)


def search(clock, data, words, query=None, like=False, limit=5, context=2.0, near=None):
    validate(clock, limit, context, near)
    fps, radius = clock.fps, round(context * clock.fps)
    near_f = None if near is None else math.floor(near * fps)
    matches = {}
    if query:
        for span, *match in passages(clock, words, query, context, near):
            matches.setdefault(span, []).append(match)
    candidates = []
    for span in clock.spans:
        if query and span not in matches:
            continue
        samples = list(visual(clock, span, data[span.take])) if span.take in data else []

        def allowed(a, span=span):
            return near_f is None or abs(span.cut + a - span.source - near_f) <= max(1, radius)

        def add(a, b, sample, score, phrase=None, *, span=span):
            lo, hi = max(span.source, a - radius), min(span.end, b + radius)
            row = {
                "context": clock.interval(span, lo, hi),
                "action": clock.interval(span, a, b),
                "speech": phrase,
                "screen": None,
            }
            if sample:
                f, delta, tile, stable, similarity = sample
                row["screen"] = {
                    "at": clock.seek(span, f),
                    "delta": round(delta, 5),
                    "peak_tile_16x9": tile if delta >= 0.01 else None,
                    "stable_next_second": stable,
                    "similarity": round(similarity, 5) if similarity is not None else None,
                }
            row["basis"] = (
                "spoken phrase"
                if phrase and phrase["exact"]
                else "nearby spoken terms"
                if phrase
                else "similar pixels"
                if like
                else "screen change"
            )
            row["caution"] = (
                "no sampled visual match"
                if sample is None
                else "no substantial screen change"
                if sample[1] < 0.01
                else "check before and after"
            )
            candidates.append((score, row))

        if query:
            for a, b, i, j, exact in matches[span]:
                options = [p for p in samples if a - radius <= p[0] < b + radius]

                def rank(p, a=a):
                    signal = p[4] if like else min(0.5, p[1]) + 0.02 * (p[3] is True)
                    return signal - 0.055 * abs(p[0] - a) / fps

                found = max(options, key=rank, default=None)
                add(
                    a,
                    b,
                    found,
                    2 * exact + (rank(found) if found else 0),
                    {
                        "raw_word_range": [i, j],
                        "exact": exact,
                        "text": " ".join(w[0] for w in words[i:j]),
                        "surrounding": " ".join(
                            w[0]
                            for w in words[max(0, i - 6) : j + 6]
                            if span.source <= w[1] * fps + 1e-5 and w[2] * fps - 1e-5 <= span.end
                        ),
                    },
                )
        else:
            for p in samples:
                if (like or p[1] >= 0.01) and allowed(p[0]):
                    add(
                        p[0],
                        min(span.end, p[0] + max(1, round(fps / HZ))),
                        p,
                        p[4] if like else p[1] * (1.25 if p[3] else 1),
                    )

    def separate(a, b):
        x, y = a["action"], b["action"]
        return x["take"] != y["take"] or abs(x["source_frame"] - y["source_frame"]) >= 2 * fps

    chosen = []
    ranked = sorted(candidates, key=lambda x: -x[0])
    for score, row in ranked:
        if not query:
            if any(not separate(r, row) for r in chosen):
                continue
            if like:
                # Check the entire search scope, even for --limit 1. A near tie can be minutes away.
                other = next(
                    (r for value, r in ranked if abs(value - score) <= 0.001 and separate(r, row)), None
                )
                row["screen"]["near_tie"] = other["action"] if other else None
                if other:
                    row["caution"] = (
                        "several moments score alike. Compare the surrounding action or narrow the search"
                    )
            # Keep this separate from an actual spoken match. Never quote across a trim.
            span = row["context"]
            lo = span["source_frame"]
            hi = lo + span["frames"]
            at = row["action"]["source_frame"]
            nearby = [w for w in words if lo <= w[1] * fps + 1e-5 and w[2] * fps - 1e-5 <= hi]
            if nearby:
                first = min(max(0, sum(w[1] * fps < at for w in nearby) - 10), max(0, len(nearby) - 20))
                span["words"] = " ".join(w[0] for w in nearby[first : first + 20])
        chosen.append(row)
        if len(chosen) == limit:
            break
    return chosen
