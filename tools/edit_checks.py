"""Run independent editor checks together on a single, already built page."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import math
import os
import subprocess
from pathlib import Path
import sys
import tempfile
import time

from beat_render import tied
from edit_files import write_json
import qos_watch


@dataclass(frozen=True)
class Check:
    name: str
    args: list
    cwd: Path
    after: str = ""


def output_dir(parent):
    parent.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix="preflight-", dir=parent))


def snapshot_times(at, fps, total, beats, owners=()):
    """Keep chosen times in order. Fill any uncovered beats and visible scene windows."""
    times = {}
    if at is not None:
        times = dict.fromkeys(float(x) for x in at.split(","))
        if any(not 0 <= x < total / fps for x in times):
            raise ValueError("snapshot times must be finite seconds within the cut")
    windows = [(b["start_frame"], b["end_frame"]) for b in beats]
    windows += [span for owner in owners if owner["kind"] == "scene" for span in owner["frames"]]
    for a, b in windows:
        if a < b and not any(a / fps <= t < b / fps for t in times):
            # The CLI seeks in seconds. A still just before a cut cannot cover the next beat.
            middle = (a + b - 1) // 2
            t = round(middle / fps, 5)
            if t < a / fps or any(abs(t - other) < .001 for other in times):
                t = round((a + .25) / fps, 5)
            times[t] = None
    if not times:
        raise ValueError("no snapshot times for this build")
    return [str(x).removesuffix(".0") for x in times]


def stills(project, folder, times):
    hf = Path(__file__).resolve().parents[1] / "node_modules/hyperframes/bin/hyperframes.mjs"
    return Check("stills", ["node", hf, "snapshot", "--at", ",".join(times), "--no-end",
                             "--keep", "--output", folder / "stills"], project)


def complete_stills(folder, times):
    # The pinned CLI seeks to the supplied time and names files with JS toFixed(3).
    expected = {float(Decimal(float(t)).quantize(Decimal(".001"), rounding=ROUND_HALF_UP)) for t in times}
    files = list((folder / "stills").glob("at-*s.png"))
    try:
        if len(files) != len(times) or {float(p.stem[3:-1]) for p in files} != expected:
            return False
        log = folder / "stills.log"
        if log.is_file():
            output = log.read_text("utf8", errors="replace").lower()
            if any(message in output for message in ("black/stale", "@hyperframes/engine unavailable",
                                                     "frame may be missing them", "fonts failed:")):
                return False
        for path in files:
            with path.open("rb") as f:
                if f.read(16) != b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR":
                    return False
                f.seek(-12, os.SEEK_END)
                if f.read(12) != b"\x00\x00\x00\x00IEND\xaeB\x60\x82":
                    return False
    except (ValueError, OSError):
        return False
    return True


def perform(check, folder):
    log = folder / (check.name + ".log")
    started = time.monotonic()
    with log.open("wb") as output:
        try:
            proc = tied.spawn([str(x) for x in check.args], cwd=check.cwd,
                              env=dict(os.environ, PYTHONUTF8="1"), stdout=output, stderr=subprocess.STDOUT)
            code = proc.wait()
        except OSError as exc:
            output.write(str(exc).encode("utf8"))
            code = 4
    return {"exit": code, "seconds": round(time.monotonic() - started, 3), "log": log.name}


def run(checks, folder, serial=False):
    """A dependent check can only consume a successful predecessor. Drain all children on error.

    The browsers get the whole processor, as a render's do: Windows 11 keeps a windowless program's children on the slow cores, where the graphics
    card question went unanswered for 15 s and the page was then drawn in software. CLAUDE_EDIT_CHECK_FAST_CORES=0 leaves it to Windows."""
    started_at = datetime.now(timezone.utc).isoformat()
    started = time.monotonic()
    futures = {}

    def execute(check, previous):
        if previous and previous.result()["exit"]:
            return {"exit": 4, "skipped_after": check.after}
        offset = round(time.monotonic() - started, 3)
        return {**perform(check, folder), "offset_s": offset}

    slow = os.environ.get("CLAUDE_EDIT_CHECK_FAST_CORES", "1") == "0"
    let_go = (lambda: None) if slow else qos_watch.start()
    try:
        return gather(checks, serial, futures, execute, folder, started, started_at)
    finally:
        let_go()


def gather(checks, serial, futures, execute, folder, started, started_at):
    with ThreadPoolExecutor(1 if serial else len(checks)) as pool:
        for check in checks:
            dependency = futures[check.after] if check.after else None
            futures[check.name] = pool.submit(execute, check, dependency)
        # Surface timing or layout problems immediately, even while slower media tasks finish.
        names = {future: name for name, future in futures.items()}
        for future in as_completed(names):
            name, row = names[future], future.result()
            if "log" in row:
                print(f"--- {name} (exit {row['exit']}, {row['seconds']}s) ---")
                print((folder / row["log"]).read_text("utf8", errors="replace").rstrip(), flush=True)
            else:
                print(f"{name} skipped after {row['skipped_after']} failed", flush=True)
        results = {name: future.result() for name, future in futures.items()}
    return {"checks": results, "started_at": started_at, "elapsed_s": round(time.monotonic() - started, 3)}


def finish(folder, report, code):
    report["exit"] = code
    write_json(folder / "preflight.json", report)
    print(f"Preflight reports: {folder}")
    return code


def cli(main):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf8", errors="replace")
    try:
        return main()
    except (ValueError, OSError, RuntimeError, KeyError, TypeError) as exc:
        print(f"Checks incomplete: {exc}", file=sys.stderr)
        return 4
