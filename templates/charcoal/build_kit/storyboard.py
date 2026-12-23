#!/usr/bin/env python3
"""Build the numbered, self-contained long-form storyboard.

  python -B templates/charcoal/build_kit/storyboard.py work/<id> [--name storyboard-v1]

Read storyboard/<name>.json and write storyboard/<name>.html in the same project.
Build the matching page first if using "at". Ready-made "stills" are local image
paths relative to the storyboard folder. Both can be used together.

  { "title": "Graphics for the camera passages",
    "lead": "Tell me which to keep, change or drop, by number.",
    "rows": [ { "title": "Words and pictures", "at": [196.5, 201, 206.8],
                "say": "His exact line", "screen": "What viewers see",
                "wording": "Text he did not say", "when": "3:09 – 3:27",
                "stills": ["a/file.png"] } ] }

Optional viewer-facing "direction" and "sound" strings add context. Optional
"threads" compare existing rows by their original 1-based numbers, for example
[{"name": "The instruction", "rows": [1, 12]}]. The private brief is never read.
"""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
from html import escape
import json
import math
import os
from pathlib import Path
import re
import string
import subprocess
import sys
import tempfile

import stills

KIT = Path(__file__).resolve().parent
HF = KIT.parents[2] / "node_modules/hyperframes/bin/hyperframes.mjs"


def stamp(t):
    return f"{int(t) // 60}:{int(t) % 60:02d}"


def name_at(t):
    return f"at-{('%.3f' % t).rstrip('0').rstrip('.')}s.png"


def check_spec(spec):
    rows = spec.get("rows") if isinstance(spec, dict) else None
    if not isinstance(rows, list) or not rows:
        raise ValueError("provide numbered storyboard rows")
    times = set()
    for n, row in enumerate(rows, 1):
        if not isinstance(row, dict) or not isinstance(row.get("title"), str):
            raise ValueError(f"row {n} needs a title")
        at, stills = row.get("at", []), row.get("stills", [])
        if not isinstance(at, list) or any(type(t) not in (float, int) or not math.isfinite(t) or t < 0 for t in at):
            raise ValueError(f"row {n} needs nonnegative times in seconds")
        if not isinstance(stills, list) or not all(isinstance(s, str) and s.strip() for s in stills):
            raise ValueError(f"row {n} needs file names for stills")
        times.update(at)
    if len({name_at(t) for t in times}) != len(times):
        raise ValueError("two different times would create the same still. Space them by at least one frame.")
    threads = spec.get("threads", [])
    if not isinstance(threads, list):
        raise ValueError("threads must be a list")
    names = set()
    for item in threads:
        name = item.get("name") if isinstance(item, dict) else None
        if not isinstance(name, str) or not name.strip() or name.strip().casefold() in names:
            raise ValueError("give each comparison a distinct name")
        names.add(name.strip().casefold())
        ids = item.get("rows")
        if (not isinstance(ids, list) or len(ids) < 2
                or any(type(i) is not int or not 1 <= i <= len(rows) for i in ids)
                or len(set(ids)) != len(ids)):
            raise ValueError(f"{name} needs at least two distinct existing row numbers")
    return sorted(times)


def snapshot(home, times, folder):
    if not HF.is_file():
        raise ValueError("missing the pinned local HyperFrames installation")
    if not (home / "full/index.html").is_file():
        raise ValueError("build the matching episode in full/ before taking stills")
    # The warm still taker first (same pictures, seconds instead of minutes); whatever it cannot give comes from the CLI.
    if stills.fast() and HF == stills.HF / "bin/hyperframes.mjs":
        quick = stills.take(home / "full", [{"time": t, "name": name_at(t)} for t in times], folder, fallback=False)
        if not quick["failed"]:
            for w in quick["warnings"]:
                print(f"warning: {w}", file=sys.stderr)
            if quick["code"]:
                print("Snapshot reported a problem but wrote every still. Check for missing media before sharing.",
                      file=sys.stderr)
            return
        print(f"Using the ordinary HyperFrames command for the stills: {quick['why']}", file=sys.stderr)
    cmd = ["node", str(HF), "snapshot", "--at", ",".join(str(t) for t in times),
           "--no-end", "--keep", "--output", str(folder)]
    result = subprocess.run(cmd, cwd=home / "full", capture_output=True, text=True,
                            encoding="utf8", errors="replace")
    missing = [t for t in times if not (folder / name_at(t)).is_file()]
    if missing:
        raise ValueError(f"snapshot missing times {missing}\n" + (result.stdout + result.stderr)[-1200:])
    if result.returncode:
        print("Snapshot reported a problem but wrote every still. Check for missing media before sharing.",
              file=sys.stderr)


def image_data(path):
    jpg = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-threads", "1",
                          "-protocol_whitelist", "file,pipe", "-i", str(path), "-vf", "scale=960:-2",
                          "-frames:v", "1", "-q:v", "4", "-threads", "1", "-f", "mjpeg", "-"],
                         capture_output=True, check=True).stdout
    if not jpg:
        raise ValueError(f"empty still at {path}")
    return "data:image/jpeg;base64," + base64.b64encode(jpg).decode("ascii")


def page(spec, default_title, images):
    """Only explicit storyboard copy enters the page. Compare existing rows without more renders."""
    e = escape
    cards, buttons = [], []
    for thread in spec.get("threads", []):
        ids = ",".join(str(i) for i in sorted(thread["rows"]))
        buttons.append(f'<button type="button" data-rows="{ids}" aria-pressed="false">{e(thread["name"])}</button>')
    for n, (row, files) in enumerate(zip(spec["rows"], images, strict=True), 1):
        at = row.get("at", [])
        when = row.get("when") or (" – ".join(map(stamp, (at[0], at[-1]))) if len(at) > 1 else stamp(at[0]) if at else "")
        title = e(row["title"])
        imgs = "".join(f'<button class="shot" type="button" aria-label="Enlarge row {n}, image {k}">'
                       f'<img loading="lazy" alt="{title}, still {k}" src="{src}"></button>'
                       for k, src in enumerate(files, 1))
        fields = "".join(f'<dt>{label}</dt><dd>{e(row[key])}</dd>' for key, label in
                         (("say", "You say"), ("screen", "On screen"), ("wording", "Wording")) if row.get(key))
        cards.append(f'<section id="row-{n}" data-number="{n}">'
                     f'<header><span class="n">{n}</span><h2>{title}</h2><span class="t">{e(when)}</span></header>'
                     + (f'<div class="imgs">{imgs}</div>' if imgs else "")
                     + (f'<dl>{fields}</dl>' if fields else "") + '</section>')
    context = "".join(f'<p><strong>{label}</strong> {e(spec[key])}</p>' for key, label in
                      (("direction", "Episode idea"), ("sound", "Sound")) if spec.get(key))
    template = string.Template((KIT / "storyboard.html").read_text(encoding="utf8"))
    return template.substitute(
        title=e(spec.get("title", default_title)),
        lead=e(spec.get("lead", "Stills from the build. Tell me which to keep, change or drop, by number.")),
        context=context, buttons="".join(buttons), cards="\n".join(cards),
        count=f"{len(cards)} " + ("row" if len(cards) == 1 else "rows"))


def build(home, name="storyboard-v1"):
    if not re.fullmatch(r"[\w-][\w .-]*", name):
        raise ValueError("use a storyboard name without path separators")
    home = Path(home).resolve()
    folder = home / "storyboard"
    spec_file = folder / f"{name}.json"
    if not spec_file.is_file() or spec_file.resolve() != spec_file:
        raise ValueError(f"write {spec_file} first")
    spec = json.loads(spec_file.read_text(encoding="utf-8-sig"))
    times = check_spec(spec)
    out = folder / f"{name}.html"
    cache = folder / "stills" / name
    if cache.resolve() != cache or out.resolve() != out:
        raise ValueError("use local storyboard outputs")
    # A prior build at the same times must never mask missing or failed snapshots.
    with tempfile.TemporaryDirectory(dir=folder, prefix=".capture-") as tmp:
        nonce = Path(tmp)
        if times:
            snapshot(home, times, nonce)
        batches = []
        for n, row in enumerate(spec["rows"], 1):
            paths = [nonce / name_at(t) for t in row.get("at", [])]
            for rel in row.get("stills", []):
                p = (folder / rel).resolve()
                if not p.is_relative_to(home) or not p.is_file():
                    raise ValueError(f"row {n} has no local still at {rel}")
                paths.append(p)
            batches.append(paths)
        unique = list(dict.fromkeys(p for batch in batches for p in batch))
        with ThreadPoolExecutor(max_workers=3) as workers:
            encoded = dict(zip(unique, workers.map(image_data, unique)))
        result = page(spec, f"{home.name} storyboard", [[encoded[p] for p in batch] for batch in batches])
        draft = nonce / "board.html"
        draft.write_text(result, encoding="utf8")
        if times:
            cache.mkdir(parents=True, exist_ok=True)
            for t in times:
                os.replace(nonce / name_at(t), cache / name_at(t))
        os.replace(draft, out)
    print(out, f"{out.stat().st_size / 1e6:.1f} MB, {len(batches)} rows, {len(times)} stills taken")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run", help="work/<id>")
    ap.add_argument("--name", default="storyboard-v1")
    a = ap.parse_args()
    try:
        build(a.run, a.name)
    except (OSError, TypeError, ValueError, OverflowError, subprocess.CalledProcessError) as error:
        sys.exit(f"Cannot build storyboard. {error}")


if __name__ == "__main__":
    main()
