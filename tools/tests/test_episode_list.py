"""The list a director reads before the first render: what it stops on, what it lists, what it leaves alone."""
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

KIT = Path(__file__).resolve().parents[2] / "templates/charcoal/build_kit"
sys.path.insert(0, str(KIT))
import episode_list as el

GRAPHIC = '<h1 class="h">Four numbers</h1><p>one</p><p>two</p><p>three</p><p>four</p><p>five</p><p>six</p>'


def save(path, item):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(item if isinstance(item, str) else json.dumps(item), encoding="utf8")


def video(name, src, w=1920, h=1080, start=0, length=5, media=0):
    return (f'<video id="{name}" class="clip" src="assets/media/{src}" data-start="{start}" data-duration="{length}" '
            f'data-media-start="{media}" style="position:absolute;left:0;top:0;width:{w}px;height:{h}px;"></video>')


class Film:
    """A built project with no pictures: only the files the list reads. Scenes run back to back."""
    def __init__(self, home):
        self.home, self.t, self.slices, self.clips, self.faces, self.sections = home, 0, [], [], [], []
        self.words = {}

    def part(self, title):
        self.sections.append({"file": f"{len(self.sections):02}-part", "title": title, "start": self.t, "end": self.t})
        return self

    def scene(self, name, length, kind="page", html=GRAPHIC, tl="", place="off", say="word"):
        a, frames = self.t, round(length * 30)
        row = {"id": name, "start": a, "end": a + length, "frame0": round(a * 30), "frames": frames, "key": name}
        if kind == "page":
            row["pg"] = {"place": place, "win": None, "moves": False, "pkey": name}
        else:
            row["ff"] = {"src": kind, "crop": [0, 0, 3840, 2160], "h": 1080, "t0": a, "place": place, "win": None}
            html = video(f"{name}-v", "x.mp4", length=length)
            self.clips.append({"id": f"{name}-v", "src": kind, "start": a, "end": a + length, "file": "x.mp4"})
        self.slices.append(row)
        save(self.home / f"full/compositions/{name}.html",
             f'<template><style>.h{{color:red}}</style><div id="{name}-wrap" class="wrap" style="left:0">{html}</div>'
             f"<script>\nconst tl = gsap.timeline({{ paused: true }});\n{tl}</script></template>")
        if not self.faces or self.faces[-1]["place"] != place:
            self.faces.append({"t": a, "place": place})
        for i in range(int(length * 2)):
            self.words[round(a + i / 2, 2)] = say
        self.t = round(a + length, 3)
        self.sections[-1]["end"] = self.t
        return self

    def write(self):
        full = self.home / "full"
        save(full / "tools/slices.json", self.slices)
        save(full / "tools/clips.json", self.clips)
        save(full / "tools/sections.json", {"sections": self.sections})
        save(full / "tools/build.mjs", "")
        save(full / "faces.json", self.faces)
        save(full / "index.html", "<!doctype html>\n<html></html>")
        save(self.home / "raw/edit.txt", "\n".join(f"{t:8.2f} {t + .4:8.2f}  {w}" for t, w in sorted(self.words.items())))
        return self.home

    def look(self):
        stops, found = el.look(el.load(self.write() / "full"))
        return stops, {k: [f for f in found if f["kind"] == k] for k in {f["kind"] for f in found}}


@pytest.fixture
def film(tmp_path):
    return Film(tmp_path / "1200-film").part("Opening").scene("o-one", 5)


def rest(film):
    """A closing chapter long after the part under test."""
    film.part("Middle")
    for i in range(12):
        film.scene(f"m-{i}", 8, html=f"<p>{i}</p>")
    return film.part("Wrap-up")


def test_a_long_stretch_of_his_face_is_measured_across_scenes(film):
    film.scene("a", 4.6, "cam").scene("b", 5, "cam")
    _, found = rest(film).scene("end", 3).look()
    assert len(found["FACE"]) == 1 and "9.6 s" in found["FACE"][0]["text"] and "word word" in found["FACE"][0]["text"]


def test_eight_seconds_of_his_face_is_fine(film):
    assert "FACE" not in rest(film.scene("a", 8.2, "cam")).scene("end", 3).look()[1]


def test_closing_opinion_and_chase_plus_read_are_left_alone(film):
    film.part("Chase AI+").scene("plus", 14, "cam")
    film.part("Numbers").scene("said", 10, "cam", say="Chase AI Plus")
    _, found = rest(film).scene("end-a", 12, "cam").scene("end-b", 2).look()
    assert "FACE" not in found


def test_the_last_chapter_of_a_pilot_is_not_the_closing(film):
    film = rest(film).scene("face", 12, "cam")
    film.words[film.t + 60] = "later"          # the cut goes on after the built part
    assert len(film.look()[1]["FACE"]) == 1


def test_face_between_shots_of_his_recording_is_one_line_a_chapter(film):
    film.part("Part 1")
    for i in range(3):
        film.scene(f"s{i}", 6, "screen", place="pip").scene(f"f{i}", 4, "cam")
    film.scene("s9", 6, "screen", place="pip")
    _, found = rest(film).scene("end", 3).look()
    assert len(found["DEMO"]) == 1
    assert "Part 1: 3 cuts to his face" in found["DEMO"][0]["text"] and "12 s" in found["DEMO"][0]["text"]


def test_one_short_look_at_him_in_a_demo_is_not_listed(film):
    film.scene("s0", 6, "screen", place="pip").scene("f0", 3, "cam").scene("s1", 6, "screen", place="pip")
    assert "DEMO" not in rest(film).scene("end", 3).look()[1]


def test_his_camera_larger_than_the_film_is_listed_and_smaller_is_not(film):
    film.part("Motion")
    film.clips.append({"id": "big-v", "src": "cam", "start": 0, "end": 9, "file": "c.mp4"})
    film.scene("big", 9, html=video("big-film", "film.mp4", 608, 1080) + video("big-v", "c.mp4", 1152, 1080))
    film.clips.append({"id": "small-v", "src": "cam", "start": 0, "end": 9, "file": "c.mp4"})
    film.scene("small", 9, html=video("small-film", "other.mp4", 1400, 788) + video("small-v", "c.mp4", 480, 600))
    _, found = rest(film).scene("end", 3).look()
    assert len(found["CENTER"]) == 1 and "Motion" in found["CENTER"][0]["text"] and "9 s in all" in found["CENTER"][0]["text"]


def leaves(film, word):
    film.scene("g-one", 5, place="pipT").scene("g-two", 4)
    film.words[max(t for t in film.words if t < film.slices[-1]["start"])] = word
    return rest(film).scene("end", 3).look()[1].get("WINDOW", [])


def test_window_leaving_in_mid_sentence_over_the_same_graphic(film):
    found = leaves(film, "Word")
    assert len(found) == 1 and "g-one to g-two" in found[0]["text"]


def test_window_leaving_at_a_full_stop_is_fine(film):
    assert not leaves(film, "Word.")


def test_window_leaving_with_a_new_graphic_is_fine(film):
    film.scene("g-one", 5, place="pipT").scene("g-two", 4, html="<b>Something</b><i>else</i>")
    assert "WINDOW" not in rest(film).scene("end", 3).look()[1]


@pytest.mark.parametrize("at,stops", [(7.0, 1), (5.05, 0), (9.95, 0), (9.8, 1)])
def test_window_going_off_inside_a_scene_stops(film, capsys, at, stops):
    film.words[4.5] = "Word."
    film.scene("page", 5, place="right", say="Word.")       # every cut falls between two sentences: only the place in the scene counts
    film.faces.append({"t": at, "place": "off"})
    rest(film).scene("end", 3).write()
    assert el.main([str(film.home)]) == stops
    out = capsys.readouterr().out
    assert ("STOP" in out) == bool(stops)
    if stops:
        assert "into page" in out
        film.faces[-1]["why"] = "the chart needs the corner"
        film.write()
        assert el.main([str(film.home)]) == 0


def test_same_footage_in_two_chapters(film):
    film.part("One").scene("x", 5, html=video("x-v", "hero.mp4", media=2))
    film.part("Two").scene("y", 5, html=video("y-v", "hero.mp4", media=4)).scene("z", 5, html=video("z-v", "hero.mp4", media=20))
    _, found = rest(film).scene("end", 3).look()
    assert len(found["TWICE"]) == 1 and "3.0 s of hero.mp4 at 0:05.0 and 0:10.0" in found["TWICE"][0]["text"]


def fade(sel, at):
    return f'    tl.fromTo("{sel}", {{ opacity: 0, x: -14 }}, {{ opacity: 1, x: 0, duration: 0.24 }}, {at});\n'


def test_something_shown_too_late_unless_the_next_scene_keeps_it(film):
    film.scene("late", 5, html='<p id="late-x">The total</p>', tl=fade("#late-x", 4.5))
    film.scene("next", 5, html="<b>new</b>")
    film.scene("keep", 5, html='<p id="keep-y">Stays</p>', tl=fade("#keep-y", 4.5))
    film.scene("kept", 5, html='<p id="kept-y">Stays</p>')
    _, found = rest(film).scene("end", 3).look()
    text = found["LATE"][0]["text"]
    assert len(found["LATE"]) == 1 and "late 'The total', 0.5 s" in text and "keep" not in text


def played(inner, a, b, at=0):
    """The way a scene plays a piece of a longer timeline, as chapters write it."""
    return (f"const inner = ((tl) => {{\n{inner}    return tl.real; }})(wrap(gsap.timeline({{ paused: true }})));\n"
            f'    tl.fromTo(inner, {{ time: {a} }}, {{ time: {b}, duration: {round(b - a, 3)}, ease: "none" }}, {at});\n')


def test_a_piece_of_a_longer_timeline_is_read_on_its_own_clock(film):
    film.scene("early", 5, html='<p id="early-x">Early</p>', tl=played(fade("#early-x", 4.5), 7.8, 12.8))    # there from the first frame
    film.scene("next", 5, html="<b>new</b>")
    film.scene("late", 5, html='<p id="late-x">Total</p>', tl=played(fade("#late-x", 12.4), 7.8, 12.8))        # 4.6 s in
    film.scene("other", 5, html="<i>else</i>")
    film.scene("mixed", 5, html='<p id="mixed-x">Own</p>', tl=played(fade("#mixed-q", 1), 7.8, 12.8) + fade("#mixed-x", 4.5))
    _, found = rest(film).scene("end", 3).look()
    text = found["LATE"][0]["text"]
    assert "late 'Total', 0.4 s" in text and "mixed 'Own', 0.5 s" in text and "early" not in text


def test_a_graphic_over_several_joins_is_read_on_its_own_clock(film):
    def piece(name, at):
        return ("const main = tl;\n{ const tl = gsap.timeline({ paused: true });\n" + fade(f"#{name}-x", at) + "const c = { t: 3 };\n"
                'main.fromTo(c, { t: 3 }, { t: 8, duration: 5, ease: "none", onUpdate: () => tl.time(c.t, false) }, 0);\n}\n')
    film.scene("early", 5, html='<p id="early-x">Early</p>', tl=piece("early", 4.5)).scene("next", 5, html="<b>new</b>")
    film.scene("late", 5, html='<p id="late-x">Late</p>', tl=piece("late", 7.5)).scene("other", 5, html="<i>else</i>")
    text = rest(film).scene("end", 3).look()[1]["LATE"][0]["text"]
    assert "late 'Late', 0.5 s" in text and "early" not in text


def test_a_black_cover_and_a_held_last_frame_are_not_arrivals(film):
    still = '<img src="last.jpg" style="display:block;width:608px;height:1080px;" />'
    film.scene("buy", 5, html='<i id="buy-x" style="background:#0a0a0a;opacity:0"></i>', tl=fade("#buy-x", 4.7))
    film.scene("next", 5, html="<b>new</b>")
    film.scene("film", 5, html=f'<div class="im" id="film-last">{still}</div>' + video("film-v", "a.mp4", 608, 1080, 1, 3.7), tl=fade("#film-last", 4.66))
    assert "LATE" not in rest(film).scene("end", 3).look()[1]


@pytest.mark.parametrize("html", ['<i id="late-x" style="background:#ff6a3d"></i>', '<i id="late-x" style="background:#0a0a0a">Total</i>',
                                  '<div id="late-x"><img src="new.jpg" style="width:608px;height:1080px;" /></div>'])
def test_other_late_things_are_still_listed(film, html):
    film.scene("late", 5, html=html, tl=fade("#late-x", 4.5)).scene("next", 5, html="<b>new</b>")
    assert "late" in rest(film).scene("end", 3).look()[1]["LATE"][0]["text"]


@pytest.mark.parametrize("first,later", [("Is one plus one better than two?", "A day with Notes Plus"), ("Opening", "Plus one more")])
def test_the_word_plus_in_a_title_silences_nothing(tmp_path, capsys, first, later):
    film = Film(tmp_path / "1200-film").part(first).scene("o-one", 5).scene("a", 10, "cam")
    film.part(later).scene("s0", 6, "screen", place="pip").scene("f0", 9, "cam").scene("s1", 6, "screen", place="pip")
    _, found = rest(film).scene("end", 3).look()
    assert len(found["FACE"]) == 2 and len(found["DEMO"]) == 1
    el.main([str(film.home)])
    assert "pitch" not in capsys.readouterr().out


@pytest.mark.parametrize("title", ["Chase AI+", "What is inside Chase AI Plus"])
def test_a_whole_video_pitch_is_said(tmp_path, capsys, title):
    film = Film(tmp_path / "1200-film").part(title).scene("a", 12, "cam")
    assert "FACE" not in rest(film).scene("end", 3).look()[1]
    el.main([str(film.home)])
    assert "FACE, CENTER and DEMO are not checked" in capsys.readouterr().out


def test_a_chapter_copy_that_starts_at_the_read_is_no_pitch(film):
    film.part("Chase AI+").scene("read", 14, "cam").part("Part 1").scene("p", 5).scene("a", 12, "cam")
    data = el.load(rest(film).scene("end", 3).write() / "full")
    data["scenes"], data["sections"] = data["scenes"][1:], data["sections"][1:]       # as writer B's copy has it
    for s in data["scenes"]:
        s["part"] -= 1
    assert not el.whole_pitch(data)
    assert [f["t"] for f in el.look(data)[1] if f["kind"] == "FACE"] == [24]


def test_no_place_for_his_window_is_said(film, capsys):
    rest(film).scene("end", 3)
    film.faces = []
    film.write()
    assert el.main([str(film.home)]) == 0
    assert "STOP and MOVES are not checked" in capsys.readouterr().out


def test_never_more_than_twelve_lines_and_every_kind_stays():
    many = [{"kind": k, "t": i, "text": ""} for k, n in (("FACE", 20), ("DEMO", 3), ("LATE", 1)) for i in range(n)]
    shown = el.short(many)
    assert len(shown) == 12 and [f["kind"] for f in shown] == ["FACE"] * 8 + ["DEMO"] * 3 + ["LATE"]


def test_missing_build_is_not_a_clean_list(tmp_path, film, capsys):
    assert el.main([str(tmp_path)]) == 4
    rest(film).scene("end", 3).write()
    (film.home / "raw/edit.txt").write_text("")
    assert el.main([str(film.home)]) == 4
    assert "could not read" in capsys.readouterr().out


def test_pages_removed_by_a_slice_build_are_said(film, capsys):
    rest(film).scene("end", 3).write()
    (film.home / "full/compositions/m-1.html").unlink()
    assert el.main([str(film.home)]) == 0
    assert "1 scene pages are not on disk" in capsys.readouterr().out


def test_chapter_copy_reads_the_window_from_its_own_page(tmp_path):
    """A real --sections build: no faces.json of its own, and the lead's old one is ignored."""
    full = tmp_path / "work/e/full"
    shutil.copytree(KIT / "tools", full / "tools", ignore=shutil.ignore_patterns("__pycache__"))
    (full / "compositions").mkdir()
    (full / "tools/sections").mkdir(exist_ok=True)
    save(full / "tools/video.json", {"id": "e", "fps": 30, "end0": 12, "face": {"radius": 0}, "series": {"label": "p", "count": 1}})
    save(full / "tools/retime.json", [])
    save(full / "assets/words.json", [["Begin", 0.0, .3, 0], ["End", 11, 11.3, 1]])
    save(full / "faces.json", [{"t": 0, "place": "off"}])
    save(tmp_path / "work/e/raw/edit.txt", "    0.00     0.30  Begin\n   11.00    11.30  End\n")
    code = ('import { face, scene } from "../kit.mjs";\nface(0, "right", 0); face(6, "corner", 0.65); face(%s);\n'
            + "".join(f'scene("s{i}", {i * 4}, {i * 4 + 4}, {{ html: "<p>{i}</p>", tl: () => "" }});\n' for i in range(3)))
    for change, stops in (('10, "off", 0', 1), ('8, "off", 0', 0), ('7.8, "off"', 0), ('7.8, "off", 0', 1)):
        save(full / "tools/sections/00-one.mjs", code % change)
        done = subprocess.run(["node", "tools/build.mjs", "--sections=00"], cwd=full, capture_output=True, text=True, encoding="utf8")
        assert not done.returncode, done.stderr
        data = el.load(full)
        assert [f["place"] for f in data["faces"]] == ["right", "corner", "off"]
        assert len(el.look(data)[0]) == stops, change


@pytest.mark.parametrize("said, to, why, stops", [
    ("word", "pip", None, 1), ("end.", "pip", None, 0), ('end."', "pip", None, 0),   # inside a sentence, after one, after a quoted one
    ("word", "corner2", None, 0), ("word", "pip", "he points there", 0)])            # the same side is no jump (below); a reason is given
def test_window_jumping_from_left_to_right_inside_a_sentence_stops(film, said, to, why, stops):
    home = film.part("Demo").scene("a", 5, place="left" if to == "pip" else "pip", say=said).scene("b", 5, place=to).write()
    if why:
        film.faces[-1]["why"] = why
        save(home / "full/faces.json", film.faces)
    save(home / "full/tools/build.mjs", 'const PLACE = { left: "{ x: 48, y: 582, scale: 0.75 }", pip: "{ x: 1512, y: 582, scale: 0.75 }", '
                                        'corner2: "{ x: 1566, y: 538, scale: 0.5375 }" };')
    found = [f for f in el.look(el.load(home / "full"))[0] if "jumps from" in f["text"]]
    assert len(found) == stops
    assert all(f["t"] == film.t - 5 and "from left to right" in f["text"] for f in found), found


@pytest.mark.parametrize("places,named", [(["pip", "left", "pip"], ["HOLD"]), (["off", "left", "pip"], ["HOLD"]), (["pip", "left", "off"], ["HOLD"]),
                                          (["pip", "pipT", "pip"], ["MOVES"]), (["off", "left", "off"], [])])
@pytest.mark.parametrize("seconds", [1.7, 3.3])
def test_one_side_held_for_a_moment_beside_a_jump_is_named_once(film, places, named, seconds):
    film.part("Demo")
    for i, (place, length) in enumerate(zip(places, (9, seconds, 9))):
        film.scene(f"s{i}", length, place=place, html=f"<b>{i}</b>")
    home = rest(film).scene("end", 3).write()
    save(home / "full/tools/build.mjs", 'const PLACE = { left: "{ x: 48, y: 582, scale: 0.75 }", pip: "{ x: 1512, y: 582, scale: 0.75 }", pipT: "{ x: 1512, y: 48, scale: 0.75 }" };')
    rows = el.window_lines(el.load(home / "full"))
    if seconds >= el.BRIEF:             # no HOLD any more, only the quick change after it, if there is one
        named = ["MOVES"] if "off" not in places[1:] else []
    assert [r["rule"] for r in rows] == named
    assert all("s1" in r["scenes"] and len(r["frames"]) == 4 for r in rows if r["rule"] == "HOLD")
    assert all(r["ask"] for r in rows) == (seconds < el.BRIEF or places[1:] != ["pipT", "pip"])     # up and down on one side after a while: listed, not asked


def test_what_stood_before_a_chapter_is_not_known(film):
    film.scene("s1", 2, place="left", html="<b>1</b>").scene("s2", 9, place="off", html="<b>2</b>")
    data = el.load(rest(film).write() / "full")
    late = lambda t: {**data, "scenes": [dict(s, a=s["a"] + 50, b=s["b"] + 50) for s in data["scenes"]], "side": {"left": "left", "right": "right"},
                      "faces": [{"t": 0, "place": "right"}, {"t": t, "place": "left"}, {"t": t + 2, "place": "off"}]}
    assert not [r for t in (50.001, 50.5) for r in el.window_lines(late(t)) if r["rule"] == "HOLD"]


PLACES = 'const PLACE = { left: "{ x: 48, y: 582, scale: 0.75 }", pip: "{ x: 1512, y: 582, scale: 0.75 }", pipT: "{ x: 1512, y: 48, scale: 0.75 }", corner: "{ x: 1566, y: 538, scale: 0.5375 }" };'


def cut(film, before, after, was="pip", now="off", why=None, kind="page", at=0, **more):
    """Two scenes that meet at 10 s, with these words on both sides of the cut: [(seconds from the cut, word)]. Its STOPs."""
    film.scene("a", 5, place=was).scene("b", 5, kind, place=now, html="<b>new</b>", **more)
    film.words = {0.0: "Begin.", **{round(10 + t, 2): w for t, w in before + after}, 19.0: "End."}
    film.faces[-1].update({"t": 10 + at, **({"why": why} if why else {})})
    home = film.write()
    save(home / "full/tools/build.mjs", PLACES)
    return el.look(el.load(home / "full"))[0]


def spoken(text, gap=0.0):
    """Words of 0.4 s back to back up to the cut, or up to `gap` before it."""
    words = text.split()
    return [(round((i - len(words)) * .4 - gap, 2), w) for i, w in enumerate(words)]


NEXT = [(0.0, "goes"), (.4, "on"), (.8, "here."), (1.2, "Next"), (1.6, "one")]


@pytest.mark.parametrize("said,gap,stops", [
    ("One. This is a longer sentence", 0, 1), ("One. This is a longer sentence,", 0, 1), ("One. This is a sentence.", 0, 0),
    ("One. This is a longer sentence", .6, 0), ("One. the second looks, uh.", 1.2, 1), ("One. the second looks. Um,", 1.2, 0),
    ("One. So,", 0, 0), ("One. But, um,", 0, 0), ("One. So you", 0, 1)])
@pytest.mark.parametrize("was,now", [("pip", "pipT"), ("pipT", "corner"), ("corner", "pip")])
def test_window_moving_to_any_place_inside_a_sentence_stops(film, was, now, said, gap, stops):
    found = cut(film, spoken(said, gap), NEXT, was, now)
    assert len(found) == stops
    assert all(f["t"] == 10 and f"moves from {was} to {now} inside a sentence, from a to b" in f["text"] for f in found), found


def test_a_change_of_sides_after_a_mere_opening_word_still_stops(film):
    assert len(cut(film, spoken("One. So,"), NEXT, "pip", "left")) == 1


@pytest.mark.parametrize("said,gap,stops", [
    ("One. This is a longer sentence", 0, 1), ("One. This is a longer sentence,", 0, 0), ("One. This is a sentence.", 0, 0),
    ("One. This is a longer sentence", .6, 0), ("One. the second looks, uh.", 1.2, 1), ("One. the second looks, uh.", 3, 0),
    ("One. It is fine. Uh,", 0, 0)])
def test_window_vanishing_in_running_words_stops(film, said, gap, stops):
    found = cut(film, spoken(said, gap), NEXT)
    assert len(found) == stops
    assert all("vanishes (pip to off) in the middle of running words, from a to b" in f["text"] for f in found), found


def test_a_stop_says_the_words_and_the_breaks_around_it(film):
    text = cut(film, spoken("One. This is a longer sentence"), NEXT)[0]["text"]
    assert '"One. This is a longer sentence | goes on here. Next one"' in text
    assert 'Sentence breaks: 0:08.0 before "This is a", 0:11.2 before "Next one End."' in text


RUNNING = "One. This is a longer sentence"


def test_a_window_coming_back_in_running_words_is_fine(film):
    assert not cut(film, spoken(RUNNING), NEXT, "off", "pip")


@pytest.mark.parametrize("gone,stops", [(0.1, 1), (0.9, 1), (1.4, 0)])
def test_a_window_gone_for_a_blink_and_back_elsewhere_has_jumped(film, gone, stops):
    film.scene("a", 5, place="pip").scene("b", 5)
    data = el.load(film.write() / "full")
    data["words"] = [[i * .4, i * .4 + .38, "word"] for i in range(25)]
    data["side"] = {"pip": "right", "pipL": "left"}
    data["faces"] = [{"t": 0, "place": "pip"}, {"t": 5, "place": "off", "why": "x"}, {"t": 5 + gone, "place": "pipL"}]
    assert len([x for x in el.window_stops(data) if "jumps" in x["text"]]) == stops


def test_a_cut_to_his_full_camera_is_no_vanishing(film):
    assert not cut(film, spoken(RUNNING), NEXT, kind="cam")


def test_his_camera_inside_the_next_page_is_no_vanishing(film):
    film.clips.append({"id": "b-me", "src": "cam", "start": 10, "end": 15, "file": "c.mp4"})
    film.scene("a", 5, place="pip").scene("b", 5, html=video("b-me", "c.mp4", 480, 600))
    home = film.write()
    assert not el.look(el.load(home / "full"))[0]
    (home / "full/compositions/b.html").unlink()             # a slice build is open: the clip list still knows
    assert not el.look(el.load(home / "full"))[0]


@pytest.mark.parametrize("now,at,stops", [("pipT", 0, 0), ("off", 0, 1), ("off", 1, 0)])
def test_a_reason_covers_a_move_and_an_off_inside_a_scene_but_no_vanishing_at_its_start(film, now, at, stops):
    words = [(t + at, w) for t, w in spoken(RUNNING)], [(t + at, w) for t, w in NEXT]
    film.scene("a0", 1, place="pip")
    film.t, film.slices = 5, film.slices[:-1]
    found = cut(film, *words, now=now, why="no free corner", at=at)
    assert len(found) == stops


def test_a_jump_between_two_stretches_of_a_copy_is_another_writers(film):
    film.scene("a", 5, place="pip").scene("gone", 5, place="pip").scene("b", 5, place="pipT")
    film.slices = [r for r in film.slices if r["id"] != "gone"]
    assert not el.look(el.load(film.write() / "full"))[0]


@pytest.mark.parametrize("faces,places,stops", [
    ('face(0, "off", 0); face(5, "left", 0)', ["off", "left"], []),                    # nothing stood there before 5
    ('face(0, "off", 0); face(4, "left", 0); face(8, "off", 0)', ["off", "left", "off"], [8]),
    ('face(0, "right", 0); face(4, "left", 0)', ["right", "left"], [4])])
def test_a_chapter_copy_that_opens_with_his_window_off(tmp_path, faces, places, stops):
    """build.mjs nests the first place in the line that hides the window."""
    full = tmp_path / "work/e/full"
    shutil.copytree(KIT / "tools", full / "tools", ignore=shutil.ignore_patterns("__pycache__"))
    (full / "compositions").mkdir()
    (full / "tools/sections").mkdir(exist_ok=True)
    save(full / "tools/video.json", {"id": "e", "fps": 30, "end0": 12, "face": {"radius": 0}, "series": {"label": "p", "count": 1}})
    save(full / "tools/retime.json", [])
    save(full / "assets/words.json", [["Begin", 0.0, .3, 0], ["End", 11, 11.3, 1]])
    save(tmp_path / "work/e/raw/edit.txt", "\n".join(f"{t / 2:8.2f} {t / 2 + .5:8.2f}  word" for t in range(24)))
    save(full / "tools/sections/00-one.mjs", 'import { face, scene } from "../kit.mjs";\n' + faces + ";\n" + "".join(
        f'scene("s{i}", {i * 4}, {i * 4 + 4}, {{ html: "<p>{i}</p>", tl: () => "" }});\n' for i in range(3)))
    done = subprocess.run(["node", "tools/build.mjs", "--sections=00"], cwd=full, capture_output=True, text=True, encoding="utf8")
    assert not done.returncode, done.stderr
    data = el.load(full)
    assert [f["place"] for f in data["faces"]] == places
    assert [f["t"] for f in el.look(data)[0]] == stops
