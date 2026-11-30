#!/usr/bin/env python3
"""Layout gate for a long-form (charcoal) project: text out of its box, things on top of text, lines through text,
text against a card edge. Run it after `node tools/build.mjs`, before Chase sees a frame.

  python templates/charcoal/build_kit/layout_gate.py work/<id>
  python templates/charcoal/build_kit/layout_gate.py work/<id> --scenes tk-cnt,fu-flow     only these scenes (fast, for a fix round)
  python templates/charcoal/build_kit/layout_gate.py work/<id> --all                       also print the classes that do not fail the gate
  python templates/charcoal/build_kit/layout_gate.py work/<id> --json out.json --keep      keep the working copy and the raw findings

What it does
  1. Sample times from full/tools/slices.json: every scene on a 1 s grid (first sample 0.5 s in) plus 1.0, 0.4 and
     0.1 s before its end. `hyperframes check` on its own samples 9 moments of the whole video.
  2. A working copy of full/ in the temp folder (pictures and video hard-linked, pages copied), because
     `hyperframes check` writes a .hyperframes/ folder into the project it checks. The project is not written to.
  3. `hyperframes check --json --no-contrast --range 0,<duration> --at <times>` there (--range switches off the
     600-frame craft pass, which is not about layout), then layout_audit.mjs at the same times.
  4. One line per finding:   scene  local_t  code  selector  text      (xN = seen at N samples)
     Exit 1 when a finding of a FAIL class is on screen at two or more samples, else 0. A scene built as layers
     (8 or more texts with something on them) is named on one line and not judged.

A finding that is meant (a strike-through, a wall of cards behind a title, a picture cropped by its frame) is waived in
the scene's source with HyperFrames' own markers, which both tools read: data-layout-allow-overflow,
data-layout-allow-overlap, data-layout-allow-occlusion, or data-layout-ignore on the element or a container inside
the scene. Measured on four approved videos and 82 re-injected defects (2026-11-28, on Windows).
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

SHORTS = Path(__file__).resolve().parents[3]
HF_BIN = SHORTS / "node_modules" / "hyperframes" / "bin" / "hyperframes.mjs"
AUDIT = Path(__file__).resolve().parent / "layout_audit.mjs"

# Classes that fail the gate. Chosen from the mutation test: each caught re-injected defects and stays quiet enough on approved videos.
FAIL = {
    "text_box_overflow",     # check: text past its box
    "content_overlap",       # check: two text blocks on each other
    "text_outside_card",     # audit: text past a card the check does not count as a box
    "text_edge_tight",       # audit: text within 6 px of the inside edge of its card (or cut by it)
    "text_cut",              # audit: a line of text cut off sideways by a crop
    "line_over_text",        # audit: a ::before/::after line, rule, outline or border through text
    "graphic_over_text",     # audit: an icon or picture on text
    "text_touches_text",     # audit: two texts whose glyphs touch
    "text_under_face",       # check: text_occluded where the cover is his face window
}
FACE = {"#face", "#facewin"}
# Printed with --all, never fail. text_occluded was 23 meant layerings to 3 real defects on the approved videos (and the
# real ones also showed as text_box_overflow); clipped_text was a code window cropping its lines; strike_through is meant;
# the rest are pictures cropped by their frame and off-canvas entrances.
QUIET = {"text_occluded", "clipped_text", "strike_through", "container_overflow", "canvas_overflow", "escaped_container", "panel_out_of_canvas",
         "video_alpha_unread", "canvas_covered", "text_not_painted", "visibility_escapes_segment", "canvas_content_at_edge", "connector_detached", "connector_orphan"}
# In a scene built as layers (a wall of cards behind a title, a collage, a terminal that scrolls under a panel) things
# sit on text by design, so past this many layering findings the scene is reported as one line and nothing in it fails.
LAYERING = {"text_occluded", "text_under_face", "content_overlap", "line_over_text", "graphic_over_text", "text_touches_text"}
LAYERED_SCENE = 8                                        # distinct texts, counted per tool
TEXT_EXT = {".html", ".json", ".css", ".js", ".mjs", ".svg", ".txt", ".md"}
SKIP_DIRS = {".hyperframes", "node_modules", ".git", "__pycache__", "renders", "out", "slices"}


def sample_times(slices, only=None, step=1.0):
    out = []
    for s in slices:
        if only and s["id"] not in only:
            continue
        a, b = s["start"], s["end"]
        d = b - a
        ts, t = [], a + min(0.5, d / 2)
        while t < b - 0.6:
            ts.append(t)
            t += step
        if d > 1.6:
            ts.append(b - 1.0)
        ts.append(b - 0.4 if d > 0.8 else a + d * 0.75)
        if d > 0.5:
            ts.append(b - 0.1)
        out += [(s["id"], round(t, 3)) for t in sorted(set(ts))]
    return out


def working_copy(full):
    """full/ without its caches: pages copied, media hard-linked (copied when the link is refused)."""
    dst = Path(tempfile.mkdtemp(prefix="layout_gate_"))
    for root, dirs, files in os.walk(full):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        rel = Path(root).relative_to(full)
        if rel.parts and rel.parts[0] == "tools" and len(rel.parts) > 1:
            continue
        (dst / rel).mkdir(parents=True, exist_ok=True)
        for f in files:
            src, to = Path(root) / f, dst / rel / f
            if rel.parts and rel.parts[0] == "tools" and f != "slices.json":
                continue
            if src.suffix.lower() in TEXT_EXT:
                shutil.copy2(src, to)
                continue
            try:
                os.link(src, to)
            except OSError:
                shutil.copy2(src, to)
    return dst


def run_check(copy, times, duration):
    cmd = ["node", str(HF_BIN), "check", str(copy), "--json", "--no-contrast", "--range", f"0,{duration}", "--at", ",".join(str(t) for t in times), "--max-issues", "5000"]
    p = subprocess.run(cmd, cwd=SHORTS, capture_output=True)       # not from inside the copy: a browser child that lingers would hold the folder
    txt = p.stdout.decode("utf-8", "replace")
    try:
        return json.loads(txt[txt.index("{"):])
    except ValueError:
        sys.exit("hyperframes check gave no report:\n" + p.stderr.decode("utf-8", "replace")[-2000:])


def run_audit(copy, times):
    out = copy / "_layout_audit.json"
    job = copy / "_layout_audit.job.json"
    job.write_text(json.dumps({"project": str(copy), "times": times, "out": str(out)}), encoding="utf8")
    p = subprocess.run(["node", str(AUDIT), str(job)], cwd=SHORTS, capture_output=True)
    if p.returncode != 0 or not out.is_file():
        sys.exit("layout_audit.mjs failed:\n" + p.stderr.decode("utf-8", "replace")[-2000:])
    return json.loads(out.read_text(encoding="utf8"))


def kit_offset(f):
    """The kit sets headings 4 px left of their column on purpose (.h{margin-left:-4px}); not a finding."""
    o = f.get("overflow") or {}
    return f.get("code") in ("container_overflow", "text_box_overflow") and set(o) == {"left"} and o["left"] <= 5


def judge(rows, per_scene):
    """Marks each row: fail (bool) and why not. A row is {scene, code, n, ...}."""
    for r in rows:
        if r["code"] == "text_occluded" and r.get("against") in FACE:
            r["code"] = "text_under_face"
    layer = {}
    for r in rows:                                       # distinct texts per tool: both tools report the same strike-through
        if r["code"] in LAYERING and r["n"] >= 2:
            layer.setdefault((r["scene"], r.get("tool")), set()).add(r.get("selector"))
    layered = {s for (s, _), k in layer.items() if len(k) >= LAYERED_SCENE}
    for r in rows:
        if r["code"] not in FAIL:
            r["fail"], r["why"] = False, "class does not fail"
        elif r["n"] < 2 and per_scene.get(r["scene"], 0) >= 2:
            r["fail"], r["why"] = False, "one sample"
        elif r["scene"] in layered:
            r["fail"], r["why"] = False, "layered scene"
        else:
            r["fail"], r["why"] = True, ""
    return layered


def main():
    for stream in (sys.stdout, sys.stderr):  # a finding's text can hold any character; a cp1252 console or a redirect must not stop the gate (found 2026-11-29: a star in a repo card)
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("project", help="work/<id> (or its full/ folder)")
    ap.add_argument("--scenes", help="comma-separated scene ids")
    ap.add_argument("--all", action="store_true", help="also print the classes that do not fail the gate")
    ap.add_argument("--json", dest="json_out", help="write every finding here")
    ap.add_argument("--keep", action="store_true", help="keep the working copy")
    ap.add_argument("--step", type=float, default=1.0, help="grid step in seconds (default 1.0)")
    ap.add_argument("--no-audit", action="store_true", help="hyperframes check only")
    a = ap.parse_args()

    H = Path(a.project).resolve()
    full = H / "full" if (H / "full" / "index.html").is_file() else H
    sf = full / "tools" / "slices.json"
    if not (full / "index.html").is_file() or not sf.is_file():
        sys.exit(f"{full} has no index.html or tools/slices.json: run node tools/build.mjs there first (a full build)")
    sl = json.loads(sf.read_text(encoding="utf8"))
    slices = sl["slices"] if isinstance(sl, dict) else sl
    by_id = {s["id"]: s for s in slices}
    only = set(a.scenes.split(",")) if a.scenes else None
    if only and only - set(by_id):
        sys.exit(f"no such scene: {', '.join(sorted(only - set(by_id)))}")
    samples = sample_times(slices, only, a.step)
    times = sorted({t for _, t in samples})
    per_scene = {}
    for sid, _ in samples:
        per_scene[sid] = per_scene.get(sid, 0) + 1
    m = re.search(r'data-composition-id="main"[^>]*data-duration="([\d.]+)"', (full / "index.html").read_text(encoding="utf8"))
    duration = float(m.group(1)) if m else max(s["end"] for s in slices)
    times = [t for t in times if t <= duration]

    t0 = time.time()
    copy = working_copy(full)
    rows, missing = [], []
    try:
        rep = run_check(copy, times, duration)
        t1 = time.time()
        for f in (rep.get("layout") or {}).get("findings") or []:
            mm = re.search(r"compositions/([^/\\]+)\.html$", (f.get("sourceFile") or "").replace("\\", "/"))
            sc = by_id.get(mm.group(1)) if mm else next((s for s in slices if s["start"] <= f.get("time", 0) < s["end"]), None)
            if not sc or (only and sc["id"] not in only) or kit_offset(f):
                continue
            ts = f.get("times") or [f.get("time", 0)]
            rows.append({"scene": sc["id"], "local_t": round(min(ts) - sc["start"], 2), "code": f.get("code"), "selector": f.get("selector") or "",
                         "text": f.get("text") or "", "n": len(set(ts)), "tool": "check", "against": f.get("containerSelector") or ""})
        missing = sorted({x.get("message", "") for x in (rep.get("runtime") or {}).get("findings") or [] if x.get("code") in ("http_error", "request_failed")})
        if not a.no_audit:
            aud = run_audit(copy, times)
            agg = {}
            for f in aud["findings"]:
                sc = by_id.get(f["host"]) or next((s for s in slices if s["start"] <= f["time"] < s["end"]), None)
                if not sc or (only and sc["id"] not in only):
                    continue
                k = (sc["id"], f["code"], f["selector"], f.get("container"))
                r = agg.setdefault(k, {"scene": sc["id"], "local_t": round(f["time"] - sc["start"], 2), "code": f["code"], "selector": f["selector"],
                                       "text": f["text"], "n": 0, "tool": "audit", "against": f.get("container") or "", "detail": f.get("detail")})
                r["n"] += 1
            rows += list(agg.values())
        t2 = time.time()
    finally:
        if a.keep:
            print(f"working copy kept: {copy}", file=sys.stderr)
        else:
            for _ in range(5):                           # the browser can hold the folder for a moment after it exits
                shutil.rmtree(copy, ignore_errors=True)
                if not copy.exists():
                    break
                time.sleep(1)

    order = {s["id"]: i for i, s in enumerate(slices)}
    rows.sort(key=lambda r: (order[r["scene"]], r["local_t"], r["code"], r["selector"]))
    layered = judge(rows, per_scene)
    failing = [r for r in rows if r["fail"]]
    for r in (rows if a.all else failing):
        mark = "" if r["fail"] else f"  ({r['why']})"
        print(f"{r['scene']:<12} {r['local_t']:>6.2f}  {r['code']:<18} {r['selector']}  {json.dumps(r['text'][:60], ensure_ascii=False)}  x{r['n']}{mark}")
    for sid in sorted(layered, key=order.get):
        k = sum(1 for r in rows if r["scene"] == sid and (r["code"] in FAIL or r["code"] in LAYERING))
        print(f"{sid:<12}      -  layered_scene      {k} findings, not judged: look at this scene by eye (--all lists them)", file=sys.stderr)
    if a.json_out:
        Path(a.json_out).write_text(json.dumps({"project": str(H), "samples": len(times), "rows": rows, "missing_media": missing}, indent=1, ensure_ascii=False), encoding="utf8")
    scenes_hit = sorted({r["scene"] for r in failing}, key=order.get)
    print(f"\nlayout gate: {len(failing)} failing finding(s) in {len(scenes_hit)} scene(s) ({len(rows) - len(failing)} more below the gate, --all shows them); "
          f"{len(times)} samples over {len(per_scene)} scenes; check {t1 - t0:.0f} s, audit {t2 - t1:.0f} s", file=sys.stderr)
    if missing:
        print(f"note: {len(missing)} file(s) did not load (text over a missing video is not judged): " + "; ".join(x.replace('404 loading ', '') for x in missing[:6]) + (" ..." if len(missing) > 6 else ""), file=sys.stderr)
    sys.exit(1 if failing else 0)


if __name__ == "__main__":
    main()
