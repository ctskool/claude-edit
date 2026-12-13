"""Bind checks in a chapter copy to the scenes and current clock it really built."""
import hashlib
import json
from pathlib import Path
import re


def is_selection(project):
    page = Path(project) / "index.html"
    if not page.is_file():
        return False
    with page.open("rb") as f:
        return b"<!-- Charcoal chapter selection -->" in f.read(128)


def selection(project):
    """Read the local preview map. It can never stand in for a pilot or full slice map."""
    project = Path(project)
    manifest = project / "tools/selection.json"
    if not is_selection(project) or not manifest.is_file():
        raise ValueError(f"run node tools/build.mjs --sections=NN in {project} first")
    raw = manifest.read_bytes()
    data = json.loads(raw)
    if not isinstance(data, dict) or data.get("fps") != 30:
        raise ValueError("incomplete chapter build or wrong frame rate. Rebuild --sections.")
    hashes, sections, slices = (data.get(k) for k in ("hashes", "sections", "slices"))
    if not (isinstance(hashes, dict) and isinstance(sections, list) and sections and isinstance(slices, list) and slices):
        raise ValueError("missing chapter build data. Rebuild --sections.")
    paths = {"index.html", "assets/words.json", "tools/video.json", "tools/retime.json",
             "tools/build.mjs", "tools/kit.mjs", "tools/local.mjs", "tools/big0.json", "tools/cut0.json",
             "tools/holds.json"}
    for group, field, pattern in ((sections, "file", "tools/sections/{}.mjs"), (slices, "id", "compositions/{}.html")):
        for item in group:
            name = item.get(field) if isinstance(item, dict) else None
            if not isinstance(name, str) or not re.fullmatch(r"[\w-][\w.-]*", name):
                raise ValueError("invalid chapter or scene name. Rebuild --sections.")
            paths.add(pattern.format(name))
    if set(hashes) != paths:
        raise ValueError("chapter build inputs changed. Rebuild --sections.")
    for path in sorted(paths):
        src = project / path
        if path == "index.html":
            page = src.read_bytes()
            footer = f"<!-- chapter map {hashlib.sha256(raw).hexdigest()} -->\n".encode()
            if not page.endswith(footer):
                raise ValueError("stale chapter clock or clip map. Rebuild --sections.")
            digest = hashlib.sha256(page[:-len(footer)]).hexdigest()
        else:
            digest = hashlib.sha256(src.read_bytes()).hexdigest() if src.is_file() else None
        if digest != hashes[path] or (digest is None and path not in {"tools/local.mjs", "tools/big0.json", "tools/cut0.json", "tools/holds.json"}):
            raise ValueError(f"stale chapter build ({path}). Rebuild --sections.")
    return data


def current_slices(project):
    """Layout and stills use actual playback frames, even after approved pause edits."""
    project = Path(project)
    if is_selection(project) or (project / ".writer.json").is_file():
        rows = selection(project)["slices"]
    else:
        if not (project / "index.html").is_file() or not (project / "tools/slices.json").is_file():
            raise ValueError(f"no built page or slices in {project}. Run node tools/build.mjs first.")
        data = json.loads((project / "tools/slices.json").read_bytes())
        rows = data.get("slices") if isinstance(data, dict) else data
    if not isinstance(rows, list) or not rows:
        raise ValueError("no built scenes")
    result = []
    for row in rows:
        if not isinstance(row, dict) or not row.get("id"):
            raise ValueError("invalid scene in the built page")
        if "frame0" in row or "frames" in row:
            a, n = row.get("frame0"), row.get("frames")
            if type(a) is not int or type(n) is not int or a < 0 or n < 1:
                raise ValueError(f"invalid frame range for {row['id']}")
            row = {**row, "start": a / 30, "end": (a + n) / 30}
        elif "start" not in row or "end" not in row:
            raise ValueError(f"missing timing for {row['id']}")
        result.append(row)
    return result
