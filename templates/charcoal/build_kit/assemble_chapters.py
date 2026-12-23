"""Collect finished sections, their artwork and any additional files named by the lead.

Invoked by writers.py --integrate. Keep the page, preview clips and timing records in each
writer's own folder. The ordinary assembled build, layout check and join check still apply.
"""
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
from urllib.parse import unquote, urlsplit

from chapter_scope import selection
import joins_check
from writers import fingerprint

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools"))
from edit_files import exclusive, write_json


class Artwork(HTMLParser):
    """Actual media references, including CSS backgrounds. A filename printed on screen is not a load."""
    def __init__(self):
        super().__init__()
        self.files = set()
        self.in_style = False

    def add(self, value):
        value = value.strip().removeprefix("./").removeprefix("/")
        if value.startswith(("assets/stills/", "assets/media/")):
            self.files.add(unquote(urlsplit(value).path)[len("assets/"):])

    def css(self, text):
        for found in re.finditer(r"""url\(\s*(?:"([^"]+)"|'([^']+)'|([^)\s]+))\s*\)""", text, re.I):
            self.add(next(v for v in found.groups() if v))

    def handle_starttag(self, tag, attrs):
        self.in_style = tag == "style"
        for attr, value in attrs:
            if not value:
                continue
            if attr in {"src", "poster", "href", "xlink:href"}:
                self.add(value)
            elif attr == "style":
                self.css(value)
            elif attr == "srcset":
                for part in value.split(","):
                    if part.strip():
                        self.add(part.strip().split()[0])

    def handle_endtag(self, tag):
        if tag == "style":
            self.in_style = False

    def handle_data(self, data):
        if self.in_style:
            self.css(data)


def read_at_build(slot, source):
    """Artwork files a chapter reads itself while it is built, e.g. JSON.parse(fs.readFileSync(M + "order.json")).
    The page never names them, so without this the joined build stops on a missing file."""
    found = set()
    for line in source.splitlines():
        call = re.search(r"\breadFile(?:Sync)?\s*\(", line)
        if not call:
            continue
        for name in re.findall(r"""["'`]([^"'`]+)["'`]""", line[call.end():]):
            name = name.replace("\\", "/").rsplit("/", 1)[-1]
            if not name or any(c in name for c in "*?[]{}$"):
                continue
            hits = [p for kind in ("stills", "media") for p in (slot / "assets" / kind).rglob(name) if p.is_file()]
            if len(hits) == 1:
                found.add(hits[0].relative_to(slot / "assets").as_posix())
    return found


def integrate(home, names, assets=()):
    home = Path(home).absolute()
    full = home / "full"
    if full.resolve() != full or not full.is_dir() or not names:
        raise ValueError("expected a local project and at least one writer")
    if json.loads((full / "tools/video.json").read_bytes()).get("id") != home.name:
        raise ValueError("project and video.json have different IDs")
    with exclusive(home / ".writers.lock"):
        return _collect(home, full, names, assets)


def _collect(home, full, names, assets):
    changes, receipts, owners, required = {}, {}, {}, set(assets)
    existing = {int(p.stem.partition("-")[0]): p.stem for p in (full / "tools/sections").glob("*.mjs")
                if p.stem.partition("-")[0].isdigit()}
    for name in names:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", name) or name.casefold() in {s.casefold() for s in receipts}:
            raise ValueError(f"invalid or repeated copy suffix {name!r}")
        slot = home / f"full-{name}"
        state = slot / ".writer.json"
        if not state.is_file() or state.resolve() != state:
            raise ValueError(f"expected a prepared copy at {slot}")
        receipt = json.loads(state.read_bytes())
        if not isinstance(receipt, dict) or not isinstance(receipt.get("sections"), dict):
            raise ValueError(f"missing assignment for {slot}")
        data = selection(slot)
        checks = joins_check.check(home, writer=name)
        if checks["bad"] or checks["late"]:
            raise ValueError(f"resolve the joins in full-{name} first")
        for chapter in data["sections"]:
            stem = chapter["file"]
            number = int(stem.partition("-")[0])
            if number in owners or existing.get(number, stem) != stem:
                raise ValueError(f"conflicting assignment for {stem}")
            owners[number] = name
            rel = f"tools/sections/{stem}.mjs"
            old, new = fingerprint(full / rel), data["hashes"][rel]
            if old != new:
                if old != receipt["sections"][stem]:
                    raise ValueError(f"{stem} changed in full. Compare the edits before integrating.")
                changes[rel] = (slot / rel, old, new)
            receipt["sections"][stem] = new
            required.update(f"{name}:{path}" for path in read_at_build(slot, (slot / rel).read_text(encoding="utf8")))
        art = Artwork()
        for row in data["slices"]:
            art.feed((slot / "compositions" / (row["id"] + ".html")).read_text(encoding="utf8"))
        art.close()
        required.update(f"{name}:{path}" for path in art.files)
        receipts[name] = (state, receipt)

    # Include direct references and named dynamic dependencies. Leave unused experiments behind.
    for item in sorted(required):
        name, _, path = item.partition(":")
        parts = path.split("/")
        if (name not in receipts or len(parts) < 2 or parts[0] not in ("stills", "media")
                or any(not p or p in (".", "..") or any(c in p for c in "\\:\0") for p in parts)):
            raise ValueError("use --asset A:stills/name.webp or B:media/name.mp4")
        rel = "assets/" + path
        source = receipts[name][0].parent / rel
        old, new = fingerprint(full / rel), fingerprint(source)
        if rel in changes and changes[rel][2] == new:
            continue
        if not new or rel.casefold() in {p.casefold() for p in changes}:
            raise ValueError(f"missing or conflicting asset {item}")
        if old and old != new:
            raise ValueError(f"preserving existing asset {rel}. Give the new file a unique name.")
        if old is None:
            changes[rel] = (source, old, new)

    # Keep replaced sections outside full/ and the render identity. Every source and destination
    # is checked before the first replacement. A repeat of a completed import is a no-op.
    history = None
    with tempfile.TemporaryDirectory(prefix=".chapters-", dir=home) as scratch:
        stage = Path(scratch)
        for rel, (source, old, new) in changes.items():
            dest = stage / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, dest)
            if fingerprint(dest) != new or fingerprint(full / rel) != old:
                raise ValueError(f"{rel} changed during collection. Rebuild and check that chapter.")
            if old:
                if history is None:
                    history = Path(tempfile.mkdtemp(prefix="before-chapters-", dir=home))
                saved = history / rel
                saved.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(full / rel, saved)
                if fingerprint(saved) != old:
                    raise ValueError(f"{rel} changed while saving the previous copy")
        installed = []
        try:
            for rel, (source, old, new) in changes.items():
                target = full / rel
                if fingerprint(target) != old or fingerprint(source) != new:
                    raise ValueError(f"{rel} changed while integrating")
                target.parent.mkdir(parents=True, exist_ok=True)
                os.replace(stage / rel, target)
                installed.append(rel)
        except (OSError, ValueError):
            for rel in reversed(installed):
                _, old, new = changes[rel]
                if fingerprint(full / rel) == new:
                    if old:
                        os.replace(history / rel, full / rel)
                    else:
                        os.replace(full / rel, stage / rel)
            raise

    # The same writer can now do a correction without treating its previous pass as a rival edit.
    for state, receipt in receipts.values():
        if json.loads(state.read_bytes()) != receipt:
            write_json(state, receipt)
    return list(changes), history
