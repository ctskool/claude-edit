"""The split and remembered layout check: what is measured again, what is not, and when it hands over to the ordinary one.
No browser, no GPU, no active project: the lanes are replaced by a stand-in that says what it was asked to measure."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
KIT = ROOT / "templates/charcoal/build_kit"
sys.path[:0] = [str(ROOT / "tools"), str(KIT)]
import layout_gate  # noqa: E402
import layout_shards as shards  # noqa: E402

STAGE = '''<!doctype html>
<html><head><!-- made by tools/build.mjs --><meta charset="UTF-8" /><script src="assets/vendor/gsap.min.js"></script>
<style>
      @font-face { font-family: "Kit"; src: url(assets/fonts/kit.woff2); }
      #facewin { position: absolute; width: 480px; height: 600px; border-radius: 113px; }
</style></head><body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="@END@" data-width="1920" data-height="1080">
      <div id="stage">
        <div id="ground-clip" data-layout-ignore><pre id="ground">@GROUND@</pre></div>
        <div id="facewin">
        <video id="face" class="clip" src="assets/face.mp4" data-start="0" data-duration="@END@" data-media-start="0.004" muted></video>
        </div>
@HOSTS@
        <audio id="voice" src="assets/voice.m4a" data-start="0" data-duration="@END@" data-media-start="0"></audio>
      </div>
    </div>
    <script>
      const tl = gsap.timeline({ paused: true });
      gsap.set("#facewin", { transformOrigin: "0 0", ...{ x: 1344, y: 206, scale: 1 }, opacity: 0 });
      tl.fromTo("#ground", { x: 0 }, { x: -40.5, duration: @END@, ease: "none" }, 0);
@FACE@
      window.__timelines = window.__timelines || {};
      const clock = { t: 0 };
      const main = gsap.timeline({ paused: true });
      main.fromTo(clock, { t: 0 }, { t: @END@, duration: @END@, ease: "none", onUpdate: () => tl.time(clock.t, false) }, 0);
      tl.time(0, false);
      window.__timelines["main"] = main;
    </script>
</body></html>
'''
SCENE = '''<template><style>.a{color:red}</style>
<div id="root" data-composition-id="@ID@" data-width="1920" data-height="1080"><div id="@ID@-wrap"><p class="a">@ID@</p>@MORE@</div></div>
<script>const tl = gsap.timeline({ paused: true });
window.__timelines = window.__timelines || {};
window.__timelines["@ID@"] = tl;</script></template>'''
IDS = ["one", "two", "three", "four"]


class Project:
    """Four scenes of 90 frames. The first frame of the first scene stands 11 ms behind the page's clock for it."""

    def __init__(self, folder):
        self.home, self.full = folder, folder / "full"
        for name in ("assets/vendor", "assets/fonts", "assets/media", "compositions", "tools"):
            (self.full / name).mkdir(parents=True, exist_ok=True)
        self.shift, self.frames, self.ms, self.ids = 0, dict.fromkeys(IDS, 90), 0, list(IDS)
        self.face = ['tl.set("#facewin", { x: 48, y: 582, scale: 0.75 }, {two+0});', 'tl.set("#facewin", { opacity: 1 }, {two+0});',
                     'tl.fromTo("#facewin", { x: 48 }, { x: 90, duration: 0.4, ease: "power2.out" }, {two+1});',
                     'tl.set("#facewin", { opacity: 0 }, {three+0});']
        self.ground, self.stage = "#..#", STAGE
        self.more = {"two": '<img src="assets/media/pic.png">', "three": '<video src="assets/clips/three.mp4"></video>'}
        for name, data in {"assets/vendor/gsap.min.js": "gsap", "assets/fonts/kit.woff2": "font", "assets/voice.m4a": "voice",
                           "assets/media/pic.png": "pic", "assets/face.mp4": "face one", "assets/clips/three.mp4": "clip",
                           "hyperframes.json": "{}", "package.json": "{}", "meta.json": "{}"}.items():
            self.write(name, data)
        self.build()

    def write(self, name, data):
        path = self.full / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data, encoding="utf8", newline="")
        # The checks trust an unchanged stamp only once it is a few seconds old.
        import os
        old = path.stat().st_mtime - 60 - sum(map(ord, data))
        os.utime(path, (old, old))

    def build(self):
        frame, rows, hosts, start = 30 + self.shift, [], [], {}
        for sid in self.ids:
            n = self.frames[sid]
            start[sid] = round(frame / 30 - .011 + self.ms / 1000, 3)
            rows.append({"id": sid, "frame0": frame, "frames": n})
            hosts.append((sid, start[sid], n / 30))
            frame += n
        end = round(frame / 30 + 1, 4)
        host = "\n".join(f'        <div id="{s}" class="scene" data-composition-id="{s}" data-composition-src="compositions/{s}.html" '
                         f'data-start="{a}" data-duration="{d:.3f}" data-track-index="1"></div>' for s, a, d in hosts)
        face = "\n".join("      " + re.sub(r"\{(\w+)\+([\d.]+)\}", lambda m: f"{start.get(m[1], 0) + float(m[2]):.3f}", x) for x in self.face
                         if set(re.findall(r"\{(\w+)\+", x)) <= set(start))
        page = self.stage.replace("@HOSTS@", host).replace("@FACE@", face).replace("@END@", str(end)).replace("@GROUND@", self.ground)
        self.write("index.html", page)
        self.write("tools/slices.json", json.dumps({"slices": rows}))
        for sid in self.ids:
            self.write(f"compositions/{sid}.html", SCENE.replace("@MORE@", self.more.get(sid, "")).replace("@ID@", sid))
        return self


@pytest.fixture
def project(tmp_path, monkeypatch):
    p = Project(tmp_path)
    p.measured, p.answer = [], {}
    p.engine = "browser 1"

    def measure(page, copy, todo, trace=None):
        p.measured += [j["id"] for j in todo]
        p.jobs = todo
        p.copy = copy
        results = {j["id"]: {"layout": [{"code": "content_overlap", "selector": "#" + j["id"], "text": "x", "time": j["base"][0],
                                         "times": j["base"][:2], "sourceFile": f"compositions/{j['id']}.html"}],
                             "audit": [], "samples": len(j["base"]), "asked": [], "clean": True} for j in todo}
        problems = {"errors": [], "failed_requests": [], "runtime": []}
        for sid, change in p.answer.items():
            if sid in results:
                results[sid].update(change.get("result", {}))
                for k in problems:
                    problems[k] += change.get(k, [])
        return results, problems, 2

    monkeypatch.setattr(shards, "measure", measure)
    monkeypatch.setattr(shards, "browser_stamp", lambda: '@["%s",1,1]' % p.engine)
    # A stand-in for ffprobe: the first word of the file is its shape, the rest its picture.
    monkeypatch.setattr(shards.Seen, "shape", lambda self, path: (Path(path).read_text("utf8").split()[0], 1e6 if "short" not in Path(path).read_text("utf8") else 5.))
    monkeypatch.setenv("CLAUDE_EDIT_LAYOUT_SEEN", "1")
    monkeypatch.setenv("CLAUDE_EDIT_LAYOUT_SPLIT", "1")

    def check(step=1.0, only=None):
        p.measured.clear()
        rows = [r for r in layout_gate.current_slices(p.full) if not only or r["id"] in only]
        p.report = shards.check(p.full, rows, step, layout_gate.sample_times, layout_gate.working_copy)
        assert p.report[2]["measured"] == len(p.measured) and p.report[2]["reused"] == len(rows) - len(p.measured)
        assert [f["selector"] for f in p.report[0]["layout"]["findings"]] == ["#" + r["id"] for r in rows]
        return list(p.measured)

    p.check = check
    assert check() == IDS
    assert check() == []
    return p


def test_nothing_changed_measures_nothing_and_says_the_same(project):
    first = project.report[:2]
    assert project.check() == [] and project.report[:2] == first
    assert not Path(project.copy).exists()


def test_one_edited_scene_is_the_only_one_measured(project):
    project.more["one"] = "<p>new words</p>"
    project.build()
    assert project.check() == ["one"]
    del project.more["one"]                       # and back again: that page is still known
    project.build()
    assert project.check() == []


@pytest.mark.parametrize("name,data,expect", [
    ("assets/media/pic.png", "another picture", ["two"]),
    ("assets/clips/three.mp4", "clip2 with another shape", ["three"]),
    ("assets/clips/three.mp4", "clip same shape, new picture", []),
    ("assets/clips/three.mp4", "clip but short", ["three"]),
    ("assets/fonts/kit.woff2", "another font", IDS),
    ("assets/vendor/gsap.min.js", "another gsap", IDS),
    ("assets/face.mp4", "face two, other words, same shape", []),
    ("assets/face.mp4", "wideface", IDS),
    ("assets/face.mp4", "face short", ["two", "three", "four"]),      # ends at 5 s: only scene one is covered
    ("assets/voice.m4a", "another voice", []),
    ("hyperframes.json", '{"a":1}', IDS),
    ("package.json", '{"a":1}', IDS),
    ("meta.json", '{"a":1}', IDS),
])
def test_every_file_a_scene_depends_on(project, name, data, expect):
    project.write(name, data)
    assert project.check() == expect
    assert project.check() == []


@pytest.mark.parametrize("name,expect", [("assets/media/pic.png", ["two"]), ("assets/face.mp4", IDS), ("assets/voice.m4a", IDS),
                                         ("assets/fonts/kit.woff2", IDS), ("assets/clips/three.mp4", ["three"])])
def test_a_missing_file_is_a_change(project, name, expect):
    (project.full / name).unlink()
    assert project.check() == expect


def test_same_size_and_old_date_do_not_hide_new_content(project):
    import os
    path = project.full / "assets/media/pic.png"
    stat = path.stat()
    path.write_text("cip", encoding="utf8")                         # same length, same file, a fresh date
    assert project.check() == ["two"]
    path.unlink()
    path.write_text("ipc", encoding="utf8")                         # a new file set back to the first date
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    assert project.check() == ["two"]


def test_stage_and_its_style(project):
    project.stage = STAGE.replace("border-radius: 113px", "border-radius: 20px")
    project.build()
    assert project.check() == IDS
    project.stage = STAGE.replace("<div id=\"facewin\">", "<div id=\"facewin\"><b>LIVE</b>")
    project.build()
    assert project.check() == IDS
    project.stage = STAGE.replace("<div id=\"facewin\">", "<div id=\"facewin\"><b class=\"live\">LIVE</b>")
    project.build()
    with pytest.raises(shards.NotSplit, match="class and no id"):
        project.check()


def test_ground_and_comments_are_not_layout(project):
    project.ground = "completely ~ different ~ ground"
    project.stage = STAGE.replace("x: -40.5", "x: -99.25").replace("</head>", "<!-- built today --></head>")
    project.build()
    assert project.check() == []
    project.stage = STAGE.replace('#ground", { x: 0 }', '#ground", { x: 0, zIndex: 9 }')      # not the builder's line
    project.build()
    assert project.check() == IDS


def test_face_window_counts_where_it_stands_and_moves_during_the_scene(project):
    project.face[2] = project.face[2].replace("x: 90", "x: 400")
    project.build()
    assert project.check() == ["two"]
    project.face[2] = project.face[2].replace("{two+1}", "{two+1.2}")
    project.build()
    assert project.check() == ["two"]
    project.face[0] = project.face[0].replace("y: 582", "y: 100")
    project.build()
    assert project.check() == ["two"]                               # hidden in one, three and four: where it waits is no matter
    project.face[3] = project.face[3].replace("{three+0}", "{four+0}")
    project.build()
    assert project.check() == ["three"]
    project.face[1] = project.face[1].replace("opacity: 1", "autoAlpha: 1")      # still a plain value, but another one
    project.build()
    assert project.check() == ["two", "three", "four"]              # it no longer counts as hidden
    project.face[1] = 'tl.add(() => slide("#facewin"), {two+0});'   # not a line the builder writes: part of the stage
    project.build()
    assert project.check() == IDS


def test_the_same_scenes_after_a_cut_elsewhere(project):
    first = [f["time"] for f in project.report[0]["layout"]["findings"]]
    project.shift = 47                                              # whole frames, not whole tenths: rounding moves the clock a ms
    project.build()
    assert project.check() == []
    assert [f["time"] for f in project.report[0]["layout"]["findings"]] == pytest.approx([t + 47 / 30 for t in first], abs=.0021)
    project.ms = 9                                                  # the same frames, but the scene's clock moved under them
    project.build()
    assert project.check() == IDS


@pytest.mark.parametrize("old,new", [
    ('data-media-start="0.004"', 'data-media-start="7.504"'),                    # his camera from another moment
    ("clock = { t: 0 }", "clock = { t: 12.5 }"),                                 # the video's clock from 12.5 s: a pilot
    ('<video id="face" ', '<video id="face-r0" '),                               # a reel with several camera films
])
def test_a_page_with_another_clock_counts_in_full(project, old, new):
    project.stage = STAGE.replace(old, new)
    project.build()
    assert project.check() == IDS and project.check() == []
    project.shift = 30
    project.build()
    assert project.check() == IDS


def test_where_the_window_starts_is_part_of_the_first_scenes(project):
    project.stage = STAGE.replace("{ x: 1344, y: 206, scale: 1 }, opacity: 0 }", "{ x: 1344, y: 206, scale: 1 } }")
    project.build()
    assert project.check() == ["one"]                               # shown until scene two moves it
    project.stage = project.stage.replace("y: 206", "y: 300")
    project.build()
    assert project.check() == ["one"]


def test_length_and_sample_step(project):
    project.frames["two"] = 96
    project.build()
    assert project.check() == ["two"]                               # three and four moved by whole frames
    assert project.check(step=.5) == IDS
    assert project.check() == []


def test_order_and_neighbours_do_not_matter(project):
    project.ids = ["one", "four", "two", "three"]
    project.build()
    assert project.check() == []
    project.ids = ["one", "two"]
    project.build()
    assert project.check() == []
    assert project.check(only={"two"}) == []


def test_tools_engine_and_browser(project, monkeypatch, tmp_path):
    for path in shards.ENGINE:
        assert path.is_file()
    pinned = list(dict.fromkeys(re.findall(r"^ '(dist/[^']+)':", shards.LANE.read_text("utf8"), re.M)))
    assert len(pinned) >= 9 and all((shards.HF / p).is_file() for p in pinned)
    real = shards.Seen.sha
    for changed in [*shards.ENGINE, *(shards.HF / p for p in pinned)]:
        with monkeypatch.context() as m:
            m.setattr(shards.Seen, "sha", lambda self, path, stat=None: "changed" if Path(path) == changed else real(self, path, stat))
            assert project.check() == IDS, changed
        assert project.check() == []
    project.engine = "browser 2"
    (project.home / "checks/.layout-seen/files.json").unlink()
    assert project.check() == IDS


def test_files_only_known_from_the_run_itself(project):
    project.write("assets/data/late.json", "1")
    project.answer["four"] = {"result": {"asked": ["assets/data/late.json"]}}
    project.more["four"] = "<i></i>"
    project.build()
    assert project.check() == ["four"]
    assert project.check() == []
    project.write("assets/data/late.json", "2")
    assert project.check() == ["four"]
    project.answer["four"] = {"result": {"asked": ["https://example.com/x.js"]}}
    project.write("assets/data/late.json", "3")
    assert project.check() == ["four"] and project.check() == ["four"]          # not ours to know: always measured


def test_a_neighbours_file_binds_only_scenes_that_could_have_asked_for_it(project):
    asked = {"result": {"asked": ["assets/media/pic.png"]}}                     # scene two names it; one and four shared its page
    project.answer.update(one=asked, four=asked)
    project.more.update(one="<script>const n = 1</script>", four="<script>new Image().src = name + '.png'</script>")
    project.build()
    project.write("assets/fonts/kit.woff2", "all again")
    assert project.check() == IDS and project.check() == []
    project.write("assets/media/pic.png", "other picture")
    assert project.check() == ["two", "four"]


def test_a_page_with_errors_is_never_kept(project):
    for trouble in ({"errors": ["bad script"]}, {"failed_requests": ["404 /x.png"]}, {"runtime": [{"code": "x", "severity": "error"}]}):
        project.answer["two"] = {"result": {"clean": False}, **trouble}
        project.more["two"] = json.dumps(trouble).replace(".png", "")
        project.build()
        assert project.check() == ["two"] and project.check() == ["two"]


def test_a_page_changed_while_it_was_measured_is_not_kept(project, monkeypatch):
    stand_in = shards.measure

    def edited(*args):
        out = stand_in(*args)
        project.write("assets/media/pic.png", "changed meanwhile")
        return out

    project.more["two"] += "<u></u>"
    project.build()
    with monkeypatch.context() as m:
        m.setattr(shards, "measure", edited)
        assert project.check() == ["two"]
    assert project.check() == ["two"]


@pytest.mark.parametrize("first", ["chapter", "assembled"])
def test_chapter_copy_and_assembled_edit_share_answers(project, first):
    project.more["one"] = "<script>const v = document.createElement('video')</script>"
    project.more["three"] += '<img src="assets/media/pic.png"><img src="assets/zz.png">'          # its clip sorts elsewhere in a chapter
    project.build()
    chapter = project.home / "full-A"
    shutil.copytree(project.full, chapter)
    (chapter / "writer-clips").mkdir()
    shutil.move(chapter / "assets/clips/three.mp4", chapter / "writer-clips/three.mp4")
    page = chapter / "compositions/three.html"
    page.write_text(page.read_text("utf8").replace("assets/clips/", "writer-clips/"), encoding="utf8", newline="")
    project.write("assets/fonts/kit.woff2", "font of today")
    shutil.copy2(project.full / "assets/fonts/kit.woff2", chapter / "assets/fonts/kit.woff2")
    copies = [chapter, project.full] if first == "chapter" else [project.full, chapter]
    for k, full in enumerate(copies):
        clips = "writer-clips" if full == chapter else "assets/clips"
        project.answer.update(one={"result": {"asked": [clips + "/three.mp4"]}})             # a clip its script put together
        project.measured.clear()
        shards.check(full, layout_gate.current_slices(full), 1.0, layout_gate.sample_times, layout_gate.working_copy)
        assert project.measured == ([] if k else IDS)


@pytest.mark.parametrize("damage", ["", "{", '{"key": 1}', "[]"])
def test_a_damaged_record_is_measured_again(project, damage):
    for path in (project.home / "checks/.layout-seen").rglob("*.json"):
        path.write_text(damage, encoding="utf8")
    assert project.check() == IDS
    assert project.check() == []


def test_switches(project, monkeypatch):
    monkeypatch.setenv("CLAUDE_EDIT_LAYOUT_SEEN", "0")
    assert project.check() == IDS and project.check() == IDS


# ---- what one small page cannot show ----

@pytest.mark.parametrize("more,why", [
    ("<style>* { letter-spacing: 1px }</style>", "bare"),
    ("<style>@property --x { syntax: '*'; inherits: false }</style>", "@property"),
    ("<style>@import url(x.css);</style>", "@import"),
    ("<style>@layer a { p { top: 1px } }</style>", "@layer"),
    ('<link rel="stylesheet" href="x.css">', "stylesheet"),
    ("<script>gsap.defaults({ ease: 'none' })</script>", "gsap.defaults"),
    ("<script>gsap.registerEase('hop', p => p)</script>", "registerEase"),
    ("<script>document.body.style.zoom = 2</script>", "document.body"),
    ("<script>window.shared = 1</script><!-- -->", None),
    ("<div data-composition-src='x.html'></div>", "composition inside"),
])
def test_scenes_that_reach_outside_go_to_the_assembled_page(project, more, why):
    project.more["one"] = more
    project.build()
    if why is None:                                                 # a global of its own is no trouble until another scene uses it
        assert project.check() == ["one"]
        project.more["two"] = more
        project.build()
        why = "window.shared"
    with pytest.raises(shards.NotSplit, match=re.escape(why)):
        project.check()


def test_the_same_name_with_another_meaning(project):
    key, font = "<style>@keyframes k{from{top:0}to{top:%dpx}}</style>", "<style>@font-face{font-family:F;src:url(%s)}</style>"
    project.more.update(one=key % 1, four=key % 1)
    project.build()
    assert project.check() == ["one", "four"]
    project.more["four"] = key % 2
    project.build()
    with pytest.raises(shards.NotSplit, match="four and one both define keyframes k"):
        project.check()
    project.more.update(one=font % "a.woff2", four=font % "b.woff2")
    project.build()
    with pytest.raises(shards.NotSplit, match="both define font F"):
        project.check()
    project.more.update(one='<b id="facewin"></b>', four="")
    project.build()
    with pytest.raises(shards.NotSplit, match="one and the stage both use the id facewin"):
        project.check()
    project.more.update(one='<b id="same"></b>', four='<b id="same"></b>')
    project.build()
    with pytest.raises(shards.NotSplit, match="both use the id same"):
        project.check()


def test_pages_the_builder_did_not_write(project):
    page = (project.full / "index.html").read_text("utf8")
    two = re.search(r'<div id="two".*?></div>', page)[0]
    start = float(re.search(r'data-start="([\d.]+)"', two)[1])
    for change in (page.replace(two, two.replace('class="scene"', 'class="scene other"')),
                   page.replace(two, two.replace(f'data-start="{start}"', f'data-start="{start - 1}"')),
                   page.replace(two, two.replace('compositions/two.html', 'compositions/one.html')),
                   page.replace(two, "")):
        project.write("index.html", change)
        with pytest.raises(shards.NotSplit):
            project.check()


# ---- the gate around it ----

def run_gate(project, monkeypatch, *args):
    out = project.home / "result.json"
    out.unlink(missing_ok=True)
    monkeypatch.setattr(sys, "argv", ["layout_gate.py", str(project.home), "--json", str(out), *args])
    with pytest.raises(SystemExit) as stop:
        layout_gate.main()
    return stop.value.code, json.loads(out.read_text("utf8")) if out.exists() else None


def test_gate_reads_the_split_report_and_keeps_its_exit_codes(project, monkeypatch, capsys):
    code, data = run_gate(project, monkeypatch)
    assert code == 1 and {r["scene"] for r in data["rows"] if r["fail"]} == set(IDS)       # seen twice each
    assert data["samples"] == len({t for _, t in layout_gate.sample_times(layout_gate.current_slices(project.full))})
    assert data["split"]["reused"] == 4 and data["missing_media"] == []
    assert "4 unchanged" in capsys.readouterr().err
    code, data = run_gate(project, monkeypatch, "--preview-scenes", "two")
    assert code == 1 and data["scope"] == "isolated-preview" and data["scenes"] == ["two"]


@pytest.mark.parametrize("trouble", [{"errors": ["bad script"]}, {"failed_requests": ["404 /x.png"]}])
def test_gate_never_passes_an_incomplete_page(project, monkeypatch, trouble):
    project.answer["two"] = {"result": {"clean": False}, **trouble}
    project.more["two"] = "<s></s>"
    project.build()
    for _ in range(2):
        code, data = run_gate(project, monkeypatch)
        assert "Incomplete layout audit" in str(code) and data is None


@pytest.mark.parametrize("why", ["refused", "crash", "off"])
def test_gate_falls_back_to_the_ordinary_check_and_says_so(project, monkeypatch, capsys, why):
    calls = []

    def ordinary(copy, times, end, start=0):
        calls.append("check")
        return {"browserSkipped": False, "layout": {"samples": times, "truncated": False, "findings": []}, "runtime": {"ok": True, "findings": []}}

    monkeypatch.setattr(layout_gate, "run_check", ordinary)
    monkeypatch.setattr(layout_gate, "run_audit", lambda copy, times: calls.append("audit") or {"samples": len(times), "findings": [], "errors": [], "failed_requests": []})
    if why == "refused":
        project.more["one"] = "<style>* { top: 0 }</style>"
        project.build()
    elif why == "crash":
        project.more["one"] = "<s></s>"
        project.build()
        monkeypatch.setattr(shards, "measure", lambda *a: 1 / 0)
    else:
        monkeypatch.setenv("CLAUDE_EDIT_LAYOUT_SPLIT", "0")
    code, data = run_gate(project, monkeypatch)
    err = capsys.readouterr().err
    assert code == 0 and "split" not in data and calls == ["check", "audit"]
    assert ("the ordinary way" in err) == (why != "off")
    assert why != "crash" or "ZeroDivisionError" in err


# ---- small parts ----

def test_only_findings_on_the_stage_are_joined_over_scenes():
    def found(selector, *times, code="content_overlap"):
        return {"sourceFile": "index.html", "selector": selector, "code": code, "time": times[0], "times": list(times)}
    out = shards.across([found("#facewin", 5, 6), found("span.opt", 5), found("#a-title", 5), found("#facewin", 2, 5), found("span.opt", 9),
                         found("#facewin", 7, code="text_cut")], {"facewin", "face", "root"})
    assert [(f["selector"], f["time"], f["times"]) for f in out] == [("#facewin", 2, [2, 5, 6]), ("span.opt", 5, [5]), ("#a-title", 5, [5]),
                                                                      ("span.opt", 9, [9]), ("#facewin", 7, [7])]


def test_groups_keep_every_scene_and_stay_small():
    for n, lanes in ((1, 8), (5, 8), (42, 8), (42, 2), (188, 8), (521, 8), (521, 1)):
        todo = [{"id": i, "base": [0] * (3 + i * 7 % 6)} for i in range(n)]
        out = shards.groups(todo, lanes)
        assert sorted(j["id"] for g in out for j in g) == list(range(n))
        assert max(map(len, out)) <= shards.MOST and len(out) >= min(n, lanes) - 1


class FakeLane:
    """A browser lane that only gets through groups `works` accepts."""
    works = staticmethod(lambda ids: True)
    asked = []

    def __init__(self, copy, log):
        self.said, lane = [{"ready": True}], self

        class Pipe:
            def write(self, data):
                job = json.loads(data)
                ids = [j["id"] for j in job["scenes"]]
                FakeLane.asked.append(ids)
                if not FakeLane.works(ids):
                    lane.said.append({"failed": "Navigation timeout"})
                    return
                Path(job["out"]).write_text(json.dumps({"ready": True, "errors": [], "failed_requests": [], "runtime": [], "samples": 1, "open_ms": 1, "ms": 1,
                                                        "scenes": {j["id"]: {"samples": len(j["base"]), "layout": [], "audit": []} for j in job["scenes"]}}))
                lane.said.append({"done": True})

            def flush(self):
                pass
        self.proc = type("P", (), {"stdin": Pipe()})()

    def say(self):
        return self.said.pop(0)

    def close(self):
        pass


@pytest.fixture
def lanes(monkeypatch, tmp_path):
    monkeypatch.setattr(shards, "Lane", FakeLane)
    monkeypatch.setattr(FakeLane, "asked", [])
    monkeypatch.setenv("CLAUDE_EDIT_LAYOUT_LANES", "3")
    page = type("Page", (), {"with_scenes": lambda self, ids: "page"})()
    todo = [{"id": f"s{i:02}", "base": [1, 2]} for i in range(30)]

    def go(works, name="copy"):
        monkeypatch.setattr(FakeLane, "works", staticmethod(works))
        (tmp_path / name).mkdir()
        return shards.measure(page, tmp_path / name, todo)
    return go


def test_a_group_that_fails_is_tried_in_smaller_parts(lanes):
    results, problems, _ = lanes(lambda ids: len(ids) <= 5)
    assert sorted(results) == [f"s{i:02}" for i in range(30)] and not any(problems.values())
    assert any(len(g) > 5 for g in FakeLane.asked) and len(FakeLane.asked) < 30        # and no group was measured twice
    assert sorted(i for g in FakeLane.asked if len(g) <= 5 for i in g) == sorted(results)


def test_one_scene_that_never_gets_through_does_not_cost_the_others(lanes):
    with pytest.raises(shards.Unmeasured, match="s07.*Navigation timeout") as stop:
        lanes(lambda ids: "s07" not in ids)
    assert "s07" not in stop.value.results and len(stop.value.results) >= 10


def test_a_browser_that_always_fails_stops_soon(lanes):
    with pytest.raises(shards.Unmeasured):
        lanes(lambda ids: False)
    assert len(FakeLane.asked) <= shards.MISSES + 4


def test_going_on_measures_only_what_was_left(project, monkeypatch, capsys):
    whole, seen = shards.measure, []

    def tired(page, copy, todo, trace=None):
        seen.append([j["id"] for j in todo])
        if len(seen) == 1:
            results, _, _ = whole(page, copy, todo[:2], trace)
            error = shards.Unmeasured("three could not be measured")
            error.results = results
            raise error
        return whole(page, copy, todo, trace)
    monkeypatch.setattr(shards, "measure", tired)
    project.more.update({sid: "<b>new</b>" for sid in IDS})
    project.build()
    code, data = run_gate(project, monkeypatch)
    assert seen == [IDS, IDS[2:]] and data["split"]["reused"] == 2 and code == 1
    assert "Going on with the scenes that are left" in capsys.readouterr().err


def test_lane_slots_are_shared_and_never_block(monkeypatch, tmp_path):
    monkeypatch.setattr(shards.tempfile, "gettempdir", lambda: str(tmp_path))
    monkeypatch.setattr(shards, "free_memory", lambda: 64e9)
    monkeypatch.setattr(shards.os, "cpu_count", lambda: 28)
    monkeypatch.delenv("CLAUDE_EDIT_LAYOUT_LANES", raising=False)
    with shards.lanes_for(64) as a, shards.lanes_for(64) as b, shards.lanes_for(64) as c:
        assert (a, b, c) == (8, 2, 1)
    with shards.lanes_for(3) as a:
        assert a == 3
    monkeypatch.setattr(shards, "free_memory", lambda: 5.3e9)
    with shards.lanes_for(64) as a:
        assert a == 2


def test_the_finer_grid_sees_whatever_stays_half_a_second():
    for frames in (20, 47, 90, 301):
        row = {"id": "x", "start": 10., "end": 10 + frames / 30}
        first, times, base, fine, behind = shards.scene_frames(row, (9.991, frames / 30, ""), 1.0, layout_gate.sample_times)
        assert (first, behind) == (300, 9) and len(times) == len(base) and not set(base) & set(fine)
        looks = sorted({*base, *fine})
        assert all(b - a <= shards.GRID + 1 for a, b in zip(looks, looks[1:]))


def staying(looks):
    lane = (KIT / "layout_shards.mjs").as_uri()
    code = (f"import {{staying}} from {json.dumps(lane)};const looks={json.dumps(looks)}.map(([time,own,...keys])=>"
            "({time,own:!!own,found:new Map(keys.map(k=>[k,{k,time}]))}));console.log(JSON.stringify(staying(looks,%s).map(i=>[i.k,i.time])))" % shards.HOLD)
    out = subprocess.run(["node", "--input-type=module", "-e", code], capture_output=True, text=True, cwd=ROOT)
    assert not out.returncode, out.stderr
    return json.loads(out.stdout)


def test_dense_finds_count_when_they_stay():
    assert staying([[0, 1], [.25, 0, "a"], [.5, 1]]) == [["a", .25]]                       # missed by the samples: one sighting
    assert staying([[0, 1], [.4, 0, "a"], [.5, 1, "a"]]) == []                              # a flash the sample saw already
    assert staying([[0, 1, "a"], [.25, 0, "a"], [.5, 1, "a"]]) == [["a", .25]]              # stays: every sighting counts
    assert staying([[0, 1], [.25, 0, "a"], [.4, 0], [.5, 0, "a"], [.75, 0]]) == [["a", .25]]            # twice, one look each
    # half a second between looks 7 frames apart: two sightings, 0.23 s from the first to the last. The ordinary gate fails it.
    assert staying([[0, 1], [.2333, 0, "a"], [.4667, 0, "a"], [.7, 0]]) == [["a", .2333], ["a", .4667]]
    assert staying([[0, 0, "a"], [.25, 0, "a", "b"], [.5, 0, "a"]]) == [["a", 0], ["a", .25], ["a", .5], ["b", .25]]


def test_lane_refuses_another_hyperframes(tmp_path):
    lane = (KIT / "layout_shards.mjs").as_uri()
    code = f"import {{qualified}} from {json.dumps(lane)};console.log(qualified(process.argv[1])===null,qualified(process.argv[2])===null)"
    pinned = re.findall(r"^ '(dist/[^']+)':", shards.LANE.read_text("utf8"), re.M)
    for name in [*pinned, "package.json"]:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(shards.HF / name, tmp_path / name)
    for name in pinned:
        with (tmp_path / name).open("ab") as f:
            f.write(b"\n")
        out = subprocess.run(["node", "--input-type=module", "-e", code, str(tmp_path), str(shards.HF)], capture_output=True, text=True, cwd=ROOT)
        assert out.stdout.split() == ["true", "false"], (name, out.stderr)
        shutil.copyfile(shards.HF / name, tmp_path / name)
