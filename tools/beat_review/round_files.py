"""Restore a review round from its local content-addressed files, never an old absolute path."""
from contextlib import contextmanager
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import tempfile

from edit_evidence import digest, object_at, sha


def local(path):
    p = Path(path).absolute()
    if p.resolve() != p or p.is_symlink():
        raise ValueError(f"review history requires local files without links: {p}")
    return p


def destination(project, rel, home_files):
    if (not isinstance(rel, str) or not rel or "\\" in rel or ":" in rel or rel.startswith("/")
            or any(s in ("", ".", "..", ".git") or s.endswith((" ", ".")) for s in rel.split("/"))):
        raise ValueError(f"invalid path in review history: {rel!r}")
    parts = PurePosixPath(rel).parts
    if parts[0] == "home":
        if len(parts) != 2 or parts[1] not in home_files:
            raise ValueError(f"unexpected shared source in review history: {rel}")
        return local(project.parents[1] / parts[1])
    return local(project.joinpath(*parts))


def confirm_round(project, root, record):
    """A style shares the beat store with its siblings, never their authorship."""
    project = local(project)
    root = local(root)
    marker = record.get("style")
    if marker is not None:
        if marker != project.name:
            raise ValueError(f"this round belongs to {marker}, not {project.name}")
    elif len([p for p in project.parent.iterdir() if p.is_dir()]) != 1:
        raise ValueError("this legacy round has no style and multiple styles exist. Check the original project first.")
    manifest = record.get("manifest")
    if not isinstance(manifest, dict) or not manifest:
        raise ValueError("missing review manifest")
    if record.get("schema") == 3 and record.get("manifest_digest") != digest(manifest):
        raise ValueError("the review manifest changed")
    entry = record.get("entry") or {}
    if (not isinstance(entry, dict) or record.get("source") not in ("current", "last_attempt")
            or any(not record.get(k) or entry.get(k) != record[k] for k in ("stitched", "composition_rev", "lock_revision"))
            or entry.get("file_sha256") != record.get("picture_sha")
            or not re.fullmatch(r"[\w-][\w.-]*", record["stitched"])):
        raise ValueError("inconsistent review identity")
    marker = next((n for n in ("ownership.json", "engine.json") if n in manifest), None)
    if not marker:
        raise ValueError("the review manifest has no composition record")
    revision = object_at(blob(root, manifest[marker], marker))
    if revision.get("composition_rev") != record["composition_rev"]:
        raise ValueError("the restored sources describe a different picture")
    return local(root / "stitched" / record["stitched"] / "review.mp4")


def blob(root, h, rel):
    if not isinstance(h, str) or not re.fullmatch("[a-f0-9]{64}", h):
        raise ValueError(f"missing content digest for {rel}")
    path = local(root / "rounds" / "blobs" / h)
    if not path.is_file():
        raise ValueError(f"this round has lost {rel}")
    return path


@contextmanager
def replacement(project, root, manifest, held, home_files):
    """Stage every change before touching sources. Roll back even a failed pointer update."""
    if not isinstance(manifest, dict) or not manifest:
        raise ValueError("missing review manifest")
    project = local(project)
    root = local(root)
    if root != project.parents[1] / "beat":
        raise ValueError("foreign review history")
    writes, removes, destinations, seen = [], [], {}, {}
    for key in dict.fromkeys([*manifest, *held]):
        path = destinations[key] = destination(project, key, home_files)
        if path in seen or (key in held and local(held[key]) != path):
            raise ValueError(f"conflicting paths in review history: {key}")
        seen[path] = key
    verified = set()
    for key, h in manifest.items():
        source = blob(root, h, key)
        if h not in verified and sha(source) != h:
            raise ValueError(f"damaged review bytes for {key}")
        verified.add(h)
        if key not in held or sha(destinations[key]) != h:
            writes.append(key)
    removes = [key for key in held if key not in manifest]
    with tempfile.TemporaryDirectory(prefix="restore-", dir=local(root / "rounds")) as work:
        work = Path(work)
        staged = {}
        for i, key in enumerate(writes):
            tmp = staged[key] = work / f"next-{i}"
            shutil.copyfile(blob(root, manifest[key], key), tmp)
            if sha(tmp) != manifest[key]:
                raise ValueError(f"changed review bytes for {key}")
        moved = []
        try:
            for i, key in enumerate([*writes, *removes]):
                target = local(destinations[key])
                target.parent.mkdir(parents=True, exist_ok=True)
                backup = None
                if target.exists():
                    if not target.is_file():
                        raise ValueError(f"file expected at {target}")
                    backup = work / f"before-{i}"
                    os.replace(target, backup)
                moved.append((target, backup))
                if key in staged:
                    os.replace(staged[key], target)
            yield writes, removes
        except BaseException:
            for target, backup in reversed(moved):
                if backup is None:
                    target.unlink(missing_ok=True)
                else:
                    os.replace(backup, target)
            raise
