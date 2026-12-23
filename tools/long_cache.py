"""Integrity records for completed charcoal slices and the pages inside a browser reel.

A V3 hit hashes the candidate bytes. Exact matches can reuse the measured frame count,
resolution and rate without launching ffprobe per hit. Original projects continue to
use their existing shape probes when a receipt is absent.
"""
import os
import time
from pathlib import Path
import re
import uuid

from cut_binding import v3
import file_proof
from edit_evidence import digest, output_record, read
from edit_files import write_json


WARM_DAYS = 3   # how long a reel rendered ahead waits for its chapter


def local(path):
    path = Path(path).absolute()
    if path.resolve() != path or path.is_symlink():
        raise ValueError(f"refusing a redirected slice cache path: {path}")
    return path


def sidecar(path):
    return local(path.with_suffix(".mp4.cache.json"))


def saved(path):
    try:
        return read(local(path))
    except ValueError:
        return None


def preserve(*paths):
    """Called only when a successful rebuild is about to replace suspect cache bytes."""
    keep = local(paths[0].parent / "unverified" / uuid.uuid4().hex)
    for path in paths:
        path = local(path)
        if path.exists():
            if not path.is_file():
                raise ValueError(f"file expected in cache: {path}")
            keep.mkdir(parents=True, exist_ok=True)
            os.replace(path, keep / path.name)
            print(f"kept previous cache entry at {keep / path.name}", flush=True)


def stamp(path):
    st = path.stat()
    return st.st_size, st.st_mtime_ns, st.st_ino


def valid_index(index):
    if not isinstance(index, dict):
        return False
    for row in index.values():
        if (not isinstance(row, list) or len(row) != 3 or not isinstance(row[0], str)
                or not re.fullmatch(r"[a-f0-9]{16}\.mp4", row[0])
                or type(row[1]) is not int or row[1] < 0 or type(row[2]) is not int or row[2] < 1):
            return False
    return True


class SliceCache:
    def __init__(self, store, scale, fps, probe):
        self.store = local(store)
        self.strict = v3(self.store.parents[1] / "raw")
        self.scale, self.fps, self.probe = scale, fps, probe
        self.shape = {"store": self.store.name, "scale": scale, "fps": fps, "schema": 1}
        self.hits = {}
        self.reels = local(self.store / "reels")
        self.index = local(self.store / "pages.json")
        self.checked_reels = {}

    def _record(self, path):
        """Validate metadata before using any cached name, frame offset or duration."""
        data = saved(sidecar(path))
        if not isinstance(data, dict):
            return None
        signature = data.pop("digest", None)
        if signature != digest(data):
            return None
        if (data.get("name") != path.name or type(data.get("frames")) is not int or data["frames"] <= 0
                or not data.get("sha256") or not data.get("size")
                or any(data.get(k) != value for k, value in self.shape.items())):
            return None
        pages = data.get("pages", {})
        if not valid_index(pages) or any(row[0] != path.name or row[1] + row[2] > data["frames"]
                                         for row in pages.values()):
            return None
        return data

    def _check(self, path):
        path = local(path)
        if not path.is_file() or not path.stat().st_size:
            return None
        meta = self._record(path)
        if not meta:
            if self.strict or sidecar(path).exists():
                return None
            before = stamp(path)
            measured = self.probe(path, self.scale, self.fps)
            return {"frames": measured, "stamp": before} if stamp(path) == before else None
        if path.stat().st_size != meta["size"]:
            return None
        before = stamp(path)
        if output_record(path)["sha256"] != meta["sha256"] or stamp(path) != before:
            return None
        return {**meta, "stamp": before}

    def hit(self, path, count):
        self.hits.pop(path, None)
        info = self._check(path)
        if not info or info["frames"] != count:
            return False
        self.hits[path] = info
        return True

    def publish(self, tmp, path, measured, *, pages=None):
        """The caller probed this freshly encoded file. Publish video first and proof last."""
        tmp, path = local(tmp), local(path)
        if tmp == path or path.parent not in (self.reels, self.store) or tmp.parent != self.store:
            raise ValueError("a fresh cache file must come from this render's staging area")
        if type(measured) is not int or measured < 1:
            raise ValueError("expected a measured frame count")
        if pages is not None and (path.parent != self.reels or not valid_index(pages)
                or any(row[0] != path.name or row[1] + row[2] > measured for row in pages.values())):
            raise ValueError("invalid reel page offsets")
        info = {**self.shape, **output_record(tmp), "name": path.name, "frames": measured}
        if pages is not None:
            info["pages"] = pages
        receipt = sidecar(path)
        if path.exists() or receipt.exists():
            preserve(path, receipt)
        with file_proof.Carry() as proof:
            proof.add(tmp)
            os.replace(tmp, path)
        write_json(receipt, info | {"digest": digest(info)})
        self.hits[path] = {**info, "stamp": stamp(path)}

    def adopt(self, old, path):
        """A checked slice found under an earlier name gets today's name too, so the next edit that changes only the
        earlier name still finds it."""
        tmp = self.store / f"_adopt-{path.name}"
        tmp.unlink(missing_ok=True)
        os.link(old, tmp)
        self.publish(tmp, path, self.hits[old]["frames"])

    def check_join(self, slices, proofs=()):
        """Refuse drift between cache selection and join. A final independently hashes every input."""
        for i, s in enumerate(slices):
            path = s["mp4"]
            info = self.hits.get(path)
            if not info or info["frames"] != s["frames"]:
                raise ValueError(f"no checked cache entry for {path.name}")
            if (stamp(path) != info["stamp"]
                    or (proofs and "sha256" in info and proofs[i]["sha256"] != info["sha256"])):
                raise ValueError(f"slice changed before join: {path.name}")

    def page_index(self):
        """Recover the advisory index from the immutable offset table of each reel."""
        self.previous = saved(self.index)
        self.broken = self.index.exists() and not valid_index(self.previous)
        pages = {} if self.strict or self.broken else dict(self.previous or {})
        for receipt in sorted(self.reels.glob("*.mp4.cache.json")):
            name = receipt.name.removesuffix(".cache.json")
            if not re.fullmatch(r"[a-f0-9]{16}\.mp4", name):
                continue
            path = local(self.reels / name)
            meta = self._record(path)
            if path.is_file() and meta:
                for key, row in meta.get("pages", {}).items():
                    # A scene kept twice at two lengths: the longer one holds every frame of the shorter.
                    if key not in pages or pages[key][0] == name or pages[key][2] < row[2]:
                        pages[key] = row
        self.pages = pages
        if self.strict and not self.broken and self.previous:
            # A full run keeps just the live pages. Additional valid pages can be re-indexed on demand.
            self.broken = any(pages.get(key) != row for key, row in self.previous.items())
        return pages

    def cached_page(self, key, count):
        item = self.pages.get(key)
        # A page is the same picture however long its scene stays up, so the first frames of a longer one will do.
        # (A page key that depends on the length, as the wide one does, can only meet its own length.)
        if not item or item[2] < count:
            return None
        name, start, _ = item
        path = local(self.reels / name)
        if name not in self.checked_reels:
            self.checked_reels[name] = self._check(path)
        info = self.checked_reels[name]
        if not info or info["frames"] < start + count:
            return None
        if "pages" in info and info["pages"].get(key) != item:
            return None
        return path, start

    def save_index(self):
        if self.previous != self.pages:
            if self.broken:
                preserve(self.index)
            write_json(self.index, self.pages)
            self.previous = dict(self.pages)
        self.broken = False

    def prune(self, live):
        """Clean only positively identified, intact reels. An untrusted index cannot delete files."""
        known = {row[0] for row in self.pages.values()}
        self.pages = {k: row for k, row in self.pages.items()
                      if k in live and local(self.reels / row[0]).is_file()}
        self.save_index()
        used = {row[0] for row in self.pages.values()}
        for name in known - used:
            path = local(self.reels / name)
            # Rendered ahead from a chapter copy (long_warm.py) that is not in this build yet.
            if path.with_suffix(".warm").exists() and time.time() - path.stat().st_mtime < WARM_DAYS * 86400:
                continue
            path.with_suffix(".warm").unlink(missing_ok=True)
            # A legacy index is only a hint. Never delete a reel with no byte proof.
            if self._record(path) and self._check(path):
                path.unlink()
                sidecar(path).unlink()
