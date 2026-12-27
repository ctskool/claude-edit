"""edge_line.py: the white scrollbar at the edge of a crop, found on the recording's own frames."""
import contextlib
import importlib
import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np
import pytest

KIT = Path(__file__).resolve().parents[2] / "templates/charcoal/build_kit"
sys.path[:0] = [str(KIT)]
import edge_line  # noqa: E402

BAR = 3812 // 4          # the recording of the tests is 960 x 540; the bar begins at 953 and is 7 wide


@pytest.fixture(scope="module")
def home(tmp_path_factory):
    """Four seconds: a dark page with a scrollbar, and in the last two seconds the same page without one."""
    h = tmp_path_factory.mktemp("line")
    (h / "raw").mkdir()
    (h / "full/tools").mkdir(parents=True)
    (h / "full/compositions").mkdir()
    page = "testsrc2=s=960x540:r=30:d=2,format=gray,eq=brightness=-0.25:contrast=0.6,format=yuv420p"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"{page},drawbox={BAR}:0:7:540:0xfcfcfc:fill", "-f", "lavfi", "-i", page,
                    "-filter_complex", "[0][1]concat=n=2:v=1", "-c:v", "libx264", "-qp", "8", "-g", "30", str(h / "raw/cut.mp4")], check=True)
    return h


def run_on(home, *scenes, clips=(), pages=None):
    rows = [{"id": n, "start": f / 30, "end": (f + k) / 30, "frame0": f, "frames": k, **({"ff": {"src": "screen", "crop": crop, "t0": f / 30}} if crop else {"pg": {}})}
            for n, f, k, crop in scenes]
    (home / "full/tools/slices.json").write_text(json.dumps(rows), "utf8")
    (home / "full/tools/clips.json").write_text(json.dumps(list(clips)), "utf8")
    for old in [*(home / "full/compositions").glob("*"), *(home / "checks").glob(".lines-*")]:
        old.unlink()
    for name, html in (pages or {}).items():
        (home / f"full/compositions/{name}.html").write_text(html, "utf8")
    return edge_line.check(home / "full")


def test_a_crop_that_reaches_the_scrollbar_gives_one_line_with_the_pixel_to_end_at(home):
    found, total, now = run_on(home, ("late", 0, 50, [96, 0, 860, 484]), ("clean", 0, 50, [92, 0, 860, 484]))
    assert (len(found), total, now) == (1, 2, 2)
    assert found[0].startswith("late: a bright line 3 px wide in the recording along the right edge; end the crop at x 951")
    assert edge_line.check(home / "full")[1:] == (2, 0)                                 # remembered


@pytest.mark.parametrize("tool", ["edge_line", "edge_check"])
def test_two_preflights_share_what_was_seen_and_one_scene_forgets_nothing(home, tool):
    """Windows refuses to replace a file another preflight is reading; and a look at one scene threw the others away."""
    check = importlib.import_module(tool).check
    run_on(home, ("a", 0, 40, [96, 0, 860, 484]), ("b", 70, 30, [96, 0, 860, 484]))
    check(home / "full")
    memory, = (home / "checks").glob(f".{'lines' if tool == 'edge_line' else 'edges'}-full.json")
    rows = json.loads((home / "full/tools/slices.json").read_text("utf8"))
    rows[0]["ff"]["crop"] = [92, 0, 860, 484]
    (home / "full/tools/slices.json").write_text(json.dumps(rows), "utf8")
    reader, replace = memory.open("rb"), os.replace

    def first_refused(a, b):
        if not reader.closed:
            with pytest.raises(PermissionError) if os.name == "nt" else contextlib.nullcontext():
                replace(a, b)
            reader.close()
            raise PermissionError(13, "in use")
        return replace(a, b)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(os, "replace", first_refused)
        assert check(home / "full", {"a"})[2] > 0
    assert reader.closed and check(home / "full")[2] == 0


def test_a_line_that_comes_or_goes_inside_the_scene_is_seen(home):
    assert len(run_on(home, ("goes", 40, 60, [96, 0, 860, 484]))[0]) == 1
    assert run_on(home, ("none", 62, 50, [96, 0, 860, 484]))[0] == []


def test_a_close_up_that_takes_in_the_whole_scrollbar(home):
    found = run_on(home, ("close", 0, 50, [560, 0, 400, 224]))[0]                       # the bar is 1.75 percent of this crop
    assert len(found) == 1 and "7 px wide in the recording along the right edge; end the crop at x 951" in found[0], found


def test_two_stretches_of_a_scene_are_one_line_and_an_edge_the_page_cuts_away_is_none(home):
    clip = lambda i, crop: {"id": i, "src": "screen", "crop": crop, "start": 0, "end": 1}
    video = lambda i, left, w: f'<div style="position:absolute;left:{left}px;top:0px;width:900px;height:1080px;overflow:hidden"><video id="{i}" src="assets/clips/{i}.mp4" data-start="0" data-duration="1" style="position:absolute;left:0;top:0;width:{w}px;height:1080px"></video></div>'
    page = lambda *v: "<template><style></style><div>" + "".join(v) + "</div><script></script></template>"
    crop = [496, 0, 460, 540]
    found = run_on(home, ("pair", 0, 30, None), clips=[clip("pair-a", crop), clip("pair-b", crop)], pages={"pair": page(video("pair-a", 0, 900), video("pair-b", 960, 900))})[0]
    assert len(found) == 1 and found[0].count("bright line") == 1
    assert run_on(home, ("cut", 0, 30, None), clips=[clip("cut-a", crop)], pages={"cut": page(video("cut-a", 0, 1000))})[0] == []


def paint(width=0, tone=251, ground=20):
    pic = np.full((400, 1200), ground, np.uint8)
    pic[:, ::7] = ground + 15
    if width:
        pic[:, -width:] = tone
    return pic


def test_what_counts_as_a_line():
    assert [edge_line.line(paint(w), "right") for w in (0, 1, 2, 6, 14)] == [0, 1, 2, 6, 14]
    assert edge_line.line(paint(60), "right") == 0                                      # a white column of the page
    narrow = np.hstack([paint()[:, :900], np.full((400, 28), 251, np.uint8)])
    assert [edge_line.line(narrow, "right", b) for b in (0, 31)] == [0, 28]              # the whole scrollbar of a 4K recording, in a close-up of it
    assert edge_line.line(narrow[:, ::-1], "left", 31) == 0                             # a scrollbar stands on the right
    assert edge_line.line(paint(3, 251, 200), "right") == 3                             # faint, on a light page
    assert edge_line.line(paint(3, 251, 238), "right") == 0                             # a white page
    bar = paint(14)
    bar[100:260, -8:] = 138                                                             # the grey thumb further out
    assert edge_line.line(bar, "right") == 14
    half = paint(3)
    half[:200, -3:] = 20                                                                # a picture's edge, half as long
    assert edge_line.line(half, "right") == 0
    for side, pic in {"left": paint(3)[:, ::-1], "bottom": paint(3).T, "top": paint(3).T[::-1]}.items():
        assert [s for s in edge_line.SIDES if edge_line.line(pic, s)] == [side]


def test_the_command_prints_look_lines_and_ends_with_0(home):
    run_on(home, ("late", 0, 50, [96, 0, 860, 484]))
    p = subprocess.run([sys.executable, "-B", str(KIT / "edge_line.py"), str(home / "full"), "late"], capture_output=True, text=True)
    assert p.returncode == 0 and p.stdout.startswith("look late: ") and "edge lines: 1 to look at" in p.stdout
    p = subprocess.run([sys.executable, "-B", str(KIT / "edge_line.py"), str(home / "nothing")], capture_output=True, text=True)
    assert p.returncode == 1 and "no built scenes" in p.stderr and "Traceback" not in p.stderr
    for tool in ("edge_line.py", "edge_check.py"):
        p = subprocess.run([sys.executable, "-B", str(KIT / tool), "--help"], capture_output=True, text=True, encoding="utf8", env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        assert p.returncode == 0 and tool in p.stdout
