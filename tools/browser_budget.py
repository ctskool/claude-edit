"""One budget of browsers for this computer, shared by the three jobs that open many of them.

First come the stills somebody waits for (stills_server.mjs), then the page checks (layout_shards.py), then drawing ahead
(long_warm.py). A still never asks: it takes what it needs. A page check takes what the stills leave. Drawing goes on at full
speed while nobody waits for a still and it fits beside the page checks. Otherwise it goes slow: all its browsers stand still
between two frames most of the time, and draw in short turns that add up to SHARE browsers. (Not fewer browsers: HyperFrames
hands each one its own frames, and those of a browser that stands still for good would never come.) Nothing is stopped or
drawn twice. Measured 2026-12-24 with six picture jobs open all the time: stills took as long with a share of 1, 2 or 3 as
without drawing (202 jobs, give or take 12%) and three times as long beside drawing at full speed. A share of 2 drew 19 frames a
second, 3 no more than that, full speed with nobody else 55. Before, drawing stood still, once for most of 26 minutes.

There is no list of who holds what that a crash could leave wrong:
  stills   are asked from the running still servers (/status). A server that is gone does not answer: nobody waits.
  checks   hold one system lock per browser (layout_shards.lanes_for). The system lets go of it when the process ends.
  drawing  holds nothing here. There is one at a time, under tools/gpu_lock.py.

  python -B tools/browser_budget.py        who has how many now
  CLAUDE_EDIT_BROWSER_BUDGET=0             nobody looks at the others, as before
  CLAUDE_EDIT_BROWSERS=n                   browsers for all three together (default: half the processors)
  CLAUDE_EDIT_WARM_SHARE=n                 browsers' worth of drawing while others work (0: it stands still then)
"""
import contextlib
import http.client
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time

STILLS_MOST = 7                  # browsers one still server opens at most (stills_server.mjs)
CHECKS_LEAST = 2                 # a page check never gets fewer than this because of stills
LOOK = .4                        # seconds between two looks while something is drawn
CALM = 3                         # looks in a row that must find room before drawing goes on at full speed
SHARE = 2                        # browsers' worth of drawing that is always left
TELL, AGAIN = 10., 60.           # seconds of going slow before the log says so, and between two such lines


def on():
    return os.environ.get("CLAUDE_EDIT_BROWSER_BUDGET") != "0"


def total():
    n = os.environ.get("CLAUDE_EDIT_BROWSERS", "")
    return int(n) if n.isdigit() and int(n) else max(4, (os.cpu_count() or 1) // 2)


def share():
    n = os.environ.get("CLAUDE_EDIT_WARM_SHARE", "")
    return int(n) if n.isdigit() else SHARE


def running(pid):
    try:
        import psutil
        return psutil.pid_exists(int(pid))
    except (ImportError, TypeError, ValueError):
        return True


def stills():
    """(browsers taking stills, pages that wait for one), over every still server on this computer."""
    busy = waiting = 0
    for state in (Path(tempfile.gettempdir()) / "claude-edit-stills").glob("*.json"):
        try:
            at = json.loads(state.read_bytes())
            if not running(at["pid"]):           # Windows takes two seconds to refuse a port nobody listens on
                continue
            c = http.client.HTTPConnection("127.0.0.1", at["port"], timeout=1)
            try:
                c.request("GET", "/status", headers={"x-stills": at["token"], "x-look": "1"})     # x-look: this is no use of it
                now = json.loads(c.getresponse().read())
            finally:
                c.close()
            busy, waiting = busy + int(now["busy"]), waiting + int(now["waiting"])
        except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException):
            continue
    return busy, waiting


def held(slot):
    """Does a process hold this system lock (edit_files.exclusive)? Only looks: taking it would make a check miss it."""
    try:
        with open(slot, "rb", buffering=0) as f:
            if os.name == "nt":
                f.read(1)                        # refused while another process has the first byte locked
            else:
                import fcntl
                fcntl.flock(f.fileno(), fcntl.LOCK_SH | fcntl.LOCK_NB)
        return False
    except FileNotFoundError:
        return False
    except OSError:
        return True


def checks():
    """Browsers that page checks have open."""
    return sum(held(p) for p in (Path(tempfile.gettempdir()) / "claude-edit-layout-lanes").glob("*"))


def for_checks():
    """How many browsers a page check that starts now may open."""
    if not on():
        return 99
    return max(CHECKS_LEAST, total() - min(STILLS_MOST, sum(stills())))


def room(browsers):
    """None when that many browsers can draw now, else what they give way to."""
    if not on():
        return None
    if any(stills()):
        return "stills"
    return "page checks" if (n := checks()) and n + browsers > total() else None


class Turn:
    """Watches for a drawing process. While `gate` exists render_fast.mjs starts no frame and wait() does not return. With no
    room it is there most of the time: of as many looks as there are browsers, all but SHARE. The file goes with this
    process's project folder, and a frame is never held longer than a while. `say` gets a line when it goes slow for long."""

    def __init__(self, gate, browsers, say=None):
        self.gate, self.browsers, self.say = Path(gate), browsers, say
        self.why = self.shut = None              # what it goes slow for; since when the gate is there
        self.gave = {}                           # seconds at the gate, by reason
        self.since = self.told = self.turn = 0
        self.over = threading.Event()
        self.thread = threading.Thread(target=self.watch, daemon=True)
        if self.gate.exists():                   # left by a process that had this number before
            self.why, self.since, self.shut = "nobody", time.monotonic(), time.monotonic()
            self.free()
        if on():
            with contextlib.suppress(Exception):
                self.look()
            self.thread.start()

    def look(self, calm=0):
        why = room(self.browsers)
        if why:
            if not self.why:
                self.since = time.monotonic()
            if self.shut and why != self.why:
                self.bank()
            self.why, calm = why, 0
            self.next()
            self.tell()
        elif self.why:
            calm += 1
            if calm >= CALM:
                self.free()
            else:
                self.next()
        return calm

    def next(self):
        """The next turn. They run on through short pauses of the others and from one time to the next: starting again with the
        still ones each time would leave less than the share when stills come in bursts."""
        if self.turn % self.browsers < self.browsers - share():
            self.close()
        else:
            self.open()
        self.turn += 1

    def close(self):
        if not self.shut:
            self.gate.touch()
            self.shut = time.monotonic()

    def bank(self):
        now = time.monotonic()
        self.gave[self.why] = self.gave.get(self.why, 0) + now - self.shut
        self.shut = now

    def open(self):
        """Windows does not delete a file another program has open (a virus scanner): then the next look tries again."""
        if self.shut:
            try:
                self.gate.unlink(missing_ok=True)
            except OSError:
                return False
            self.bank()
            self.shut = None
        return True

    def free(self):
        """Draw on at full speed."""
        if self.why and self.open():
            self.why = None

    def tell(self):
        now = time.monotonic()
        if self.say and now - self.since >= TELL and now - self.told >= AGAIN:
            self.told = now
            what = "{} browsers taking stills, {} pages waiting".format(*stills()) if self.why == "stills" else f"{checks()} browsers in page checks"
            self.say(f"gives way to {self.why} for {now - self.since:.0f} s now ({what}), "
                     + (f"draws at {min(share(), self.browsers)}/{self.browsers} speed" if share() else "stands still"))

    def watch(self):
        calm = 0
        while not self.over.wait(LOOK):
            try:
                calm = self.look(calm)
            except Exception:                    # noqa: BLE001 - who else works is a courtesy: on any doubt, draw on
                self.free()

    def wait(self):
        while self.shut and not self.over.is_set():
            time.sleep(.1)

    def given(self):
        """Seconds spent standing still so far."""
        return sum(self.gave.values()) + (time.monotonic() - shut if (shut := self.shut) else 0)

    def summary(self):
        """What it gave way to, for the last line of a chapter; empty when hardly anything."""
        parts = [f"{s:.0f} s for {why}" for why, s in sorted(self.gave.items(), key=lambda r: -r[1]) if s >= 1]
        return f"{self.given():.0f} s of it giving way: " + ", ".join(parts) if parts else ""

    def stop(self):
        self.over.set()
        if self.thread.is_alive():
            self.thread.join()
        self.free()


def main():
    busy, waiting = stills()
    print(f"{total()} browsers in all" + ("" if on() else " (switched off)"))
    print(f"stills: {busy} working, {waiting} pages waiting\npage checks: {checks()}\na page check that starts now: up to {for_checks()}")
    for n in (6, 4):
        print(f"drawing with {n}: " + (f"gives way to {why}, {share()}/{n} speed" if (why := room(n)) else "full speed"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
