"""A slice's key holds what its picture is made of: nothing else renders it again, and nothing real is missed."""
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from types import SimpleNamespace
import hashlib

import pytest

ROOT = Path(__file__).resolve().parents[2]
KIT = ROOT / "templates/charcoal/build_kit"
sys.path[:0] = [str(KIT), str(ROOT / "tools")]
import long_build
import long_cache
import long_evidence
import long_keys
import long_warm
sys.modules.pop("new_project", None)          # both kits have one, and another test file may have loaded the other
import new_project

GSAP = ROOT / "node_modules/hyperframes/dist/vendor/npm/gsap@3.15.0/dist/gsap.min.js"
SCENES = '''import {{ face, scene, clipTag, screenFull }} from "../kit.mjs";
face({a}, "right", 0);
{body}
'''


def save(path, item):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(item), encoding="utf8")


@pytest.fixture
def video(tmp_path):
    if not GSAP.is_file():
        pytest.skip("no pinned HyperFrames")
    h = tmp_path / "work/video"
    f = h / "full"
    shutil.copytree(KIT / "tools", f / "tools", ignore=shutil.ignore_patterns("__pycache__"))
    for name in ("hyperframes.json", "package.json"):
        shutil.copy2(KIT / "project" / name, f / name)
    save(f / "meta.json", {})
    (f / "compositions").mkdir()
    (f / "tools/sections").mkdir(exist_ok=True)
    shutil.copytree(KIT / "assets/fonts", f / "assets/fonts")
    (f / "assets/vendor").mkdir()
    shutil.copy2(GSAP, f / "assets/vendor/gsap.min.js")
    (f / "assets/stills").mkdir()
    for name in ("one.png", "two.png"):
        (f / "assets/stills" / name).write_bytes(name.encode())
    (f / "assets/face.mp4").write_bytes(b"face")
    save(f / "tools/video.json", {"id": "video", "fps": 30, "end0": 12, "face": {"radius": 113}, "series": {"label": "p", "count": 4}})
    save(f / "tools/retime.json", [])
    words = [["Begin", 0.0, .3, 0], ["End", 11, 11.3, 1]]
    save(f / "assets/words.json", words)
    save(h / "raw/cut_words.json", words)
    save(h / "raw/edl.json", {"fps": 30, "dur": 12, "inputs": {"x": 1}, "keeps": [[0, 360]]})
    save(h / "raw/session.json", {"schema": 3})
    (h / "raw/cut.mp4").write_bytes(b"cut")
    for j, name in enumerate(("one", "two", "three", "four")):
        a, b = j * 3, j * 3 + 3
        art = f'<img src="assets/stills/{name}.png">' if j < 2 else "<p>Words</p>"
        (f / f"tools/sections/0{j}-{name}.mjs").write_text(SCENES.format(a=a, body=(
            f'scene("{name}",{a},{b},{{html:`{art}`, tl:()=>"", exit:false}});')), encoding="utf8")
    return h


def keys(home):
    job = long_evidence.Render(home, SimpleNamespace(rev="t1", partial=False, dry=True, res=""), "nvenc")
    with job:
        slices = job.build()
        job.prepare(slices, 30)
    return {s["id"]: (s["key"], s["pg"]["pkey"]) for s in slices}, job


def changed(a, b, part=0):
    return {i for i in a if a[i][part] != b[i][part]}


def edit(path, old, new):
    text = path.read_text("utf8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf8")


@pytest.fixture
def v3(monkeypatch):
    monkeypatch.setattr(long_evidence, "v3", lambda raw: True)
    monkeypatch.delenv("CLAUDE_EDIT_WIDE_KEYS", raising=False)


def test_an_edit_that_no_picture_uses_keeps_every_slice(video, v3):
    before, job = keys(video)
    assert job.shell and job.built
    f = video / "full"
    edit(f / "tools/build.mjs", "const PLACE = {", "const PLACE = { spare: \"{ x: 1, y: 2, scale: 1 }\",")
    (f / "tools/kit.mjs").write_text((f / "tools/kit.mjs").read_text("utf8") + "\nexport const spare = 1;\n", "utf8")
    save(f / "assets/chart-data.json", [1])
    (f / "assets/stills/later.png").write_bytes(b"x")
    cfg = json.loads((f / "tools/video.json").read_text())
    save(f / "tools/video.json", cfg | {"media_rev": 7})
    after, _ = keys(video)
    assert after == before


def test_the_switch_restores_the_wide_key(video, v3, monkeypatch):
    narrow, job = keys(video)
    monkeypatch.setenv("CLAUDE_EDIT_WIDE_KEYS", "1")
    wide, _ = keys(video)
    assert changed(narrow, wide) == set(wide)
    # A slice rendered under the wide key is still found.
    assert all(wide[i][0] in {k for k, _ in job.legacy_keys[narrow[i][0]]} for i in wide)
    save(video / "full/assets/chart-data.json", [1])
    assert changed(wide, keys(video)[0]) == set(wide)


@pytest.mark.parametrize("what, expected", [
    ("still", {"one"}), ("font", "all"), ("gsap", "all"), ("engine", "all"), ("stage", "all"), ("ground", "all"),
    ("template", "all"), ("word", {"three"}), ("face", "all"), ("radius", "all"), ("shell script", "all")])
def test_every_real_change_is_a_miss(video, v3, what, expected):
    before, _ = keys(video)
    f = video / "full"
    if what == "still":
        (f / "assets/stills/one.png").write_bytes(b"other")
    elif what == "font":
        next((f / "assets/fonts").glob("geist-mono-latin-500*")).write_bytes(b"other")
    elif what == "gsap":
        (f / "assets/vendor/gsap.min.js").write_bytes(b"other")
    elif what == "engine":
        edit(f / "hyperframes.json", "{", "{ ")
    elif what == "stage":
        edit(f / "tools/build.mjs", "#stage { position: absolute;", "#stage { opacity: .9; position: absolute;")
    elif what == "ground":
        edit(f / "tools/build.mjs", "#ground { position: absolute;", "#ground { opacity: .9; position: absolute;")
    elif what == "template":
        edit(f / "tools/kit.mjs", "#root { position: absolute; inset: 0; }", "#root { position: absolute; inset: 1px; }")
    elif what == "word":
        edit(f / "tools/sections/02-three.mjs", "Words", "Other words")
    elif what == "face":
        (f / "assets/face.mp4").write_bytes(b"other")
    elif what == "radius":
        cfg = json.loads((f / "tools/video.json").read_text())
        save(f / "tools/video.json", cfg | {"face": {"radius": 9}})
    elif what == "shell script":
        edit(f / "tools/build.mjs", "main.seek(0);", "main.seek(0); main.timeScale(1);")
    after, _ = keys(video)
    assert changed(before, after) == (set(before) if expected == "all" else expected)
    # The window is ffmpeg's work: the browser picture under it is kept.
    if what in ("face", "radius"):
        assert not changed(before, after, 1)
    else:
        assert changed(before, after, 1) == changed(before, after)


def test_ground_is_the_kits_own():
    """Python writes the strip the kit's JavaScript writes. If they part, the shell counts it raw and every key is wide or new."""
    text = (KIT / "tools/build.mjs").read_text("utf8")
    assert "374761393" in text and "668265263" in text
    drift, strip = long_keys.ground(30.0)
    assert drift == 200 and strip.count("\n") == 9


@pytest.mark.parametrize("extra", [
    "document.body.style.color='red'", "el.src='assets/x.png'", "const a='assets/'", "fetch('x')", "new Image()", "window.foo()",
    "el.style.backgroundImage='x'", "el['inner'+'HTML']; el.innerHTML='x'", "'\\u0061'", "eval('1')", "import('x')",
    "el.setAttribute('href','x')", "document.createElement('img')", "[].constructor", "document['body']",
    "el.setAttribute(name,'x')", "el.setAttribute('src','x')", "el.setAttribute('style',x)", "el.setAttribute('d', a['src'])",
    "el['setAttribute']('href','x')", "c.getContext('webgl')", "c.getContext(kind)", "c.getContext('2d').drawImage(new Image(),0,0)"])
def test_a_script_that_could_load_a_file_is_not_named(extra):
    page = "<template><style>p{}</style><script>document.querySelector('p'); window.__timelines={}; %s</script></template>"
    assert long_keys.loads(page % "", scripts=1) == set()
    with pytest.raises(long_keys.Unproven):
        long_keys.loads(page % extra, scripts=1)


@pytest.mark.parametrize("body", [
    '<iframe src="assets/a.html"></iframe>', '<object data="x"></object>', '<link rel="stylesheet" href="x.css">',
    '<img srcset="assets/a.png 2x">', '<img src="https://example.com/a.png">', '<img src="assets/../raw/a.png">',
    '<p onclick="x()">', '<svg><use href="assets/a.svg#x"/></svg>', "<style>@import 'x.css';</style>",
    '<style>p{background:image-set("assets/a.png" 1x)}</style>', "<style>p{background:u\\72l(assets/a.png)}</style>",
    '<div style="background:url(assets/a.css)">', "<script>1</script>", '<script src="assets/a.js"></script>'])
def test_a_page_that_could_load_a_file_unseen_is_not_named(body):
    with pytest.raises(long_keys.Unproven):
        long_keys.loads(f"<template>{body}<script>1</script></template>", scripts=1)


def test_every_named_file_counts():
    found = long_keys.loads('<template><style>p{background:url("assets/a.png")} @font-face{src:url(assets/f.woff2)}</style>'
                            '<div style="mask:url(\'assets/b%20c.svg\')"></div><video src="assets/clips/v.mp4" poster="assets/p.jpg"></video>'
                            '<script>1</script></template>', scripts=1)
    assert found == {"assets/a.png", "assets/f.woff2", "assets/b c.svg", "assets/clips/v.mp4", "assets/p.jpg"}


# ---------- the cut ----------
def cut_home(folder, pieces, sha="a" * 64, fps=30):
    save(folder / "raw/edl.json", {"fps": fps})
    save(folder / "raw/rendered.json", {"outputs": {"cut.mp4": {"sha256": sha}}, "pieces": {"cut.mp4": pieces}})
    return long_keys.Cut(folder, {"screen": sha})


def test_a_shot_that_only_moved_keeps_its_name(tmp_path):
    a, b, c = "1" * 64, "2" * 64, "3" * 64
    one = cut_home(tmp_path / "a", [[a, 90], [b, 200], [c, 90]])
    two = cut_home(tmp_path / "b", [[b, 200], [c, 90]], "b" * 64)
    assert one.span("screen", 4.0, 60) == two.span("screen", 1.0, 60)
    assert one.span("screen", 4.0, 60) != two.span("screen", 1.033, 60)
    assert one.span("screen", 4.0, 60) != two.span("screen", 1.0, 61)
    # Same first frame, but more than half a frame early: ffmpeg shows it twice. Near the half, the millisecond counts.
    assert one.span("screen", 4.001, 60) == one.span("screen", 4.015, 60) != one.span("screen", 4.02, 60)
    assert one.span("screen", 4.02, 60) == one.span("screen", 4.033, 60) != one.span("screen", 4.016, 60)
    assert one.span("screen", 4.016, 60) != one.span("screen", 4.017, 60)
    # A moment that now runs into another piece, another recording or the held end is another picture.
    other = cut_home(tmp_path / "c", [[a, 90], [c, 200], [b, 90]], "c" * 64)
    assert one.span("screen", 4.0, 60) != other.span("screen", 4.0, 60)
    assert one.span("screen", 12.0, 60)[0] == "file"
    # A receipt that is not about this file is not trusted.
    assert long_keys.Cut(tmp_path / "a", {"screen": "f" * 64}).span("screen", 4.0, 60)[0] == "file"
    with pytest.raises(long_keys.Unproven):
        one.span("cam", 0, 1)


def pictures(cmd):
    out = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", *cmd, "-an", "-f", "framemd5", "-"], check=True, capture_output=True, text=True).stdout
    return [(int(r.split(",")[2]), r.split(",")[-1].strip()) for r in out.splitlines() if not r.startswith("#")]


@pytest.fixture(scope="module")
def footage(tmp_path_factory):
    file = tmp_path_factory.mktemp("footage") / "cut.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-f", "lavfi", "-i", "testsrc2=size=160x90:rate=30:duration=4", "-c:v", "libx264",
                    "-g", "30", "-pix_fmt", "yuv420p", "-video_track_timescale", "60000", str(file)], check=True)
    return file, [h for _, h in pictures(["-i", str(file)])]


@pytest.mark.parametrize("ms", range(0, 34, 3))
def test_ffmpeg_reads_the_frames_the_key_names(footage, ms):
    file, every = footage
    t = round(1 + ms / 1000, 3)
    first = math.ceil(t * 30 - 1e-3)
    seek = long_evidence.on_picture(t, 30.)
    plain, moved = (pictures(["-ss", f"{x:.4f}", "-i", str(file), "-frames:v", "5", "-vf", "fps=30"]) for x in (t, seek))
    assert [h for _, h in plain] == [h for _, h in moved] == every[first:first + 5]
    # The rule for cards and windows: the first output frame has a picture. Without it these starts have none.
    assert moved[0][0] == 0
    assert (plain[0][0] == 1) == (seek != t)


def shown(file, seek, count=6):
    """The pictures a slice shows: the fps filter's timestamps, held until the next one, as the encoder writes them."""
    rows = pictures(["-ss", f"{seek:.4f}", "-i", str(file), "-frames:v", str(count), "-vf", "fps=30"])
    out = [rows[0][1]] * rows[0][0]
    return (out + [h for _, h in rows])[:count]


def test_starts_with_one_name_show_the_same_pictures(footage, tmp_path):
    file, _ = footage
    cut = cut_home(tmp_path, [["1" * 64, 120]])
    named = {}
    for ms in range(1000, 1067):
        named.setdefault(json.dumps(cut.span("screen", ms / 1000, 6)), set()).add(tuple(shown(file, ms / 1000)))
    assert all(len(v) == 1 for v in named.values())
    assert 4 < len(named) < 20


def test_only_a_late_start_moves_and_never_at_60():
    for ms in range(0, 2000):
        t = ms / 1000
        s = long_evidence.on_picture(t, 30.)
        up = math.ceil(t * 30 - 1e-3) / 30
        assert (s != t) == (up - t > long_evidence.LATE)
        assert up - s <= long_evidence.LATE
        assert long_evidence.on_picture(t, 60.) == t


def test_clips_follow_the_same_rule(tmp_path):
    source = (KIT / "tools/make_clips.py").read_text("utf8")
    body = re.search(r"def picture_t\(t\):.*?\n\n\n", source, re.S)[0]
    save(tmp_path / "raw/edl.json", {"fps": 30})
    scope = {"json": json, "math": math, "SRC": {"screen": tmp_path / "raw/cut.mp4"}}
    exec(body, scope)
    assert all(scope["picture_t"](ms / 1000) == long_evidence.on_picture(ms / 1000, 30.) for ms in range(500))


def test_an_empty_first_frame_is_found_before_a_render(tmp_path, monkeypatch):
    save(tmp_path / "raw/edl.json", {"fps": 30})
    save(tmp_path / "full/tools/holds.json", [])
    rows = [{"id": "card", "ff": {"t0": 1.012, "card": {"x": 1}}}, {"id": "plain", "ff": {"t0": 1.012}}]
    assert long_evidence.empty_starts(tmp_path, rows) == []
    monkeypatch.setattr(long_evidence, "on_picture", lambda t, fps: t)
    assert long_evidence.empty_starts(tmp_path, rows) == ["card"]


# ---------- a kept browser picture, words, builds ----------
def test_a_longer_kept_scene_serves_a_shorter_one(tmp_path):
    cache = object.__new__(long_cache.SliceCache)
    cache.reels, cache.pages = tmp_path, {"k": ["a.mp4", 10, 50]}
    cache.checked_reels = {"a.mp4": {"frames": 60, "pages": {"k": ["a.mp4", 10, 50]}}}
    assert cache.cached_page("k", 40) == (tmp_path / "a.mp4", 10) == cache.cached_page("k", 50)
    assert cache.cached_page("k", 51) is None and cache.cached_page("other", 1) is None


def test_a_word_that_only_moved_keeps_its_moment():
    rows = [[5.0, -1 / 3]]
    old = [["a", 1.0, 1.2, 0], ["b", 6.123, 6.4, 1], ["c", 7.0, 7.3, 2], ["d", 8.0, 8.1, 3]]
    new = [["a", 1.0, 1.2, 0], ["b", 5.79, 6.067, 1], ["c", 6.7, 7.0, 2], ["x", 7.667, 7.767, 3]]
    want = json.loads(json.dumps(new))
    assert new_project.steady_words(old, new, [], rows) == 1
    assert new[1][1:3] == [round(6.123 - 1 / 3, 6), round(6.4 - 1 / 3, 6)]
    assert [new[0], new[2], new[3]] == [want[0], want[2], want[3]]      # heard differently, or another word: untouched
    assert all(abs(p - q) <= .0015 for a, b in zip(new, want) for p, q in zip(a[1:3], b[1:3]))


def test_builds_replace_pages_whole_and_only_when_they_change(video):
    f = video / "full"
    assert not long_build.node(f).returncode
    stamps = {p: p.stat().st_mtime_ns for p in f.rglob("*") if p.is_file()}
    (f / "compositions/gone.html").write_text("old", "utf8")
    assert not long_build.node(f).returncode
    assert {p: p.stat().st_mtime_ns for p in f.rglob("*") if p.is_file()} == stamps
    edit(f / "tools/sections/03-four.mjs", "scene(", "throw 1; scene(")
    assert long_build.node(f).returncode and not list((f / "compositions").glob("*.html"))


def test_a_render_never_empties_the_folder_a_check_reads(video, v3):
    f = video / "full"
    before, _ = keys(video)
    stamps = {p: p.stat().st_mtime_ns for p in f.rglob("*") if p.is_file()}
    after, _ = keys(video)
    assert after == before and {p: p.stat().st_mtime_ns for p in f.rglob("*") if p.is_file()} == stamps
    edit(f / "tools/sections/02-three.mjs", "Words", "Other words")
    keys(video)
    now = {p: p.stat().st_mtime_ns for p in f.rglob("*") if p.is_file()}
    assert {p.name for p in now if now[p] != stamps.get(p)} == {"02-three.mjs", "three.html", "slices.json"}
    assert not list(video.glob(".worker-*")) and (f / "assets/face.mp4").read_bytes() == b"face"


def test_segments_are_asked_for_before_anything_renders(tmp_path):
    (tmp_path / "raw").mkdir()
    (tmp_path / "raw/edit.txt").write_text("[  0.50] Hello\n", "utf8")
    path = tmp_path / "full/tools/segments.json"
    with pytest.raises(ValueError, match="is missing"):
        long_evidence.segments_ready(tmp_path)
    for bad in ([], [[1, 2]], [[3, "b"], [1, "a"]], [[4, "late"]], {"a": 1}):
        save(path, bad)
        with pytest.raises(ValueError, match="segments.json"):
            long_evidence.segments_ready(tmp_path)
    save(path, [[0.5, "open"], [9, "next"]])
    long_evidence.segments_ready(tmp_path)


# ---------- rendering ahead ----------
def chapter(home, name="full-A"):
    f = home / name
    shutil.copytree(home / "full", f)
    for p in (f / "tools/sections").glob("0[23]-*"):
        p.unlink()
    save(f / ".writer.json", {"sections": {"00-one": "", "01-two": ""}})
    assert not long_build.node(f, "--sections=00,01").returncode
    return f


@pytest.mark.parametrize("approved", (False, True))
def test_a_chapter_copy_names_its_scenes_as_the_whole_video_does(video, v3, approved):
    full, _ = keys(video)
    copy = chapter(video)
    stamps = {p: p.stat().st_mtime_ns for p in copy.rglob("*") if p.is_file()}
    private = video / ".worker-warm-test"
    private.mkdir()
    long_warm.workspace(copy, private)
    art = long_warm.artwork(video, copy, video / "slices/_warm")
    raw = {"screen": hashlib.sha256(b"cut").hexdigest()}
    rows, left, _ = long_warm.plan(video, copy, private, {"full-A/" + k: v["sha256"] for k, v in art.items()}, raw, approved)
    long_build.unlink(private / "assets")
    assert not left and {s["id"]: (s["key"], s["pg"]["pkey"]) for s in rows} == {k: full[k] for k in ("one", "two")}
    assert {p: p.stat().st_mtime_ns for p in copy.rglob("*") if p.is_file()} == stamps


def test_only_a_checked_unchanged_chapter_is_drawn_ahead(video):
    import datetime
    import os
    copy = chapter(video)
    assert long_warm.checked(video, "full-A") == (None, "no preflight yet")
    now = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=2)
    report = {"project": str(copy), "started_at": now.isoformat(), "scenes": [], "exit": 0, "checks": {"layout": {"exit": 0}}}
    save(video / "checks/preflight-1/preflight.json", report)
    assert long_warm.checked(video, "full-A")[0]
    later = now.timestamp() + 5
    os.utime(copy / "tools/sections/00-one.mjs", (later, later))
    assert long_warm.checked(video, "full-A") == (None, "changed since its preflight")
    save(video / "checks/preflight-2/preflight.json", report | {"exit": 1, "checks": {"layout": {"exit": 1}},
                                                                "started_at": (now + datetime.timedelta(seconds=9)).isoformat()})
    assert long_warm.checked(video, "full-A") == (None, "its last preflight did not pass")


def test_a_stop_takes_the_whole_tree_at_once():
    import time
    import psutil
    sys.path.insert(0, str(ROOT / "tools"))
    from beat_render import tied
    code = "import subprocess,sys,time; p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)']); print(p.pid,flush=True); time.sleep(60)"
    for again in range(2):          # it starts another one later
        p = tied.spawn([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
        child = int(p.stdout.readline())
        t = time.monotonic()
        long_warm.stop(p)
        assert p.poll() is not None and time.monotonic() - t < 5
        for _ in range(50):
            if not psutil.pid_exists(child):
                break
            time.sleep(.05)
        assert not psutil.pid_exists(child)


def test_sweeping_a_stopped_drawing_leaves_the_linked_artwork(video):
    copy, private = chapter(video), video / ".worker-warm-test"
    private.mkdir()
    long_warm.workspace(copy, private)
    half = video / "slices/nv-1080/_warm-x.mp4"
    half.parent.mkdir(parents=True)
    half.write_bytes(b"half")
    before = {p for p in copy.rglob("*")}
    long_warm.sweep(video)
    assert not private.exists() and not half.exists() and {p for p in copy.rglob("*")} == before


def test_foreground_work_is_noticed(monkeypatch):
    import time
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(20)", "x/tools/rawcut.py"])
    try:
        time.sleep(.3)
        assert long_warm.busy(True) == "rawcut.py"
    finally:
        p.kill()
        p.wait()


def test_a_slice_from_before_these_keys_is_found_again_after_the_next_edit(video, v3, monkeypatch):
    monkeypatch.setattr(long_cache, "v3", lambda raw: True)
    store = video / "slices/nv-1080"
    store.mkdir(parents=True)
    probe = lambda path, scale, fps: 90
    monkeypatch.setenv("CLAUDE_EDIT_WIDE_KEYS", "1")
    wide, _ = keys(video)
    cache = long_cache.SliceCache(store, 1, 30, probe)
    for key, _ in wide.values():
        (store / "_x.mp4").write_bytes(key.encode())
        cache.publish(store / "_x.mp4", store / (key + ".mp4"), 90)
    monkeypatch.delenv("CLAUDE_EDIT_WIDE_KEYS")
    for step in range(2):
        cache = long_cache.SliceCache(store, 1, 30, probe)
        job = long_evidence.Render(video, SimpleNamespace(rev="t1", partial=False, dry=True, res=""), "nvenc")
        with job:
            slices = job.build()
            job.prepare(slices, 30)
            job.dry = False         # only the look-up, nothing renders
            assert all(job.reuse(cache, s) for s in slices)
        assert {s["mp4"].read_bytes().decode() for s in slices} == {k for k, _ in wide.values()}
        edit(video / "full/tools/build.mjs", "const PLACE = {", "const PLACE = { spare: \"{ x: 1, y: 2, scale: 1 }\",")


def test_a_moving_window_is_named_by_its_own_page(video, v3):
    f = video / "full"
    edit(f / "tools/sections/01-two.mjs", 'face(3, "right", 0);', 'face(3, "right", 0); face(4.5, "left", .5);')
    before, job = keys(video)
    assert set(job.moving) == {"two"}
    edit(f / "tools/build.mjs", "const PLACE = {", "const PLACE = { spare: \"{ x: 1, y: 2, scale: 1 }\",")
    assert not changed(before, keys(video)[0])      # its page key is never looked up
    edit(f / "tools/sections/01-two.mjs", '"left", .5', '"left", .6')
    after, _ = keys(video)
    assert changed(before, after) == {"two"}
    (f / "assets/face.mp4").write_bytes(b"other")
    assert "two" in changed(after, keys(video)[0])
    now, _ = keys(video)
    edit(f / "tools/build.mjs", "#facewin > video { position: absolute;", "#facewin > video { opacity: .9; position: absolute;")
    assert changed(now, keys(video)[0]) == {"two"}


@pytest.mark.parametrize("still", ["window", "card"])
def test_slices_cut_side_by_side_share_one_drawn_still(tmp_path, monkeypatch, still):
    """Two windows of one place used to draw it twice, and moving the second in failed while an ffmpeg read the first."""
    import threading
    import time
    from concurrent.futures import ThreadPoolExecutor
    import render_slices
    page = tmp_path / "full/cards/a.html"; page.parent.mkdir(parents=True); page.write_text("x")
    draws, start = [], threading.Barrier(4)

    def draw(cmd, **_):
        draws.append(cmd); time.sleep(.3)
        folder, name = (Path(cmd[2]), cmd[3]) if still == "window" else (Path(cmd[3]), cmd[4])
        for part in ("ring", "mask", "bg"): (folder / f"{part}-{name}.png").write_bytes(b"picture")
    monkeypatch.setattr(render_slices.subprocess, "run", draw)

    def use(_):
        start.wait()
        if still == "window": one, mask = render_slices.facewin_stills(tmp_path, "left", dict(x=1, y=2, scale=.5), 20, 1)
        else: one, mask = render_slices.card_stills(tmp_path, tmp_path / "full", dict(html="cards/a.html", x=1, y=2, w=3, h=4, r=5), 1)
        with open(one, "rb") as a, open(mask, "rb") as b:
            time.sleep(.5)
            return a.read() + b.read()
    with ThreadPoolExecutor(4) as pool:
        assert list(pool.map(use, range(4))) == [b"picturepicture"] * 4
    assert len(draws) == 1


def test_a_link_to_the_shared_camera_is_not_a_change_of_it(tmp_path):
    """Every chapter copy has his camera track as a link to one file. A new link must not throw a drawn chapter away."""
    project, more = tmp_path / "full-X", tmp_path / "full-Y"
    (project / "assets").mkdir(parents=True), more.mkdir()
    face = project / "assets/face.mp4"
    face.write_bytes(b"his camera" * 9000)
    art = long_warm.artwork(tmp_path, project, tmp_path / "_warm")
    before = dict(art["assets/face.mp4"])
    os.link(face, more / "face.mp4")
    assert long_warm.still(project, art)
    wrote = face.stat().st_mtime_ns
    face.write_bytes(b"HIS camera" * 9000)
    os.utime(face, ns=(wrote, wrote))
    art["assets/face.mp4"] = before
    assert not long_warm.still(project, art)
    face.unlink()
    assert not long_warm.still(project, art)


@pytest.mark.parametrize("body, script", [
    ('<svg><path id="p" d="M0 0" vector-effect="non-scaling-stroke"/></svg>', """p.setAttribute("d", x || "M0 0"); p.setAttribute('stroke-width', 2)"""),
    ('<canvas id="c" width="20" height="10"></canvas><img src="assets/stills/a.png">', 'c.getContext("2d").drawImage(img, 0, 0)')])
def test_a_drawn_line_and_a_flat_canvas_are_named(body, script):
    assert long_keys.loads(f"{body}<script>{script}</script>", scripts=1) == ({"assets/stills/a.png"} if "img" in body else set())
