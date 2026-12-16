"""Use the same verified cut identity in chapter, preview and render commands."""
from hashlib import sha256
import json
from pathlib import Path
import re

from edit_files import media_revision

KIT = Path(__file__).resolve().parents[1] / "templates/charcoal/build_kit"
# The last shipped builder. A changed local tool may implement a different recipe.
PREVIOUS = "37cc4f7207461cfdcc41272362ba8096afd481ad87f3e8656351cf2f17163b6e"


def builder(project):
    local = Path(project) / "tools/make_clips.py"
    current = KIT / "tools/make_clips.py"
    if local.is_file() and current.is_file():
        data = local.read_bytes().replace(b"\r\n", b"\n")
        if sha256(data).hexdigest() == PREVIOUS or data == current.read_bytes().replace(b"\r\n", b"\n"):
            return current
    return local.resolve()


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
    return None
