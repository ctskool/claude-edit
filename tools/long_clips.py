"""Use the same verified cut identity in chapter, preview and render commands."""
import contextlib
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import time

from edit_files import media_revision

KIT = Path(__file__).resolve().parents[1] / "templates/charcoal/build_kit"
# The builders shipped before this one, all with today's recipe. A changed local tool may implement a different one.
PREVIOUS = {"37cc4f7207461cfdcc41272362ba8096afd481ad87f3e8656351cf2f17163b6e",
            "75342706a1e30ac988201aa28440fe7eec8d1c44ada68ade83f428b1616108c2",
            "69f3b49b415681e0a251c36e428a0613e90c0d31f34dfeda124d5ecaa06d73cb"}     # the last one before this: two at once could collide


READ_BEFORE = "checks/.raw-hashes.json"


def builder(project):
    local = Path(project) / "tools/make_clips.py"
    current = KIT / "tools/make_clips.py"
    if local.is_file() and current.is_file():
        data = local.read_bytes().replace(b"\r\n", b"\n")
        if sha256(data).hexdigest() in PREVIOUS or data == current.read_bytes().replace(b"\r\n", b"\n"):
            return current
    return local.resolve()


def into_place(stage, out, wait=60.):
    """Move a finished file over `out` in one step. Windows refuses while anybody reads the old one (stills, a layout check,
    a hash): then a little later again, for at most `wait` seconds. Whoever reads meanwhile has the whole old file."""
    end, pause = time.monotonic() + wait, .01
    while True:
        try:
            os.replace(stage, out)
            return
        except PermissionError:
            if time.monotonic() >= end:
                raise
            time.sleep(pause)
            pause = min(pause * 1.5, .5)


def _object(path):
    try:
        record = json.loads(path.read_bytes())
        return record if isinstance(record, dict) else {}
    except (OSError, ValueError):
        return {}


def known_hash(path, revision):
    """A cut receipt or a verified player render may already have read this raw file."""
    home = path.parent.parent
    for receipt, field, key in (("raw/rendered.json", "outputs", path.name),
                                ("v2/editorial/longform.json", "media", "raw/" + path.name)):
        entries = _object(home / receipt).get(field)
        item = entries.get(key) if isinstance(entries, dict) else None
        if not isinstance(item, dict):
            continue
        stamp = item.get("stamp") if field == "outputs" else [item.get("size"), item.get("mtime_ns")]
        value = item.get("sha256")
        if (stamp == revision[:2] and item.get("revision") == revision[2]
                and isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value)):
            return value
    kept = _object(home / READ_BEFORE).get(path.name)
    if isinstance(kept, dict) and kept.get("revision") == revision and re.fullmatch("[0-9a-f]{64}", str(kept.get("sha256"))):
        return kept["sha256"]
    return None


def remember_hash(path, revision, value):
    """This file was read whole and stayed at this revision. The next check need not read gigabytes again."""
    target = path.parent.parent / READ_BEFORE
    with contextlib.suppress(OSError):
        target.parent.mkdir(exist_ok=True)
        part = target.with_name(f"{target.name}.{os.getpid()}")
        part.write_text(json.dumps({**_object(target), path.name: {"revision": revision, "sha256": value}}), encoding="utf8")
        os.replace(part, target)
