"""The still taker: same pictures as `hyperframes snapshot`, never an old one, and nothing left running."""
import hashlib
import json
import os
from pathlib import Path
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
    at = "0,0.7,1.9667,2,3.1,4,5.2,5.9667"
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
