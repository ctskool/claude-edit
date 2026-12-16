"""Exercise the public authoring surface without touching a working project."""

import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
from creative import author, joins, watch
from creative.author import Layer, Registration, compile_layers, overlay, word

WORDS = [
    {"i": i * 10, "text": w, "start": t, "end": t + 0.1}
    for i, (w, t) in enumerate(
        [("a", 0), ("silver", 0.35), ("key", 0.42), ("a", 1), ("new", 1.1), ("key", 1.3)]
    )
]


def compile_one(*layers, **kw):
    spec = {"id": "test", "start": 0, "end": 2, "layers": layers, "beat": "b1"}
    return compile_layers([{**spec, **kw}], WORDS)[0]


def test_plain_components_compose_without_style_and_keep_custom_work():
    layer = Layer("bob", [0, 0, 32, 32], label="<&").move(
        word("silver key"), 5, {"y": 0}, {"y": 52}, "expo.in"
    )
    child = Layer("seam", parent="bob", html="<svg></svg>")
    result = compile_one(layer, child, raw="drawSomething();")
    assert result == compile_one(layer, child, raw="drawSomething();")
    assert "&lt;&amp;" in result["html"] and '<div id="test-seam"' in result["html"]
    assert '"ease":"expo.in"' in result["js"] and "drawSomething();" in result["js"]
    assert result["window"] == ["#test", 0, 2] and result["cues"] == [["silver key", 0.35]]
    assert not result["binds"] and not list(watch.records(result["js"].encode()))


def test_custom_properties_are_seekable_and_consistent():
    ripple = Layer("ink").track(8, 4, lambda t: {"rotation": 37 * t * t, "scale": 1 + t})
    result = compile_one(ripple)["js"]
    assert result.count("tl.fromTo") == 4
    assert '"rotation":37,"scale":2' in result and '"rotation":9.25,"scale":1.5' in result
    assert result == compile_one(ripple)["js"]
    with pytest.raises(ValueError, match="inconsistent"):
        compile_one(Layer("ink").track(5, 2, lambda t: {"x": 0} if t < 0.5 else {"y": 0}))
    with pytest.raises(ValueError, match="positive duration"):
        Layer("ink").follow(0, 0, lambda t: [t, t])


def test_shifted_chapter_retains_local_page_and_clamps_last_frame():
    def page(offset):
        layer = Layer("leaf").set(word("on"), opacity=1).watch(word("on"), 4)
        words = [["on", offset + 0.2, offset + 0.3, 77]]
        spec = {"id": "tree", "engine": "long", "start": offset, "end": offset + 1.01, "layers": [layer]}
        return compile_layers([spec], words)[0]

    a, b = page(0), page(0.5 + 124)
    assert a["js"] == b["js"] and a["html"] == b["html"]
    assert next(watch.records(a["js"].encode()))["start"] == 6
    with pytest.raises(ValueError, match="outside"):
        compile_one(Layer("tooLate").set(30, x=42), engine="long", end=1.01, total=30)


def test_offsets_not_source_ids_and_actual_word_clock():
    q = word("key", index=2)
    r = compile_one(Layer("item").set(q, x=17).watch(q, 3))
    assert "A(0.4333333)" in r["js"]
    assert next(watch.records(r["js"].encode()))["start"] == 13
    assert list(watch.records(r["js"].encode(), ["other"])) == []
    assert "A(1.3)" in compile_one(Layer("item").set(word("key", index=5), x=2))["js"]
    with pytest.raises(ValueError, match="matched 0"):
        compile_one(Layer("item").set(word("key", index=20), x=2))


def test_kit_uses_four_ms_switch_and_looks_use_native_clocks():
    words = [{"text": "first", "start": 0.102, "end": 0.31}]
    s = {"id": "a", "start": 0, "end": 1, "layers": [Layer("b").watch(word("first"), 3)]}
    assert next(watch.records(compile_layers([s], words)[0]["js"].encode()))["start"] == 3
    for engine in ("sky", "blueprint"):
        html, js = overlay(engine, "a", words, 0, 1, *s["layers"])
        assert next(watch.records(js.encode()))["start"] == 4
        assert "scene." not in html and "opacity:0" in html and "A(" not in js
        assert 'tl.set("#a",{opacity:0},1)' in js


def test_event_copy_window_and_lead_are_one_declaration(tmp_path):
    owners = SimpleNamespace(WINDOWS=[], EVENT_BINDS={}, COPY_BINDS=[])
    beat = {
        "id": "b1",
        "start": 0,
        "end": 2,
        "layout": "split",
        "anchor": {"event_id": "mark", "t": 0.1},
        "actions": [],
        "sub_anchors": [],
    }

    def draw(b):
        b.scene("b1", Layer("seed", label="x").bind("mark", "appear", 31, lead=1).copy(2))

    body, code = author.assemble(
        draw, {"beats": [beat]}, WORDS, owners, lambda n, x: x, "// @BLOCKS", tmp_path
    )
    assert 'id="sc-b1"' in body and 'own("scene.sc-b1");' in code
    assert owners.WINDOWS == [["#sc-b1", 0, 2]]
    assert owners.EVENT_BINDS["mark"] == ["scene.sc-b1", "#sc-b1-seed", "appear", None, 30, 1]
    assert owners.COPY_BINDS == [["b1", "x", "scene.sc-b1", "#sc-b1-seed", 0.0666667]]
    with pytest.raises(ValueError, match="duplicate owner"):
        author.assemble(draw, {"beats": [beat]}, WORDS, owners, lambda n, x: x, "// @BLOCKS", tmp_path)


def test_frame_sampled_curve_and_custom_path():
    a = Layer("orb").follow(12, 10, [(0, 0), (15, 3), (60, 4), (70, 2)])
    b = Layer("reflected").follow(20, 8, lambda t: [t * 10, 7])
    js = compile_one(a, b)["js"]
    assert js.count("tl.fromTo") == 18 and '"x":70,"y":2' in js
    assert '"x":10,"y":7' in js


@pytest.mark.parametrize(
    "layer,problem",
    [
        (Layer("s").watch(word("key"), 1), "matched 2"),
        (Layer("s").watch(word("a", frame=0), 2), "one anchor"),
        (Layer("s").watch(0, 2, avoid=["s"]), "avoid self"),
        (Layer("s").watch(word("missing"), 1), "matched 0"),
        (Layer("s").set(60, x=0), "outside"),
        (Layer("s").watch(59, 2), "only 1"),
        (Layer("s").watch(1, 0), "needs"),
        (Layer("s").watch(0, 1, change=True), "preceding"),
        (Layer("s").watch(4, 6, avoid=["missing"]), "missing layer"),
        (Layer("s", parent="s"), "circular"),
        (Layer("s").move(3, 8, {"x": 0}, {"x": 1}, "none"), "outside"),
        (Layer("s").move(5, 2, {"x": 0}, {"x": 2}, "none").set(4, x=4), "competing"),
        (Layer("s").set(0, repeat=-1), "raw timeline"),
        (Layer("s").bind("wrong", "present", 30), "unknown"),
        (Layer("s").follow(3, 2, [[1, 2]]), "control points"),
        (Layer("s", [-1, 2, -2, 4]), "invalid box"),
        (Layer("not safe"), "invalid"),
    ],
)
def test_diagnostics(layer, problem):
    with pytest.raises(ValueError, match=problem):
        compile_one(layer)


def test_long_chapter_reports_remapped_words_and_checks_exit():
    uri = (TOOLS / "creative/motion.mjs").as_uri()
    script = (
        """
    import {chapter,layer,registration} from """
        + json.dumps(uri)
        + """;
    const k = {CFG:{fps:30},END0:8,RETIME:[[2,1]],mapT:t=>t>2?t+1:t,
      W:[['thing',3.5,3.6,91],['thing',4.5,4.6,99]],
      cue:(phrase,start)=>{if(start<3.49)throw Error('wrong occurrence');return 3.5;},
      scene:(id,a,b,opts)=>{if(a!==2.5||b!==4||!opts.tl().includes('1);'))throw Error('wrong clock')}};
    const l=layer('x',{label:'x'}).set({word:'thing',source:99},{opacity:1});
    const r=chapter(k,'p',2.5,4,[l],{exit:false});
    let error;
    try {chapter(k,'p',2.5,4,[layer('z').watch(34,7)]);}catch(e){error=e.message;}
    console.log(JSON.stringify([r.cues,error,registration([120,60],[10,5,20,20],"cover").image]));
    """
    )
    result = json.loads(subprocess.check_output(["node", "--input-type=module", "-e", script]))
    assert result[0] == [["thing", 4.5]] and "before exit" in result[1]
    assert result[2] == Registration([120, 60], [10, 5, 20, 20], "cover").image == [0, 5, 40, 20]
    assert Registration([120, 60], [10, 5, 20, 20], "contain").point([60, 30]) == [20, 15]


def test_join_follows_first_retained_camera_frame(tmp_path):
    (tmp_path / "raw").mkdir()
    for path, value in [
        ("face_map.json", {"map": [0, 1, 1, 2, 3, 5], "src_frames": 6, "ticks": 6, "fps": 30, "src_fps": 30}),
        ("raw/cuts.json", [{"t": 0.067, "big": True}]),
        ("raw/edl.json", {"fps": 30, "keeps": [[0, 2], [9, 13]]}),
    ]:
        (tmp_path / path).write_text(json.dumps(value))
    plan = {"beats": [{"id": "one", "start": 0, "end": 2 / 30}, {"id": "two", "start": 2 / 30, "end": 0.2}]}
    assert joins.inspect(tmp_path, [2])[0]["offset"] == -1
    with pytest.raises(ValueError, match="frame 3"):
        joins.check(tmp_path, plan, {"two"}, {})
    joins.check(tmp_path, plan, {"two"}, {3: "one-frame anticipation, inspect the join"})


def test_overlap_of_different_labels_without_declared_avoid(tmp_path):
    gsap = TOOLS.parent / "node_modules/gsap/dist/gsap.min.js"
    if not gsap.exists():
        pytest.skip("install pinned JS dependencies")
    r = compile_one(
        Layer("one", [20, 10, 200, 60], label="outgoing"),
        Layer("two", [20, 10, 200, 60], label="incoming").watch(2, 3),
    )
    path = tmp_path / "index.html"
    path.write_text(
        f"""<script src="{gsap.as_uri()}"></script>
    <div data-composition-id="main">{r["html"]}</div><script>
    const tl=gsap.timeline({{paused:true}});{r["js"]}
    window.__timelines={{main:tl}};</script>""",
        encoding="utf8",
    )
    issues = watch.measure(tmp_path, [path])["issues"]
    assert any(i["reason"] == "text overlaps #test-one" for i in issues)


def test_browser_measures_mid_hold_loss_and_overlap(tmp_path):
    gsap = TOOLS.parent / "node_modules/gsap/dist/gsap.min.js"
    if not gsap.exists():
        pytest.skip("install pinned JS dependencies")
    r = compile_one(
        Layer("one", [0, 0, 40, 40], style="background:blue")
        .watch(1, 14, avoid=["two"], why="deliberate contact")
        .set(6, opacity=0)
        .set(7, opacity=1),
        Layer("two", [38, 0, 20, 20], label="wide text", style="white-space:nowrap").watch(
            3, 2, why="deliberate"
        ),
    )
    path = tmp_path / "index.html"
    path.write_text(
        f"""<style>body{{margin:0}}</style><script src="{gsap.as_uri()}"></script>
    <div data-composition-id="main">{r["html"]}</div><script>const tl=gsap.timeline({{paused:true}});
    const A=t=>t-.004;{r["js"]}
    window.__timelines={{main:tl}};</script>""",
        encoding="utf8",
    )
    result = watch.measure(tmp_path, [path])
    assert result["readings"] == 16
    issues = {v["reason"]: v for v in result["issues"]}
    assert not issues["not visible"]["why"] and issues["overlaps #test-two"]["why"]
    assert issues["not visible"]["first"] == issues["not visible"]["last"] == 6
    assert "overlaps #test-two" in issues and issues["content overflows layer"]["why"] == "deliberate"
