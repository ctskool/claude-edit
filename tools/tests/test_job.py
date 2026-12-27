"""Waiting for a long command ends when it ends, however it ends."""
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "templates/charcoal/build_kit"))
import job  # noqa: E402

TOOL = ROOT / "templates/charcoal/build_kit/job.py"


@pytest.fixture
def run(tmp_path):
    env = {**os.environ, "TEMP": str(tmp_path), "TMP": str(tmp_path), "TMPDIR": str(tmp_path), "PYTHONIOENCODING": "utf-8"}
    env.pop("CLAUDE_EDIT_JOBS", None)

    def go(*args, **more):
        return subprocess.run([sys.executable, "-B", str(TOOL), *map(str, args)], capture_output=True, text=True, encoding="utf8", env={**env, **more}, cwd=tmp_path, timeout=60)
    go.home = tmp_path
    yield go
    for f in tmp_path.glob("claude-edit-jobs/*/*/job.json"):
        go("stop", f.parent.name)


def py(code):
    return ["--", sys.executable, "-c", code]


def last(p):
    return p.stdout.strip().splitlines()[-1]


def state(run, name):
    return json.loads(next(run.home.glob(f"claude-edit-jobs/*/{name}/job.json")).read_bytes())


def test_finished_and_failed_keep_their_exit(run):
    began = time.time()
    assert run("start", "a", *py("import time; print('one'); time.sleep(1); print('two')")).returncode == 0
    assert time.time() - began < 1.5 or os.environ.get("CI")
    p = run("wait", "a")
    assert p.returncode == 0 and last(p).startswith("FINISHED a: exit 0") and "one\ntwo\n" in p.stdout
    run("start", "b", *py("import sys; print('no such scene', file=sys.stderr); sys.exit(3)"))
    p = run("wait", "b")
    assert p.returncode == 3 and last(p).startswith("FAILED b: exit 3") and "no such scene" in p.stdout
    run("start", "c", "--", "no-such-program-here")
    p = run("wait", "c")
    assert p.returncode == 127 and "could not start" in p.stdout and last(p).startswith("FAILED c")
    assert run("wait", "a").returncode == 0                # asking again gives the same answer


def test_a_cancelled_job_ends_every_wait(run):
    run("start", "a", *py("import subprocess,sys,time; subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)']); print('up',flush=True); time.sleep(60)"))
    got = []
    t = threading.Thread(target=lambda: got.append(run("wait", "a")))
    t.start()
    time.sleep(1)
    began = time.time()
    p = run("stop", "a")
    t.join(20)
    assert p.returncode == 0 and got[0].returncode == 130 and last(got[0]).startswith("CANCELLED a") and time.time() - began < 15
    assert run("start", "a", *py("print('again')")).returncode == 0 and run("wait", "a").returncode == 0


def test_a_killed_job_ends_the_wait(run):
    psutil = pytest.importorskip("psutil")
    run("start", "a", *py("import time; time.sleep(60)"))
    got = []
    t = threading.Thread(target=lambda: got.append(run("wait", "a")))
    t.start()
    time.sleep(1)
    keeper = psutil.Process(state(run, "a")["pid"])
    kids = keeper.children(recursive=True)
    keeper.kill()
    for k in kids:
        k.kill()
    t.join(15)
    assert got[0].returncode == 137 and last(got[0]).startswith("KILLED a")


def test_killing_only_the_command_is_a_failure(run):
    psutil = pytest.importorskip("psutil")
    run("start", "a", *py("import time; time.sleep(60)"))
    for k in psutil.Process(state(run, "a")["pid"]).children(recursive=True):
        k.kill()
    p = run("wait", "a")
    assert p.returncode != 0 and last(p).startswith("FAILED a")


def test_a_wait_comes_back_before_its_own_limit(run):
    run("start", "a", *py("import time; print('drawing 3 of 9', flush=True); time.sleep(60)"))
    began = time.time()
    p = run("wait", "a", "--for", 1)
    assert p.returncode == 75 and last(p).startswith("STILL RUNNING a") and "drawing 3 of 9" in last(p) and time.time() - began < 10
    assert "running" in run("list").stdout
    second = run("start", "a", *py("print(1)"))
    assert second.returncode == 1 and "running already" in second.stderr


def test_several_jobs_and_a_name_nobody_started(run):
    run("start", "a", *py("print(1)"))
    run("start", "b", *py("import sys; sys.exit(4)"))
    p = run("wait", "a", "b")
    assert p.returncode == 4 and "FINISHED a" in p.stdout and "FAILED b" in p.stdout
    p = run("wait", "typo")
    assert p.returncode == 2 and last(p).startswith("NO SUCH JOB: typo")
    assert run("start", "../out", *py("print(1)")).returncode == 1


def test_switched_off_it_runs_right_there(run):
    began = time.time()
    run("start", "a", *py("import time; time.sleep(1)"), CLAUDE_EDIT_JOBS="0")
    assert time.time() - began >= 1
    assert last(run("wait", "a")).startswith("FINISHED a")


@pytest.mark.parametrize("without", [False, True])
def test_stopping_leaves_the_shared_still_server(monkeypatch, without):
    psutil = pytest.importorskip("psutil")
    child = "import subprocess,sys,time; p=subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)','stills_server.mjs']); q=subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)']); print(p.pid,q.pid,flush=True); time.sleep(60)"
    p = subprocess.Popen([sys.executable, "-c", child], stdout=subprocess.PIPE, text=True)
    server, other = map(int, p.stdout.readline().split())
    try:
        with monkeypatch.context() as m:
            if without:
                m.setitem(sys.modules, "psutil", None)
            job.end_command(p)
        psutil.wait_procs([psutil.Process(other)] if psutil.pid_exists(other) else [], timeout=5)
        assert psutil.pid_exists(server) and not psutil.pid_exists(other)
    finally:
        for pid in (server, other):
            if psutil.pid_exists(pid):
                psutil.Process(pid).kill()
        p.stdout.close()


# ---- what the pages for writers and reviewers teach ----
def test_the_pages_teach_one_way_to_wait():
    kit, skill = ROOT / "templates/charcoal/build_kit", ROOT / ".claude"
    brief = (kit / "BUILD-BRIEF.md").read_text(encoding="utf8")
    assert "$J start <id>-X-check --" in brief and "$J wait <id>-X-check" in brief and brief.count("Never wait with") == 1
    for page in (kit / "REVIEW-BRIEF.md", skill / "agents/scene-writer.md"):
        assert "job.py" in page.read_text(encoding="utf8")
    for page in (kit / "BUILD-BRIEF.md", kit / "REVIEW-BRIEF.md", skill / "agents/scene-writer.md", skill / "agents/stills-reviewer.md", skill / "skills/claude-edit/long.md"):
        text = page.read_text(encoding="utf8")
        assert "tail -n" not in text and "Start-Sleep" not in text and "sleep 5" not in text


def test_serious_faults_are_fixed_before_the_link_and_taste_is_not():
    faults = ("wrong or black picture", "wrong number or a false claim", "private data", "covered or cut off", "his face vanishing", "broken sound or a broken cut")
    lead = (ROOT / ".claude/skills/claude-edit/long.md").read_text(encoding="utf8")
    review = (ROOT / "templates/charcoal/build_kit/REVIEW-BRIEF.md").read_text(encoding="utf8")
    for text in (lead, review):
        assert all(f in text for f in faults) and "at most three changes" in text and "or none" in text
    assert "Serious faults are fixed before he gets the link" in lead and "Taste never delays his first look" in lead
    assert "It never delays his first look" not in lead            # the old rule let a black picture through as well
    for tool in ("review_set.py", "chapter_check.py"):
        assert tool in lead and (ROOT / "templates/charcoal/build_kit" / tool).is_file()
