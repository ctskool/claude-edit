"""Headless local tests of the optional portrait kit contrast check. No renders or media service."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

import pytest


ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "tools/beat_check/contrast.mjs"
KIT = ROOT / "templates/ivory/build_kit"
LOCK = {"fps": 30, "total_frames": 120,
        "beats": [{"start_frame": 0, "end_frame": 60}, {"start_frame": 60, "end_frame": 120}]}
PAGE = """<!doctype html><meta charset="utf-8">
<script src="gsap.min.js"></script>
<style>
  :root { --bd: #d5d0c6 }
  body { margin: 0; background: #f4f1ea; font: 40px/80px Arial; color: #1b1a18 }
  #root { width: 1080px; height: 1920px; position: relative }
  section { width: 700px; height: 105px; position: relative }
  section>* { position: absolute; left: 0; top: 0; width: 700px; height: 80px; text-align: right }
  .bar { background: #423f3b }
  .tag { pointer-events: none }
</style>
<div id="root" data-composition-id="main" data-width="1080" data-height="1920" data-fps="30">
  <section><div id="bars" class="bar"></div><div class="tag" id="minutes">94 MIN</div>
    <svg width="700" height="80"><rect width="700" height="80" stroke="red" fill="none"/></svg>
  </section>
  <section><div id="cost" class="bar">$20</div></section>
  <section><div id="good" style="background:#fafafa">Always legible</div></section>
  <section><video></video><div class="tag">Over footage</div></section>
  <section><div style="background:linear-gradient(black, white)">Gradient</div></section>
  <section><div style="clip-path:inset(5%)" class="bar">Masked</div></section>
  <section><div style="opacity:.7" class="bar">Translucent</div></section>
  <section><div class="bar" id="moving">In transit</div></section>
  <section><div class="bar">Hidden by a card</div><div style="background:white;pointer-events:none"></div></section>
  <section><div class="bar">Under a stroke</div><svg width="700" height="80">
    <rect x="350" width="350" height="80" fill="red"/></svg>
  </section>
  <section><div class="bar" style="text-shadow:0 0 3px white">Shadow</div></section>
  <section><div class="bar" style="display:none">Hidden</div></section>
</div>
<script>
  if (navigator.onLine) throw Error("browser must stay offline");
  const main = gsap.timeline({paused:true});
  main.to('#moving', {x:160,duration:4,ease:'none'}, 0);
  window.__timelines = {main};
</script>
"""


@pytest.fixture
def kit(tmp_path):
    shutil.copyfile(KIT / "assets/vendor/gsap.min.js", tmp_path / "gsap.min.js")
    (tmp_path / "index.html").write_text(PAGE, encoding="utf8")
    (tmp_path / "beats.lock.json").write_text(json.dumps(LOCK))
    return tmp_path


def run(folder, *args, code=0):
    result = subprocess.run(["node", TOOL, folder, "--json", *args], cwd=ROOT,
                            capture_output=True, text=True, encoding="utf8", timeout=40)
    assert result.returncode == code, result.stderr or result.stdout
    if code:
        assert not result.stdout
        return result.stderr
    return json.loads(result.stdout)


def files(folder):
    return {p.name: (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns)
            for p in folder.iterdir()}


def test_flat_sibling_and_self_backgrounds_only_with_no_project_writes(kit):
    before = files(kit)
    result = run(kit, "--frames", "75,25,25")
    assert files(kit) == before
    assert result["advisory"] and result["frames"] == [25, 75]
    assert result["checked"] == 6 and result["uncertain"] == 16
    low = result["findings"]
    assert [(f["element"], f["text"], f["plate"]) for f in low] == [
        ("#minutes", "94 MIN", "#bars"), ("#cost", "$20", "#cost")]
    assert all(f["ratio"] == 1.66 and f["foreground"] == "#1b1a18" and f["background"] == "#423f3b"
               and f["frames"] == [25, 75] for f in low)


def test_using_the_look_border_variable_clears_both_labels(kit):
    (kit / "index.html").write_text(PAGE.replace("#423f3b", "var(--bd)"), encoding="utf8")
    result = run(kit)
    assert result["frames"] == [39, 49, 99, 109]
    assert result["checked"] == 12 and not result["findings"]


@pytest.mark.parametrize("frames", ["1.2", "1,,3", "120", "a"])
def test_invalid_frame_request_never_returns_a_clean_result(kit, frames):
    assert "frame" in run(kit, "--frames", frames, code=2).lower()


def test_bad_lock_or_broken_page_is_unavailable(kit):
    path = kit / "beats.lock.json"
    path.write_text(json.dumps({**LOCK, "total_frames": 121}))
    assert "cover" in run(kit, code=2)
    path.write_text(json.dumps(LOCK))
    (kit / "index.html").write_text("<script>throw Error('no composition')</script>", encoding="utf8")
    assert "timeline" in run(kit, code=2)
