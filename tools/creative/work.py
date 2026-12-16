"""Bounded CPU jobs for evidence, source crops and real browser type measurements."""

import json
import math
from functools import partial
from pathlib import Path

from .cache import batch, identity, product, stamp
from .pictures import extract, index, passage, version


def local(path):
    path = Path(path)
    if not path.is_absolute() or str(path).startswith(("//", "\\\\")) or not path.is_file():
        raise ValueError(f"missing local source: {path}")
    return path.resolve()


def size(path):
    import subprocess

    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-protocol_whitelist",
            "file,pipe",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        check=True,
        timeout=20,
    )
    meta = json.loads(result.stdout)["streams"][0]
    return meta["width"], meta["height"]


def measure(font, job):
    """Report the author's chosen font and line breaks. Never resize or substitute a different face."""
    from playwright.sync_api import sync_playwright

    if font.suffix.lower() not in {".woff", ".woff2", ".otf", ".ttf"}:
        raise ValueError("expected a local font")
    if not isinstance(job["text"], str) or not job["text"]:
        raise ValueError("expected non-empty text")
    if "size" not in job:
        raise ValueError("give the intended font size in pixels")
    for k in ("size", "width", "leading", "tracking"):
        n = job.get(k, 1)
        if type(n) not in (float, int) or not math.isfinite(n) or (k != "tracking" and n <= 0):
            raise ValueError(f"invalid {k}")
    import base64

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, args=["--disable-gpu"])
        page = browser.new_page()
        try:
            return page.evaluate(
                """async ({data,text,size,width,leading=1.2,tracking=0}) => {
              const face = new FontFace('Custom', 'url(data:font/woff2;base64,'+data+')');
              document.fonts.add(await face.load());
              const e = document.createElement('div'); e.textContent=text;
              Object.assign(e.style,{font:size+'px/'+leading+' Custom',letterSpacing:tracking+'px',
                position:'absolute',whiteSpace:'pre',width:'max-content'});
              document.body.appendChild(e);
              const natural=e.getBoundingClientRect().width, height=e.getBoundingClientRect().height;
              e.style.whiteSpace='pre-wrap';
              if(width) e.style.width=width+'px';
              return {natural, height:e.getBoundingClientRect().height, overflow:e.scrollWidth>e.clientWidth+1,
                      wraps:e.getBoundingClientRect().height>height+1, fontLoaded:face.status==='loaded'};
            }""",
                {**job, "data": base64.b64encode(font.read_bytes()).decode("ascii")},
            )
        finally:
            browser.close()


def crop_product(cache, path, digest, state, when, crop):
    if crop is not None:
        w, h = size(path)
        if (
            not isinstance(crop, list)
            or len(crop) != 4
            or any(type(n) is not int or n < 0 for n in crop)
            or not crop[2]
            or not crop[3]
            or crop[0] + crop[2] > w
            or crop[1] + crop[3] > h
        ):
            raise ValueError(f"crop {crop} exceeds {w}x{h} or has invalid coordinates")
    recipe = {"kind": "plate-1", "source": digest, "engine": version(), "seek": when, "crop": crop}
    return product(cache, recipe, ".png", lambda dest: extract(path, dest, when, crop), path, state)


def prepare(clock, cache, requests=(), workers=2, scan=True, identities=None, windows=None):
    """Resolve every address before scheduling. Independent tasks only receive read-only source paths."""
    sources = {} if identities is None else identities
    actions = {}

    def identify(p):
        if p not in sources:
            try:
                source = local(p)
                if any(Path(t["path"]) == p for t in clock.files):
                    clock.validate_take(p)
                sources[p] = identity(source)
            except OSError as exc:
                sources[p] = ValueError(str(exc))
            except ValueError as exc:
                sources[p] = exc
        if isinstance(sources[p], Exception):
            raise sources[p]
        return sources[p]

    def plan(row):
        if "font" in row:
            if set(row) - {"name", "font", "width", "size", "leading", "tracking", "text"}:
                raise ValueError("unexpected font options")
            p = local(row["font"])
            identify(p)
            return partial(measure, p, row)
        if "still" in row:
            p = local(row["still"])
            if set(row) - {"name", "still", "crop"}:
                raise ValueError("unexpected still options")
            point = {"seek_s": 0, "path": str(p)}
        else:
            if set(row) - {"name", "frame", "crop"} or type(row["frame"]) is not int:
                raise ValueError("expected an integer frame on the active clock")
            span, frame = clock.source_at(row["frame"])
            point = clock.seek(span, frame)
            p = Path(point["path"])
        digest, state = identify(p)
        return lambda: dict(
            at=point,
            source_sha256=digest,
            **crop_product(cache, p, digest, state, point["seek_s"], row.get("crop")),
        )

    def failed(error):
        raise error

    for row in requests:
        name = row["name"]
        if not isinstance(name, str) or not name or name.startswith("take:") or name in actions:
            raise ValueError("each prep job needs a unique name")
        try:
            actions[name] = plan(row)
        except (KeyError, OSError, ValueError, TypeError) as exc:
            actions[name] = partial(failed, exc)
    # Keep short independent jobs ahead of potentially long scans.
    if scan and windows is not None:
        for i, first, end in windows:
            take = clock.files[i]
            path = Path(take["path"])
            name = f"take:{i}:{first}-{end}"
            try:
                actions[name] = partial(
                    passage, cache, path, *identify(path), first, end, take.get("seek_off", 0)
                )
            except (OSError, ValueError) as exc:
                actions[name] = partial(failed, exc)
    elif scan:
        for i, take in enumerate(clock.files):
            path = Path(take["path"])
            if any(Path(t["path"]) == path for t in clock.files[:i]):
                continue
            try:
                actions[f"take:{i}"] = partial(index, cache, path, *identify(path))
            except (OSError, ValueError) as exc:
                actions[f"take:{i}"] = partial(failed, exc)
    report = batch(actions, workers)
    for p, info in sources.items():
        if not isinstance(info, Exception) and stamp(p) != info[1]:
            raise ValueError("input changed during preparation, repeat with the current source")
    report["sources"] = {str(p): v[0] for p, v in sources.items() if not isinstance(v, Exception)}
    return report
