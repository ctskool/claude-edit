"""Looking how busy the still server is (tools/browser_budget.py) must not keep it open."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import pytest

ROOT = Path(__file__).resolve().parents[2]
SERVER = ROOT / "templates/charcoal/build_kit/stills_server.mjs"
sys.path.insert(0, str(ROOT / "tools"))
import browser_budget                                           # noqa: E402


@pytest.mark.parametrize("looks", [True, False])
def test_a_look_is_no_use(tmp_path, monkeypatch, looks):
    monkeypatch.setattr(browser_budget.tempfile, "gettempdir", lambda: str(tmp_path))
    state = tmp_path / "claude-edit-stills/x.json"
    state.parent.mkdir()
    env = {**os.environ, "CLAUDE_EDIT_STILLS_IDLE_S": "4", "CLAUDE_EDIT_STILLS_BROWSERS": "1"}
    p = subprocess.Popen(["node", str(SERVER), str(state)], env=env, stdin=subprocess.DEVNULL)
    try:
        end = time.time() + 20
        while not state.exists() and time.time() < end:
            time.sleep(.05)
        at, t = json.loads(state.read_text()), time.time()
        import http.client
        while p.poll() is None and time.time() - t < 14:
            if looks:
                assert browser_budget.stills() == (0, 0)
            else:                                               # an ordinary caller asking the same thing does keep it open
                c = http.client.HTTPConnection("127.0.0.1", at["port"], timeout=2)
                c.request("GET", "/status", headers={"x-stills": at["token"]})
                c.getresponse().read()
                c.close()
            time.sleep(.3)
        assert (p.poll() is not None) is looks
    finally:
        if p.poll() is None:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True) if os.name == "nt" else p.kill()
        p.wait(20)
