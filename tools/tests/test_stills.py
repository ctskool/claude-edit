"""The still taker: same pictures as `hyperframes snapshot`, never an old one, and nothing left running."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import random
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
import time

import pytest

ROOT = Path(__file__).resolve().parents[2]
KIT = ROOT / "templates/charcoal/build_kit"
sys.path[:0] = [str(KIT), str(ROOT / "tools")]
import stills  # noqa: E402

Image = pytest.importorskip("PIL.Image")
HF = ROOT / "node_modules/hyperframes"
needs_browser = pytest.mark.skipif(not (HF / "dist").is_dir() or not shutil.which("node") or not shutil.which("ffmpeg"), reason="needs the pinned HyperFrames")


# ---- a small project shaped like a Charcoal build: 3 scenes, a picture, a clip, a window that moves ----
def scene(name, body, script=""):
    return f"""<template id="{name}-template"><div id="{name}" data-composition-id="{name}" data-width="1920" data-height="1080" data-start="0" data-duration="2">
<style>#{name}-wrap {{ position:absolute; inset:0; color:#fff; font:700 90px sans-serif; }}</style>
<div id="{name}-wrap">{body}</div>
<script>(function() {{ const tl = gsap.timeline({{ paused: true }}); {script} window.__timelines["{name}"] = tl; }})();</script>
</div></template>"""


def index(ids, extra="", length=2):
    hosts = "\n".join(f'<div id="{i}" class="scene" data-composition-id="{i}" data-composition-src="compositions/{i}.html" data-start="{k * 2}" data-duration="{length}" data-track-index="1" data-width="1920" data-height="1080"></div>' for k, i in enumerate(ids))
    return f"""<!doctype html><html><head><meta charset="UTF-8"><meta name="viewport" content="width=1920, height=1080">
<script src="assets/vendor/gsap.min.js"></script><style>
* {{ margin:0; padding:0; box-sizing:border-box }} html,body {{ width:1920px; height:1080px; overflow:hidden; background:#1a1917 }}
#root {{ position:relative; width:1920px; height:1080px; overflow:hidden }} #win {{ position:absolute; left:0; top:0; width:200px; height:200px; background:#d95f2b; z-index:3 }}
</style></head><body><div id="root" data-composition-id="main" data-start="0" data-duration="{len(ids) * 2}" data-width="1920" data-height="1080">
{hosts}
<div id="win"></div></div>
<script>
      const tl = gsap.timeline({{ paused: true }});
      tl.set("#win", {{ x: 100 }}, 0);
      tl.set("#win", {{ x: 900 }}, 2);
      {extra}
      window.__timelines = window.__timelines || {{}}; window.__timelines["main"] = tl;
</script></body></html>"""


def picture(path, color):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (64, 64), color).save(path)


@pytest.fixture
def project(tmp_path):
    p = tmp_path / "full"
    (p / "compositions").mkdir(parents=True)
    gsap = next((f for f in [*ROOT.glob("templates/charcoal/**/gsap.min.js"), *ROOT.glob("node_modules/gsap/dist/gsap.min.js"), *ROOT.glob("templates/**/gsap.min.js")]), None)
    if not gsap:
        pytest.skip("no gsap file")
    (p / "assets/vendor").mkdir(parents=True)
    shutil.copy(gsap, p / "assets/vendor/gsap.min.js")
    picture(p / "assets/stills/pic.png", "red")
    (p / "compositions/one.html").write_text(scene("one", '<p id="one-t">First</p>', 'tl.fromTo("#one-t", { x: 0 }, { x: 1000, duration: 2, ease: "none" }, 0);'), encoding="utf8")
    (p / "compositions/two.html").write_text(scene("two", '<img src="assets/stills/pic.png" style="position:absolute;left:400px;top:400px;width:600px;height:600px">'), encoding="utf8")
    (p / "compositions/three.html").write_text(scene("three", "<p>Third</p>"), encoding="utf8")
    (p / "index.html").write_text(index(["one", "two", "three"]), encoding="utf8")
    (p / "tools").mkdir()
    slices(p, 3)
    (p / "assets/words.json").write_text(json.dumps([["Hello", 0.1, 0.4, 0], ["there", 0.5, 0.9, 1], ["friend", 2.4, 2.9, 2]]))
    return p


def slices(p, n, frames=60):
    (p / "tools/slices.json").write_text(json.dumps({"slices": [{"id": i, "frame0": k * 60, "frames": frames} for k, i in enumerate(["one", "two", "three"][:n])]}))


# ---- what is asked for ----
def test_places_stay_inside_short_scenes():
    row = {"id": "a", "frame0": 90, "frames": 100}
    assert [round(s["time"] * 30) for s in stills.at_places(row, (25, 60, 95))] == [115, 150, 185]
    assert [round(s["time"] * 30) for s in stills.at_places({**row, "frames": 2}, (0, 25, 60, 95, 100))] == [90, 91]
    strip = stills.strip(row, 12)
    assert len(strip) == 12 and round(strip[0]["time"] * 30) == 90 and round(strip[-1]["time"] * 30) == 189
    assert len(stills.strip({**row, "frames": 5}, 12)) == 5


def test_words_mark_the_one_he_says(project):
    w = stills.Words(project)
    assert w.at(0.2) == "[Hello] there friend"
    assert w.at(1.8) == "Hello there [pause] friend"
    assert w.at(0) == "" and stills.Words(project / "nowhere").at(1) == ""


def test_changed_means_what_the_viewer_sees(project):
    def prints():
        page, rows = stills.clocks(project)
        return stills.fingerprints(project, page, rows)

    before = prints()
    stills.remember(project, before, list(before))
    assert stills.changed(project, prints()) == []
    page = (project / "index.html").read_text(encoding="utf8")
    # the scene's page
    f = project / "compositions/one.html"
    old = f.read_text(encoding="utf8")
    f.write_text(old.replace("First", "Fir5t"), encoding="utf8")
    assert stills.changed(project, prints()) == ["one"]
    f.write_text(old, encoding="utf8")
    # a picture it shows
    picture(project / "assets/stills/pic.png", "blue")
    assert stills.changed(project, prints()) == ["two"]
    stills.remember(project, prints(), ["two"])
    # a picture with a space in its name
    named = f.read_text(encoding="utf8")
    f.write_text(named.replace("First", '<img src="assets/stills/hero shot.png">'), encoding="utf8")
    picture(project / "assets/stills/hero shot.png", "red")
    stills.remember(project, prints(), ["one"])
    assert stills.changed(project, prints()) == []
    picture(project / "assets/stills/hero shot.png", (1, 2, 3))
    os.utime(project / "assets/stills/hero shot.png", (1, 1))
    assert stills.changed(project, prints()) == ["one"]
    f.write_text(named, encoding="utf8")
    stills.remember(project, prints(), ["one"])
    # the window over it, and what every scene shares
    (project / "index.html").write_text(page.replace("x: 900", "x: 901"), encoding="utf8")
    assert stills.changed(project, prints()) == ["two", "three"]
    (project / "index.html").write_text(page.replace("#1a1917", "#1a1918"), encoding="utf8")
    assert stills.changed(project, prints()) == ["one", "two", "three"]
    # its length; a later start alone is not a change
    (project / "index.html").write_text(page.replace('data-start="4" data-duration="2"', 'data-start="4" data-duration="1.5"'), encoding="utf8")
    assert stills.changed(project, prints()) == ["three"]
    (project / "index.html").write_text(page.replace('data-start="4" data-duration="2"', 'data-start="4.5" data-duration="2"'), encoding="utf8")
    assert stills.changed(project, prints()) == []


# ---- a page as the builder writes it: his window, the ground, one style for all scenes ----
KIT_CSS = ".h{color:#fff}\n    .k b{color:red}\n    .only{left:0}"


def built(p, moves=(), css=KIT_CSS, own=None, length=(2.004, 2, 2.03), first="{ x: 1, y: 2, scale: 0.75 }", drift="x: -40", ground="..::--", stage="#1a1917", script="main.seek(0);", total=6.034, face="0.004"):
    """Scenes a, b, c. Each begins inside a frame, as his words do."""
    for d in ("compositions", "tools", "assets/fonts", "assets/clips", "assets/vendor"):
        (p / d).mkdir(parents=True, exist_ok=True)
    for name in ("assets/fonts/f.woff2", "assets/fonts/g.woff2", "assets/face.mp4", "assets/voice.m4a", "assets/clips/b.mp4", "assets/vendor/gsap.min.js"):
        if not (p / name).exists():
            (p / name).write_bytes(name.encode() * (90000 if name.endswith("mp4") else 1))
    hosts, t = [], 0
    for i, n in zip("abc", length):
        body = {"a": '<p class="h">A</p>', "b": '<p class="k"><b>B</b></p><video src="assets/clips/b.mp4"></video>', "c": '<p class="h">C</p>'}[i]
        style = "\n    ".join(f"#{i}-wrap {rule.strip()}" for rule in css.splitlines())
        (p / f"compositions/{i}.html").write_text(f"""<template>
  <style>
    @font-face {{ font-family: "G"; src: url("assets/fonts/g.woff2") format("woff2"); }}
    {style}
  </style>
  <div id="root" data-composition-id="{i}"><div id="{i}-wrap">{(own or {}).get(i, body)}</div></div>
  <script>
    const tl = gsap.timeline({{ paused: true }});
  </script>
</template>""", encoding="utf8")
        hosts.append((i, round(t, 3), n))
        t += n
    lines = "\n".join(f'      tl.{x}' for x in moves)
    rows = "\n".join(f'      <div id="{i}" class="scene" data-composition-id="{i}" data-composition-src="compositions/{i}.html" data-start="{a}" data-duration="{n}" data-track-index="1"></div>' for i, a, n in hosts)
    (p / "index.html").write_text(f"""<!doctype html>
<html><head><script src="assets/vendor/gsap.min.js"></script><style>
      @font-face {{ font-family: "F"; src: url("assets/fonts/f.woff2") format("woff2"); }}
      #stage {{ background: {stage}; }}
</style></head><body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{total}" data-width="1920">
      <div id="ground-clip"><pre id="ground">{ground}</pre></div>

{rows}

      <div id="facewin">
        <video id="face" src="assets/face.mp4" data-start="0" data-duration="{total}" data-media-start="{face}"></video>
      </div>
      <audio id="voice" src="assets/voice.m4a" data-start="0" data-duration="{total}" data-volume="1"></audio>
    </div>
    <script>
      const tl = gsap.timeline({{ paused: true }});
      gsap.set("#facewin", {{ transformOrigin: "0 0", ...{first} }});
      tl.fromTo("#ground", {{ x: 0 }}, {{ {drift}, duration: 6, ease: "none" }}, 0);
{lines}
      const main = gsap.timeline({{ paused: true }});
      main.fromTo(clock, {{ t: 0 }}, {{ t: {total}, duration: {total}, ease: "none" }}, 0);
      {script}
    </script></body></html>
<!-- chapter map {hash(lines)} -->""", encoding="utf8")
    (p / "tools/slices.json").write_text(json.dumps([{"id": i, "frame0": -int(-a * 30 // 1), "frames": -int(-(a + n) * 30 // 1) + int(-a * 30 // 1)} for i, a, n in hosts]))
    page, rows = stills.clocks(p)
    return stills.fingerprints(p, page, rows)


def other(a, b):
    return "".join(i for i in a if a[i] != b[i])


OFF, ON = 'set("#facewin", { opacity: 0 }, %s);', 'set("#facewin", { opacity: 1 }, %s);'
PUT = 'set("#facewin", { x: %s, y: 2, scale: 0.75 }, %s);'
GLIDE = 'fromTo("#facewin", { x: 1, y: 2, scale: 0.75 }, { ...{ x: 9, y: 2, scale: 0.75 }, duration: %s, ease: "power3.inOut", immediateRender: false }, %s);'


def test_a_window_line_counts_only_for_the_scenes_it_is_seen_in(tmp_path):
    plain = built(tmp_path)
    assert other(plain, built(tmp_path, [PUT % (9, 2.004), PUT % (1, 4.004)])) == "b"
    assert other(plain, built(tmp_path, [PUT % (9, 4.004)])) == "c"
    assert other(plain, built(tmp_path, [OFF % 2.004, ON % 4.004])) == "b"
    assert other(plain, built(tmp_path, [PUT % (9, 0.5), PUT % (1, 2.004)])) == "a"
    assert other(plain, built(tmp_path, [PUT % (1, 2.004), ON % 2.004])) == ""             # said again where it already is
    assert other(plain, built(tmp_path, first="{ x: 7, y: 2, scale: 0.75 }")) == "abc"
    assert other(built(tmp_path, [PUT % (3, 2.004)]), built(tmp_path, [PUT % (3, 2.004)], first="{ x: 7, y: 2, scale: 0.75 }")) == "a"


def test_a_move_that_runs_into_the_next_scene_counts_there(tmp_path):
    done = built(tmp_path, [GLIDE % (0.4, 1.5)])
    assert other(done, built(tmp_path, [PUT % (9, 1.5)])) == "a"                          # over before b begins: only where it ended counts
    late = built(tmp_path, [GLIDE % (0.4, 1.9)])
    assert other(late, built(tmp_path, [PUT % (9, 1.9)])) == "ab"
    assert other(late, built(tmp_path, [GLIDE % (0.6, 1.9)])) == "ab" and other(late, built(tmp_path, [GLIDE % (0.4, 1.8)])) == "ab"
    twice = built(tmp_path, [GLIDE % (0.4, 1.0), PUT % (5, 1.2)])                          # two at once: both count from there on
    assert other(twice, built(tmp_path, [PUT % (5, 1.2)])) == "abc"


def test_a_line_that_is_no_plain_step_counts_everywhere(tmp_path):
    plain = built(tmp_path)
    for line in ('to("#facewin", { x: 5, repeat: 3 }, 4.5);', 'fromTo("#facewin", { x: 0 }, { x: 5, duration: 1 }, 4.5);', 'set("#facewin", { x: () => 5 }, 4.5);',
                 'to("#facewin", { x: 5 }, "+=1");', 'timeScale(2);', 'set(".scene", { x: 5 }, 4.5);'):
        assert other(plain, built(tmp_path, [line])) == "abc", line


def test_everything_a_scene_is_built_from_counts(tmp_path):
    plain = built(tmp_path)
    assert built(tmp_path) == plain
    assert other(plain, built(tmp_path, own={"c": '<p class="h">C!</p>'})) == "c"
    assert other(plain, built(tmp_path, length=(2.004, 2, 2.05))) == "c"
    for what in ({"stage": "#1a1918"}, {"script": "main.seek(1);"}, {"ground": "..::-="}, {"drift": "x: -41"}, {"face": "0.104"}):
        assert other(plain, built(tmp_path, **what)) == "abc", what
    for name, seen in (("assets/clips/b.mp4", "b"), ("assets/fonts/f.woff2", "abc"), ("assets/fonts/g.woff2", "abc"), ("assets/vendor/gsap.min.js", "abc"), ("assets/voice.m4a", "")):
        f = tmp_path / name
        raw, day = f.read_bytes(), f.stat().st_mtime_ns
        os.utime(f, (1, 1))
        assert built(tmp_path) == plain, name                                              # another date, or written anew
        f.unlink()
        f.write_bytes(raw)
        assert built(tmp_path) == plain, name
        f.write_bytes(raw[:-1] + b"?")                                                     # the same size
        assert other(plain, built(tmp_path)) == seen, name
        f.unlink()
        assert other(plain, stills.fingerprints(tmp_path, *stills.clocks(tmp_path))) == seen, name
        f.write_bytes(raw)
        os.utime(f, ns=(day, day))
        assert built(tmp_path) == plain, name


def test_his_face_counts_only_where_his_window_shows(tmp_path):
    moves = [OFF % 2.004, ON % 4.004]
    plain = built(tmp_path, moves)
    (tmp_path / "assets/face.mp4").write_bytes(b"another take" * 200000)
    assert other(plain, built(tmp_path, moves)) == "ac"


def test_the_way_a_picture_is_drawn_counts(tmp_path, monkeypatch):
    plain = built(tmp_path)
    monkeypatch.setattr(stills, "ENGINE", tmp_path / "engine.mjs")
    (tmp_path / "engine.mjs").write_text("another way")
    assert other(plain, built(tmp_path)) == "abc"


def test_a_style_rule_for_another_scene_is_no_change(tmp_path):
    plain = built(tmp_path)
    more = lambda rule, **k: built(tmp_path, css=f"{KIT_CSS}\n    {rule}", **k)
    assert other(plain, more(".new{top:0}")) == "" and other(plain, more(".new .h,.k .new{top:0}")) == ""
    assert other(plain, more(".h{top:0}")) == "ac" and other(plain, more(".new,.k{top:0}")) == "b"
    for rule in ("p{top:0}", ".h:not(.new){top:0}", "[class=new]{top:0}", "/* .new */ .h{top:0}", ":root{--a:1}"):
        assert other(plain, more(rule)) == "abc", rule                                     # it may match: it counts
    makes = {"a": '<p class="h">A</p><script>x.classList.add("n" + "ew")</script>'}
    assert other(built(tmp_path, own=makes), more(".new{top:0}", own=makes)) == "a"


def test_a_crop_that_is_not_cut_yet_counts(tmp_path):
    clip = {"file": "assets/clips/b.mp4", "src": "screen", "crop": [0, 0, 100, 100], "w": 100, "h": 100, "start": 1.01, "end": 3.01}
    note = lambda name, data: (tmp_path / name).write_text(json.dumps(data))
    built(tmp_path)
    note("assets/clips/b.json", {**clip, "frames": 60})
    note("tools/clips.json", [clip])
    plain = built(tmp_path)
    note("tools/clips.json", [{**clip, "start": 1.015, "end": 3.015}])
    assert built(tmp_path) == plain                                                        # the same whole frames
    for new in ({"crop": [5, 0, 100, 100]}, {"start": 1.043, "end": 3.043}, {"end": 3.043}, {"src": "cam"}):
        note("tools/clips.json", [{**clip, **new}])
        assert other(plain, built(tmp_path)) == "b", new


# ---- which clips are cut again: exactly those that make_clips.py would take from other frames ----
CUT = re.compile(r"^(made|ok|copied|FAIL)\b", re.M)


def cutter(full, monkeypatch):
    """{file: the note make_clips.py writes beside it}, by the tool's own code up to the cutting."""
    class Enough(Exception):
        pass

    def stop(out, recipe, rev):
        raise Enough(recipe)
    monkeypatch.chdir(full)
    spec = importlib.util.spec_from_file_location("the_cutter", KIT / "tools/make_clips.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    tool.match, notes = stop, {}
    for c in tool.clips:
        with pytest.raises(Enough) as got:
            tool.cut(c, Path(c["file"]), ("raw", None), [])
        notes[c["file"]] = got.value.args[0]
    return notes


def frames_of(note, fps):
    """What ffmpeg takes for it: the first frame at or after the second it seeks to, and how many."""
    return -(-round(note["start"] * 1000) * fps // 1000), note["frames"]


@pytest.mark.parametrize("fps", [30, 60])
@pytest.mark.parametrize("holds", [[], [[40.0, 2.4], [90.0, -1.2333333], [200.5, 0.7666667]]])
def test_a_clip_is_old_when_the_cutter_takes_other_frames_and_never_otherwise(tmp_path, monkeypatch, fps, holds):
    full, pick = tmp_path / "full", random.Random(fps + len(holds))
    for d in (full / "tools", full / "assets/clips", tmp_path / "raw"):
        d.mkdir(parents=True)
    (full / "tools/holds.json").write_text(json.dumps(holds))
    (tmp_path / "raw/edl.json").write_text(json.dumps({"fps": fps}))
    rows, shots = [], []
    for i in range(200):
        start = pick.choice([pick.uniform(0, 400), pick.randrange(12000) / 30, pick.randrange(24000) / 60])
        rows.append({"id": f"c{i}", "file": f"assets/clips/c{i}.mp4", "src": "screen", "crop": [0, 0, 64, 64], "w": 64, "h": 64,
                     "start": round(start, 3), "end": round(start + pick.uniform(.3, 9), 3), **({"footage": f"s{i}"} if i % 3 == 0 else {})})
        if i % 6 == 0:                                                                     # plain footage: its shot says how long it is
            shots.append({"id": f"s{i}", "ff": {}, "frames": round((rows[-1]["end"] - rows[-1]["start"]) * 30) + pick.choice([-1, 0, 1])})
    (full / "tools/slices.json").write_text(json.dumps(shots))

    def asks(rows):
        (full / "tools/clips.json").write_text(json.dumps(rows))
        recipes = stills.clip_recipes(full)
        assert len(recipes) == len(rows)
        return {f for f in recipes if stills.outdated(full, f, recipes)}, cutter(full, monkeypatch)
    notes = asks(rows)[1]
    for f, note in notes.items():
        (full / f).write_bytes(b"x")
        (full / f).with_suffix(".json").write_text(json.dumps(note))
    assert asks(rows)[0] == set()
    for move in ({"start": 1}, {"start": -1}, {"end": 1}, {"end": -1}, {"start": 1, "end": 1}, {"start": 2, "end": 2}, {"start": .2, "end": .2}):
        old, now = asks([{**r, **{k: max(0, round(r[k] + n / 30, 3)) for k, n in move.items()}} for r in rows])
        assert old == {f for f in notes if frames_of(now[f], fps) != frames_of(notes[f], fps)}, move
        if not holds and move.get("start", 0) >= 1:                                         # 2.067 and 2.1 are one frame to the cutter, two frames never
            assert len(old) == 200 if move["start"] == 2 else len(old) > 140, (move, len(old))


def test_the_list_the_cutter_reads_is_the_one_that_counts(tmp_path):
    row = {"file": "a.mp4", "src": "screen", "crop": [0, 0, 64, 64], "w": 64, "h": 64, "start": 1.0, "end": 2.0}
    (tmp_path / "tools").mkdir()
    note = lambda name, start: (tmp_path / "tools" / name).write_text(json.dumps([{**row, "start": start}] if name == "clips.json" else {"clips": [{**row, "start": start}], "slices": []}))
    asked = lambda: {n: c["start"] for n, c in stills.clip_recipes(tmp_path).items()}
    (tmp_path / "index.html").write_text("<!doctype html>\n<!-- Generated -->")
    assert asked() == {}
    note("clips.json", 1.0)
    assert asked() == {"a.mp4": 1.0}
    note("selection.json", 1.5)                                                            # left there by an earlier chapter build
    assert asked() == {"a.mp4": 1.0}
    (tmp_path / "index.html").write_text("<!doctype html>\n<!-- Charcoal chapter selection -->")
    assert asked() == {"a.mp4": 1.5}
    (tmp_path / "tools/selection.json").unlink()                                           # a chapter without its list: unknown, not the other list
    assert asked() == {}


def test_one_frame_is_seen_in_a_chapter_copy(tmp_path):
    row = {"file": "writer-clips/a.mp4", "src": "screen", "crop": [0, 0, 64, 64], "w": 64, "h": 64, "start": 2.0, "end": 4.0}
    copy = tmp_path / "full-A"
    for d in (copy / "tools", copy / "writer-clips", tmp_path / "raw"):
        d.mkdir(parents=True)
    (tmp_path / "raw/edl.json").write_text('{"fps": 30.0}')
    (copy / "index.html").write_text("<!doctype html>\n<!-- Charcoal chapter selection -->")
    (copy / row["file"]).write_bytes(b"x")

    def old(note={}, **new):
        (copy / "writer-clips/a.json").write_text(json.dumps({**{k: v for k, v in row.items() if k != "file"}, "frames": 60, **note}))
        (copy / "tools/selection.json").write_text(json.dumps({"clips": [{**row, **new}], "slices": []}))
        return stills.outdated(copy, row["file"])
    assert not old() and not old({"start": 2.029}, start=2.001, end=4.001)                 # moved to its first picture by the cutter
    assert old(start=2.033, end=4.033) and old(start=1.966, end=3.966) and old(end=4.033) and old(end=3.967)


@pytest.fixture
def joined(tmp_path):
    """A whole video, work/<id>/full, with an invented recording and the kit's own cutter."""
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        pytest.skip("needs ffmpeg")
    full = tmp_path / "full"
    for d in (full / "compositions", full / "tools", tmp_path / "raw"):
        d.mkdir(parents=True)
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-f", "lavfi", "-i", "testsrc2=size=160x120:rate=30:duration=4", "-c:v", "libx264", str(tmp_path / "raw/cut.mp4")], check=True)
    (tmp_path / "raw/edl.json").write_text('{"fps": 30.0}')
    shutil.copy(KIT / "tools/make_clips.py", full / "tools")
    (full / "index.html").write_text("<!doctype html>")
    rows = [{"id": i, "file": f"assets/clips/{i}.mp4", "src": "screen", "crop": [0, 0, 64, 64], "w": 64, "h": 64, "start": 1.0, "end": 1.5} for i in "ab"]
    for i in "ab":
        (full / f"compositions/{i}.html").write_text(f'<video src="assets/clips/{i}.mp4"></video>')

    def ask(**new):
        (full / "tools/clips.json").write_text(json.dumps([{**rows[0], **new}, rows[1]]))
    ask()
    return full, ask


def test_stills_of_the_whole_video_cut_a_moved_clip_once(joined, monkeypatch, capsys):
    full, ask = joined
    clips, runs, run = full / "assets/clips", [], subprocess.run

    def seen(cmd, **k):
        r = run(cmd, **k)
        runs.append(CUT.findall(r.stdout))
        return r

    def look():
        runs.clear()
        stills.cut_clips(full, ["a", "b"])
        assert not stills.missing_clips(full, ["a", "b"])
        return sum(runs, [])
    monkeypatch.setattr(stills.subprocess, "run", seen)
    (full / "tools/selection.json").write_text(json.dumps({"clips": [], "slices": []}))   # of an earlier chapter build
    assert look() == ["made", "made"] and look() == [] and runs == []
    was, other = (clips / "a.mp4").read_bytes(), (clips / "b.mp4").stat().st_mtime_ns
    ask(start=1.033, end=1.533)                                                            # one frame later
    assert look() == ["made"] and (clips / "a.mp4").read_bytes() != was
    assert look() == [] and runs == []
    ask(start=1.033, end=1.567)                                                            # one frame longer
    assert look() == ["made"] and look() == [] and runs == []
    for broken in (None, "{", "[]", "{}"):
        (clips / "a.json").unlink()
        if broken:
            (clips / "a.json").write_text(broken)
        assert stills.missing_clips(full, ["a", "b"]) == ["assets/clips/a.mp4"]
        assert look() == ["made"] and look() == [] and runs == [], broken
    assert (clips / "b.mp4").stat().st_mtime_ns == other and capsys.readouterr().err == ""


def test_clips_a_render_cut_for_4k_stay_as_large(joined):
    full, ask = joined
    clips = full / "assets/clips"
    subprocess.run([sys.executable, "-B", str(KIT / "tools/make_clips.py")], cwd=full, env={**os.environ, "CLIP_SCALE": "2"}, check=True, capture_output=True)
    other = (clips / "b.mp4").stat().st_mtime_ns
    ask(start=1.033, end=1.533)
    stills.cut_clips(full, ["a", "b"])
    notes = [json.loads((clips / f"{i}.json").read_text()) for i in "ab"]
    assert [n["k"] for n in notes] == [2, 2] and notes[0]["start"] > 1 and (clips / "b.mp4").stat().st_mtime_ns == other


@pytest.mark.parametrize("before", ["missing", "old"])
def test_stills_never_shrink_the_clips_a_4k_render_cuts_at_the_same_time(joined, monkeypatch, before):
    full, ask = joined
    clips, run = full / "assets/clips", subprocess.run
    cutter = [sys.executable, "-B", str(KIT / "tools/make_clips.py")]
    if before == "old":
        run(cutter, cwd=full, check=True, capture_output=True)                             # of a 1080p review
        ask(start=1.033, end=1.533)

    def render_first(cmd, **k):                                                            # stills has looked already, the render's cutter is first
        run(cutter, cwd=full, env={**os.environ, "CLIP_SCALE": "2"}, check=True, capture_output=True)
        render_first.left = {f.name: f.stat().st_mtime_ns for f in clips.glob("*.mp4")}
        return run(cmd, **k)
    monkeypatch.setattr(stills.subprocess, "run", render_first)
    stills.cut_clips(full, ["a", "b"])
    assert [json.loads((clips / f"{i}.json").read_text())["k"] for i in "ab"] == [2, 2]
    assert {f.name: f.stat().st_mtime_ns for f in clips.glob("*.mp4")} == render_first.left and len(render_first.left) == 2


def test_where_nothing_can_be_cut_the_old_clip_stays_and_is_named(joined, capsys):
    full, ask = joined
    stills.cut_clips(full, ["a", "b"])
    clip = full / "assets/clips/a.mp4"
    was = clip.read_bytes()
    ask(start=2.0, end=2.5)
    (full.parent / "raw/cut.mp4").unlink()
    stills.cut_clips(full, ["a", "b"])
    assert "not cut yet" in (said := capsys.readouterr().err) and "assets/clips/a.mp4" in said and "b.mp4" not in said
    assert clip.read_bytes() == was and stills.missing_clips(full, ["a"]) == ["assets/clips/a.mp4"]
    ask()
    (full / "assets/clips/a.json").unlink()
    (full / "tools/make_clips.py").write_text("# a project's own cutter, which writes no notes")
    assert stills.missing_clips(full, ["a"]) == []                                         # it would be asked again every time
    (full / "tools/make_clips.py").unlink()
    assert stills.missing_clips(full, ["a"]) == []
    (full / "tools/clips.json").write_text("[]")
    shutil.copy(KIT / "tools/make_clips.py", full / "tools")
    assert stills.missing_clips(full, ["a"]) == []                                         # not in the build: nobody could cut it


def test_a_writers_still_and_a_review_set_name_the_same_state(tmp_path):
    built(tmp_path, [GLIDE % (0.4, 1.9)])
    page, hosts = stills.clocks(tmp_path)
    rows = stills.current_slices(tmp_path)
    assert [r["start"] for r in rows] != [h["start"] for h in hosts]                       # whole frames, and his words
    assert stills.shows(tmp_path, page, rows) == stills.shows(tmp_path, page, hosts)
    assert [s[1:] for s in stills.shows(tmp_path, page, rows).values()] == [[0, 0], [2.004, 61], [4.004, 121]]


# ---- the film's clock (a switch of one frame looked right in a still and came one frame late in the film) ----
def test_a_second_is_the_frame_that_contains_it():
    assert [stills.frame_at(t) for t in (0, 0.032, 0.033, 0.0333, 0.05, 908.1, 908.13, 908.133, 908.133333, 915.4, 2.1)] == [0, 0, 1, 1, 1, 27243, 27243, 27244, 27244, 27462, 63]
    assert [stills.frame_at(round(f / 30, 3)) for f in range(40000)] == list(range(40000))      # the seconds stills.py prints
    # a scene written from 908.103 is first seen on frame 27244; 908.11 still shows the scene before it
    rows = [{"id": "a", "start": 900., "end": 27244 / 30, "frame0": 27000, "frames": 244}, {"id": "b", "start": 27244 / 30, "end": 915.4, "frame0": 27244, "frames": 218}]
    got = stills.at_seconds([908.11, 908.133, 914.31, 915.4], rows)
    assert [(s["scene"], round(s["time"] * 30), round(s["local"] * 30)) for s in got] == [("a", 27243, 243), ("b", 27244, 0), ("b", 27429, 185), ("b", 27461, 217)]
    assert got[2]["name"] == "b_at-914.31s.png"                                            # named as it was asked for
    # without the render's own list: the first whole frame, and a sum of decimals is no new frame
    assert stills.scene_frames({"start": 908.103, "end": 915.403}) == (27244, 219)
    assert stills.scene_frames({"start": 2.1, "end": 2.1 + 1.9}) == (63, 57)


def late(p):
    """Scene two is written from 2.003 and switches for one frame, at 0.55 and 0.583 of its own time."""
    page = index(["one", "two", "three"]).replace('data-start="2" data-duration="2"', 'data-start="2.003" data-duration="2"').replace('data-start="4" data-duration="2"', 'data-start="4.003" data-duration="1.997"')
    (p / "index.html").write_text(page, encoding="utf8")
    (p / "compositions/two.html").write_text(scene("two", '<p id="two-t" style="position:absolute;left:400px;top:400px;width:600px;height:600px;background:red;opacity:0"></p>',
                                                   'tl.set("#two-t", { opacity: 1 }, 0.55); tl.set("#two-t", { opacity: 0 }, 0.583);'), encoding="utf8")
    (p / "tools/slices.json").write_text(json.dumps([{"id": "one", "frame0": 0, "frames": 61}, {"id": "two", "frame0": 61, "frames": 60}, {"id": "three", "frame0": 121, "frames": 59}]))


def test_what_is_taken_over_knows_the_clock(project, monkeypatch):
    late(project)
    page, hosts = stills.clocks(project)
    assert stills.cut_frames(project, page) == {"one": (0, 61, 0.0), "two": (61, 60, 2.003), "three": (121, 59, 4.003)}
    # 2.034 can be the rounded start of frame 61 (2.0333) or a start just after it, seen from frame 62: two pictures of one page
    (project / "index.html").write_text(page.replace('data-start="2.003"', 'data-start="2.034"'), encoding="utf8")
    page, hosts = stills.clocks(project)
    seen = []
    for first in (61, 62):
        (project / "tools/slices.json").write_text(json.dumps([{"id": "two", "frame0": first, "frames": 121 - first}]))
        seen.append(stills.shows(project, page, hosts)["two"])
    assert seen[0][:2] == seen[1][:2] and [s[2] for s in seen] == [61, 62]
    # a list of another build says nothing: the rule of build.mjs counts
    (project / "tools/slices.json").write_text(json.dumps([{"id": "two", "frame0": 90, "frames": 60}]))
    assert stills.cut_frames(project, page)["two"] == (62, 59, 2.034)
    # pictures made by an older rule
    new = set(stills.fingerprints(project, page, hosts).values())
    monkeypatch.setattr(stills, "CLOCK", "scenes from their written start")
    assert len(new) == 3 and not set(stills.fingerprints(project, page, hosts).values()) & new


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_page_runs_on_the_films_clock(project):
    late(project)
    window = '      tl.set("#facewin", { opacity: 0 }, {});'
    page = (project / "index.html").read_text(encoding="utf8")
    page = page.replace("      tl.set", "\n".join(window.replace("{});", f"{t});") for t in ("2.003", "2.034", "2.04", "4.0335")) + "\n      main.fromTo(clock, { t: 0 }, { t: 6.667, duration: 6.6666, ease: \"none\" }, 0);\n      tl.set", 1)
    (project / "index.html").write_text(page, encoding="utf8")
    got = node(f"""import fs from 'node:fs';const s=await import({json.dumps((KIT / 'stills_server.mjs').as_uri())}),e=await import({json.dumps((KIT / 'stills_engine.mjs').as_uri())});
      const dir={json.dumps(str(project))},p=s.project(dir),text=fs.readFileSync(dir+'/index.html','utf8');
      const move=p.hosts.map(h=>h.id==='two'?{{...h,moves:true}}:h);
      console.log(JSON.stringify([p.hosts,e.onFilm(text,p.hosts),e.onFilm(text,move),e.onFilm(text,s.filmed([{{id:'x',start:51.667,length:1.333}}],new Map([['x',{{frame0:1550,frames:40}}]])))]))""")
    hosts, film, moving, _ = got
    assert [(h["start"], h["first"], h["frames"]) for h in hosts] == [(0, 0, 61), (2.03333, 61, 60), (4.03333, 121, 59)]
    assert 'data-start="2.03333" data-duration="2"' in film and 'data-start="4.03333" data-duration="1.966"' in film
    assert "{ t: 6.6666, duration: 6.6666," in film                                        # rounding never puts the video's clock ahead
    cuts = lambda text: re.findall(r'"#facewin", \{ opacity: 0 \}, ([\d.]+)', text)
    assert cuts(film) == ["2.003", "2.03333", "2.04", "4.03333"] and cuts(moving) == ["2.003", "2.034", "2.04", "4.03333"]
    # what stands in both languages is one rule
    assert {h["id"]: (h["first"], h["frames"]) for h in hosts} == {i: c[:2] for i, c in stills.cut_frames(project, page).items()}


def test_the_ordinary_command_is_asked_for_the_same_picture(project):
    late(project)
    assert stills.written_second(project, 1.0) == 1.0                                      # scene one starts on a whole frame
    assert stills.written_second(project, 61 / 30) == 2.003
    assert abs(stills.written_second(project, 78 / 30) - (2.003 + 17 / 30)) < 2e-6


def test_the_storyboard_asks_the_ordinary_command_for_the_films_frames(project, tmp_path, monkeypatch):
    """Its own call passed the seconds as they were written: half a frame off, and a scene written off the film's frames ran ahead."""
    import storyboard
    late(project)
    if not (home := project.parent / "full").exists():
        shutil.copytree(project, home)
    asked = []

    def run(cmd, **_):
        asked.extend(float(t) for t in cmd[cmd.index("--at") + 1].split(","))
        out = Path(cmd[cmd.index("-o") + 1])
        for i, t in enumerate(asked):
            (out / f"frame-{i:02d}-at-{t:.1f}s.png").write_bytes(str(t).encode())
        return subprocess.CompletedProcess(cmd, 0, "", "")
    monkeypatch.setenv("CLAUDE_EDIT_FAST_STILLS", "0")
    monkeypatch.setattr(stills.subprocess, "run", run)
    storyboard.snapshot(home.parent, [1.01, 2.62, 2.625], tmp_path)
    assert [round(t, 6) for t in asked] == [1.0, round(2.003 + 17 / 30, 6), round(2.003 + 17 / 30, 6)]
    assert {p.name for p in tmp_path.glob("at-*")} == {"at-1.01s.png", "at-2.62s.png", "at-2.625s.png"}


def node(code):
    r = subprocess.run(["node", "--input-type=module", "-e", code], capture_output=True, text=True, encoding="utf8", cwd=ROOT)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def scenes_on_page(project, times):
    return node(f"""import fs from 'node:fs';const m=await import({json.dumps((KIT / 'stills_server.mjs').as_uri())});
      console.log(JSON.stringify({json.dumps(times)}.map(t=>m.sceneSet({json.dumps(str(project))},m.project({json.dumps(str(project))}),[t]))))""")


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_a_scene_brings_what_it_could_share_with_others(project):
    assert scenes_on_page(project, [1, 2, 3]) == [["one"], ["one", "two"], ["two"]]
    c = project / "compositions"
    plain = {n: (c / f"{n}.html").read_text(encoding="utf8") for n in ("one", "two", "three")}

    def edit(**kw):
        for n, text in {**plain, **kw}.items():
            (c / f"{n}.html").write_text(text, encoding="utf8")

    # reaches outside its own box: on every page
    for reach in ("<style>:root { --x: 1 }</style>", "<script>document.body.style.color='red'</script>", "<script>window.shared = 1</script>", '<link rel="stylesheet" href="assets/x.css">', "<style>body { color: red }</style>", "<style>#root { background: red }</style>",
                  # HyperFrames leaves these unscoped: a real snapshot of another scene showed each of them
                  "<style>* { letter-spacing: 9px }</style>", "<style>@media (min-width: 9px) { .a, * { letter-spacing: 9px } }</style>", '<style>@import url("assets/x.css");</style>',
                  '<script>gsap.registerEase("hop", p => p)</script>', "<script>gsap.config({ units: { x: 'vw' } })</script>", "<script>gsap.defaults({ ease: 'none' })</script>"):
        edit(three=plain["three"] + reach)
        assert scenes_on_page(project, [1]) == [["one", "three"]], reach
    assert scenes_on_page(project, [9]) == [None]                      # between or after scenes: the page as it is
    # the same id twice, an animation name defined elsewhere
    edit(three=plain["three"].replace("<p>", '<p id="one-t">'))
    assert scenes_on_page(project, [1, 3]) == [["one", "three"], ["two"]]
    edit(three=plain["three"] + "<style>@keyframes glow { to { opacity: 0 } }</style>", one=plain["one"].replace("<p ", '<p style="animation: glow 1s" '))
    assert scenes_on_page(project, [1]) == [["one", "three"]]
    # a font only another scene loads; the same font from two files
    face = '<style>@font-face {{ font-family: "Demo"; src: url("assets/fonts/{}.woff2") }}</style>'
    edit(three=plain["three"] + face.format("a"), one=plain["one"].replace("sans-serif", "Demo"))
    assert scenes_on_page(project, [1, 3]) == [["one", "three"], ["two"]]
    edit(**{n: plain[n] + face.format(f) for n, f in (("one", "a"), ("two", "a"), ("three", "b"))})
    assert scenes_on_page(project, [1]) == [["one", "two", "three"]]
    # a page that does not look like the builder's: everything stays
    edit()
    (project / "index.html").write_text((project / "index.html").read_text(encoding="utf8").replace('class="scene"', 'class="scene big"', 1), encoding="utf8")
    assert scenes_on_page(project, [1]) == [None]


# ---- routes ----
def cli(project, *args, env=None):
    r = subprocess.run([sys.executable, "-B", str(KIT / "stills.py"), str(project), *args], capture_output=True, text=True, encoding="utf8", env={**os.environ, **(env or {})})
    return r


def fake_ordinary(log):
    def run(project, todo, out, got):
        log.append([s["name"] for s in todo])
        for s in todo:
            f = out / ("x" + s["name"])
            Image.new("RGB", (192, 108)).save(f)
            got(s["name"], f)
        return [], 0
    return run


def test_every_failure_ends_at_the_ordinary_command(project, tmp_path, monkeypatch, capsys):
    want = [{"time": t, "name": f"{t}.png"} for t in (0.5, 1, 3)]
    for kind in ("off", "no server", "dies", "partial", "refuses"):
        out, log = tmp_path / kind, []
        out.mkdir()
        monkeypatch.setattr(stills, "ordinary", fake_ordinary(log))
        monkeypatch.setenv("CLAUDE_EDIT_FAST_STILLS", "0" if kind == "off" else "1")

        class Fake:
            def shoot(self, project, todo, folder, whole, got):
                if kind == "off":
                    raise AssertionError("asked although it is off")
                if kind == "no server":
                    raise stills.Unavailable("no server")
                if kind == "refuses":
                    yield {"failed": [s["name"] for s in todo], "why": "broken"}
                    return
                if kind == "partial" and any(s["name"] == "0.5.png" for s in todo):
                    f = folder / "part.png"
                    Image.new("RGB", (192, 108)).save(f)
                    got("0.5.png", f)
                raise OSError("the still server stopped")

        monkeypatch.setattr(stills, "Warm", Fake)
        r = stills.take(project, want, out)
        assert not r["failed"] and r["route"] == "ordinary command"
        assert log == [["1.png", "3.png"] if kind == "partial" else ["0.5.png", "1.png", "3.png"]]
        assert "ordinary HyperFrames command" in capsys.readouterr().err


def test_a_still_nobody_could_make_is_an_error(project, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("CLAUDE_EDIT_FAST_STILLS", "0")
    monkeypatch.setattr(stills, "ordinary", lambda *a: (["broken"], 1))
    assert stills.main([str(project), "--scenes", "one", "--out", str(tmp_path / "o")]) == 1
    text = capsys.readouterr()
    assert "MISSING" in text.err and "0 of 3 stills" in text.out
    assert not (project / ".hyperframes/stills/last/one.txt").exists()


def test_camera_clips_are_cut_before_the_first_stills(project, tmp_path, monkeypatch, capsys):
    """Writers got empty full-camera stills, because only the page check cut the clips."""
    monkeypatch.setenv("CLAUDE_EDIT_FAST_STILLS", "0")
    monkeypatch.delitem(sys.modules, "preflight", raising=False)       # another test may have loaded the beat renderer's
    monkeypatch.syspath_prepend(str(KIT))
    monkeypatch.setattr(stills, "ordinary", fake_ordinary([]))
    page = project / "compositions/two.html"
    page.write_text(page.read_text(encoding="utf8").replace("<img", '<video src="writer-clips/two.mp4" muted></video><img'), encoding="utf8")
    asked, real = [], subprocess.run

    def run(cmd, *a, **k):
        if "make_clips.py" not in " ".join(map(str, cmd)):
            return real(cmd, *a, **k)
        asked.append(cmd)
        if len(asked) == 2:
            (project / "writer-clips").mkdir()
            (project / "writer-clips/two.mp4").write_bytes(b"x")
        return subprocess.CompletedProcess(cmd, len(asked) == 1, "", "no camera file")
    monkeypatch.setattr(stills.subprocess, "run", run)
    stills.main([str(project), "--scenes", "one", "--out", str(tmp_path / "o")])
    assert not asked                                                                  # nothing missing in this scene
    stills.main([str(project), "--scenes", "two", "--out", str(tmp_path / "o")])
    assert len(asked) == 1 and "writer-clips/two.mp4. no camera file" in capsys.readouterr().err
    for _ in range(2):
        stills.main([str(project), "--scenes", "two", "--out", str(tmp_path / "o")])
    assert len(asked) == 2 and "not cut yet" not in capsys.readouterr().err


# ---- scenes that make everybody wait ----
def test_a_heavy_scene_is_told_and_never_refused(project, monkeypatch):
    Image.new("RGB", (2624, 1476)).save(project / "assets/stills/wide.jpg")
    piece = '<div class="ti" style="position:absolute;background-image:url(assets/stills/wide.jpg);background-size:1312px 738px"></div>'
    page = project / "compositions/one.html"

    def note(body):
        page.write_text(scene("one", body), encoding="utf8")
        return stills.heavy(project, ["one"], 12)
    assert note(piece * 16) == [] and note("<b></b>" * 2000) == []
    said = note(piece * 432)
    assert len(said) == 1 and "one is heavy to draw" in said[0] and "1673 megapixels" in said[0] and "432 pictures" in said[0]
    assert note('<img src="assets/stills/wide.jpg">' * 36) and note('<img src="assets/stills/none.jpg">' * 36) == []
    page.write_text(scene("one", '<i class="ti a"></i>' * 40).replace("<style>", "<style>.ti { background: url('assets/stills/wide.jpg') 0 0/10px }"), encoding="utf8")
    assert stills.heavy(project, ["one"], 12)
    monkeypatch.setenv("CLAUDE_EDIT_HEAVY_NOTE", "0")
    assert stills.heavy(project, ["one"], 12) == []


def test_a_scene_that_was_slow_is_told_next_time(project):
    stills.remember_pace(project, ["one"], 9.0)
    assert "9 s a still" in stills.heavy(project, ["one"], 3)[0]
    stills.remember_pace(project, ["one"], 1.0)                # it was the computer, not the scene
    stills.remember_pace(project, ["one"], 9.0)
    assert stills.heavy(project, ["one"], 3) == []
    stills.remember_pace(project, ["two", "three"], 9.0)       # two scenes on a page: nobody knows which
    assert stills.heavy(project, ["two", "three"], 3) == []
    stills.remember_pace(project, ["two"], 9.0)
    page = project / "compositions/two.html"
    page.write_text(page.read_text(encoding="utf8") + "<!-- lighter now -->", encoding="utf8")
    assert stills.heavy(project, ["two"], 3) == []             # another page: the old time says nothing


def test_a_stale_chapter_is_refused(project, capsys):
    page = project / "index.html"
    page.write_text("<!-- Charcoal chapter selection -->\n" + page.read_text(encoding="utf8"), encoding="utf8")
    with pytest.raises(SystemExit, match="Rebuild|run node"):
        stills.main([str(project), "--scenes", "one"])


# ---- the real thing ----
def color(path, x, y):
    with Image.open(path) as im:
        return im.convert("RGB").getpixel((x, y))


def pixels(path):
    with Image.open(path) as im:
        return hashlib.sha256(im.convert("RGBA").tobytes()).hexdigest()


@pytest.fixture
def warm(tmp_path, monkeypatch):
    """A server of this test's own, closed at the end."""
    monkeypatch.setenv("CLAUDE_EDIT_STILLS_TEST", str(tmp_path))      # part of the server's name
    monkeypatch.setenv("CLAUDE_EDIT_STILLS_BROWSERS", "3")
    w = stills.Warm()
    yield w
    try:
        w.ask("/stop")
    except OSError:
        pass


def shoot(project, out, *args):
    r = cli(project, "--out", str(out), *args)
    assert r.returncode == 0, r.stdout + r.stderr
    assert r.stdout.strip().endswith("fast"), r.stdout + r.stderr
    return r.stdout


@needs_browser
def test_pictures_match_and_are_never_old(project, tmp_path, warm):
    clip = project / "assets/media/clip.mp4"
    clip.parent.mkdir(parents=True)

    def make_clip(kind):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"{kind}s=640x360:r=30:d=2", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-g", "30", str(clip)], check=True)

    make_clip("testsrc2=")
    three = project / "compositions/three.html"
    three.write_text(scene("three", '<video id="three-v" class="clip" src="assets/media/clip.mp4" data-start="0" data-duration="2" data-media-start="0" data-track-index="0" muted playsinline style="position:absolute;left:300px;top:300px;width:640px;height:360px"></video>'), encoding="utf8")
    at = "0,0.7,1.966667,2,3.1,4,5.2,5.966667"
    shoot(project, tmp_path / "a", "--at", at)
    plain = tmp_path / "plain"
    subprocess.run(["node", str(HF / "bin/hyperframes.mjs"), "snapshot", str(project), "--no-end", "--at", at, "-o", str(plain)], check=True, capture_output=True, cwd=ROOT)
    old = sorted(plain.glob("frame-*.png"), key=lambda f: int(f.name.split("-")[1]))
    new = sorted((tmp_path / "a").glob("*.png"), key=lambda f: float(re.search(r"at-([\d.]+)s", f.name)[1]))
    assert len(old) == len(new) == 8
    assert [pixels(f) for f in old] == [pixels(f) for f in new]

    # a picture with the same size and date as before
    pic = project / "assets/stills/pic.png"
    size, when = pic.stat().st_size, pic.stat().st_mtime_ns
    assert color(tmp_path / "a/two_at-3.1s.png", 700, 700) == (255, 0, 0)
    picture(pic, "blue")
    with pic.open("ab") as f:
        f.write(b"\0" * max(0, size - pic.stat().st_size))
    os.utime(pic, ns=(when, when))
    shoot(project, tmp_path / "b", "--at", "3.1")
    assert color(tmp_path / "b/two_at-3.1s.png", 700, 700) == (0, 0, 255)

    # the clip
    make_clip("color=c=lime:")
    shoot(project, tmp_path / "c", "--at", "5.2")
    r, g, b = color(tmp_path / "c/three_at-5.2s.png", 600, 480)
    assert g > 200 and r < 60 and b < 60

    # the scene, a shared file and the clock
    one = project / "compositions/one.html"
    one.write_text(one.read_text(encoding="utf8").replace("color:#fff", "color:#fff; background:#00f"), encoding="utf8")
    page = (project / "index.html").read_text(encoding="utf8")
    (project / "index.html").write_text(page.replace("#d95f2b", "#00ff00"), encoding="utf8")
    shoot(project, tmp_path / "d", "--at", "1")
    assert color(tmp_path / "d/one_at-1s.png", 1500, 900) == (0, 0, 255) and color(tmp_path / "d/one_at-1s.png", 200, 100) == (0, 255, 0)
    (project / "index.html").write_text(page.replace('data-start="2" data-duration="2"', 'data-start="2.5" data-duration="1.5"'), encoding="utf8")
    assert "do not match" in cli(project, "--at", "2.2").stderr
    rows = json.loads((project / "tools/slices.json").read_text())
    rows["slices"][1].update(frame0=75, frames=45)
    (project / "tools/slices.json").write_text(json.dumps(rows))
    shoot(project, tmp_path / "e", "--at", "2.2,2.6")
    assert color(tmp_path / "e/at-2.2s.png", 700, 700) == (26, 25, 23) and color(tmp_path / "e/two_at-2.6s.png", 700, 700) == (0, 0, 255)


@needs_browser
def test_a_switch_of_one_frame_is_where_the_film_has_it(project, tmp_path, warm):
    late(project)
    # the film: the scene's own clock is 0 on frame 61, so 0.55 is first passed on its frame 17 (0.5667) and 0.583 on 18 (0.6)
    asked = [60, 61, 76, 77, 78, 79, 80, 120, 121]
    shoot(project, tmp_path / "a", "--at", ",".join(f"{f / 30:.3f}" for f in asked))
    red = lambda out: [f for f in asked if color(next(out.glob(f"*at-{f'{f / 30:.3f}'.rstrip('0').rstrip('.')}s.png")), 700, 700) == (255, 0, 0)]
    assert red(tmp_path / "a") == [78]
    assert (tmp_path / "a/one_at-2s.png").is_file() and (tmp_path / "a/two_at-2.033s.png").is_file()
    # any second inside a frame gives that frame, and the ordinary command shows the same switch
    shoot(project, tmp_path / "b", "--at", "2.59,2.61,2.63,2.64")
    assert [color(tmp_path / f"b/two_at-{s}s.png", 700, 700) == (255, 0, 0) for s in ("2.59", "2.61", "2.63", "2.64")] == [False, True, True, False]
    r = cli(project, "--at", "2.567,2.6,2.634", "--out", str(tmp_path / "c"), env={"CLAUDE_EDIT_FAST_STILLS": "0"})
    assert r.returncode == 0, r.stdout + r.stderr
    assert [color(tmp_path / f"c/two_at-{s}s.png", 700, 700) == (255, 0, 0) for s in ("2.567", "2.6", "2.634")] == [False, True, False]


@needs_browser
def test_a_part_of_the_packet_list_finds_the_same_frame(tmp_path):
    files = []
    for name, extra in (("even", ["-g", "30"]), ("sparse", ["-g", "250", "-bf", "3"]), ("late", ["-g", "60", "-output_ts_offset", "1.7"])):
        files.append(str(tmp_path / f"{name}.mp4"))
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=160x90:r=30:d=100", "-c:v", "libx264", "-preset", "ultrafast", *extra, files[-1]], check=True)
    rows = node(f"""const e=await import({json.dumps((KIT / 'stills_engine.mjs').as_uri())});await e.load();const out=[];
      for(const f of {json.dumps(files)}){{const cache={{streams:new Map(),landings:new Map(),packets:new Map()}};
       for(const t of [0,.01,39.99,40.01,41.3,57.777,63.0333,88.8,99.9,99.99,100,101])out.push([f,t,await e.plan(f,t,true),await e.planWhole(f,t,true,cache,110)])}}
      console.log(JSON.stringify(out));process.exit()""")
    assert len(rows) == 36
    for f, t, part, whole in rows:
        assert part == whole, (f, t)


@needs_browser
def test_one_command_for_a_review(project, tmp_path, warm):
    shoot(project, tmp_path / "r", "--all")                          # a reviewer's folder: the writer has not seen them
    text = shoot(project, tmp_path / "a", "--changed")
    assert "9 of 9 stills, 3 scene(s)" in text and '"[Hello] there friend"' not in text and "Hello there [pause]" in text
    with Image.open(tmp_path / "a/sheet-01.jpg") as im:
        assert im.width == 2212                                       # two stills of 1100
    assert "No scene changed" in cli(project, "--changed").stdout
    f = project / "compositions/two.html"
    f.write_text(f.read_text(encoding="utf8").replace("left:400px", "left:500px"), encoding="utf8")
    text = shoot(project, tmp_path / "b", "--changed")
    assert "3 of 3 stills, 1 scene(s), 2 unchanged" in text and "two_60.png" in text
    text = shoot(project, tmp_path / "c", "--strip", "one", "--frames", "8")
    assert (tmp_path / "c/strip-one.jpg").is_file() and "8 of 8" in text
    assert "no such scene" in cli(project, "--scenes", "nope").stderr


@needs_browser
def test_five_at_once_and_a_crash_in_the_middle(project, tmp_path, warm):
    import psutil

    shoot(project, tmp_path / "ref", "--at", "0.5,1,1.5,2.5,3,3.5,4.5,5")
    want = {f.name: pixels(f) for f in (tmp_path / "ref").glob("*.png")}

    def ask(i):
        out = tmp_path / f"u{i}"
        r = cli(project, "--at", "0.5,1,1.5,2.5,3,3.5,4.5,5", "--out", str(out))
        return r.returncode, {f.name: pixels(f) for f in out.glob("*.png")}, r.stdout + r.stderr

    with ThreadPoolExecutor(5) as pool:
        for code, got, text in pool.map(ask, range(5)):
            assert code == 0 and got == want, text
    # one browser process dies: its stills are made again
    with ThreadPoolExecutor(3) as pool:
        jobs = [pool.submit(ask, f"w{i}") for i in range(3)]
        time.sleep(0.9)
        for pid in warm.ask("/status")["workers"][:1]:
            psutil.Process(pid).kill()
        for j in jobs:
            code, got, text = j.result()
            assert code == 0 and got == want, text
    # the server itself dies: the callers start another
    first = warm.ask("/status")
    with ThreadPoolExecutor(3) as pool:
        jobs = [pool.submit(ask, f"s{i}") for i in range(3)]
        time.sleep(0.9)
        psutil.Process(first["pid"]).kill()
        for j in jobs:
            code, got, text = j.result()
            assert code == 0 and got == want, text
    assert warm.ask("/status")["pid"] != first["pid"]
    gone(first["workers"])


def gone(pids, seconds=60):
    import psutil

    end = time.time() + seconds
    while time.time() < end and any(psutil.pid_exists(p) for p in pids):
        time.sleep(0.2)
    assert not [p for p in pids if psutil.pid_exists(p)]


@needs_browser
def test_nothing_stays_open(project, tmp_path, monkeypatch):
    import psutil

    monkeypatch.setenv("CLAUDE_EDIT_STILLS_TEST", str(tmp_path))
    monkeypatch.setenv("CLAUDE_EDIT_STILLS_IDLE_S", "3")
    shoot(project, tmp_path / "a", "--at", "1")
    w = stills.Warm()
    s = w.ask("/status")
    tree = [s["pid"], *(c.pid for c in psutil.Process(s["pid"]).children(recursive=True))]
    assert len(tree) > 3                                              # server, worker, browser and its helpers
    gone(tree, 60)                                                    # they go one after another; a full machine takes its time
    assert not w.state.exists()
