"""Where the minutes of an edit went.

  python -B tools/timesheet.py work/<id>              the whole edit so far
  python -B tools/timesheet.py work/<id> --since 10:40   from a time today (or 2026-12-23T10:40)

The main commands call start() when run from the command line. Each run leaves two lines in work/<id>/times.jsonl: when it
began and when it ended. A begin without an end was stopped or is still running. Nothing here can stop a command: any
trouble with the file is ignored. CLAUDE_EDIT_TIMES=0 turns it off.
"""
import argparse
import atexit
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = "times.jsonl"
BREAK = 20 * 60      # nothing ran for this long: a pause (his review, a night), not work


def home_of(words):
    """work/<id> named anywhere on the command line, as a path or as the bare id project.py takes."""
    work = ROOT / "work"
    for word in words:
        if not word or word.startswith("-"):
            continue
        path = Path(word) if Path(word).is_absolute() else ROOT / word
        try:
            parts = path.resolve().relative_to(work).parts
        except ValueError:
            parts = ()
        if parts and (work / parts[0]).is_dir():
            return work / parts[0]
    for word in words:
        if word and "/" not in word and "\\" not in word and word not in (".", "..") and (work / word / "run.json").is_file():
            return work / word
    return None


def append(path, row):
    line = (json.dumps(row, ensure_ascii=False) + "\n").encode("utf8")
    with open(path, "ab") as file:
        if os.name == "nt":      # eight writers can end a command in the same instant
            import msvcrt
            file.seek(0)
            msvcrt.locking(file.fileno(), msvcrt.LK_LOCK, 1)
            try:
                file.seek(0, 2)
                file.write(line)
                file.flush()
            finally:
                file.seek(0)
                msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            file.write(line)


def start(argv=None):
    try:
        argv = list(sys.argv if argv is None else argv)
        if os.environ.get("CLAUDE_EDIT_TIMES") == "0" or {"-h", "--help"} & set(argv):
            return None
        home = home_of(argv[1:])
        if home is None:
            return None
        begun, path = time.time(), home / NAME
        row = {"id": f"{int(begun * 1000)}-{os.getpid()}", "cmd": Path(argv[0]).stem, "args": " ".join(argv[1:])[:160]}
        append(path, {**row, "begin": round(begun, 2)})

        def end():
            try:
                append(path, {"id": row["id"], "end": round(time.time(), 2)})
            except Exception:
                pass
        atexit.register(end)
        return end
    except Exception:
        return None


def read(home):
    runs = {}
    path = Path(home) / NAME
    for line in path.read_text("utf8", errors="replace").splitlines() if path.is_file() else ():
        try:
            row = json.loads(line)
            runs.setdefault(row["id"], {}).update(row)
        except (ValueError, KeyError, TypeError):
            continue
    return sorted((r for r in runs.values() if "begin" in r), key=lambda r: r["begin"])


def label(run):
    """A renderer drawing ahead in the background keeps nobody waiting; a render does."""
    words = run.get("args", "").split()
    if run["cmd"] == "render_slices":
        return "render ahead" if "--warm" in words else "4K ahead" if "--candidate" in words else "render"
    if run["cmd"] == "preflight":
        return "chapter check" if "--writer" in words else "whole check"
    if run["cmd"] == "project":
        return "project " + next((w for w in words if not w.startswith("-")), "")
    return run["cmd"]


def union(spans):
    total, last = 0.0, None
    for a, b in sorted(spans):
        if last is None or a > last:
            total, last = total + b - a, b
        elif b > last:
            total, last = total + b - last, b
    return total


def summary(runs):
    done = [r for r in runs if "end" in r]
    if not done:
        return None
    pauses, edge = [], runs[0]["begin"]
    for r in runs:
        if r["begin"] - edge > BREAK:
            pauses.append((edge, r["begin"]))
        edge = max(edge, r.get("end", r["begin"]))
    kinds = {}
    for r in done:
        kinds.setdefault(label(r), []).append(r)
    rows = []
    for name, group in kinds.items():
        lengths = sorted(r["end"] - r["begin"] for r in group)
        rows.append({"what": name, "runs": len(group), "sum": sum(lengths), "typical": lengths[len(lengths) // 2],
                     "longest": lengths[-1], "clock": union([(r["begin"], r["end"]) for r in group])})
    rows.sort(key=lambda r: -r["clock"])
    return {"from": runs[0]["begin"], "to": edge, "work": edge - runs[0]["begin"] - sum(b - a for a, b in pauses),
            "pauses": pauses, "rows": rows, "open": len(runs) - len(done)}


def since(text):
    if "T" in text or len(text) > 5:
        return datetime.fromisoformat(text).timestamp()
    hour, minute = text.split(":")
    return datetime.now().replace(hour=int(hour), minute=int(minute), second=0, microsecond=0).timestamp()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("home", type=Path)
    parser.add_argument("--since", help="HH:MM today, or 2026-12-23T10:40")
    args = parser.parse_args(argv)
    home = args.home if args.home.is_dir() else ROOT / args.home
    first = since(args.since) if args.since else 0
    found = summary([r for r in read(home) if r["begin"] >= first])
    if not found:
        print("No timed commands yet.")
        return 0
    clock = lambda t: datetime.fromtimestamp(t).strftime("%m-%d %H:%M")
    print(f"{clock(found['from'])} to {clock(found['to'])}: {found['work'] / 60:.0f} min of work"
          + (f", {len(found['pauses'])} pauses of 20 min or more left out" if found["pauses"] else ""))
    print(f"{'':22}{'clock':>9}{'runs':>6}{'typical':>9}{'longest':>9}{'added up':>10}")
    for r in found["rows"]:
        print(f"{r['what'][:21]:22}{r['clock'] / 60:>6.1f} min{r['runs']:>6}{r['typical']:>7.0f} s{r['longest']:>7.0f} s"
              f"{r['sum'] / 60:>6.1f} min")
    print("clock = minutes in which at least one of them ran. added up = what all writers together waited.")
    if found["open"]:
        print(f"{found['open']} begun without an end: stopped, or still running.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
