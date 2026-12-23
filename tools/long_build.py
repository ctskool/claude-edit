"""Build a long-form project in a private folder beside it, then hand back only what changed.

`node tools/build.mjs` empties compositions/ and writes it again. A check, a second build or a render that reads
the same folder meanwhile sees half a build. A render now builds a snapshot of its own (tools and pages copied,
artwork linked), renders from that snapshot, and copies a page back only when its bytes differ, each in one step.
"""
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile
import time

from edit_evidence import sha
from edit_files import exclusive

SMALL = 8 * 1024 * 1024
OWN = {"compositions", "cards", "tools"}


def link(source, dest):
    """A folder link that needs no administrator. Remove it with unlink(), never through it."""
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(str(source), str(dest))
    else:
        os.symlink(source, dest, target_is_directory=True)


def junction(path):
    """Path.is_junction() needs Python 3.12."""
    return os.name == "nt" and os.lstat(path).st_reparse_tag == stat.IO_REPARSE_TAG_MOUNT_POINT


def unlink(folder):
    """Take the links out before the folder goes, so a clean-up can never reach the project's files."""
    folder = Path(folder)
    if not folder.is_dir():
        return
    for path in folder.iterdir():
        if path.is_symlink():
            path.unlink()
        elif junction(path):
            os.rmdir(path)


def snapshot(project, folder):
    """What a build reads and writes. Big folders it only reads (or adds named files to) are linked."""
    project, folder = Path(project), Path(folder)
    for path in project.iterdir():
        if path.is_symlink() or junction(path):
            raise ValueError(f"redirected folder in the project: {path}")
        if path.is_file():
            if path.stat().st_size <= SMALL:
                shutil.copy2(path, folder / path.name)
        elif path.name in ("tools", "cards"):
            shutil.copytree(path, folder / path.name, ignore=shutil.ignore_patterns("__pycache__"))
        elif path.name != "compositions" and not path.name.startswith("."):
            link(path, folder / path.name)
    (folder / "compositions").mkdir()
    (folder / "cards").mkdir(exist_ok=True)


def files(folder):
    """Everything the build owns in a snapshot. Never follows a link."""
    folder = Path(folder)
    found = {p.name: p for p in folder.iterdir() if p.is_file()}
    for name in OWN:
        root = folder / name
        found.update({p.relative_to(folder).as_posix(): p for p in root.rglob("*")
                      if p.is_file() and "__pycache__" not in p.parts})
    return found


def replace(source, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".build-", suffix=".tmp", dir=dest.parent)
    os.close(fd)
    try:
        shutil.copyfile(source, name)
        for delay in (0, .02, .05, .1, .3, .6):
            time.sleep(delay)
            try:
                os.replace(name, dest)
                return
            except PermissionError:
                if delay == .6:
                    raise
    finally:
        Path(name).unlink(missing_ok=True)


def node(folder, *args):
    return subprocess.run(["node", "tools/build.mjs", *args], cwd=folder, capture_output=True, text=True,
                          encoding="utf8", errors="replace")


def hand_back(folder, project, before):
    """Copy the pages and maps this build made. A tool or section edited meanwhile is left alone. Returns the names."""
    project, made, changed = Path(project), files(folder), []
    order = sorted(made, key=lambda name: (name == "index.html", name))
    for name in order:
        if name.startswith("compositions/") or before.get(name) != sha(made[name]):
            dest = project / name
            if not dest.is_file() or sha(dest) != sha(made[name]):
                replace(made[name], dest)
                changed.append(name)
    for path in (project / "compositions").glob("*.html"):
        if "compositions/" + path.name not in made:
            path.unlink()
            changed.append("compositions/" + path.name)
    return changed


def reel_scene(rows):
    """Any designed scene whose window stays put. The page around it is the same for all of them."""
    return next((s["id"] for s in rows or [] if (s.get("pg") or {}).get("moves") is False
                 and re.fullmatch(r"[\w-][\w.-]*", str(s.get("id")))), None)


def reel_page(folder, scene):
    """The page a reel of this project really is, from its own build. None when the project has no reel."""
    done = node(folder, "--reel=" + scene)
    page = Path(folder) / "index.html"
    return page.read_text("utf8") if not done.returncode and page.is_file() else None


def moving_pages(folder, rows, most=6):
    """{scene: the page that draws it with its face window moving, alone}. Few scenes need it; past `most` it costs more than it saves."""
    ids = [s["id"] for s in rows if (s.get("pg") or {}).get("moves")]
    tool = Path(folder) / "tools/build.mjs"
    if not ids or len(ids) > most or "--move-reel=" not in tool.read_text("utf8"):
        return {}
    pages = {}
    for sid in ids:
        done = node(folder, "--move-reel=" + sid)
        if not done.returncode:
            pages[sid] = (Path(folder) / "index.html").read_text("utf8")
    return pages


def lock(home):
    return exclusive(Path(home) / ".build.lock", timeout=120)
