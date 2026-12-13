"""Read-only selection between two local Claude Edit installations.

Run without a project for a new edit, or give an existing edit ID to resume it.
A standalone V3 checkout needs no configuration. Only the installed pair uses this CLI.
"""
import argparse
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ".claude-edit-pair.json"


def legacy_root(root):
    """Only trust an explicit, local pairing that belongs to this installation."""
    root = Path(root).resolve()
    path = root / CONFIG
    if not path.exists() and not path.is_symlink():
        return None
    if path.resolve() != path or not path.is_file():
        raise ValueError(f"Unexpected editor configuration path: {path}")
    obj = json.loads(path.read_text(encoding="utf-8-sig"))
    if (not isinstance(obj, dict) or obj.get("schema") != 1
            or not all(isinstance(obj.get(k), str) for k in ("legacy_root", "v3_root"))
            or Path(obj["v3_root"]) != root):
        raise ValueError(f"Wrong or invalid editor pair: {path}")
    old = Path(obj["legacy_root"])
    if not old.is_absolute() or old.is_relative_to(root) or root.is_relative_to(old):
        raise ValueError(f"Editors must be in separate local directories: {path}")
    for base in (root, old):
        work = base / "work"
        lock = base / "tools/gpu_lock.py"
        if (not work.is_dir() or work.resolve() != work or not lock.is_file()
                or lock.resolve() != lock):
            raise ValueError(f"Missing or redirected editor installation: {base}")
    return old


def project(root, name):
    if __package__:
        from . import editor_config, run_state
    else:
        import editor_config
        import run_state
    # Some older study folders predate run IDs and start with an underscore.
    # Their existing sources remain accessible. New IDs still use run_state's validator.
    if re.fullmatch(r"_[A-Za-z0-9][A-Za-z0-9_-]*", name):
        home = Path(root) / "work" / name
    else:
        home = run_state.run_home(root, name)
    if (home.resolve() != home or home.is_symlink()
            or re.fullmatch(r"CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9]", name, re.I)
            or editor_config.frozen_id(name) or (home / "bundle.json").exists()):
        raise ValueError(f"Use the working project ID, never a link, device or frozen final: {name}")
    return home


def protect_new(root, name):
    """A development checkout has no pairing. A daily install reserves both namespaces."""
    old = legacy_root(root)
    if old is not None and project(old, name).exists():
        raise ValueError(f"{name} already exists in {old / 'work'}. Resume it there or use a fresh ID.")


def route(root, name=None):
    root = Path(root).resolve()
    old = legacy_root(root)
    if old is None:
        raise ValueError(f"This is a standalone checkout. No paired editor configured in {root}.")
    selected = root
    if name is not None:
        matches = [p for p in (project(old, name), project(root, name)) if p.exists()]
        if not matches:
            raise ValueError(f"No existing project named {name} in either editor. Check the ID before resuming.")
        if len(matches) != 1:
            raise ValueError(f"Both editors contain {name}. Use the exact original project path before continuing.")
        home = matches[0]
        if not home.is_dir() or not any((home / k).exists() for k in
                                         ("run.json", "RUN.md", "v2", "raw", "full", "beats.json")):
            raise ValueError(f"No edit record in {home}. For a new video use this as source material with a fresh ID.")
        selected = home.parents[1]
    return {"editor": "v3" if selected == root else "legacy",
            "root": selected.as_posix(),
            "project": (selected / "work" / name).as_posix() if name is not None else None}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("id", nargs="?", help="existing edit ID, omit for a new edit")
    args = parser.parse_args(argv)
    try:
        print(json.dumps(route(ROOT, args.id)))
    except (OSError, ValueError) as error:
        print(f"Could not select an editor: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
