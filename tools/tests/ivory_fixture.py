"""A disposable project built by the actual Ivory kit.

Source and test media are generated under the caller's temp directory. Preserve
the production builders and the historical regression cases (overlapping
captions, repeated windows, shared HUD nodes, and deliberately off-grid cuts).
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from .beat_fixture import KIT, ROOT, editorial

# Inclusive beat ranges. Grid leaves the screen during b08 and returns during b09.
GROUPS = [
    ("ho", 1, 2), ("rp", 3, 3), ("a", 5, 6), ("grid", 7, 7), ("grid", 9, 12),
    ("vit", 13, 13), ("b", 15, 15), ("dr", 16, 16), ("sk", 17, 17),
    ("c", 18, 18), ("vo", 19, 19), ("d", 21, 22), ("e", 23, 23),
    ("f", 25, 26), ("g", 28, 29), ("h", 30, 31), ("i", 33, 34),
    ("j", 35, 35), ("k", 37, 38), ("l", 39, 39), ("m", 41, 42),
    ("n", 43, 44), ("o", 45, 46), ("p", 48, 49), ("q", 50, 51),
    ("r", 52, 52), ("s", 53, 53), ("t", 54, 54), ("u", 56, 56),
]
HUD = [["strip", 6.8], ["seat0", 7.35], ["seat1", 32.22], ["seat2", 35.25], ["seat3", 40.12],
       ["seat4", 49.42], ["rings-all", 49.42], ["ring1", 64.65], ["ring0", 86.59], ["ring2", 89.25], ["ring3", 95.88]]
STILL = "stills/jarvis-toggle.png"

# Real position and ownership faults get planted into these specific declarations.
EXTRA_DOM = {
    "ho": '<div id="ho-vit">Start</div>',
    "grid": '<img id="grid-photo" src="assets/stills/jarvis-toggle.png" style="width:120px" alt="">'
            '<div id="gr-word" style="opacity:0"><div id="gr-w1">personal life</div></div>',
    "dr": '<div id="dr-tile">Tile</div>',
    "sk": '<div id="sk-h1">Skills</div>',
}
EXTRA_JS = {
    "ho": 'show("#ho-vit", 2.32);\n        tl.fromTo("#ho-vit", { x: 2 }, { x: 0, duration: 0.2 }, 2.32);',
    "grid": 'tl.fromTo("#gr-word", { y: -22, opacity: 0 }, { y: 0, opacity: 1, duration: 0.35, ease: "back.out(1.6)", immediateRender: false }, 19.12);',
    "dr": 'pop("#dr-tile", 28.69);',
    "sk": 'hide("#sk-h1", 30.617);',
    "vit": '// ---- b13 vitals',
    "vo": 'tl.set("#cab3", { attr: { "stroke-dashoffset": 110 } }, A(37.133));',
}


def captions(beats, duration):
    # Keep the caption assigned to b02 starting one frame early, and #66 on "personal".
    starts = [0, 1.1, 65/30, 74/30]
    starts += [round(74/30 + (19.12 - 74/30) * i / 19, 5) for i in range(1, 19)]
    starts += [round(19.12 + (duration - 19.12) * i / 134, 5) for i in range(134)]
    words, chunks = [], []
    for n, (start, end) in enumerate(zip(starts, starts[1:] + [duration])):
        t = 2.2 if n == 2 else start
        beat = next(b["id"] for b in beats if b["start"] <= t < b["end"])
        line = "personal life changes" if n == 22 else f"Test line {n}"
        first = len(words)
        for i, token in enumerate(line.split()):
            words.append({"text": token, "start": t + (end - t)*i/3, "end": t + (end - t)*(i + 1)/3})
        chunks.append({"beat": beat, "on": start, "off": end, "text": line, "position": "seam",
                       "words": list(range(first, len(words)))})
    return words, chunks


def declarations(beats):
    windows, binds, copies = [], {}, []
    for scene, a, b in GROUPS:
        windows.append(["#sc-" + scene, beats[a-1]["start"], beats[b-1]["end"]])
        for beat in beats[a-1:b]:
            t = round(beat["start"] + .1, 4)
            event = beat["anchor"] = {"event_id": beat["id"] + ".e1", "t": t}
            owner = "scene.sc-" + scene
            if beat["id"] == "b11":
                event.update(t=19.12, word_i=66)
                binds[event["event_id"]] = (owner, "#gr-word", "appear", "personal life", 30)
                copies.append(("b11", "personal life", owner, "#gr-w1", 19.7))
            else:
                label, target = "Card " + scene, "#title-" + scene
                binds[event["event_id"]] = (owner, target, "present", label, 6)
                if len(copies) < 24:
                    copies.append((beat["id"], label, owner, target, t))
    for beat in beats:
        beat.setdefault("anchor", {"event_id": beat["id"] + ".e1", "t": beat["start"]})
        beat.update(sub_anchors=[], actions=[], proof_span=None)
    beats[6]["assets"] = ["assets/" + STILL]
    return windows, binds, copies


def sources(project, beats):
    local = project / "tools_local"

    def fill(filename, replacements):
        path = local / filename
        source = path.read_text(encoding="utf8")
        for old, new in replacements.items():
            if source.count(old) != 1:
                raise ValueError(f"{filename}: missing or ambiguous kit marker {old!r}")
            source = source.replace(old, new, 1)
        path.write_text(source, encoding="utf8", newline="\n")

    windows, binds, copies = declarations(beats)
    hud_targets = {"strip": "#strip", "rings-all": "#dot-on"}
    hud_targets.update({f"seat{i}": f"#plugs .plug:nth-child({i+1})" for i in range(5)})
    hud_targets.update({f"ring{i}": f"#rings .ring:nth-child({i+1})" for i in range(4)})
    fill("owners.py", {
        "WINDOWS = []": f"WINDOWS = {windows!r}",
        "HUD = []": f"HUD = {HUD!r}",
        "HUD_PLUGS = []": 'HUD_PLUGS = [["i-grid", "ic"]] * 5',
        "HUD_BINDS = {}": f"HUD_BINDS = {hud_targets!r}",
        "EXTRA_ROOTS = {}": 'EXTRA_ROOTS = {"scene.sc-vo": ["#cab3"]}',
        "EVENT_BINDS = {}": f"EVENT_BINDS = {binds!r}",
        "COPY_BINDS = []": "COPY_BINDS = [\n    " + ",\n    ".join("(" + json.dumps(c)[1:-1] + ")" for c in copies) + "\n]",
    })
    dom = [f'nat("{STILL}")', """S.append('<svg width="10" height="10"><path id="cab3" d="M0 0 L1 1"/></svg>')"""]
    blocks = []
    for scene in dict.fromkeys(name for name, _, _ in GROUPS):
        markup = f'<div id="sc-{scene}" class="scene"><div id="title-{scene}">Card {scene}</div>{EXTRA_DOM.get(scene, "")}</div>'
        if scene == "rp":  # library.py must include the local binding when extracting this scene
            dom.append("W, K = 800, 600")
            markup = markup.replace('id="title-rp"', 'id="title-rp" style="width:{W}px;height:{K}px"')
        dom.append(f'S.append(own("sc-{scene}", f{markup!r}))')
        blocks.append(f'own("scene.sc-{scene}");')
        blocks.append(f'tl.set("#title-{scene}", {{ x: 5 }}, 0);')
        if scene in EXTRA_JS:
            blocks.append(EXTRA_JS[scene])
    fill("scenes.py", {"# @SCENES": "\n    ".join(dom)})
    fill("timeline.js", {"// @BLOCKS": "\n        ".join(blocks)})
    return copies


def build(project):
    # The production builder uses relative imports from work/<id>. Allow arbitrary temp roots.
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(str(ROOT / name) for name in
                                                      ("tools/beat_render", "tools/beat_check", "tools")))
    return subprocess.run([sys.executable, "-B", str(project / "tools_local/build.py")], cwd=project,
                          check=True, capture_output=True, env=env, timeout=30)


def source_project(root, *, media=False, legacy=False):
    plan, timeline = editorial()
    beats, duration = plan["beats"], timeline["duration"]
    project = root / "v2/editorial"
    local = project / "tools_local"
    shutil.copytree(KIT / "tools_local", local, ignore=shutil.ignore_patterns("__pycache__"))
    if legacy:
        # Recreate the pre-source_frame_time builder that final.edit_sources() must still support.
        path = local / "build.py"
        builder = path.read_text(encoding="utf8")
        builder = builder.replace('runs = layout_runs(plan["beats"])', 'runs = plan["computed_stats"]["layout_runs"]')
        builder = builder.replace('from common import frame_of, source_frame_time', 'from common import frame_of')
        for key in ("start", "end"):
            builder = builder.replace(f'source_frame_time(b["{key}"])', f'b["{key}"]')
        path.write_text(builder, encoding="utf8", newline="\n")
    assets = project / "assets"
    shutil.copytree(KIT / "assets", assets)
    vendor = assets / "vendor/gsap.min.js"
    vendor.write_text(vendor.read_text(encoding="utf8"), encoding="utf8", newline="\n")  # stable under autocrlf
    (assets / "stills").mkdir(exist_ok=True)
    shutil.copyfile(KIT / "looks/collage/assets/vox/torn-strip.png", assets / STILL)
    if media:
        # A gentle moving gradient makes a misplaced reference or clipped viewport measurable.
        video = "color=gray:size=90x80:rate=30,geq=lum='102+38*sin(X/8+N/70)+25*cos(Y/6)':cb=128:cr=128"
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", video,
                        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000",
                        "-frames:v", str(timeline["total_frames"]), "-map", "0:v",
                        "-c:v", "libx264", "-preset", "ultrafast", "-g", "30", "-threads", "2", str(assets / "face_half.mp4"),
                        "-t", str(duration), "-map", "1:a", "-c:a", "aac", str(assets / "voice.m4a")],
                       check=True, timeout=60)
    else:
        # Non-browser tests read file hashes only. Use stable, version-independent bytes.
        (assets / "face_half.mp4").write_bytes(b"half")
        (assets / "voice.m4a").write_bytes(b"voice")
    shutil.copy(assets / "face_half.mp4", assets / "face_full.mp4")
    copies = sources(project, beats)
    words, chunks = captions(beats, duration)
    runs = []
    for beat in beats:
        if runs and runs[-1][2] == beat["layout"]:
            runs[-1][1] = beat["end"]
        else:
            runs.append([beat["start"], beat["end"], beat["layout"]])
    plan.update(duration=duration, cta_start=102.5, captions={"chunks": chunks}, computed_stats={"layout_runs": runs},
                allow_full_face=True, allow_full_face_source="synthetic regression test only",
                composition_files=["tools_local/" + p for p in ("build.py", "scenes.py", "timeline.js", "style.css", "owners.py")])
    by_beat = {c[0]: c[1] for c in copies}
    for filename, data in {
            "metadata.json": {"duration": duration},
            "words.json": words,
            "beats.json": {"beats": [{"id": b["id"], "say": b["say"], "copy": by_beat.get(b["id"])} for b in beats]},
            "v2/editorial/plan.json": plan,
            "fixture.json": {"waivers": []},
    }.items():
        (root / filename).write_text(json.dumps(data, indent=1) + "\n", encoding="utf8", newline="\n")
    try:
        build(project)
    except subprocess.CalledProcessError as e:
        raise AssertionError(e.stderr.decode(errors="replace")) from e
    return project
