"""onFrame: a switch inside a scene lands on the same recorded frame, wherever the scene starts between two frames."""
from pathlib import Path
import json
import re
import subprocess

KIT = Path(__file__).resolve().parents[2] / "templates/charcoal/build_kit/tools/kit.mjs"
# The last ones are written finer than a millisecond beside a whole frame (real scenes: 290 / 30, 994.20033). build.mjs gives a scene the
# first whole frame after its start as it was written: counted from the rounded start, a switch came a frame early or late.
STARTS = "const STARTS = [...Array.from({ length: 36 }, (_, k) => 100 + k / 397), 290 / 30, 994.2003333333333, 3.30034, 2000 / 30];"


def test_switch_is_drawn_first_on_the_frame_asked_for():
    line = re.search(r"^export const onFrame = .*$", KIT.read_text("utf8"), re.M)[0].replace("export ", "")
    script = f"""const mapT = (t) => t, r3 = (n) => Math.round(n * 1000) / 1000;
{line}
{STARTS}
const out = [];
for (const a of STARTS) {{ const T = (t) => r3(t - a), first = Math.ceil(a * 30 - 1e-4);
  for (const f of [first, first + 1, first + 2, first + 17, first + 250]) {{ const t = onFrame(T, a, f / 30); let n = 0; while (n / 30 + 1e-9 < t) n++; out.push([f, first + n]); }} }}
console.log(JSON.stringify(out));"""
    rows = json.loads(subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout)
    assert len(rows) == 200
    assert [r for r in rows if r[0] != r[1]] == []


def test_swap_shows_and_hides_on_the_frames_asked_for():
    text = KIT.read_text("utf8")
    on_frame = re.search(r"^export const onFrame = .*$", text, re.M)[0]
    swap = re.search(r"^export const swap = .*?^};$", text, re.M | re.S)[0]
    assert "T.start = start;" in text                                   # scene() gives it the start to count from
    script = f"""const mapT = (t) => t, r3 = (n) => Math.round(n * 1000) / 1000;
{(on_frame + chr(10) + swap).replace("export ", "")}
{STARTS}
const out = [], refused = [];
for (const a of STARTS) {{ const T = (t) => r3(t - a); T.start = a; const first = Math.ceil(a * 30 - 1e-4);
  for (const [on, off] of [[first + 1, first + 2], [first + 17, first + 250], [first + 3, undefined], [first - 30, first + 5]]) {{
    const cuts = [...swap(T, "#x", on / 30, off && off / 30).matchAll(/opacity: ([01]) }}, {{ opacity: ([01]), duration: 0\\.001.*?, ([\\d.]+)\\);/g)].map((m) => [+m[1], +m[2], +m[3]]);
    const seen = (n) => {{ let v = cuts[0][0]; for (const [, to, t] of cuts) if (n / 30 >= t + 0.001 || (t === 0 && to)) v = to; return v; }};
    const lit = []; for (let n = 0; n < 300; n++) if (seen(n)) lit.push(first + n);
    out.push([on, off ?? null, lit[0], lit[lit.length - 1], lit.length, first]); }}
  for (const bad of [[first + 5, first + 5], [first - 9, first - 3]]) try {{ swap(T, "#x", bad[0] / 30, bad[1] / 30); }} catch (e) {{ refused.push(e.message); }} }}
console.log(JSON.stringify([out, refused.length]));"""
    rows, refused = json.loads(subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout)
    assert len(rows) == 160 and refused == 80
    for on, off, lit, last, n, first in rows:
        assert lit == max(on, first) and last == (off - 1 if off else first + 299) and n == last - lit + 1


def test_the_writer_reads_each_rule_once():
    kit, root = KIT.parents[1], KIT.parents[4]
    pages = {p: (root / p).read_text("utf8") for p in (".claude/agents/scene-writer.md", ".claude/agents/stills-reviewer.md", ".claude/skills/claude-edit/long.md")}
    pages |= {p: (kit / p).read_text("utf8") for p in ("BUILD-BRIEF.md", "REVIEW-BRIEF.md")}
    for phrase, home in {"on ONE of several items he compares without naming them": "REVIEW-BRIEF.md", "wholly shown or wholly hidden": "REVIEW-BRIEF.md", "a frozen picture over his live demonstration": "REVIEW-BRIEF.md",
                         "leaves a band": "BUILD-BRIEF.md", "ends before its white scrollbar": "BUILD-BRIEF.md", "`swap(T, ": "BUILD-BRIEF.md"}.items():
        assert {p: t.count(phrase) for p, t in pages.items() if phrase in t} == {home: 1}, phrase
    rows = pages["REVIEW-BRIEF.md"].split("## The seven rows")[1].split("## Two lists")[0]         # the part every last checker reads too
    assert all(p in rows for p in ("ONE of several items", "wholly shown", "a frozen picture", "scrollbar"))
    assert "seven rows" in pages[".claude/agents/scene-writer.md"] and "#the-seven-rows" in pages["BUILD-BRIEF.md"]
