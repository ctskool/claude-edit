"""Browse and verify the bundled Shorts SFX collection. Never reads a project or writes a mix."""

import argparse
import json
from pathlib import Path
import sys
import wave

import sound_design as sd
import sound_mix as sm
import sound_solve as ss
import sound_spot as spot


def verify():
    """Check the shipped WAVs, signal measurements, source keys and timing classes."""
    bank = ss.SHORTS_SFX
    if len(bank) != 74 or len({row["sha256"] for row in bank.values()}) != 74:
        raise ValueError("expected 74 distinct recordings in Shorts SFX Volume 01")
    ledger = Path(sm.ROOT) / "licenses" / "shorts-sfx" / "sources.json"
    sources = json.loads(ledger.read_text(encoding="utf8"))
    used = set()
    for name, row in bank.items():
        mono, stereo = sd.slice_samples(name, Path(sm.SFX), with_channels=True)
        if stereo.shape[1] != 2 or row["from"] != 0 or round(row["to"] * sm.SR) != len(mono):
            raise ValueError(f"{name} needs its complete stereo recording")
        if max(abs(mono).max(), abs(stereo).max()) >= 1:
            raise ValueError(f"{name} overloads in stereo or mono")
        if round(sm.attack(mono) * 1000) != row["attack_ms"]:
            raise ValueError(f"{name} attack differs from the catalog")
        # Use the same complete 5 ms windows as sound_mix.attack.
        size = sm.SR // 200
        frames = mono[:len(mono) // size * size].reshape(-1, size)
        peak_ms = int((frames ** 2).mean(axis=1).argmax()) * 5
        if peak_ms - row["attack_ms"] != row["peak_from_attack_ms"]:
            raise ValueError(f"{name} peak time differs from the catalog")
        family = row["family"]
        if ([f for f, group in ss.FAMILY.items() for k in group if k == name] != [family]
                or (name in spot.TIMED_RUNS) != (family in {"type", "count"})
                or (name in ss.MOVES) != (family == "move")):
            raise ValueError(f"{name} has inconsistent timing rules")
        if not row["sources"] or any(k not in sources for k in row["sources"]):
            raise ValueError(f"missing source credit for {name}")
        used.update(row["sources"])
    if used != set(sources):
        raise ValueError("source ledger differs from the collection")
    return len(bank)


def search(family=None, *, query="", span_ms=None, ticks=None, peak_ms=None):
    """Filter by visible action. For runs, use the production crop for the requested span."""
    if family is not None and family not in {v["family"] for v in ss.SHORTS_SFX.values()}:
        raise ValueError("unknown sound family")
    if span_ms is not None and (family not in {"count", "type"} or span_ms < 5):
        raise ValueError("give count or type and a span of at least 5 ms")
    if ticks is not None and (family != "count" or ticks < 2):
        raise ValueError("use --ticks with count and at least two steps")
    if peak_ms is not None and peak_ms < 0:
        raise ValueError("give a nonnegative peak time after the attack")
    timing = None
    if span_ms is not None:
        kind = "count" if family == "count" else "typing"
        fits = spot.runs(kind, 1, 1 + span_ms / 1000, timing=True, ticks=ticks)
        timing = {fit["name"]: fit for fit in fits}
    results = []
    for name, row in ss.SHORTS_SFX.items():
        if family and row["family"] != family:
            continue
        fields = (name, row["title"], row["group"], row["use"], row["note"])
        if query.casefold() not in " ".join(fields).casefold():
            continue
        if timing is not None and name not in timing:
            continue
        motion = {} if timing is None else timing[name]
        if timing is None and family == "count":
            motion = {"ticks": len(sd.bursts(sd.slice_samples(name, Path(sm.SFX))))}
            if ticks is not None and ticks != motion["ticks"]:
                continue
        results.append({
            "name": name, "family": row["family"], "ms": round(row["to"] * 1000),
            "peak_from_attack_ms": row["peak_from_attack_ms"],
            "use": row["use"], "note": row["note"], **motion,
        })
    if peak_ms is not None:
        results.sort(key=lambda r: abs(r["peak_from_attack_ms"] - peak_ms))
    elif span_ms is not None and family == "type":
        results.sort(key=lambda r: (r["raw_quiet_end_ms"] > 40, abs(r["ms"] - span_ms)))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("verify", help="check the 74 bundled masters and their source references")
    find = commands.add_parser("find", help="list matching recordings in Volume 01")
    find.add_argument("family", nargs="?", choices=sorted({v["family"] for v in ss.SHORTS_SFX.values()}))
    find.add_argument("--query", default="", help="match an action or recording name")
    find.add_argument("--span-ms", type=int, help="duration of visible typing or counting")
    find.add_argument("--ticks", type=int, help="number of separate steps in a count")
    find.add_argument("--peak-ms", type=int, help="sort by the crest of the full sound after its attack")
    args = parser.parse_args()
    try:
        if args.command == "verify":
            print(f"Shorts SFX Volume 01. Verified {verify()} stereo recordings.")
        else:
            matches = search(args.family, query=args.query, span_ms=args.span_ms, ticks=args.ticks, peak_ms=args.peak_ms)
            print(json.dumps({"collection": "Shorts SFX Volume 01", "matches": matches}, indent=2))
    except (ValueError, OSError, wave.Error, EOFError, KeyError) as exc:
        print(f"FAIL {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
