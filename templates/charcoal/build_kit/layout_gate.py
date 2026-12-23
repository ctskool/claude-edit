#!/usr/bin/env python3
"""Layout gate for a long-form (charcoal) project: text out of its box, things on top of text, lines through text,
text against a card edge. Run it after `node tools/build.mjs`, before Chase sees a frame.

  python templates/charcoal/build_kit/layout_gate.py work/<id>
  python templates/charcoal/build_kit/layout_gate.py work/<id> --scenes tk-cnt,fu-flow     sample these scenes in the assembled page
  python templates/charcoal/build_kit/layout_gate.py work/<id> --preview-scenes tk-cnt     isolated layout feedback while writing
  python templates/charcoal/build_kit/layout_gate.py work/<id> --all                       also print the classes that do not fail the gate
  python templates/charcoal/build_kit/layout_gate.py work/<id> --json out.json --keep      keep the working copy and the raw findings

Use --preview-scenes only for quick feedback while writing. It keeps the same sampling
clock but removes other scene hosts. Cross-scene interactions need the assembled check.

What it does
  1. Sample the full or selected scenes at their current playback frames: every scene on a 1 s grid (first sample 0.5 s in) plus 1.0, 0.4 and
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
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from chapter_scope import current_slices
import layout_shards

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


FAST_CHECK = AUDIT.with_name("layout_fast.mjs")


def fast_layout(times):
    return len(times) >= 96 and os.environ.get("CLAUDE_EDIT_FAST_LAYOUT") != "0"


def room_for_audit():
    """A second browser project is optional. Keep sequential checking on smaller machines."""
    if (os.cpu_count() or 1) < 4:
        return False
    # Use the checker runtime so even minimal installations need no extra package.
    probe = "Math.min(require('node:os').freemem(),process.availableMemory?.()??Infinity)"
    try:
        available = subprocess.check_output(["node", "-p", probe], cwd=SHORTS, timeout=5, stderr=subprocess.DEVNULL)
        return int(available) >= 4 * 1024**3
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


def complete_check(report, times):
    """Worker crashes and partial browser reports cannot count as a completed scan."""
    if not isinstance(report, dict):
        return False
    layout, runtime = report.get("layout"), report.get("runtime")
    if not isinstance(layout, dict) or not isinstance(runtime, dict):
        return False
    samples = layout.get("samples")
    return (report.get("browserSkipped") is False and layout.get("truncated") is False
            and isinstance(layout.get("findings"), list) and isinstance(runtime.get("findings"), list)
            and isinstance(samples, list) and all(type(t) in (int, float) and math.isfinite(t) for t in samples)
            and set(times).issubset({round(t, 3) for t in samples}))


def run_check(copy, times, end, start=0):
    args = [str(HF_BIN), "check", str(copy), "--json", "--no-contrast",
            "--range", f"{start},{end}", "--at", ",".join(str(t) for t in times), "--max-issues", "5000"]
    # Use the ordinary CLI, including its archive and project-wide checks.
    # No reuse between invocations or write to the installed package.
    for fast in ([True, False] if fast_layout(times) and FAST_CHECK.is_file() else [False]):
        cmd, env = ["node"], dict(os.environ)
        if fast:
            cmd += ["--import", FAST_CHECK.as_uri()]
            # A pre-existing warm CLI process would not have this invocation's loader.
            env.update(CLAUDE_EDIT_LAYOUT_PYTHON=sys.executable, CI="1")
        p = subprocess.run(cmd + args, cwd=SHORTS, capture_output=True, env=env)
        text = p.stdout.decode("utf-8", "replace")
        detail = p.stderr.decode("utf-8", "replace")
        if os.environ.get("CLAUDE_EDIT_LAYOUT_TRACE") == "1":
            for line in detail.splitlines():
                if line.startswith("[layout]"):
                    print(line, file=sys.stderr)
        try:
            report = json.loads(text[text.index("{"):])
        except ValueError:
            report = None
        if p.returncode in (0, 1) and complete_check(report, times):
            return report
        if fast:
            print("Incomplete layout scan. Retrying the regular HyperFrames command.", file=sys.stderr)
    sys.exit("hyperframes check gave no complete report:\n" + detail[-2000:])


def run_audit(copy, times):
    out = copy / "_layout_audit.json"
    job = copy / "_layout_audit.job.json"
    job.write_text(json.dumps({"project": str(copy), "times": times, "out": str(out)}), encoding="utf8")
    env = dict(os.environ)
    if env.get("CLAUDE_EDIT_FAST_LAYOUT") == "0":
        env["CLAUDE_EDIT_BATCH_MEASURE"] = "0"
    while True:
        # This is a disposable working copy. Ignore any report from an earlier build.
        out.unlink(missing_ok=True)
        p = subprocess.run(["node", str(AUDIT), str(job)], cwd=SHORTS, capture_output=True, env=env)
        try:
            audit = json.loads(out.read_text(encoding="utf8")) if p.returncode == 0 else None
        except (OSError, ValueError):
            audit = None
        if (isinstance(audit, dict) and audit.get("samples") == len(times)
                and all(isinstance(audit.get(key), list) for key in ("findings", "errors", "failed_requests"))):
            return audit
        if env.get("CLAUDE_EDIT_BATCH_MEASURE") == "0":
            sys.exit("layout_audit.mjs returned an incomplete scan:\n" + p.stderr.decode("utf-8", "replace")[-2000:])
        print("Incomplete layout audit. Retrying individual measurements.", file=sys.stderr)
        env["CLAUDE_EDIT_BATCH_MEASURE"] = "0"


# Only the hosts emitted by the Charcoal builder are safe to isolate. Preserve
# their absolute times, main timeline, camera moves, real clips and narration.
HOST = re.compile(r'<div id="([\w.-]+)" class="scene" data-composition-id="\1" '
                  r'data-composition-src="compositions/\1\.html" [^>]*></div>')
HOST_TIME = re.compile(r'data-start="([\d.]+)" data-duration="([\d.]+)"')
MEDIA = re.compile(r'(\bsrc=["\'])((?:assets|writer-clips)/[\w./-]+\.(?:mp4|m4a|webm|mov))(["\'])', re.I)


def preview_copy(full, dst, slices, only):
    """An isolated preview is never an assembled layout report or a player input."""
    page = (full / "index.html").read_text(encoding="utf8")
    hosts = list(HOST.finditer(page))
    ids = [m[1] for m in hosts]
    if (not only or not only.issubset(ids) or len(set(ids)) != len(ids)
            or ids != [s["id"] for s in slices] or page.count("data-composition-src=") != len(ids)):
        raise ValueError("Unrecognized scene hosts or stale build. Rebuild and use --scenes.")
    for host, row in zip(hosts, slices):
        clock = HOST_TIME.search(host[0])
        if not clock:
            raise ValueError("Unknown scene clock. Use --scenes.")
        start, length = map(float, clock.groups())
        # The builder rounds HTML to milliseconds but snaps slices to the
        # next 30 fps frame, a difference of up to one frame plus rounding.
        if (length <= 0 or row["end"] <= row["start"] or abs(start - row["start"]) > .035
                or abs(start + length - row["end"]) > .035):
            raise ValueError("Stale scene clock. Rebuild before previewing.")
    page = HOST.sub(lambda m: m[0] if m[1] in only else "", page)
    docs = {"index.html": page}
    for sid in only:
        rel = f"compositions/{sid}.html"
        docs[rel] = (full / rel).read_text(encoding="utf8")
        if "data-composition-src=" in docs[rel]:
            raise ValueError("Nested compositions need --scenes.")

    # HyperFrames archives every file in its project before and after a
    # check. These derived media belong in the scratch project's outputs/
    # directory. Use private copies so NTFS link changes don't invalidate
    # the editor's source fingerprints. Never change the authored pages.
    media = set()
    for rel, html in docs.items():
        media.update(m[2] for m in MEDIA.finditer(html))
        target = dst / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(MEDIA.sub(r"\1outputs/\2\3", html), encoding="utf8")
    for rel in sorted(media):
        source = full / rel
        if ".." in Path(rel).parts or source.resolve() != source.absolute() or not source.is_file():
            raise ValueError(f"Missing or redirected preview media: {rel}")
        target = dst / "outputs" / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    for rel in ("hyperframes.json", "package.json", "meta.json"):
        if (full / rel).is_file():
            shutil.copyfile(full / rel, dst / rel)
    # Keep static assets available to CSS, scripts and fonts, even for
    # computed names. Dynamic video paths require the assembled check.
    def skip_media(folder, names):
        skip = []
        for name in names:
            src = Path(folder) / name
            if src.suffix.lower() in {".mp4", ".mov", ".webm", ".m4a"}:
                skip.append(name)
            elif src.resolve() != src.absolute():
                raise ValueError(f"Redirected asset {name}. Use --scenes.")
        return skip
    assets = full / "assets"
    if assets.is_dir():
        if assets.resolve() != assets.absolute():
            raise ValueError("Redirected assets. Use --scenes.")
        shutil.copytree(assets, dst / "assets", ignore=skip_media)


def parallel_checks(copy, times, end, start=0, keep=False):
    """Independent browser caches, same copy of authored inputs and exact sample list."""
    other = working_copy(copy)
    try:
        with ThreadPoolExecutor(1) as pool:
            audit = pool.submit(run_audit, other, times)
            rep = run_check(copy, times, end, start)
            aud = audit.result()
        if keep:
            if (other / "_layout_audit.json").is_file():
                shutil.copy2(other / "_layout_audit.json", copy / "_layout_audit.json")
            if (other / "_layout_audit.job.json").is_file():
                # A kept job can be replayed after the auxiliary copy is gone.
                job = {"project": str(copy), "times": times, "out": str(copy / "_layout_audit.json")}
                (copy / "_layout_audit.job.json").write_text(json.dumps(job), encoding="utf8")
        return rep, aud
    finally:
        shutil.rmtree(other, ignore_errors=True)


def preview_checks(copy, times, slices, only, duration):
    chosen = [s for s in slices if s["id"] in only]
    if not times or not chosen or max(s["end"] for s in chosen) > duration + .001:
        raise ValueError("Preview selection is outside the project clock. Rebuild and use --scenes.")
    start = max(0, round(min(s["start"] for s in chosen) - .05, 3))
    end = min(duration, round(max(s["end"] for s in chosen) + .05, 3))
    rep, aud = parallel_checks(copy, times, end, start)
    layout = rep.get("layout") or {}
    runtime = rep.get("runtime") or {}
    if (rep.get("browserSkipped") is not False or layout.get("truncated") is not False
            or not isinstance(layout.get("findings"), list) or not isinstance(aud.get("findings"), list)
            or not isinstance(runtime.get("findings"), list) or runtime.get("ok") is not True
            or {round(t, 3) for t in layout.get("samples", [])} != set(times)
            or aud.get("samples") != len(times) or aud.get("errors") != [] or aud.get("failed_requests") != []
            or any(f.get("severity") == "error" or f.get("code") in ("request_failed", "http_error")
                   for f in runtime["findings"])):
        raise ValueError("Incomplete preview or missing media. Run --scenes in the assembled page.")
    return rep, aud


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
    scope = ap.add_mutually_exclusive_group()
    scope.add_argument("--scenes", help="comma-separated scene ids")
    scope.add_argument("--preview-scenes", help="isolate scenes for quick feedback, then check the assembled edit as usual")
    ap.add_argument("--all", action="store_true", help="also print the classes that do not fail the gate")
    ap.add_argument("--json", dest="json_out", help="write every finding here")
    ap.add_argument("--keep", action="store_true", help="keep the working copy")
    ap.add_argument("--step", type=float, default=1.0, help="grid step in seconds (default 1.0)")
    ap.add_argument("--no-audit", action="store_true", help="hyperframes check only")
    a = ap.parse_args()

    H = Path(a.project).resolve()
    full = H / "full" if (H / "full" / "index.html").is_file() else H
    try:
        slices = current_slices(full)
    except (ValueError, TypeError, OSError) as error:
        sys.exit(f"Cannot check layout. {error}")
    by_id = {s["id"]: s for s in slices}
    preview = a.preview_scenes is not None
    if preview and (not a.preview_scenes or a.no_audit):
        ap.error("--preview-scenes needs scene ids and both checks")
    selection = a.preview_scenes if preview else a.scenes
    only = set(selection.split(",")) if selection else None
    if not 0 < a.step < float("inf"):
        sys.exit("--step must be a positive finite number")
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
    split = None
    if not a.no_audit and not layout_shards.off("CLAUDE_EDIT_LAYOUT_SPLIT") and os.environ.get("CLAUDE_EDIT_FAST_LAYOUT") != "0":
        measured = [s for s in slices if not only or s["id"] in only]
        try:
            try:
                split = layout_shards.check(full, measured, a.step, sample_times, working_copy, keep=a.keep)
            except layout_shards.Unmeasured as why:      # a full computer, usually: only what is missing is measured now
                print(f"Going on with the scenes that are left: {why}", file=sys.stderr)
                split = layout_shards.check(full, measured, a.step, sample_times, working_copy, keep=a.keep)
        except layout_shards.NotSplit as why:
            print(f"Checking the {'preview' if preview else 'assembled page'} the ordinary way: {why}", file=sys.stderr)
    if split:
        did = split[2]
        per_scene, times = did["per_scene"], range(did["samples"])
    copy = None if split else Path(tempfile.mkdtemp(prefix="layout_preview_")) if preview else working_copy(full)
    rows, missing = [], []
    parallel = not split and not preview and not a.no_audit and fast_layout(times) and room_for_audit()
    try:
        if split:
            rep, aud, _ = split
            if preview and any(f.get("severity") == "error" for f in rep["runtime"]["findings"]):
                sys.exit("Cannot preview layout. Incomplete preview or missing media. Run --scenes in the assembled page.")
        elif preview:
            try:
                preview_copy(full, copy, slices, only)
                rep, aud = preview_checks(copy, times, slices, only, duration)
            except (ValueError, TypeError, OSError) as error:
                sys.exit(f"Cannot preview layout. {error}")
        elif parallel:
            rep, aud = parallel_checks(copy, times, duration, keep=a.keep)
        else:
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
            if not split and not preview and not parallel:
                aud = run_audit(copy, times)
            if aud.get("errors") or aud.get("failed_requests"):
                sys.exit("Incomplete layout audit. Inspect page errors and missing assets: "
                         + str([aud.get("errors"), aud.get("failed_requests")])[:1200])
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
        if copy is None:
            pass
        elif a.keep:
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
        report = {"project": str(H), "samples": len(times), "rows": rows, "missing_media": missing}
        if split:
            report["split"] = {k: v for k, v in did.items() if k != "per_scene"}
        if preview:
            report.update(scope="isolated-preview", scenes=sorted(only))
        Path(a.json_out).write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf8")
    scenes_hit = sorted({r["scene"] for r in failing}, key=order.get)
    label = "isolated preview (assembled layout still unchecked)" if preview else "layout gate"
    timing = f"{did['measured']} scenes measured in {did['browsers']} browsers, {did['reused']} unchanged since they were last measured, {t2 - t0:.1f} s" if split else f"both checks {t2 - t0:.1f} s" if preview or parallel else f"check {t1 - t0:.0f} s, audit {t2 - t1:.0f} s"
    print(f"\n{label}: {len(failing)} failing finding(s) in {len(scenes_hit)} scene(s) ({len(rows) - len(failing)} more below the gate, --all shows them); "
          f"{len(times)} samples over {len(per_scene)} scenes; {timing}", file=sys.stderr)
    if missing:
        print(f"note: {len(missing)} file(s) did not load (text over a missing video is not judged): " + "; ".join(x.replace('404 loading ', '') for x in missing[:6]) + (" ..." if len(missing) > 6 else ""), file=sys.stderr)
    sys.exit(1 if failing else 0)


if __name__ == "__main__":
    main()
