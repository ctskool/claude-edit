"""One heavy job at a time across sessions and agents: transcription, cut-outs, renders (long-form, 4K finals, and since
2026-11-16 every review render from tools/beat_render/run.py; `--no-queue` skips it for the player's native-size beat).

  python tools/gpu_lock.py run --who "hook2 review render" -- python tools/beat_review/review.py ...
  python tools/gpu_lock.py status
  python tools/gpu_lock.py hold --who "..."     # take it with no command (release with: release)
  python tools/gpu_lock.py release

The lock is a folder (mkdir is atomic on every OS) holding owner.json. A holder whose process is gone is stale and is
cleared, so a crashed job never blocks the queue. `run` waits, checking every 5 s, and says who it is waiting for.
A renderer takes it in-process with `with gpu_lock.held(who):` (the long-form renderers do).

A holder whose owner.json says "yields" (a short's final candidate, tools/beat_review/prefinal.py) gives the lock up to
anyone who waits. Only then does a waiter write work/.gpu-lock-waiters/<pid>.json and check every 0.5 s, so the
holder can see it and stop. With no yielding holder nothing here changes.
"""
import argparse, contextlib, json, os, subprocess, sys, time
from pathlib import Path


def _queue_root():
    """Share the original editor's GPU queue only on a paired installation."""
    root = Path(__file__).resolve().parents[1]
    try:
        (root / ".claude-edit-pair.json").lstat()
    except FileNotFoundError:
        return root  # This helper also ships on its own.
    if __package__:
        from .editor_route import legacy_root
    else:
        from editor_route import legacy_root
    return legacy_root(root) or root


LOCK = _queue_root() / "work" / ".gpu-lock"
WAITERS = LOCK.with_name(".gpu-lock-waiters")  # only while a yielding holder has the lock
UNSIGNED_SECONDS = 60  # signing takes milliseconds
ENV = "CLAUDE_EDIT_GPU_LOCK"  # set for everything that runs under the lock, so a renderer started by `run` does not wait for its own parent


def alive(pid):
    if not pid:
        return False
    if os.name == "nt":
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
        return str(pid) in out
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def owner():
    try:
        return json.loads((LOCK / "owner.json").read_text(encoding="utf8"))
    except (OSError, ValueError):
        return None


def unsigned():
    """A job that died between taking the lock and signing it left an empty folder: nobody holds it and nobody will release it.
    True when that was cleared. rmdir refuses a folder that got its owner.json in the meantime."""
    try:
        if time.time() - LOCK.stat().st_mtime < UNSIGNED_SECONDS:
            return False
        LOCK.rmdir()
        return True
    except OSError:
        return False


def mark_waiting(pid, who):
    """Tells a yielding holder that this job waits. Removed with unmark_waiting as soon as it has the lock, or gives up."""
    WAITERS.mkdir(parents=True, exist_ok=True)
    (WAITERS / f"{pid}.json").write_text(json.dumps({"who": who, "pid": pid, "since": time.strftime("%H:%M:%S")}), encoding="utf8")


def unmark_waiting(pid):
    (WAITERS / f"{pid}.json").unlink(missing_ok=True)


def take(who, pid):
    waited = 0
    marked = False
    try:
        while True:
            try:
                LOCK.mkdir(parents=True)
                (LOCK / "owner.json").write_text(json.dumps({"who": who, "pid": pid, "since": time.strftime("%H:%M:%S")}), encoding="utf8")
                return
            except FileExistsError:
                o = owner()
                if o is None and unsigned():
                    print("gpu_lock: clearing a lock nobody signed", file=sys.stderr)
                    continue
                if o and not alive(o.get("pid")):
                    print(f"gpu_lock: clearing a stale lock from {o.get('who')!r}", file=sys.stderr)
                    release()
                    continue
                if waited % 300 == 0:
                    print(f"gpu_lock: waiting for {o.get('who') if o else 'another job'} (since {o.get('since') if o else '?'})", file=sys.stderr)
                if o and o.get("yields"):  # a final candidate holds it and stops for us: say so, and look again soon
                    if not marked:
                        mark_waiting(pid, who)
                        marked = True
                    time.sleep(0.5)
                    waited += 0.5
                    continue
                time.sleep(5)
                waited += 5
    finally:
        if marked:
            unmark_waiting(pid)


@contextlib.contextmanager
def nudge(who):
    """For a render that skips the queue (`run.py --no-queue`): it never waits, but a yielding holder still stops for it.
    Does nothing unless a yielding holder has the lock as it starts."""
    o = owner()
    if not (o and o.get("yields") and alive(o.get("pid"))):
        yield
        return
    mark_waiting(os.getpid(), who)
    try:
        yield
    finally:
        unmark_waiting(os.getpid())


def release():
    (LOCK / "owner.json").unlink(missing_ok=True)
    try:
        LOCK.rmdir()
    except OSError:
        pass


@contextlib.contextmanager
def held(who):
    """For a renderer to take the lock itself: `with gpu_lock.held("long-form render 1110-slop"): ...`.
    Passes straight through when this process already runs under the lock (`gpu_lock.py run`, or an outer held())."""
    if os.environ.get(ENV):
        yield
        return
    take(who, os.getpid())
    os.environ[ENV] = str(os.getpid())
    try:
        yield
    finally:
        os.environ.pop(ENV, None)
        release()


class Hold:
    """The lock as held() takes it, but given back as soon as nothing left in the job starts a browser or a GPU encode
    (release), and taken again, waiting its turn like anyone, if a later stage needs one (take). From scoped() only.
    Under an outer holder (`gpu_lock.py run`, an outer held(), a prefinal step) both do nothing: the outer job owns the lock."""

    def __init__(self, who):
        self.who = who
        self.outer = bool(os.environ.get(ENV))
        self.mine = False
        self.since = None
        self.held_s = 0.0
        self.waited_s = 0.0
        self.takes = 0
        self.released_at = []  # what the job was doing each time it let go early

    def take(self):
        if self.outer or self.mine:
            return
        started = time.perf_counter()
        take(self.who, os.getpid())
        self.since = time.perf_counter()
        self.waited_s += self.since - started
        self.takes += 1
        self.mine = True
        os.environ[ENV] = str(os.getpid())

    def release(self, at=None):
        if not self.mine:
            return
        self.mine = False
        os.environ.pop(ENV, None)
        self.held_s += time.perf_counter() - self.since
        if at:
            self.released_at.append(at)
        o = owner()
        if o and o.get("pid") == os.getpid():  # never someone else's: only the folder this process made goes
            for attempt in range(20):  # Windows refuses the unlink while a waiter is reading owner.json (WinError 32): look again shortly
                try:
                    release()
                    return
                except PermissionError:
                    time.sleep(0.05)
            release()

    def record(self):
        return {"outer": self.outer, "held_s": round(self.held_s + (time.perf_counter() - self.since if self.mine else 0), 2),
                "waited_s": round(self.waited_s, 2), "takes": self.takes, "released_early_at": self.released_at}


@contextlib.contextmanager
def scoped(who):
    """held(), with a Hold the job can give back early and take again. Leaves the lock free on the way out, whatever happened."""
    hold = Hold(who)
    hold.take()
    try:
        yield hold
    finally:
        hold.release()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["run", "status", "hold", "release"])
    ap.add_argument("--who", default="")
    ap.add_argument("--pid", type=int, help="hold: the process the lock belongs to (default: this shell's parent)")
    argv = sys.argv[1:]
    cut = argv.index("--") if "--" in argv else len(argv)
    a = ap.parse_args(argv[:cut])
    a.cmd = argv[cut + 1:]
    if a.action == "status":
        o = owner()
        print(f"held by {o['who']!r} since {o['since']} (pid {o['pid']}, {'running' if alive(o['pid']) else 'gone'})" if o else "free")
        return 0
    if a.action == "release":
        release()
        return 0
    if a.action == "hold":
        take(a.who or "held by hand", a.pid or os.getppid())
        print("held")
        return 0
    cmd = a.cmd
    if not cmd:
        sys.exit("run needs a command after --")
    take(a.who or " ".join(cmd)[:80], os.getpid())
    try:
        return subprocess.run(cmd, env={**os.environ, ENV: str(os.getpid())}).returncode
    finally:
        release()


if __name__ == "__main__":
    sys.exit(main())
