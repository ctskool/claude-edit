"""Drawing only what changed (tools/look_partial.py, look_frames.mjs, look_partial.mjs) and nothing at all when only the cues did.

  python -m pytest tools/tests/test_look_partial.py -q

No HyperFrames render here: stand-in videos are encoded the way HyperFrames encodes (libx264, no B-frames), the page reader runs in the
real headless Chrome on small pages, and the renderer patch is checked against the pinned files. The pictures were compared on a real short on Windows on 2026-12-23,
not here.
"""
import json, os, shutil, subprocess, sys, tempfile, types, unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tools" / "beat_render")]
import look_partial as lp  # noqa: E402
import look_player  # noqa: E402
import store  # noqa: E402

ROWS = [{"beat_id": "b01", "start_frame": 0, "end_frame": 40}, {"beat_id": "b02", "start_frame": 40, "end_frame": 90}]
X264 = ["-c:v", "libx264", "-preset", "medium", "-crf", "16", "-bf", "0", "-x264-params", "aq-mode=3:aq-strength=0.8:deblock=1,1:colorprim=bt709:transfer=bt709:colormatrix=bt709",
        "-pix_fmt", "yuv420p", "-video_track_timescale", "15360"]


def film(path, frames, *, source="testsrc2", keys=(0, 30, 60), tone=440, total=90, more=()):
    """The film frames `frames` of a moving test picture, with a tone of the whole film's length under it."""
    pick = "+".join(f"eq(n,{f})" for f in frames)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"{source}=size=1080x1920:rate=30:duration={total / 30}", "-f", "lavfi", "-i", f"sine=frequency={tone}:duration={total / 30}:sample_rate=48000",
                    "-vf", f"select='{pick}',setpts=N/30/TB", "-r", "30", *X264, "-force_key_frames", "expr:" + "+".join(f"eq(n,{k})" for k in keys), *more, "-c:a", "aac", str(path)], check=True)


def pictures(path):
    out = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:v:0", "-f", "framemd5", "-"], capture_output=True, text=True, check=True).stdout
    return [line.rsplit(",", 1)[1].strip() for line in out.splitlines() if not line.startswith("#")]


def sound(path):
    return subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:a:0", "-f", "md5", "-"], capture_output=True, text=True, check=True).stdout


class Folder(unittest.TestCase):
    def setUp(self):
        (ROOT / "work").mkdir(exist_ok=True)
        self.dir = Path(tempfile.mkdtemp(dir=ROOT / "work", prefix="_test-partial-"))
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)


class Route(Folder):
    """draw() around a stand-in for HyperFrames: what is kept when it took its usual route, another route, or failed."""

    def draw(self, log, code=0):
        renders = self.dir / "renders"
        renders.mkdir(exist_ok=True)
        whole, said = renders / "t_whole.mp4", []

        def page(cmd, **k):
            Path(cmd[-1]).write_text(json.dumps({"schema": 1, "frames": ["0"] * 90, "unsure": []}))
            return types.SimpleNamespace(poll=lambda: 0)

        class Film:
            proc = types.SimpleNamespace(poll=lambda: None)

            def __init__(self, cmd, cwd, env):
                (Path(cwd) / cmd[-1]).write_bytes(b"film")

            def end(self):
                return code, log

            def close(self):
                pass
        with patch.object(lp.subprocess, "Popen", page), patch.object(lp, "Film", Film), patch.object(lp, "reader", return_value={}):
            note = lp.draw(self.dir, whole, ROWS, 90, {}, None, {}, say=said.append)
        return note, whole.is_file(), said

    def test_a_whole_render_is_kept_once_whatever_route_the_renderer_took(self):
        asked = "[look_partial] drawing the whole film\n"
        note, there, said = self.draw(asked + "drawelement capture · hardware gpu")
        self.assertTrue(there and note["list"])
        self.assertEqual(said, ["whole render: no earlier render with a list of its frames"])
        note, there, _ = self.draw(asked + "screenshot capture · hardware gpu")
        self.assertTrue(there)
        self.assertIsNone(note["list"])      # nothing is joined into it next round
        self.assertIsNone(self.draw(asked, code=1)[0])
        self.assertIsNone(self.draw("drawelement capture · hardware gpu")[0])   # the patch never spoke: not trusted


class SwitchedOff(Folder):
    """After failed renders HyperFrames draws everything by screenshot for a while: a partial draw is then wasted time before a whole one."""

    def test_it_is_read_from_hyperframes_own_settings(self):
        settings = self.dir / ".hyperframes" / "config.json"
        settings.parent.mkdir()
        trip = {"deParallelRouterBreaker": {"trip": {"version": "0.9.13", "reason": "capture_error"}}}
        strike = {"deParallelRouterBreaker": {"strike": {"version": "0.9.13", "reason": "capture_error"}}}
        with patch.object(lp.Path, "home", return_value=self.dir), patch.dict(os.environ):
            os.environ.pop("HF_DE_PARALLEL_ROUTER", None)
            self.assertFalse(lp.switched_off())
            settings.write_text(json.dumps(strike))
            self.assertFalse(lp.switched_off())
            settings.write_text(json.dumps(trip))
            self.assertTrue(lp.switched_off())
            settings.write_text(json.dumps(trip).replace("0.9.13", "0.9.14"))
            self.assertFalse(lp.switched_off())

    def test_the_whole_short_is_then_asked_for_at_once(self):
        renders, plans, said = self.dir / "renders", [], []
        renders.mkdir()

        class Film:
            proc = types.SimpleNamespace(poll=lambda: None)

            def __init__(self, cmd, cwd, env):
                self.plan = Path(env["CLAUDE_EDIT_FRAMES"])
                (Path(cwd) / cmd[-1]).write_bytes(b"film")

            def end(self):
                plans.append(json.loads(self.plan.read_text())["frames"])
                return 0, "[look_partial] drawing the whole film\nscreenshot capture · hardware gpu"

            def close(self):
                pass

        def page(cmd, **k):
            Path(cmd[-1]).write_text(json.dumps({"schema": 1, "frames": ["0"] * 90, "unsure": []}))
            return types.SimpleNamespace(poll=lambda: 0)
        with patch.object(lp, "switched_off", return_value=True), patch.object(lp, "kept", return_value={}), patch.object(lp, "reader", return_value={}), \
                patch.object(lp, "Film", Film), patch.object(lp.subprocess, "Popen", page):
            note = lp.draw(self.dir, renders / "t_whole.mp4", ROWS, 90, {}, {}, {}, say=said.append)
        self.assertEqual(plans, [None])
        self.assertEqual(note["drawn"], 90)
        self.assertIn("switched off", said[0])


class Replaced(Folder):
    """CLAUDE_EDIT_LOCK_TAIL=1: another `player` on the same project puts its film in place while this one draws."""

    BASE = {"schema": 1, "css": "c", "cssFiles": [], "media": [], "root": [], "unsure": []}

    def setUp(self):
        super().setUp()
        self.renders = self.dir / "renders"
        self.renders.mkdir()
        self.whole = self.renders / "t_whole.mp4"
        film(self.whole, range(90))
        self.old = self.dir / "old.mp4"
        shutil.copy(self.whole, self.old)
        self.other = self.dir / "other.mp4"         # a box in frames 3 to 12 only, where this round neither draws nor looks
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(self.old), "-vf", "drawbox=x=300:y=300:w=300:h=300:color=red:t=fill:enable='between(n,3,12)'", *X264,
                        "-force_key_frames", "expr:eq(n,0)+eq(n,30)+eq(n,60)", "-c:a", "copy", str(self.other)], check=True)

    def draw(self, during=lambda: None, joining=lambda: None):
        codes, said = [str(i) for i in range(90)], []
        rec = {"schema": 1, "whole": self.whole.name, "whole_sha256": lp.sha(self.whole), "frames": 90, "video": "v", "tools": {}, "inputs": {}}
        lp.remember(self.renders, {"list": {**self.BASE, "by": lp.reader(), "frames": codes}}, "v")
        real, join = subprocess.Popen, lp.splice

        def popen(cmd, *a, **k):
            if "look_frames" not in str(cmd):
                return real(cmd, *a, **k)
            Path(cmd[-1]).write_text(json.dumps({**self.BASE, "frames": [*codes[:45], "x", *codes[46:]]}))
            return types.SimpleNamespace(poll=lambda: 0)

        class Film:
            proc = types.SimpleNamespace(poll=lambda: None)

            def __init__(self, cmd, cwd, env):
                self.part, self.plan = Path(cwd) / cmd[-1], Path(env["CLAUDE_EDIT_FRAMES"])

            def end(self):
                plan = json.loads(self.plan.read_text())
                frames = plan["frames"]
                film(self.part, frames, keys=[i for i, f in enumerate(frames) if f in plan["keys"] or not i or f != frames[i - 1] + 1])
                during()
                return 0, f"[look_partial] drawing {len(frames)} of 90 frames\ndrawelement capture \u00b7 hardware gpu"

            def close(self):
                pass

        def splice(*a):
            join(*a)
            joining()
        with patch.object(lp.subprocess, "Popen", popen), patch.object(lp, "Film", Film), patch.object(lp, "splice", splice):
            return lp.draw(self.dir, self.whole, ROWS, 90, {}, rec, {}, say=said.append), said

    def test_the_film_of_another_run_is_never_joined(self):
        for when in ("during", "joining"):
            with self.subTest(when):
                shutil.copy(self.old, self.whole)
                note, said = self.draw(**{when: lambda: shutil.copy(self.other, self.whole)})
                self.assertIsNone(note)             # picture() then has the ordinary command draw the whole short
                self.assertIn("was replaced", said[-1])
                self.assertEqual(lp.sha(self.whole), lp.sha(self.other))
        shutil.copy(self.old, self.whole)
        note, said = self.draw()
        self.assertEqual((note["drawn"], note["changed"]), (36, 1))      # left alone it joins
        self.assertEqual(note["joined_from"], lp.sha(self.old))
        self.assertEqual(pictures(self.whole)[3:13], pictures(self.old)[3:13])
        self.assertEqual(note["film"], lp.sha(self.whole))

    def test_a_film_that_took_this_ones_place_is_not_written_down_as_this_one(self):
        for name in ("index.html", "hyperframes.json", "package.json"):
            (self.dir / name).write_text("{}")
        now, mine = look_player.render_inputs(self.dir), lp.sha(self.whole)
        self.assertEqual(look_player.write_bind(self.dir, self.whole, self.whole, 90, now, film=mine)["whole_sha256"], mine)
        (self.renders / look_player.BIND).unlink()
        shutil.copy(self.other, self.whole)
        self.assertIsNone(look_player.write_bind(self.dir, self.whole, self.whole, 90, now, film=mine))
        self.assertFalse((self.renders / look_player.BIND).exists())


class Join(Folder):
    def test_kept_frames_are_the_same_pictures_and_the_sound_is_the_new_one(self):
        old, part, dst = (self.dir / n for n in ("old.mp4", "part.mp4", "dst.mp4"))
        film(old, range(90))
        frames = [5, *range(30, 60), 75]
        film(part, frames, keys=(0, 1, 31), tone=880)
        lp.splice(old, part, frames, [[30, 60]], dst)
        a, b, c = pictures(old), pictures(part), pictures(dst)
        self.assertEqual(c, a[:30] + b[1:31] + a[60:])
        self.assertEqual(sound(dst), sound(part))
        self.assertNotEqual(sound(dst), sound(old))
        fps, count, audio = look_player.probe(dst)
        self.assertEqual((fps, count, audio), (30, 90, True))
        self.assertEqual(lp.packets(dst)[0], lp.packets(old)[0])
        times = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts,dts,duration", "-of", "csv=p=0", str(dst)], capture_output=True, text=True).stdout
        again = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts,dts,duration", "-of", "csv=p=0", str(old)], capture_output=True, text=True).stdout
        self.assertEqual(times, again)

    def test_refuses_what_it_cannot_join_without_encoding(self):
        old, part, dst = (self.dir / n for n in ("old.mp4", "part.mp4", "dst.mp4"))
        film(old, range(90))
        frames = list(range(30, 60))
        film(part, frames, keys=(0,), more=("-refs", "4", "-level", "5.2"))
        with self.assertRaisesRegex(lp.Whole, "not encoded alike"):
            lp.splice(old, part, frames, [[30, 60]], dst)
        film(part, frames[:-1], keys=(0,))
        with self.assertRaisesRegex(lp.Whole, "29 frames were drawn"):
            lp.splice(old, part, frames, [[30, 60]], dst)
        film(part, range(20, 60), keys=(0,))
        with self.assertRaisesRegex(lp.Whole, "key frame"):
            lp.splice(old, part, list(range(20, 60)), [[20, 60]], dst)

    def test_a_frame_that_moved_without_being_named_is_seen(self):
        old, part = self.dir / "old.mp4", self.dir / "part.mp4"
        film(old, range(90))
        frames = [5, *range(30, 60)]
        film(part, frames, keys=(0, 1))
        self.assertLess(lp.differs(old, part, frames, frames)[1], lp.SAME)
        film(part, [6, *range(30, 60)], keys=(0, 1), source="testsrc")
        self.assertGreater(lp.differs(old, part, frames, [5])[1], lp.SAME)


class Decide(unittest.TestCase):
    def lists(self, **more):
        base = {"frames": [f"{i}" for i in range(90)], "css": "c", "cssFiles": ["assets/f.woff2"], "media": ["VIDEOsrc=face", "AUDIOsrc=cues"], "root": ["d=3"], "unsure": []}
        return {**base, **more}

    INPUTS = {"index.html": "1", "hyperframes.json": "h", "package.json": "p", "assets/f.woff2": "f", "assets/face.mp4": "v", "assets/cues.wav": "s", "assets/img/a.png": "i"}

    def changed(self, new=None, now=None, old=None):
        return lp.changed(old or self.lists(), new or self.lists(), self.INPUTS, {**self.INPUTS, **(now or {})}, 90)

    def test_names_the_frames_that_ask_for_something_else(self):
        codes = self.lists()["frames"]
        codes[41] = codes[42] = "x"
        self.assertEqual(self.changed(self.lists(frames=codes)), [41, 42])
        self.assertEqual(self.changed(self.lists(media=["VIDEOsrc=face", "AUDIOsrc=other"]), {"assets/cues.wav": "t", "index.html": "2"}), [])

    def test_everything_that_reaches_every_frame_draws_the_whole_short(self):
        for name, new, now in (("css", self.lists(css="d"), {}), ("root", self.lists(root=["d=4"]), {}), ("video", self.lists(media=["VIDEOsrc=other", "AUDIOsrc=cues"]), {}),
                               ("length", self.lists(frames=["1"] * 91), {}), ("unsure", self.lists(unsure=["uses webgl"]), {}), ("font", None, {"assets/f.woff2": "g"}),
                               ("face", None, {"assets/face.mp4": "w"}), ("settings", None, {"hyperframes.json": "i"}), ("fonts", self.lists(cssFiles=[]), {})):
            with self.subTest(name), self.assertRaises(lp.Whole):
                self.changed(new, now)
        with self.assertRaises(lp.Whole):
            self.changed(old=self.lists(unsure=["uses webgl"]))

    def test_whole_stretches_and_a_look_at_what_stays(self):
        self.assertEqual(lp.stretches([0, 30, 60], [41], 90), [[30, 60]])
        self.assertEqual(lp.stretches([0, 30, 60], [29, 30], 90), [[0, 60]])
        self.assertEqual(lp.stretches([0, 30, 60], [89], 90), [[60, 90]])
        self.assertEqual(lp.stretches([0, 30, 60], [], 90), [])
        with self.assertRaises(lp.Whole):
            lp.stretches([1, 30], [41], 90)
        self.assertEqual(lp.witnesses(ROWS, [[30, 60]]), [0, 15, 29, 60, 75, 89])


class Kept(Folder):
    def setUp(self):
        super().setUp()
        self.whole = self.dir / "t_whole.mp4"
        film(self.whole, range(90))
        self.rec = {"schema": 1, "whole": "t_whole.mp4", "whole_sha256": lp.sha(self.whole), "frames": 90, "video": "v", "tools": {"a": 1}, "inputs": {}}
        lp.remember(self.dir, {"list": {"schema": 1, "by": lp.reader(), "frames": ["0"] * 90}}, "v")

    def test_the_kept_render_is_used_only_as_it_was_written_down(self):
        self.assertEqual(lp.kept(self.dir, self.rec, {"a": 1})["whole"], self.whole)
        for name, rec, tools in (("tools", self.rec, {"a": 2}), ("other picture", {**self.rec, "video": "w"}, {"a": 1}), ("no picture", {**self.rec, "video": None}, {"a": 1}), ("bytes", {**self.rec, "whole_sha256": "0"}, {"a": 1}),
                                 ("length", {**self.rec, "frames": 91}, {"a": 1}), ("gone", {**self.rec, "whole": "x.mp4"}, {"a": 1}), ("outside", {**self.rec, "whole": "../t_whole.mp4"}, {"a": 1}), ("none", None, {"a": 1})):
            with self.subTest(name), self.assertRaises(lp.Whole):
                lp.kept(self.dir, rec, tools)
        with patch.object(lp, "reader", return_value={"reader": "other"}), self.assertRaises(lp.Whole):
            lp.kept(self.dir, self.rec, {"a": 1})
        lp.remember(self.dir, None, None)
        with self.assertRaises(lp.Whole):
            lp.kept(self.dir, self.rec, {"a": 1})


PAGE = """<!doctype html><html><head><meta charset=utf-8><style>body{margin:0}.beat{position:absolute;inset:0;visibility:hidden}canvas{position:absolute;top:0;left:0}%(css)s</style></head><body>
<div id=root data-composition-id=t data-width=1080 data-height=1920 data-duration=3><canvas id=art width=1080 height=900></canvas>
<div class=beat id=b1>%(one)s</div><div class=beat id=b2>%(two)s<img src="assets/img/a.svg"></div></div><script>
const c=document.getElementById('art').getContext('2d');let T=0;
const tl={pause(){},totalTime(t){T=t;const F=Math.round(t*30);b1.style.visibility=F<40?'visible':'hidden';b2.style.visibility=F<40?'hidden':'visible';
 %(clear)s;c.fillStyle=F>=70?'%(late)s':'#222222';c.fillRect(F*4,100,80,80);%(extra)s}};
window.__timelines['t']=tl;tl.totalTime(0);
</script></body></html>"""


class Reader(Folder):
    """look_frames.mjs in the real browser."""

    def read(self, svg="<svg xmlns='http://www.w3.org/2000/svg' width='9' height='9'/>", **more):
        page = {"css": "", "one": "One", "two": "Two", "late": "#333333", "extra": "", "clear": "c.fillStyle='#ffffff';c.fillRect(0,0,1080,900)", **more}
        p = Path(tempfile.mkdtemp(dir=self.dir))
        (p / "assets/img").mkdir(parents=True)
        (p / "assets/img/a.svg").write_text(svg)
        (p / "index.html").write_text(PAGE % page, encoding="utf8")
        (p / "in.json").write_text(json.dumps({"assets/img/a.svg": lp.sha(p / "assets/img/a.svg")}))
        subprocess.run(["node", str(ROOT / "tools/look_frames.mjs"), str(p), "90", str(p / "in.json"), str(p / "out.json")], check=True, timeout=900)
        return json.loads((p / "out.json").read_text())

    def differ(self, a, b):
        return [i for i, (x, y) in enumerate(zip(a["frames"], b["frames"])) if x != y]

    def test_reads_what_changed_and_when(self):
        from concurrent.futures import ThreadPoolExecutor
        jobs = {"plain": {}, "same": {}, "words": {"two": "Three"}, "hidden": {"one": "First"}, "canvas": {"late": "#444444"}, "picture": {"svg": "<svg xmlns='http://www.w3.org/2000/svg' width='8' height='9'/>"},
                "css": {"css": "b{color:red}"}, "webgl": {"extra": "document.createElement('canvas').getContext('webgl')"}, "pixels": {"extra": "c.getImageData(0,0,1,1)"}, "trail": {"clear": ""}, "moving": {"css": "b{transition:color 1s}"}}
        with ThreadPoolExecutor(3) as pool:
            got = dict(zip(jobs, pool.map(lambda kw: self.read(**kw), jobs.values())))
        plain = got["plain"]
        self.assertEqual((len(plain["frames"]), plain["unsure"], plain["carried"]), (90, [], []))
        self.assertEqual(self.differ(plain, got["same"]), [])
        self.assertEqual(self.differ(plain, got["words"]), list(range(40, 90)))     # only while that element shows
        self.assertEqual(self.differ(plain, got["hidden"]), list(range(0, 40)))
        self.assertEqual(self.differ(plain, got["canvas"]), list(range(70, 90)))    # only while that colour is used
        self.assertEqual(self.differ(plain, got["picture"]), list(range(40, 90)))   # the page is the same, the file is not
        self.assertNotEqual(plain["css"], got["css"]["css"])
        for name in ("webgl", "pixels", "trail", "moving"):
            self.assertTrue(got[name]["unsure"], name)


    KEYS = "@keyframes pop{from{opacity:0}to{opacity:1}}"
    LAID = "style='position:absolute;top:300px"
    # What a hand-made scene can do that hides words from a reader who skips what does not show. %s is the word. Each has to be seen on the
    # frames named, or reported as unsure.
    TRAPS = {
        "keyframes in a class": ({"css": KEYS + ".k{position:absolute;opacity:0;animation:pop .3s 60s both paused}", "two": "<div class=k>%s</div>"}, None),
        "keyframes in a style": ({"css": KEYS, "two": "<div " + LAID + ";opacity:0;animation:pop .3s 2s both'>%s</div>"}, None),
        "keyframes inside a media rule": ({"css": "@media all{" + KEYS + ".k{position:absolute;opacity:0;animation:pop .3s both}}", "two": "<div class=k>%s</div>"}, None),
        "a drawing that moves by itself": ({"two": "<svg " + LAID + "' opacity=0><set attributeName=opacity to=1 begin=1s /><text y=50>%s</text></svg>"}, None),
        "a transition in a style": ({"two": "<div id=tt " + LAID + ";opacity:0;transition:opacity .4s'>%s</div>", "extra": "tt.style.opacity=F>=60?1:0"}, None),
        "a variable on the parent": ({"css": ".v{position:absolute;opacity:var(--o,0)}", "two": "<div class=v>%s</div>", "extra": "b2.style.setProperty('--o',F>=60?1:0)"}, range(60, 90)),
        "a data attribute on the parent": ({"css": ".d{display:none}[data-on='1'] .d{display:block}", "two": "<div class=d>%s</div>", "extra": "b2.dataset.on=F>=60?1:0"}, range(60, 90)),
        "a data attribute two levels up": ({"css": ".d{position:absolute;opacity:0}[data-on='1'] .d{opacity:1}", "two": "<div><div class=d>%s</div></div>", "extra": "root.dataset.on=F>=60?1:0"}, range(60, 90)),
        "a field": ({"two": "<input id=ff>", "extra": "ff.value='%s'"}, range(40, 90)),
        "a text box": ({"two": "<textarea id=ff></textarea>", "extra": "ff.value=F>=60?'%s':''"}, range(60, 90)),
        "a rule that changes": ({"css": ".r{position:absolute;opacity:0}", "two": "<div class=r>%s</div>", "extra": "[...document.styleSheets[0].cssRules].find(r=>r.selectorText==='.r').style.opacity=F>=60&&F<80?1:0"}, None),
        "a drawing pointed at": ({"two": "<svg style='display:none'><symbol id=sy><text y=50>%s</text></symbol></svg><svg><use href='#sy'/></svg>"}, range(40, 90)),
        "shown by its own attribute": ({"css": ".p{position:absolute;visibility:hidden}", "two": "<svg class=p><text y=50 visibility=visible>%s</text></svg>"}, range(0, 90)),
        "a change after the frame": ({"two": "<div id=la " + LAID + ";opacity:0'>%s</div>", "extra": "if(F>=60)queueMicrotask(()=>{la.style.opacity=1})"}, None),
    }

    def test_a_change_it_could_miss_is_seen_or_reported(self):
        from concurrent.futures import ThreadPoolExecutor
        fill = lambda page, word: {k: v.replace("%s", word) for k, v in page.items()}
        jobs = {(name, word): fill(page, word) for name, (page, _) in self.TRAPS.items() for word in ("Reel", "Posted")}
        with ThreadPoolExecutor(8) as pool:
            got = dict(zip(jobs, pool.map(lambda kw: self.read(**kw), jobs.values())))
        for name, (_, frames) in self.TRAPS.items():
            a, b = got[name, "Reel"], got[name, "Posted"]
            with self.subTest(name):
                self.assertEqual((bool(a["unsure"]), bool(b["unsure"])), (frames is None,) * 2, a["unsure"])
                if frames is not None:
                    self.assertEqual(self.differ(a, b), list(frames))


class Patch(Folder):
    def node(self, code):
        file = self.dir / "t.mjs"
        file.write_text(f"import * as p from {json.dumps((ROOT / 'tools/look_partial.mjs').as_uri())};import fs from 'node:fs';\n" + code, encoding="utf8")
        return subprocess.run(["node", str(file)], capture_output=True, text=True, cwd=self.dir, timeout=120)

    def test_the_patch_fits_the_pinned_renderer_and_still_parses(self):
        root = json.dumps(str(ROOT / "node_modules/hyperframes"))
        r = self.node(f"let i=0;for(const s of p.qualified({root}).values())fs.writeFileSync('p'+(i++)+'.mjs',s);console.log(i)")
        self.assertEqual(r.stdout.strip(), "2", r.stderr)
        for i in range(2):
            self.assertEqual(subprocess.run(["node", "--check", str(self.dir / f"p{i}.mjs")], capture_output=True).returncode, 0)

    def test_another_renderer_is_not_touched(self):
        fake = self.dir / "hf"
        (fake / "dist").mkdir(parents=True)
        for version in ("0.9.14", "0.9.13"):
            (fake / "package.json").write_text(json.dumps({"version": version}))
            for name in ("chunk-AB6DKVKC.js", "chunk-N43XGFAZ.js"):
                (fake / "dist" / name).write_text("changed")
            self.assertEqual(self.node(f"console.log(p.qualified({json.dumps(str(fake))}))").stdout.strip(), "null")

    def test_the_plan(self):
        (self.dir / "plan.json").write_text('{"frames":[4,20,21,22,60],"keys":[21]}')
        (self.dir / "whole.json").write_text('{"frames":null}')
        (self.dir / "bad.json").write_text('{"frames":[4,4]}')
        r = self.node("""const g=p.planner('plan.json',process.pid);const a=await g();const o={};o.before=[g.keys(),g.count()];o.n=a.begin(90,{});o.keys=g.keys();o.count=g.count();o.near=a.near(30,f=>f===22);
let twice='no';try{a.begin(90,{})}catch{twice='refused'}o.twice=twice;o.whole=await p.planner('whole.json',process.pid)();try{await p.planner('bad.json',process.pid)()}catch{o.bad='refused'}console.log(JSON.stringify(o))""")
        self.assertEqual(json.loads(r.stdout), {"before": [None, None], "n": 5, "keys": "expr:eq(n,0)+eq(n,1)+eq(n,2)+eq(n,4)", "count": 5, "near": 21, "twice": "refused", "whole": None, "bad": "refused"}, r.stderr)


class OnlySound(Folder):
    """picture() when nothing the browser draws changed."""

    def setUp(self):
        super().setUp()
        self.out = self.dir / "v2/sky"
        (self.out / "assets").mkdir(parents=True)
        (self.out / "renders").mkdir()
        for name in ("index.html", "hyperframes.json", "package.json"):
            (self.out / name).write_text("{}")
        self.tone("voice.m4a", 300)
        self.tone("cues.wav", 500)
        (self.dir / "words.json").write_text("[]")
        self.spec = types.SimpleNamespace(OUT=self.out, NAME="t", END=3.0, BEATS=[0, 1.0], WORDS=self.dir / "words.json")
        self.whole = self.out / "renders/t_whole.mp4"
        film(self.whole, range(90))
        self.drawn = []
        env = patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        for name in (lp.ENV, look_player.DIRECT_ENV, look_player.PROMOTE_ENV):
            os.environ[name] = "1"                 # their default is off outside Windows
        self.kept = lp.video_id(self.whole)
        self.first = self.finish(self.whole, self.out / "renders/t.mp4")
        look_player.write_bind(self.out, self.whole, self.out / "renders/t.mp4", 90, look_player.render_inputs(self.out), video=self.kept)

    def tone(self, name, hz):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=frequency={hz}:duration=3:sample_rate=48000", str(self.out / "assets" / name)], check=True)

    def finish(self, raw, final):
        import finish
        finish.loudnorm(str(raw), str(final))

    def draw(self, out, whole, rows, total, *a, **k):
        self.drawn.append(1)
        return None

    def hf(self, cmd, cwd):
        film(self.whole, range(90), source="testsrc")
        return 0

    def picture(self):
        import contextlib
        with patch.object(lp, "draw", self.draw):
            return look_player.picture(self.spec, self.out, self.hf, self.finish, turn=contextlib.nullcontext)

    def test_new_cues_keep_every_video_packet_and_the_final_is_made_from_them(self):
        before = sound(self.out / "renders/t.mp4")
        self.tone("cues.wav", 900)
        pic = self.picture()
        self.assertEqual(self.drawn, [])
        self.assertEqual(lp.video_id(pic), self.kept)
        self.assertNotEqual(sound(pic), before)
        rec = store.read_json(self.out / "renders" / look_player.BIND)
        self.assertEqual((rec["picture_sha256"], rec["inputs"]), (lp.sha(pic), look_player.render_inputs(self.out)))
        with patch.object(look_player, "marker", return_value=None):
            final = look_player.promote(self.spec, self.out, self.finish, lp.sha(self.out / "index.html"), lp.sha(pic))
        self.assertEqual(lp.sha(final), lp.sha(pic))
        self.tone("cues.wav", 700)            # a second round mixes from his voice again, never on top of the mix before
        self.assertEqual(lp.video_id(self.picture()), self.kept)
        self.assertEqual(self.drawn, [])

    def test_anything_else_draws(self):
        for name, change in (("voice", lambda: self.tone("voice.m4a", 310)), ("page", lambda: (self.out / "index.html").write_text("{ }")), ("new file", lambda: (self.out / "assets/x.png").write_bytes(b"x"))):
            with self.subTest(name):
                self.setUp()
                change()
                self.picture()
                self.assertEqual(self.drawn, [1])

    def test_a_damaged_kept_render_draws(self):
        self.whole.write_bytes(self.whole.read_bytes()[:-1] + b"x")
        self.tone("cues.wav", 900)
        self.picture()
        self.assertEqual(self.drawn, [1])

    def test_the_switch_draws_the_whole_short_the_ordinary_way(self):
        os.environ[lp.ENV] = "0"
        self.tone("cues.wav", 900)
        pic = self.picture()
        self.assertEqual(self.drawn, [])
        self.assertNotEqual(lp.video_id(pic), self.kept)
        self.assertFalse((self.out / "renders" / lp.LIST).exists())


if __name__ == "__main__":
    unittest.main()
