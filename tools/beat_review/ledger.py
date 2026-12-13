"""Read the same note outcomes and source evidence in the player and project status."""
import json
from pathlib import Path


def read_json(path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return default


def history(root):
    """A damaged round must never disappear from numbering or silently reopen approval."""
    folder = Path(root) / "rounds"
    rounds = {}
    for path in sorted(folder.glob("[0-9][0-9][0-9][0-9].json")):
        row = read_json(path)
        n = int(path.stem)
        if not isinstance(row, dict) or type(row.get("n")) is not int or row["n"] != n or "parent" not in row:
            raise ValueError(f"damaged review history at {path.name}")
        parent = row["parent"]
        if parent is not None and (type(parent) is not int or parent not in rounds):
            raise ValueError(f"damaged review history at round {n}")
        rounds[n] = row
    head = read_json(folder / "head.json", {})
    if not isinstance(head, dict) or (rounds or head) and (
            type(head.get("n")) is not int or head["n"] not in rounds):
        raise ValueError("damaged review history at head.json")
    return rounds, head.get("n")


def note_ledger(project, root):
    """What the rounds on the head's line did to their notes. A round go_back left behind did nothing to this picture, so what it did reads as undone, and what it left undone says nothing."""
    home, folder = Path(root).parent, Path(root) / "rounds"
    rounds, n = history(root)
    line = []
    while n is not None:
        if n in line or n not in rounds:
            raise ValueError(f"damaged review history at round {n}")
        line.append(n)
        n = rounds[n]["parent"]
    done, held = set(), {}
    for r in (rounds[i] for i in reversed(line)):
        done |= set(r.get("note_ids", []))
        held.update(r.get("not_done", {}))
    dropped = {row["id"] for row in read_json(home / "dropped_notes.json", [])}
    undone_at = {}
    for r in rounds.values():
        if r["n"] not in line:
            for i in r.get("note_ids", []):
                undone_at[i] = max(undone_at.get(i, -1), r["n"])
    # Explicit adoption after a go-back may carry a note as not_done. Earlier adoption must not undo a later go-back's flag.
    adopted = {i for n in line for i in rounds[n].get("adopted_note_ids", []) if n > undone_at.get(i, -1)}
    frozen = set(read_json(folder / "frozen.json", {}).get("note_ids", []))
    # Sound outcomes are independent of the picture head and never take a snapshot.
    for outcome in read_json(home / "sound_rounds.json", []):
        done.update(outcome["done"])
        held.update(outcome["not_done"])
    return {"done": done - dropped, "held": {i: why for i, why in held.items() if i not in done | dropped}, "undone": set(undone_at) - done - dropped - adopted, "dropped": dropped, "frozen": frozen - done - dropped}


def shown_note(root, row, ledger, newest):
    """A stored row plus what is true of it now. older_picture means no round picks it up without asking him: left on an older picture, or undone by going back. A note left undone is carried, whatever picture it was left on."""
    still = Path(root) / row["still"] if row.get("still") else None
    i = row["id"]
    closed = i in ledger["done"] or i in ledger["dropped"]
    held = ledger["held"].get(i)
    undone = i in ledger["undone"]
    return {**row, "still": str(still) if still else None, "still_ready": bool(still and still.is_file()), "closed": closed, "dropped": i in ledger["dropped"], "not_done": held, "undone": undone,
            "older_picture": row.get("older_picture", False) if newest is None else (not closed and i not in ledger.get("frozen", set()) and (undone or (row["picture_sha"] != newest and held is None)))}


def validate_source(report):
    """Validate what the player, waivers and status will read. Legacy rows may omit optional fields."""
    def label(value):
        return isinstance(value, str) and bool(value.strip())

    scope = report.get("scope")
    if "scope" in report and scope != "all" and not (isinstance(scope, list) and scope and all(map(label, scope))):
        raise ValueError("invalid source scope")
    statuses = ("PASS", "UNVERIFIED", "FAIL")
    observed, ids, totals = [], set(), {}
    for group, key in (("events", "event_id"), ("findings", "check")):
        if not isinstance(report.get(group), list):
            raise ValueError("missing source rows")
        for row in report[group]:
            if not isinstance(row, dict) or not label(row.get(key)) or row.get("status") not in statuses:
                raise ValueError("invalid source row")
            observed.append(row["status"])
            if group == "findings":
                if row["status"] == "FAIL" and not label(row.get("message")):
                    raise ValueError("missing failure message")
                continue
            frame, problems = row.get("frame"), row.get("problems", [])
            if (row[key] in ids or ("kind" in row and not label(row["kind"]))
                    or (frame is not None and (type(frame) is not int or frame < 0))
                    or not isinstance(problems, list) or not all(isinstance(p, str) for p in problems)):
                raise ValueError("invalid source event")
            ids.add(row[key])
            group_counts = totals.setdefault(row.get("kind"), dict.fromkeys(statuses, 0))
            group_counts[row["status"]] += 1
    if "counts" in report and (report["counts"] != totals or any(
            type(n) is not int for counts in report["counts"].values() for n in counts.values())):
        raise ValueError("inconsistent source counts")
    if not ids:
        observed.append("UNVERIFIED")
    if "status" in report and report["status"] != max(observed, key=statuses.index):
        raise ValueError("inconsistent source status")
    if scope == "all" and not ids and "FAIL" not in observed:
        raise ValueError("empty full source report")
    if any(f["check"] == "measurement" and f["status"] != "PASS" for f in report["findings"]):
        raise ValueError("source measurement did not run")


def source_reports(root, pic):
    """Load full and incremental reports of these pixels. A broken update cannot hide behind an older pass."""
    folder = Path(root) / "checks" / pic["composition_rev"][:16]
    tag = pic["file_sha256"][:16]
    reports, damaged = [], []
    paths = sorted(folder.glob(f"source-*{tag}.json"), key=lambda p: (p.stat().st_mtime_ns, p.name))
    for path in paths:
        try:
            report = read_json(path)
            if (not isinstance(report, dict) or report.get("render_sha16", tag) != tag
                    or report.get("composition_rev", pic["composition_rev"]) != pic["composition_rev"]):
                raise ValueError("wrong picture")
            validate_source(report)
        except (OSError, ValueError):
            damaged.append(path.name)
            continue
        if report.get("scope") == "all" and report["events"]:
            # Full measurement replaces earlier partials, including failures like
            # runtime and assets that emit no row at all on a successful retry.
            reports.clear()
            damaged.clear()
        reports.append(report)
    if damaged:
        reports.append({"events": [], "findings": [{
            "check": "report", "status": "FAIL",
            "message": f"Invalid source report {damaged[-1]}. Recheck all beats on this exact picture."
        }]})
    return reports


def source_rows(reports):
    """The newest report covering a particular event or check has the last word on it."""
    events, findings = {}, {}
    for report in reports:
        events.update({e["event_id"]: e for e in report["events"]})
        # Several broken assets or owner problems can share one check. Passing
        # another item in the same measurement cannot clear such a failure.
        measured = {}
        for row in report["findings"]:
            name = row["check"]
            prior = measured.get(name)
            if prior and prior["status"] == "FAIL":
                if row["status"] == "FAIL":
                    measured[name] = {**prior, "message": prior["message"] + "\n" + row["message"]}
            elif not prior or row["status"] != "PASS":
                measured[name] = row
        findings.update(measured)
    return events, findings


def pending_source(events, findings):
    counts = {}
    for rows, label in ((events, "kind"), (findings, "check")):
        for row in rows.values():
            if row["status"] == "UNVERIFIED":
                kind = row.get(label) or "source"
                counts[kind] = counts.get(kind, 0) + 1
    return counts
