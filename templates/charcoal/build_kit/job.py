#!/usr/bin/env python3
"""Run a long command beside your work, and wait for it in a way that always ends.

  python -B templates/charcoal/build_kit/job.py start NAME -- <command...>    starts it and comes back at once
  python -B templates/charcoal/build_kit/job.py wait NAME [NAME ...]          comes back the moment it ends, however it ends
  python -B templates/charcoal/build_kit/job.py stop NAME                     ends it
  python -B templates/charcoal/build_kit/job.py list                          what ran here lately

`wait` prints the end of the output and then one last line that begins with one of these words:
  FINISHED       exit 0
  FAILED         any other exit; `wait` leaves with the same number
  CANCELLED      somebody used `stop`
  KILLED         its process is gone and left no result: stopped from outside, or the computer restarted
  STILL RUNNING  nothing ended within 100 s (--for changes that), so that a tool with a time limit never cuts the wait off.
                 Do something else, or run the same line again. Exit 75.

Use it for anything that may take over a minute. Never tail, grep, sleep or look for a file in a loop: those go on when the job is gone.
Names are shared by everybody in this editor folder, so put the project and the chapter in: my-video-B-set.
CLAUDE_EDIT_JOBS=0: `start` runs the command right there and comes back when it is done.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[3]
LOOK = .15                                                # seconds between two looks at a running job
CANCELLED, KILLED, RUNNING = 130, 137, 75


def home():
    """Outside the project: a job is about this computer, and the pictures and checks it makes have their own folders."""
    return Path(tempfile.gettempdir()) / "claude-edit-jobs" / hashlib.sha256(str(ROOT).lower().encode("utf8")).hexdigest()[:12]


def folder(name):
    if not re.fullmatch(r"[A-Za-z0-9][\w.-]{0,79}", name):
        sys.exit(f"a job name is made of letters, digits, - and _ , not {name!r}")
    return home() / name


def write(path, data):
    tmp = path.with_name(f"{path.name}.{os.getpid()}")
    tmp.write_text(json.dumps(data), encoding="utf8")
    for _ in range(50):
        try:
            return os.replace(tmp, path)
        except PermissionError:                           # Windows: somebody is reading the old one
            time.sleep(.02)
    os.replace(tmp, path)


def load(path):
    for _ in range(5):
        try:
            return json.loads(path.read_bytes())
        except PermissionError:
            time.sleep(.02)
        except (OSError, ValueError):
            return {}
    return {}


class Held:
    """The one sign of life: a lock the job's keeper holds. The system lets go of it when the keeper ends, by any way."""
    def __init__(self, path):
        self.path, self.file = path, None

    def take(self):
        f = open(self.path, "a+b")
        try:
            if os.name == "nt":
                import msvcrt
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            f.close()
            return False
        self.file = f
        return True

    def drop(self):
        if self.file:
            self.file.close()
            self.file = None


def running(name):
    lock = Held(folder(name) / "alive")
    if not lock.path.exists():
        return False
    free = lock.take()
    lock.drop()
    return not free


# ---- the keeper: one small process beside each command ----
def family(top):
    """What end_command() needs when psutil is missing, from the system's own list: the command and what it started, without the still server."""
    if os.name == "nt":
        ask = ["powershell", "-NoProfile", "-Command", "Get-CimInstance Win32_Process | ForEach-Object { '{0} {1} {2} {3}' -f "
               "$_.ProcessId, $_.ParentProcessId, $_.CreationDate.Ticks, (\"$($_.CommandLine)\" -replace '\\s+', ' ') }"]
        flags = {"creationflags": subprocess.CREATE_NO_WINDOW}
    else:
        ask, flags = ["ps", "-A", "-ww", "-o", "pid=", "-o", "ppid=", "-o", "args="], {}
    try:
        text = subprocess.run(ask, capture_output=True, stdin=subprocess.DEVNULL, timeout=20, **flags).stdout.decode("utf8", errors="replace")
    except (OSError, subprocess.SubprocessError):
        return [top]
    rows = {}
    for line in text.splitlines():
        if found := re.match(r"\s*(\d+)\s+(\d+)\s+(?:(\d{15,}) )?(.*)", line):
            rows[int(found[1])] = int(found[2]), int(found[3] or 0), found[4]
    mine, todo = [], [top]
    while todo:
        pid = todo.pop()
        born = rows.get(pid, (0, 0, ""))[1]
        mine.append(pid)                                  # Windows gives numbers out again: a child is never older than its parent
        todo += [p for p, (parent, when, what) in rows.items() if parent == pid and p not in mine and when >= born and "stills_server.mjs" not in what]
    return mine


def end_command(process):
    """The command and what it started, except the still taker's server: others are using that."""
    try:
        import psutil
        mine, todo = [], [psutil.Process(process.pid)]
        while todo:
            p = todo.pop()
            try:
                if any(part.endswith("stills_server.mjs") for part in p.cmdline()):
                    continue
                todo += p.children()
                mine.append(p)
            except psutil.Error:
                pass
        for p in mine:
            try:
                p.kill()
            except psutil.Error:
                pass
    except ImportError:
        for pid in family(process.pid):
            try:
                os.kill(pid, getattr(signal, "SIGKILL", signal.SIGTERM))
            except OSError:
                pass
    except Exception:                                     # it is gone already
        pass
    if process.poll() is None:
        process.kill()
    process.wait()


def keep(name, run):
    at = folder(name)
    job = load(at / "job.json")
    lock = Held(at / "alive")
    end = time.time() + 5
    while not lock.take():                                # a `wait` may be looking this very moment
        if time.time() > end:
            return 1
        time.sleep(.02)
    result = {"run": run}
    with open(at / f"{run}.log", "ab") as log:
        env = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}
        flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
        try:
            process = subprocess.Popen(job["command"], cwd=job["cwd"], env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log, **flags)
        except OSError as error:
            log.write(f"could not start: {error}\n".encode("utf8"))
            result["exit"] = 127
        else:
            write(at / "job.json", {**job, "ready": True, "pid": os.getpid()})
            while process.poll() is None:
                if (at / f"{run}.stop").exists():
                    end_command(process)
                    result["cancelled"] = True
                    break
                time.sleep(LOOK)
            result["exit"] = process.returncode
    result["seconds"] = round(time.time() - job["started"], 1)
    write(at / f"{run}.end", result)
    lock.drop()
    return 0


# ---- what people type ----
def start(name, command):
    at = folder(name)
    at.mkdir(parents=True, exist_ok=True)
    first = Held(at / "starting")
    if not first.take() or running(name):
        first.drop()
        print(f"{name} is running already. Wait for it, or stop it first: python -B templates/charcoal/build_kit/job.py stop {name}", file=sys.stderr)
        return 1
    try:
        for old in [*at.glob("*.log"), *at.glob("*.end"), *at.glob("*.stop")]:
            try:
                old.unlink()
            except OSError:
                pass
        run = f"{time.time_ns():x}"
        job = {"run": run, "name": name, "command": command, "cwd": os.getcwd(), "started": time.time()}
        write(at / "job.json", job)
        me = [sys.executable, "-B", str(Path(__file__).resolve()), "--keep", name, run]
        if os.environ.get("CLAUDE_EDIT_JOBS") == "0":
            subprocess.run(me)
        else:
            flags = {"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
            keeper = subprocess.Popen(me, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **flags)
            end = time.time() + 20
            while not (load(at / "job.json").get("ready") or (at / f"{run}.end").exists()):
                if keeper.poll() is not None or time.time() > end:
                    print(f"{name} could not be started. Run the command itself to see why.", file=sys.stderr)
                    return 1
                time.sleep(.02)
    finally:
        first.drop()
    print(f"started {name}. When you need its result: job.py wait {name}")
    return 0


def tail(path, lines):
    try:
        with open(path, "rb") as f:
            f.seek(max(0, path.stat().st_size - 20000))
            text = f.read().decode("utf8", errors="replace")
    except OSError:
        return []
    return [x.rstrip() for x in text.splitlines() if x.strip()][-lines:]


def wait(names, longest, lines):
    names = list(dict.fromkeys(names))
    jobs = {n: load(folder(n) / "job.json") for n in names}
    if unknown := [n for n in names if not jobs[n].get("run")]:
        print(f"NO SUCH JOB: {', '.join(unknown)}. `job.py list` shows the ones that ran here.")
        return 2
    end, code, left = time.time() + longest, 0, list(names)

    def over(n):
        """(word, exit, rest of the last line) once the job is over, else None."""
        job, at = jobs[n], folder(n)
        now = load(at / "job.json")
        if now.get("run") == job["run"] and running(n):
            return None
        result = load(at / f"{job['run']}.end")
        took = f"after {result.get('seconds', 0):.0f} s"
        if result.get("cancelled"):
            return "CANCELLED", CANCELLED, f"{took}, by job.py stop"
        if result:
            c = result["exit"]
            return ("FINISHED" if c == 0 else "FAILED"), c, f"exit {c} {took}"
        if now.get("run") != job["run"]:
            return "KILLED", KILLED, "somebody started another job under this name"
        return "KILLED", KILLED, "its process is gone and left no result. Start it again if you still need it"

    while left:
        for n in list(left):
            if not (what := over(n)):
                continue
            left.remove(n)
            log = folder(n) / f"{jobs[n]['run']}.log"
            for x in tail(log, lines):
                print(x)
            print(f"{what[0]} {n}: {what[2]}. All its output: {log}", flush=True)
            code = code or (what[1] if 0 <= what[1] < 256 else 1)
        if left and time.time() > end:
            for n in left:
                last = tail(folder(n) / f"{jobs[n]['run']}.log", 1)
                print(f"STILL RUNNING {n}: {time.time() - jobs[n]['started']:.0f} s so far." + (f" Its last line: {last[0][:200]}." if last else "")
                      + " Do something else, or run the same wait again.")
            return RUNNING
        if left:
            time.sleep(LOOK)
    return code


def stop(name):
    job = load(folder(name) / "job.json")
    if not job.get("run") or not running(name):
        print(f"{name} is not running.")
        return 0
    (folder(name) / f"{job['run']}.stop").touch()
    return 0 if wait([name], 30, 3) in (CANCELLED, 0) else 1


def listing():
    rows = sorted((load(p) for p in home().glob("*/job.json")), key=lambda j: j.get("started", 0))
    for j in rows[-30:]:
        result = load(folder(j["name"]) / f"{j['run']}.end")
        state = ("running" if running(j["name"]) else "cancelled" if result.get("cancelled") else f"exit {result['exit']}" if result else "killed")
        print(f"{time.strftime('%H:%M:%S', time.localtime(j['started']))}  {j['name']:<28} {state:<10} {subprocess.list2cmdline(j['command'])[:120]}")
    if not rows:
        print("nothing ran here")
    return 0


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["--keep"]:
        return keep(argv[1], argv[2])
    command = argv[argv.index("--") + 1:] if "--" in argv else []
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=("start", "wait", "stop", "list"))
    ap.add_argument("names", nargs="*")
    ap.add_argument("--for", dest="longest", type=float, default=100, help="wait: seconds before it says STILL RUNNING (default 100)")
    ap.add_argument("--lines", type=int, default=12, help="wait: how much of the output's end to show (default 12)")
    a = ap.parse_args(argv[:argv.index("--")] if "--" in argv else argv)
    if a.what == "list":
        return listing()
    if a.what == "start":
        if len(a.names) != 1 or not command:
            ap.error("job.py start NAME -- <command...>")
        return start(a.names[0], command)
    if not a.names:
        ap.error(f"job.py {a.what} NAME")
    if a.what == "stop":
        return max(stop(n) for n in a.names)
    return wait(a.names, a.longest, a.lines)


if __name__ == "__main__":
    sys.exit(main())
