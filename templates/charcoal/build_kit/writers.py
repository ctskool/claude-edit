#!/usr/bin/env python3
"""Prepare or sync chapter copies. Only --integrate edits full/.

  python -B templates/charcoal/build_kit/writers.py work/<id> A=00-hook,01-start B=02-demo C=03-end
  python -B templates/charcoal/build_kit/writers.py work/<id> --sync A B C
  python -B templates/charcoal/build_kit/writers.py work/<id> --integrate A B --asset A:stills/hk-source.webp

Use section stems, including the chapter number. Only an owner's existing section files come
along. New ones start unwritten. Each copy has private art and preview directories.
Use --copy-assets to copy even the read-only media tracks. Choose fresh suffixes to restage.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile


TRACKS = ("assets/face.mp4", "assets/voice.m4a")
CLOCK = ("tools/video.json", "tools/retime.json", "tools/cut0.json", "tools/big0.json",
         "tools/holds.json", "assets/words.json")
SHARED = (*CLOCK, "tools/local.mjs", *TRACKS)


def fingerprint(path):
    if path.resolve() != path.absolute():
        raise ValueError(f"expected local file {path}")
    if not path.exists():
        return None
    if not path.is_file():
        raise ValueError(f"expected a regular file at {path}")
    result = hashlib.sha256()
    with path.open("rb") as src:
        for part in iter(lambda: src.read(1024 * 1024), b""):
            result.update(part)
    return result.hexdigest()


def split(specs):
    groups, numbers = {}, set()
    for spec in specs:
        name, _, stems = spec.partition("=")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", name) or name.lower() in {s.lower() for s in groups}:
            raise ValueError(f"invalid or repeated copy suffix {name!r}")
        groups[name] = stems.split(",")
        for stem in groups[name]:
            m = re.fullmatch(r"([0-9]+)-[\w-]+", stem)
            if not m:
                raise ValueError(f"expected section stem such as 00-hook, got {stem!r}")
            number = int(m[1])
            if number in numbers:
                raise ValueError(f"chapter {m[1]} assigned more than once")
            numbers.add(number)
    return groups


def compare_assignment(project, data):
    """Protect the lead's work. A changed idea is a cue to read the brief, never a creative veto."""
    path = project / ".writer.json"
    if not path.is_file():
        return
    receipt = json.loads(path.read_bytes())
    expected = receipt.get("sections") if isinstance(receipt, dict) else None
    if not isinstance(expected, dict):
        raise ValueError("missing writer assignment")
    for chapter in data["sections"]:
        stem = chapter["file"]
        if stem not in expected:
            raise ValueError(f"{stem} is outside this writer's assignment")
        rel = "tools/sections/" + stem + ".mjs"
        current = fingerprint(project.parent / "full" / rel)
        if current != expected[stem] and current != data["hashes"][rel]:
            raise ValueError(f"{stem} changed in full. Compare the edits before integrating.")
    if isinstance(receipt.get("lead"), dict) and any(
            receipt["lead"].get(rel) != stamp for rel, stamp in inputs(project.parent / "full").items() if rel in TRACKS):
        print("The lead's tracks changed. Run writers.py with --sync for active copies before still review.", file=sys.stderr)
    if receipt.get("brief") != fingerprint(project.parent / "BUILD-BRIEF.md"):
        print("Direction changed since setup. Read the latest brief and check affected connections.", file=sys.stderr)


def transfer(src, dst, link):
    if link:
        try:
            os.link(src, dst)
            return dst
        except OSError:
            pass
    return shutil.copy2(src, dst)


def stage_assets(source, dest, copy_assets):
    """Private asset paths for every writer. Only the lead's finished tracks can share bytes."""
    def copy(src, dst):
        link = not copy_assets and Path(src).relative_to(source.parent).as_posix() in TRACKS
        return transfer(src, dst, link)

    # The writer makes its own clips. Don't bring along render caches or in-flight encodes.
    def skip(root, names):
        if Path(root) != source:
            return set()
        return {"clips", "face.cut.mp4"} | {
            n for n in names if n.startswith(("face.before-", "voice.before-", "words.before-"))
        }

    shutil.copytree(source, dest, copy_function=copy, ignore=skip)
    for name in ("media", "stills"):
        (dest / name).mkdir(exist_ok=True)


def prepare(home, specs, *, copy_assets=False, stage=stage_assets):
    """stage(full/assets, <copy>/assets, copy_assets) fills the copy's artwork. tools/note_drafts.py brings only what one section shows."""
    groups = split(specs)
    home = Path(home).absolute()
    full, assets = home / "full", home / "full/assets"
    tools = full / "tools"
    for path in (home, full, assets, tools, tools / "sections"):
        if not path.is_dir() or path.resolve() != path:
            raise ValueError(f"expected a local project directory at {path}")
    for path in (tools / "build.mjs", tools / "kit.mjs", tools / "video.json", tools / "retime.json", assets / "words.json"):
        if not path.is_file() or path.resolve() != path:
            raise ValueError(f"missing local project input {path}")
    if json.loads((tools / "video.json").read_bytes()).get("id") != home.name:
        raise ValueError("project and video.json have different IDs")
    if b"Charcoal chapter selection" not in (tools / "build.mjs").read_bytes():
        raise ValueError("this copy predates selected checks. Keep its builder and use the existing manual split.")
    # Preflight the whole batch before creating the first directory.
    dirs = {key: home / f"full-{key}" for key in groups}
    for slot in dirs.values():
        if os.path.lexists(slot):
            raise ValueError(f"preserving existing {slot}. Choose a new suffix.")
    existing = list((tools / "sections").glob("*.mjs"))
    files = [p for p in tools.rglob("*") if p.is_file() and "sections" not in p.relative_to(tools).parts
             and "__pycache__" not in p.parts and p.name not in {"selection.json", "slices.json", "sections.json", "clips.json"}]
    files += [p for p in (full / "package.json", full / "hyperframes.json", full / "meta.json") if p.is_file()]
    for p in files + existing:
        if p.resolve() != p:
            raise ValueError(f"expected local source {p}")
    for root, subdirs, names in os.walk(assets):
        if Path(root) == assets and "clips" in subdirs:
            subdirs.remove("clips")
        if any((Path(root) / n).resolve() != Path(root) / n for n in subdirs + names):
            raise ValueError("writer setup requires local assets")
    for stems in groups.values():
        for stem in stems:
            for p in existing:
                if (p.stem.partition("-")[0].isdigit() and int(p.stem.partition("-")[0]) == int(stem.partition("-")[0])
                        and p.stem != stem):
                    raise ValueError(f"chapter already exists as {p.stem}. Use its current name.")
    shared = inputs(full)
    for key, slot in dirs.items():
        slot.mkdir()
        (slot / "compositions").mkdir()
        (slot / "tools/sections").mkdir(parents=True)
        sources = {stem: tools / "sections" / f"{stem}.mjs" for stem in groups[key]}
        receipt = dict(sections={name: fingerprint(p) for name, p in sources.items()},
                       brief=fingerprint(home / "BUILD-BRIEF.md"), copy_assets=copy_assets)
        for path in files + [p for p in sources.values() if p.is_file()]:
            dest = slot / path.relative_to(full)
            dest.parent.mkdir(exist_ok=True, parents=True)
            shutil.copy2(path, dest)
        stage(assets, slot / "assets", copy_assets)
        receipt.update(lead=shared, staged=inputs(slot))
        if inputs(full) != shared:
            raise ValueError("project refreshed during setup. Finish the media refresh and use fresh suffixes.")
        (slot / ".writer.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf8")
    return dirs


def inputs(folder):
    """Small timeline files by content, the two replace-only tracks by file identity."""
    stamps = {}
    for rel in SHARED:
        path = folder / rel
        if path.resolve() != path or (path.exists() and not path.is_file()):
            raise ValueError(f"expected local file {path}")
        if rel in TRACKS and path.is_file():
            s = path.stat()
            stamps[rel] = [s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns]
        else:
            stamps[rel] = fingerprint(path)
    return stamps


def sync(home, names):
    """Refresh only inputs owned by the lead. Never replace a chapter or a writer's artwork."""
    home = Path(home).absolute()
    if home.resolve() != home or not (home / "full").is_dir():
        raise ValueError("expected a local lead project")
    root = str(Path(__file__).resolve().parents[3] / "tools")
    if root not in sys.path:
        sys.path.insert(0, root)
    from edit_files import exclusive
    with exclusive(home / ".writers.lock"):
        return _sync(home, names)


def _sync(home, names):
    full = home / "full"
    latest = inputs(full)
    if not all(latest[r] for r in ("tools/video.json", "tools/retime.json", "assets/words.json")):
        raise ValueError("incomplete lead project. Finish the refresh first.")
    if json.loads((full / "tools/video.json").read_bytes()).get("id") != home.name:
        raise ValueError("project and video.json have different IDs")
    plan = {}
    with tempfile.TemporaryDirectory(prefix=".writer-sync-", dir=home) as stage:
        for label in names:
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", label) or label.lower() in {i.lower() for i in plan}:
                raise ValueError(f"invalid or repeated copy suffix {label!r}")
            slot = home / f"full-{label}"
            state = slot / ".writer.json"
            if not state.is_file() or state.resolve() != state:
                raise ValueError(f"expected a prepared local copy in {slot}")
            receipt = json.loads(state.read_bytes())
            if not isinstance(receipt, dict) or not all(isinstance(receipt.get(k), dict) and
                    set(receipt[k]) == set(SHARED) for k in ("lead", "staged")):
                raise ValueError(f"{slot} predates sync. Preserve that copy and sync manually.")
            old = inputs(slot)
            updates = [r for r in SHARED if receipt["lead"][r] != latest[r] or old[r] != receipt["staged"][r]]
            temp = Path(stage) / slot.name
            temp.mkdir()
            for rel in updates:
                if old[rel] is not None and old[rel] != receipt["staged"][rel] and old[rel] != latest[rel]:
                    # A previous attempt may have installed a physical copy before a file lock
                    # interrupted the rest. Compare bytes only on that exceptional retry.
                    if rel not in TRACKS or fingerprint(slot / rel) != fingerprint(full / rel):
                        raise ValueError(f"preserving a local change to {slot / rel}. Compare both versions.")
                if latest[rel] is not None:
                    (temp / rel).parent.mkdir(exist_ok=True)
                    transfer(full / rel, temp / rel, rel in TRACKS and not receipt["copy_assets"])
            plan[label] = (slot, receipt, updates, temp, old)
        if latest != inputs(full) or any(inputs(slot) != old for slot, _, _, _, old in plan.values()):
            raise ValueError("inputs changed during sync. Retry when the media refresh is complete.")
        for slot, receipt, updates, temp, old in plan.values():
            if not updates:
                continue
            # Invalidate the old map before replacing any input, even for a tracks-only update.
            selection = slot / "tools/selection.json"
            if selection.resolve() != selection:
                raise ValueError("expected local selection map")
            (temp / "expired").write_text("{}")
            os.replace(temp / "expired", selection)
            for rel in updates:
                if latest[rel] is not None:
                    os.replace(temp / rel, slot / rel)
                elif old[rel] is not None:
                    (temp / rel).parent.mkdir(exist_ok=True)
                    os.replace(slot / rel, temp / rel)
            receipt["lead"] = latest
            current = inputs(slot)
            receipt["staged"].update({rel: current[rel] for rel in updates})
            (temp / "receipt").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf8")
            os.replace(temp / "receipt", slot / ".writer.json")
    return {name: files for name, (_, _, files, _, _) in plan.items()}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("home", type=Path)
    parser.add_argument("groups", nargs="+", help="e.g. A=00-hook,01-start B=02-demo")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--copy-assets", action="store_true", help="use independent physical copies")
    mode.add_argument("--sync", action="store_true", help="bring an updated clock and tracks into existing slots, e.g. --sync A B")
    mode.add_argument("--integrate", action="store_true", help="collect checked selections into full when idle")
    parser.add_argument("--asset", action="append", default=[], help="a new file to collect, e.g. A:stills/subject.webp")
    args = parser.parse_args(argv)
    try:
        if args.integrate:
            from assemble_chapters import integrate
            files, history = integrate(args.home, args.groups, args.asset)
            if history:
                print(f"Previous versions in {history}")
            print(f"Collected {len(files)} file(s). Rebuild and check the assembled scope.")
            for rel in files:
                print(rel)
            return 0
        if args.asset:
            raise ValueError("--asset belongs with --integrate")
        if args.sync:
            for name, files in sync(args.home, args.groups).items():
                print(f"full-{name}: " + (", ".join(files) + ". Rebuild --sections." if files else "already current"))
            return 0
        slots = prepare(args.home, args.groups, copy_assets=args.copy_assets)
    except (OSError, ValueError, TypeError, KeyError, ArithmeticError) as error:
        print(f"Cannot process writer copies. {error}", file=sys.stderr)
        return 2
    print("Share the episode direction and spoken boundaries with all ready groups together.")
    for name, stems in split(args.groups).items():
        ids = ",".join(s.partition("-")[0] for s in stems)
        print(f"{slots[name]}  {', '.join(stems)}  node tools/build.mjs --sections={ids}")
    return 0


if __name__ == "__main__":
    sys.path.append(str(Path(__file__).resolve().parents[3] / "tools"))
    import timesheet
    timesheet.start()
    sys.exit(main())
