"""The layout check of one whole page (Sky, Blueprint): the same `hyperframes check`, its samples dealt out over several browsers.

    python -B tools/page_check.py <page folder> check [options]      prints what `hyperframes check` prints, leaves with its code

tools/page_check.mjs does the dealing out, in memory, for the pinned HyperFrames only. Whenever it cannot vouch for the split it leaves with 86
and the ordinary command runs from the start, and this says so. A page checked before with nothing changed since gives its kept result back;
a result with trouble of the moment in it (a file that did not load, a time-out) is never kept, so checking again really checks again.

The first two switches are on by default on Windows, where they were measured, and off elsewhere unless set to 1 (never run there).

    CLAUDE_EDIT_PAGE_CHECK=0           the ordinary command, nothing else
    CLAUDE_EDIT_PAGE_CHECK_MEMORY=0    always check, also when nothing changed
    CLAUDE_EDIT_CHECK_BROWSERS=4       how many browsers (2 to 10; otherwise by free cores and memory, at most 6)
"""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from threading import Thread
import time

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
UNSPLIT = 86
KEEP = 6
OWN = {".hyperframes", "renders", "checks", "node_modules", "__pycache__", ".git"}   # what the check itself or another tool writes beside the page
sys.path.insert(0, str(HERE))
from beat_render import tied  # noqa: E402
from edit_files import write_json  # noqa: E402


# Something the page takes from the web, from above its own folder or from a folder that is not looked at: its content is not in the key.
ELSEWHERE = re.compile(r"""(?:src|href|poster)\s*=\s*["']?\s*(?:https?:)?//|url\(\s*["']?(?:https?:)?//|(?:fetch|import|from)\s*\(?\s*["'`](?:https?:)?//"""
                       r"""|["'`(=/]\.\./|["'`(=](?:\./)?(?:\.hyperframes|renders|checks|node_modules)/""", re.I)


def self_contained(page):
    return not any(ELSEWHERE.search(p.read_text("utf8", errors="replace")) for p in page_files(page) if p.suffix.lower() in (".html", ".css", ".js", ".mjs", ".svg"))


def switched_off(name):
    return os.environ.get(name, "1" if sys.platform == "win32" else "0").strip().lower() in ("0", "off", "false", "no")


def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(1 << 22):
            h.update(block)
    return h.hexdigest()


def page_files(page):
    for folder, dirs, names in os.walk(page):
        dirs[:] = sorted(d for d in dirs if d not in OWN)
        for name in sorted(names):
            yield Path(folder) / name


def stamp(path):
    s = path.stat()
    return [s.st_size, s.st_mtime_ns, s.st_ctime_ns, s.st_ino]


def contents(page):
    """Every file beside the page by its whole content, the face video too: Windows can keep a file's size and dates through a change."""
    paths = list(page_files(page))
    with ThreadPoolExecutor(8) as pool:
        return [[path.relative_to(page).as_posix(), value] for path, value in zip(paths, pool.map(digest, paths))]


def listing(folder):
    try:
        return sorted([e.name, e.stat().st_size, e.stat().st_mtime_ns] for e in os.scandir(folder) if e.is_file())
    except OSError:
        return []


def program(name):
    found = shutil.which(name)
    return [found, stamp(Path(found))] if found else None


def surroundings(hyperframes):
    """What can change the answer without the page changing: the check's code, HyperFrames, its browsers, node, ffmpeg, fonts, settings, the card's driver."""
    dist = [[p.relative_to(hyperframes).as_posix(), p.stat().st_size, p.stat().st_mtime_ns]
            for p in sorted(hyperframes.rglob("*")) if p.is_file() and "node_modules" not in p.relative_to(hyperframes).parts]
    home = Path.home()
    windows = Path(os.environ.get("SystemRoot", "C:/Windows"))
    chrome = [[p.as_posix(), stamp(p)] for p in sorted((home / ".cache").glob("*/chrome*/**/chrome*")) if p.is_file() and p.suffix in ("", ".exe")]
    try:
        driver = subprocess.run(["nvidia-smi", "--query-gpu=name,driver_version", "--format=csv,noheader"], capture_output=True, text=True, timeout=20).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        driver = ""
    settings = {k: v for k, v in sorted(os.environ.items())
                if k.upper().startswith(("HYPERFRAMES", "HF_", "PRODUCER_", "PUPPETEER", "CHROME", "FFMPEG", "FFPROBE", "NODE_", "CLAUDE_EDIT_CHECK"))}
    return {"code": [digest(HERE / "page_check.mjs"), digest(HERE / "page_check.py")], "hyperframes": dist, "chrome": chrome,
            "node": program("node"), "ffmpeg": program("ffmpeg"), "ffprobe": program("ffprobe"), "settings": settings, "driver": driver,
            "fonts": [listing(windows / "Fonts"), listing(home / "AppData/Local/Microsoft/Windows/Fonts"),
                      *(listing(Path(p)) for p in ("/Library/Fonts", "/usr/share/fonts")), listing(home / "Library/Fonts"), listing(home / ".local/share/fonts")]}


def key_of(page, options, hyperframes):
    rows = {"page": contents(page), "options": options, "around": surroundings(hyperframes), "where": str(page).lower()}
    return hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()


def run(args, page):
    """The command's own output, as it comes, and all of it once more as text."""
    process = tied.spawn([str(a) for a in args], cwd=page, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    said = []

    def pass_on():
        for line in process.stdout:
            said.append(line)
            sys.stdout.buffer.write(line)
            sys.stdout.buffer.flush()
    reader = Thread(target=pass_on, daemon=True)
    reader.start()
    code = process.wait()
    reader.join(5)   # the end of its output; a helper of its own that still holds the line must not hold this one
    return code, b"".join(said).decode("utf8", errors="replace")


STEADY = {"clip_media_fit", "gsap_tween_tail", "motion_blur_no_movers"}   # what HyperFrames works out about the page and files under Runtime
MOMENT = re.compile(r"⚠|✗|time[ds]?[ -]?out|did not (?:become|finish|load)|probe → software|scan failed|[1-9]\d* failed \(|crashed|a browser was left out", re.I)


def trouble(said):
    """Why this finished check may have come out otherwise at another moment, or None. Anything the page's browser logged counts: a failed load and an error
    of the page itself look alike. What a check says before its report is about the run, what follows is about the page (and may quote any words)."""
    said = re.sub(r"\x1b\[[0-9;]*m", "", said).replace("\r", "")
    for line in said.split("\nLint\n")[0].split("\n"):
        if MOMENT.search(line):
            return line.strip()[:200]
    try:
        report = json.loads(Path(re.findall(r"^Report: (.+)$", said, re.M)[-1].strip()).read_text("utf8"))
        for finding in report["runtime"]["findings"]:
            if finding["code"] not in STEADY:
                return f"{finding['code']}: {finding['message']}"[:200]
        if any(f["code"] == "audio_check_unavailable" for f in report["audio"]["findings"]) or report["hdr"]["inspection"] != "available":
            return "the sound or the colours could not be looked at"
        return "the page was not opened" if report["browserSkipped"] else None
    except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
        return f"its report could not be read ({type(exc).__name__})"


def check(page, options, root=ROOT):
    page = Path(page).resolve()
    hyperframes = root / "node_modules/hyperframes"
    ordinary = ["node", hyperframes / "bin/hyperframes.mjs", "check", *options]
    if switched_off("CLAUDE_EDIT_PAGE_CHECK"):
        return run(ordinary, page)[0]
    folder = page / ".hyperframes/page-check"
    keep = not switched_off("CLAUDE_EDIT_PAGE_CHECK_MEMORY") and "--json" not in options   # that output names no report, so it is never kept
    key = None
    if keep:
        try:
            before = [stamp(p) for p in page_files(page)]
            key = key_of(page, options, hyperframes) if self_contained(page) else None
            kept = json.loads((folder / f"{key}.json").read_text("utf8"))
            if kept["key"] == key and kept["exit"] in (0, 1) and hashlib.sha256(kept["output"].encode()).hexdigest() == kept["sha256"]:
                sys.stdout.flush()
                sys.stdout.buffer.write(kept["output"].rstrip().encode("utf8") + b"\n")   # as bytes, like the check itself: a cp1252 pipe has no ◆
                sys.stdout.buffer.flush()
                print(f"[page check] nothing changed since this page was checked at {kept['at']}: those are its findings")
                return kept["exit"]
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass
    code, said = run(["node", "--import", (HERE / "page_check.mjs").as_uri(), *ordinary[1:]], page)
    if code == UNSPLIT:
        print("[page check] so the ordinary check runs now, one browser after another", flush=True)
        code, said = run(ordinary, page)
    # A check that did not get through (stopped, or 1 without a finished report) is never kept, nor one with trouble of the moment in it.
    if key and code in (0, 1) and "Report: " in said:
        if why := trouble(said):
            line = f"[page check] this result is not kept, the next check looks at the page again: {why}\n"
            sys.stdout.flush()
            sys.stdout.buffer.write(line.encode("utf8"))
            sys.stdout.buffer.flush()
            return code
        try:
            if [stamp(p) for p in page_files(page)] == before:
                folder.mkdir(parents=True, exist_ok=True)
                write_json(folder / f"{key}.json", {"key": key, "exit": code, "at": time.strftime("%H:%M on %Y-%m-%d"), "output": said,
                                                   "sha256": hashlib.sha256(said.encode()).hexdigest()})
                for path in sorted(folder.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[KEEP:]:
                    path.unlink(missing_ok=True)
        except OSError as exc:
            print(f"[page check] the result could not be kept: {exc}")
    return code


if __name__ == "__main__":
    if sys.argv[2:3] != ["check"]:
        sys.exit("usage: page_check.py <page folder> check [options]")
    sys.exit(check(sys.argv[1], sys.argv[3:]))
