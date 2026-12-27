"""What a repair changed: read from the build and from the film, never from what a writer says."""
import json
from pathlib import Path
import shutil
import subprocess
import sys

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "templates/charcoal/build_kit"), str(ROOT / "tools")]
import changed  # noqa: E402

Image = pytest.importorskip("PIL.Image")
IDS = ["a", "b", "c", "d"]


# ---- a built chapter ----
def chapter(home, css="p{color:red}", moves=(), length=2.0, own=None, first=0.0, words=None):
    (home / "compositions").mkdir(parents=True, exist_ok=True)
    (home / "assets").mkdir(exist_ok=True)
    rows = []
    for k, i in enumerate(IDS):
        (home / "compositions" / f"{i}.html").write_text(f"<style>\n{css}\n</style>\n<p id='{i}-t'>{(own or {}).get(i, i)}</p>\n<img src=\"assets/{i}.png\">", encoding="utf8")
        if not (home / f"assets/{i}.png").exists():
            Image.new("RGB", (8, 8), (k, 0, 0)).save(home / f"assets/{i}.png")
        rows.append({"id": i, "start": first + k * length, "end": first + (k + 1) * length})
    (home / "assets/words.json").write_text(json.dumps(words or [[f"w{k}", first + k * .5 + .1, first + k * .5 + .4, k] for k in range(16)]))
    page = "<div>stage</div>\n" + "\n".join(f'      tl.set("#facewin", {what}, {t});' for t, what in moves)
    return json.loads(json.dumps(changed.inputs(home, page, rows, rows)))


PLACE = [(0, "{ x: 100, y: 48, scale: 0.75 }"), (0, "{ opacity: 1 }")]


def test_each_input_is_seen_and_named(tmp_path):
    old = chapter(tmp_path, moves=PLACE)
    assert changed.compare(old, chapter(tmp_path, moves=PLACE)) == ({}, set())
    assert changed.compare(old, chapter(tmp_path, moves=PLACE, own={"b": "B"})) == ({"b": ["page"]}, set())
    moved = [*PLACE, (2.5, "{ x: 1512, y: 48, scale: 0.75 }")]                    # during b, so c and d begin with it
    assert changed.compare(old, chapter(tmp_path, moves=moved)) == ({i: ["his window"] for i in "bcd"}, set())
    longer = changed.compare(old, chapter(tmp_path, moves=PLACE, length=2.2))[0]
    assert all("length" in w for w in longer.values()) and len(longer) == 4
    Image.new("RGB", (8, 8), "green").save(tmp_path / "assets/c.png")
    assert changed.compare(old, chapter(tmp_path, moves=PLACE)) == ({"c": ["pictures or clips"]}, set())


def test_the_same_file_written_again_is_no_change(tmp_path):
    old = chapter(tmp_path)
    raw = (tmp_path / "assets/a.png").read_bytes()
    (tmp_path / "assets/a.png").unlink()
    (tmp_path / "assets/a.png").write_bytes(raw)
    assert changed.compare(old, chapter(tmp_path)) == ({}, set())


def test_a_scene_that_only_moved_with_his_words_is_no_change(tmp_path):
    old = chapter(tmp_path)
    assert changed.compare(old, chapter(tmp_path, first=1.5)) == ({}, set())
    early = [[f"w{k}", k * .5 + .3, k * .5 + .4, k] for k in range(16)]
    assert all(w == ["words under it"] for w in changed.compare(old, chapter(tmp_path, words=early))[0].values())


def test_a_window_that_is_off_has_no_place(tmp_path):
    off = lambda x: [(0, f"{{ x: {x}, y: 48, scale: 0.75 }}"), (0, "{ opacity: 0 }")]
    assert changed.compare(chapter(tmp_path, moves=off(1)), chapter(tmp_path, moves=off(900))) == ({}, set())


def test_the_place_his_window_starts_in_is_known():
    page = lambda first, *more: "\n".join([f'      gsap.set("#facewin", {{ transformOrigin: "0 0", ...{{ x: {first}, y: 48 }} }});', *more])
    rows = [{"id": i, "start": k * 2., "end": k * 2 + 2.} for k, i in enumerate(IDS)]
    again = '      tl.set("#facewin", { x: 1, y: 48 }, 4);', '      tl.set("#facewin", { opacity: 1 }, 4);'
    assert changed.window(page(1), rows) == changed.window(page(1, *again), rows) == {i: [[["x", "1"], ["y", "48"]], []] for i in IDS}
    old, new = changed.window(page(1, again[0]), rows), changed.window(page(7, again[0]), rows)
    assert [i for i in IDS if old[i] != new[i]] == ["a", "b"]


def test_a_shared_style_is_left_to_the_pictures(tmp_path):
    old = chapter(tmp_path)
    why, shared = changed.compare(old, chapter(tmp_path, css="p{color:blue}", own={"b": "B"}))
    assert why == {"b": ["page"]} and shared == {"a", "c", "d"}


def test_the_same_lines_in_another_order_are_a_change(tmp_path):
    own = lambda text: {"b": text}
    old = chapter(tmp_path, own=own("x\n<b>1</b>\n<i>2</i>\n"))
    assert changed.compare(old, chapter(tmp_path, own=own("x\n<i>2</i>\n<b>1</b>\n"))) == ({"b": ["page"]}, set())


def test_neighbours_and_new_meetings():
    assert changed.around(IDS, {"b"}) == [("a", "b"), ("b", "c")]
    assert changed.around(["a", "c", "d"], set(), IDS) == [("a", "c")]             # b is gone: a and c meet


def test_two_picture_files(tmp_path):
    a, b = tmp_path / "a.png", tmp_path / "b.png"
    im = Image.new("RGB", (1920, 1080), "#202020")
    im.save(a)
    im.save(b)
    assert changed.gap(a, b) == 0
    for x in range(300, 700):
        im.putpixel((x, 300), (0x40, 0x40, 0x40))                                 # a thin faint line
    im.save(b)
    assert changed.gap(a, b) > changed.STILL
    assert np.asarray(changed.marked(Image.open(a).convert("RGB"), im))[291, 400, 0] == 255


# ---- a film ----
@pytest.fixture(scope="module")
def films(tmp_path_factory):
    """work/<id> with v1 and v2: three pieces joined without drawing them again, as the renderer does."""
    if not shutil.which("ffmpeg"):
        pytest.skip("needs ffmpeg")
    home = tmp_path_factory.mktemp("work") / "my-video"
    (home / "out").mkdir(parents=True)
    (home / "full/tools").mkdir(parents=True)

    def piece(name, extra="", frames=45, crf=16):
        f = home / f"{name}.ts"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x303840:s=1920x1080:r=30", "-vf", f"drawbox=x=200:y=200:w=500:h=300:c=0x90a0b0:t=fill{extra}",
                        "-frames:v", str(frames), "-c:v", "libx264", "-preset", "ultrafast", "-crf", str(crf), "-bf", "0", "-pix_fmt", "yuv420p", str(f)], check=True)
        return f

    def film(rev, *pieces):
        (home / "list.txt").write_text("".join(f"file '{p.as_posix()}'\n" for p in pieces))
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(home / "list.txt"), "-c", "copy", str(home / f"out/my-video-{rev}.mp4")], check=True)
    one, two, three = piece("one"), piece("two", ",drawbox=x=900:y=700:w=80:h=40:c=white:t=fill"), piece("three")
    film("v1", one, two, three)
    line = ",drawbox=x=900:y=700:w=80:h=40:c=white:t=fill,drawbox=x=1000:y=300:w=400:h=200:c=0x60686f:t=1"
    film("v2", one, piece("line", line), three)                                    # an outline one pixel wide
    film("v3", one, two, piece("stray", ",drawbox=x=800:y=600:w=60:h=60:c=white:t=fill:enable='eq(n,30)'"))
    film("v4", one, piece("again", ",drawbox=x=900:y=700:w=80:h=40:c=white:t=fill", crf=18), three)
    film("v5", one, piece("longer", ",drawbox=x=900:y=700:w=80:h=40:c=white:t=fill", frames=60), three)
    film("v6", one, three)
    (home / "full/tools/slices.json").write_text(json.dumps([{"id": i, "frame0": k * 45, "frames": 45} for k, i in enumerate(("one", "two", "three"))]))
    return home


def look(home, a, b):
    out = home / f"review/{a}-{b}"
    return changed.films(home / f"out/my-video-{a}.mp4", home / f"out/my-video-{b}.mp4", home, out, gpu=False), out


def test_a_thin_outline_in_one_scene_is_found_and_shown(films):
    r, out = look(films, "v1", "v2")
    assert list(r["changed"]) == ["two"] and r["neighbours"] == ["one", "three"] and r["same_again"] == {}
    assert r["sheets"] == {"changed": ["changed-01.jpg"], "cuts": ["cuts-01.jpg"], "motion": ["motion-01.jpg"]} and (out / "cuts-01.jpg").is_file()
    assert Image.open(out / "changed-01.jpg").width > 2 * 1000 and Image.open(out / "cuts-01.jpg").width > 4 * 600


def test_one_wrong_frame_is_found_at_its_moment(films):
    r, _ = look(films, "v1", "v3")
    assert list(r["changed"]) == ["three"] and r["changed"]["three"]["first"] == r["changed"]["three"]["clearest"] == 30


def test_what_the_picture_check_named_is_on_the_motion_sheet(films, monkeypatch):
    assert look(films, "v1", "v3")[0]["picture_check"] is None                    # it has not looked at v3 yet
    note, shown = films / "review/picture-my-video-v3.json", []
    row = lambda rule, a: {"rule": rule, "first": a, "last": a, "scene": "", "time": "", "note": ""}
    note.write_text(json.dumps({"frames": 135, "findings": [row("stray", 120), row("stray", 10), row("hold", 120)]}))
    monkeypatch.setattr(changed, "sheets", lambda out, kind, items, *_: shown.extend(s["title"] for s in items if kind == "motion"))
    r, _ = look(films, "v1", "v3")
    note.unlink()
    assert [f["first"] for f in r["picture_check"]] == [120]                      # not the one in scene "one", which stayed
    assert [t for t in shown if "WRONG" in t] == ["WRONG PICTURE  three  0:04.00"] and len(shown) == 6 + 3


def test_a_picture_check_of_a_few_scenes_does_not_count_as_one_of_the_film(films):
    note = films / "review/picture-my-video-v3.json"
    note.parent.mkdir(exist_ok=True)
    try:
        for seen, says in ((40, None), (135, [])):
            note.write_text(json.dumps({"frames": 135, "looked_at": seen, "findings": []}))
            assert look(films, "v1", "v3")[0]["picture_check"] == says
    finally:
        note.unlink()


def test_where_a_scene_was_taken_out_the_new_cut_is_shown(films):
    rows = films / "full/tools/slices.json"
    kept = rows.read_text()
    rows.write_text(json.dumps([{"id": "one", "frame0": 0, "frames": 45}, {"id": "three", "frame0": 45, "frames": 45}]))
    try:
        r, out = look(films, "v1", "v6")
    finally:
        rows.write_text(kept)
    assert r["changed"] == {} and r["cuts"] == [("one", "three")] and r["sheets"]["cuts"] == ["cuts-01.jpg"]
    assert len(look(films, "v1", "v6")[0]["cuts"]) == 1                           # without a scene list that fits, too


def test_a_scene_drawn_again_with_the_same_picture_is_named_not_shown(films):
    r, _ = look(films, "v1", "v4")
    assert r["changed"] == {} and list(r["same_again"]) == ["two"] and r["same_again"]["two"] < 1
    r, _ = look(films, "v1", "v1")
    assert r["changed"] == r["same_again"] == {}


def test_a_scene_that_got_longer_does_not_drag_the_rest_along(films):
    rows = films / "full/tools/slices.json"
    kept = rows.read_text()
    rows.write_text(json.dumps([{"id": "one", "frame0": 0, "frames": 45}, {"id": "two", "frame0": 45, "frames": 60}, {"id": "three", "frame0": 105, "frames": 45}]))
    try:
        assert list(look(films, "v1", "v5")[0]["changed"]) == ["two"]
    finally:
        rows.write_text(kept)
    r, _ = look(films, "v1", "v5")                                                # the list does not fit this film
    assert "no scene list" in r["remark"] and [(f["frame0"], f["frames"]) for f in r["changed"].values()] == [(45, 60)]


def test_another_colour_of_the_same_grey_is_found(monkeypatch):
    old = np.full((810, 960), 128, np.int16)
    new = old.copy()
    new[600:610, 100:120] += 15                                                   # below the grey picture: its colours
    monkeypatch.setattr(changed, "read", lambda path, first, count, gpu: ((new if path == "new" else old) for _ in range(count)))
    assert changed.differs("old", "new", 0, 0, 30)[0] is not None and changed.differs("old", "old", 0, 0, 30)[0] is None


def test_the_pictures_keep_the_scale_the_limits_were_measured_on(films):
    f = films / "out/my-video-v1.mp4"
    grey = subprocess.run(changed.pc.command(f, 0, 1, 30, False, (960, 540)), capture_output=True).stdout
    grey = np.frombuffer(grey, np.uint8).reshape(540, 960).astype(int)
    assert abs(next(changed.read(f, 0, 1, False))[:540] - grey).max() <= 2
