"""locate(): a whole page, the part boxed, one move in, then still."""
import json
from pathlib import Path
import shutil
import struct
import subprocess
import zlib

import pytest

KIT = Path(__file__).resolve().parents[2] / "templates/charcoal/build_kit/tools"
PIP = (1512, 582, 360, 450)


def png(path, w, h):
    """A real, blank PNG of any size in a few KB."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    row = b"\0" + b"\0" * ((w + 7) // 8)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 1, 0, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(row * h, 9)) + chunk(b"IEND", b""))


@pytest.fixture
def run(tmp_path):
    full = tmp_path / "full"
    shutil.copytree(KIT, full / "tools", ignore=shutil.ignore_patterns("sections"))
    (full / "assets").mkdir()
    (full / "compositions").mkdir()
    (full / "tools/video.json").write_text(json.dumps({"id": "e", "end0": 60, "fps": 30, "face": {"radius": 0},
                                                       "series": {"label": "p", "count": 1}}))
    (full / "tools/retime.json").write_text("[]")
    (full / "assets/words.json").write_text("[]")

    def go(size, opts, place="pip", span=(0, 5), ok=True):
        png(full / "assets/page.png", *size)
        (full / "tools/go.mjs").write_text(
            'import { face, faces, locate, scenes } from "./kit.mjs";\n'
            f'face(0, "{place}", 0);\n'
            f'const got = locate("lo", {span[0]}, {span[1]}, {{ image: "assets/page.png", ...{json.dumps(opts)} }});\n'
            'console.log(JSON.stringify({ got, faces, made: scenes.length }));', encoding="utf8")
        done = subprocess.run(["node", "tools/go.mjs"], cwd=full, capture_output=True, text=True, encoding="utf8")
        assert (done.returncode == 0) == ok, done.stderr
        if not ok:
            return done.stderr
        return json.loads(done.stdout) | {"html": (full / "compositions/lo.html").read_text("utf8")}
    return go


def part(view, box):
    x, y, w, h = box
    return view["X"] + x * view["s"], view["Y"] + y * view["s"], w * view["s"], h * view["s"]


def apart(a, b):
    return a[0] + a[2] <= b[0] or a[0] >= b[0] + b[2] or a[1] + a[3] <= b[1] or a[1] >= b[1] + b[3]


PAGES = [((5100, 2700), (250, 540, 2590, 1400)),       # a screen of a page
         ((3280, 10000), (260, 5080, 1800, 580)),      # tall
         ((5100, 1344), (30, 30, 2780, 98)),           # wide, the part on its top left edge
         ((9600, 5400), (8700, 4800, 860, 560)),       # bottom right, where his window sits
         ((4000, 12000), (300, 11000, 3000, 800))]     # far down a very long page


@pytest.mark.parametrize("size,box", PAGES)
def test_the_part_stays_in_the_picture_clear_of_his_window_and_sharp(run, size, box):
    got = run(size, {"box": box, "label": "here"})["got"]
    window = {"pip": PIP, "pipL": (48, 582, 360, 450), "pipT": (1512, 48, 360, 450)}[got["place"]]
    for view in (got["whole"], got["close"]):
        at = part(view, box)
        assert at[0] >= 0 and at[1] >= 0 and at[0] + at[2] <= 1920 and at[1] + at[3] <= 1080
        assert apart(at, window)
        assert view["s"] <= 0.5                          # two of its pixels for each stage pixel: sharp in 4K
    assert got["close"]["s"] > got["whole"]["s"]


def test_whole_page_first(run):
    whole = run((5100, 2000), {"box": [250, 540, 2590, 1400]})["got"]["whole"]
    assert whole["X"] == 0 and whole["Y"] == 0 and abs(whole["s"] * 5100 - 1920) < 0.01
    tall = run((3280, 6000), {"box": [260, 3080, 1800, 580]})["got"]["whole"]
    assert abs(tall["s"] * 6000 - 1080) < 0.01


@pytest.mark.parametrize("x,left", [(250, 0), (2900, -120)])
def test_a_page_a_little_short_of_the_frame_fills_it(run, x, left):
    """No strip under the page, and what goes at the side is never the part."""
    whole = run((5100, 2700), {"box": [x, 200, 2190, 1000], "face": "off"})["got"]["whole"]
    assert abs(whole["s"] * 2700 - 1080) < 0.01 and whole["X"] == left


def test_one_move_and_then_nothing(run):
    import re
    html = run((5100, 2700), {"box": [250, 540, 2590, 1400], "label": "three steps"})["html"]
    ends = [(float(d), float(t)) for d, t in re.findall(r"duration: ([\d.]+).*?\}, ([\d.]+)\);", html)]
    assert ends and max(t + d for d, t in ends) <= 1.8 + 0.9 + 0.001
    assert html.count("ease: zoom") == 5                 # the page and the four sides of its box, together
    assert "back.out" not in html and "repeat" not in html


def test_the_move_can_start_on_a_word(run):
    assert "}, 2.5);" in run((5100, 2700), {"box": [250, 540, 2590, 1400], "at": 12.5}, span=(10, 16))["html"]


def test_a_thin_capture_stops_and_says_how_dense(run):
    said = run((1440, 900), {"box": [900, 100, 200, 60]}, ok=False)
    assert "too thin for a sharp close-up" in said and "times as dense" in said


def test_the_density_it_asks_for_is_enough(run):
    import re
    size, box = (5100, 1344), (4580, 36, 500, 84)
    k = float(re.search(r"Capture it ([\d.]+) times", run(size, {"box": box}, ok=False))[1])
    run([round(v * k) for v in size], {"box": [int(v * k) for v in box]})


REPO = (2560, 1700)       # a real capture at --dsf 2: at its sharpness limit on the whole page already


def test_a_move_that_moves_nothing_stops(run):
    """The part fills the room, but no larger than on the whole page: no close-up."""
    import re
    box = [60, 1000, 1700, 500]
    said = run(REPO, {"box": box}, ok=False)
    k = float(re.search(r"Capture it ([\d.]+) times", said)[1])
    got = run([round(v * k) for v in REPO], {"box": [int(v * k) for v in box]})["got"]
    assert got["close"]["s"] >= 1.249 * got["whole"]["s"]


def test_a_part_too_large_beside_his_window_stops_without_talk_of_density(run):
    said = run(REPO, {"box": [60, 600, 1800, 900]}, ok=False)
    assert "leave no room to come closer" in said and "times as dense" not in said


def test_every_close_up_is_visibly_closer_or_stops(run):
    seen = 0
    for size, box in [*PAGES, ((5100, 2700), (300, 300, 3400, 1500)), ((3400, 1800), (100, 100, 2600, 700))]:
        try:
            got = run(size, {"box": box})["got"]
        except AssertionError:
            continue
        seen += 1
        assert got["close"]["s"] >= 1.249 * got["whole"]["s"], (size, box)
    assert seen >= len(PAGES)


def test_a_part_that_is_the_whole_page_is_said(run):
    said = run((5100, 2700), {"box": [0, 0, 5100, 2700]}, ok=False)
    assert "most of the picture already" in said and "times as dense" not in said


def test_a_capture_no_browser_can_save_is_not_asked_for(run):
    said = run((1000, 10000), {"box": [100, 1200, 300, 80]}, ok=False)
    assert "--clip" in said and "times as dense" not in said


def frame(box):
    return {"image": None, "src": "assets/page.png", "box": box}


@pytest.mark.parametrize("box", [[600, 600, 600, 400], [600, 600, 760, 130], [600, 600, 700, 600], [3300, 60, 300, 90]])
def test_a_small_part_of_his_4k_recording_works(run, box):
    """The menu and the call bar he asked for on 2026-11-27: twice as large is as close as his 4K picture goes."""
    got = run((3840, 2160), frame(box))["got"]
    assert got["close"]["s"] == pytest.approx(2 * got["whole"]["s"]) and got["close"]["s"] <= 1


def test_a_thin_frame_of_his_recording_gets_advice_that_can_be_followed(run):
    said = run((1920, 1080), frame([300, 300, 300, 200]), ok=False)
    assert "Take the frame from the 4K recording" in said and "dsf" not in said and "dense" not in said
    run((3840, 2160), frame([600, 600, 600, 400]))


def test_his_window_moves_only_when_it_would_cover_the_part(run):
    assert run((5100, 2700), {"box": [250, 540, 2200, 900]})["got"]["place"] == "pip"
    corner = run((7680, 4320), {"box": [6200, 3000, 1300, 900]})
    assert corner["got"]["place"] != "pip" and corner["faces"][-1]["place"] == corner["got"]["place"]
    said = run((7680, 4320), {"box": [6200, 3000, 1300, 900], "face": "pip"}, ok=False)
    assert "would cover the part" in said and "Clear places: pipT" in said


@pytest.mark.parametrize("opts,span,say", [
    ({"box": [10, 10, 9000, 100]}, (0, 5), "is outside"),
    ({"box": [250, 540, 2590]}, (0, 5), "box is [x, y, w, h]"),
    ({"box": [250, 540, 2590, 1400]}, (0, 2.6), "is too short"),
    ({"box": [250, 540, 2590, 1400], "hold": 0.4}, (0, 5), "at least 1 s"),
    ({"box": [250, 540, 2590, 1400], "label": "this is a whole sentence, no label"}, (0, 5), "two or three words"),
])
def test_mistakes_are_said_plainly(run, opts, span, say):
    assert say in run((5100, 2700), opts, span=span, ok=False)
