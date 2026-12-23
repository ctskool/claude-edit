"""The newer speed switches: on by default on Windows, where they were measured, off on every other system, and 1 and 0 always decide.
Each is asked in a process of its own that takes itself for another system. Nothing else of that system is imitated."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from conftest import SWITCHES

ROOT = Path(__file__).resolve().parents[2]
ASK = """
import importlib.util, json, pathlib, re, sys
root = pathlib.Path(sys.argv[1])
kit = root / "templates/charcoal/build_kit"
sys.path[:0] = [str(kit), str(root / "tools"), str(root)]
def load(name):                      # tools/ has a footage.py too
    spec = importlib.util.spec_from_file_location("kit_" + name, kit / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
footage = load("footage")
import face_retime, face_track, layout_shards, long_evidence, look_partial, look_player, page_check, render_slices, stills
from tools.cut_review import core
sys.platform = sys.argv[2]
def line(file, name):                # a switch that is read in the middle of something bigger: only its own expression
    found = re.findall(r'os\\.environ\\.get\\("%s".*?\\) [!=]= "0"' % name, (root / file).read_text("utf8"))
    assert len(found) == 1, (file, name, found)
    import os
    return eval(found[0]) == ("!=" in found[0])
print(json.dumps({
    "RAWCUT_AHEAD": line("tools/cut_review/server.py", "RAWCUT_AHEAD"),
    "FACE_REUSE": line("templates/charcoal/build_kit/new_project.py", "FACE_REUSE"),
    "CLIP_REUSE": line("templates/charcoal/build_kit/tools/make_clips.py", "CLIP_REUSE"),
    "CLAUDE_EDIT_FAST_STILLS": stills.fast(),
    "CLAUDE_EDIT_LAYOUT_SPLIT": not layout_shards.off("CLAUDE_EDIT_LAYOUT_SPLIT"),
    "CLAUDE_EDIT_LAYOUT_SEEN": not layout_shards.off("CLAUDE_EDIT_LAYOUT_SEEN"),
    "CLAUDE_EDIT_FINAL_CANDIDATE": long_evidence.candidates_on(),
    "CLAUDE_EDIT_PAGE_CHECK": not page_check.switched_off("CLAUDE_EDIT_PAGE_CHECK"),
    "CLAUDE_EDIT_PAGE_CHECK_MEMORY": not page_check.switched_off("CLAUDE_EDIT_PAGE_CHECK_MEMORY"),
    "CLAUDE_EDIT_FOOTAGE_PROXY": not footage.off(),
    "LOOK_PARTIAL": look_partial.enabled(),
    "LOOK_DIRECT_PICTURE": look_player.direct_enabled()}))
"""


@pytest.mark.parametrize("system", ["win32", "darwin", "linux"])
@pytest.mark.parametrize("value", [None, "1", "0"])
def test_only_windows_has_them_on_by_default(system, value):
    env = {k: v for k, v in os.environ.items() if k not in SWITCHES} | ({} if value is None else dict.fromkeys(SWITCHES, value))
    out = subprocess.run([sys.executable, "-B", "-c", ASK, str(ROOT), system], capture_output=True, text=True, env=env, cwd=ROOT)
    assert out.returncode == 0, out.stderr[-1500:]
    assert json.loads(out.stdout) == dict.fromkeys(SWITCHES, system == "win32" if value is None else value == "1")
