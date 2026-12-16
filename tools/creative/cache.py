"""Local mechanical work. Immutable products, validated bytes, one producer per key."""

import hashlib
import json
import os
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from edit_files import exclusive, media_revision, write_json


def fingerprint(path):
    h = hashlib.sha256()
    with path.open("rb") as src:
        for part in iter(lambda: src.read(1024 * 1024), b""):
            h.update(part)
    return h.hexdigest()


def stamp(path):
    # Includes Windows change time even when a replacement preserves the modification time.
    return tuple(media_revision(path))


def identity(path):
    before = stamp(path)
    value = fingerprint(path)
    if before != stamp(path):
        raise ValueError(f"input changed while reading {path}")
    return value, before


def run_ffmpeg(args, out):
    # No hardware decode/encode, speculative video renders, network inputs or shared project writes.
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-xerror",
        "-threads",
        "2",
        "-filter_threads",
        "1",
        "-protocol_whitelist",
        "file,pipe",
        *args,
    ]
    with out.open("wb") as stream:
        proc = subprocess.run(cmd, stdout=stream, stderr=subprocess.PIPE, check=False, timeout=7200)
    if proc.returncode or not out.stat().st_size:
        raise ValueError(
            "FFmpeg could not read source: "
            + (proc.stderr.decode(errors="replace")[-600:] or "no frame at this seek")
        )


def product(cache, recipe, suffix, produce, source, state):
    start = time.perf_counter()
    key = hashlib.sha256(json.dumps(recipe, sort_keys=True, allow_nan=False).encode()).hexdigest()
    base = cache / key[:2] / key
    target = base.with_suffix(suffix)
    proof = base.with_suffix(".json")
    with exclusive(base.with_suffix(".lock"), timeout=7200):
        wait = time.perf_counter() - start
        if stamp(source) != state:
            raise ValueError(f"input changed before preparation: {source}")
        try:
            record = json.loads(proof.read_bytes())
            hit = (
                record["key"] == key and target.stat().st_size > 0 and fingerprint(target) == record["sha256"]
            )
        except (OSError, ValueError, KeyError, TypeError):
            hit = False
        if not hit:
            with tempfile.TemporaryDirectory(dir=base.parent) as tmp:
                stage = Path(tmp) / target.name
                produce(stage)
                if (
                    not stage.stat().st_size
                    or stamp(source) != state
                    or (recipe.get("kind") == "screens-1" and identity(source) != (recipe["source"], state))
                ):
                    raise ValueError(f"input changed during preparation: {source}")
                record = {"key": key, "sha256": fingerprint(stage)}
                os.replace(stage, target)
                write_json(proof, record)
        if stamp(source) != state:
            raise ValueError(f"input changed during validation: {source}")
        return {
            "file": str(target),
            "reused": hit,
            "wait_s": round(wait, 4),
            "seconds": round(time.perf_counter() - start, 4),
            "sha256": record["sha256"],
        }


def batch(tasks, workers):
    """Run only code-owned, independent producers. Keep successes even if one input is missing."""
    if not 1 <= workers <= 4:
        raise ValueError("choose 1 to 4 CPU workers")
    results = {}
    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        running = {pool.submit(job): name for name, job in tasks.items()}
        for future in as_completed(running):
            name = running[future]
            error = future.exception()
            # Surface errors per job while letting interrupts propagate out of the batch.
            results[name] = {"error": str(error)} if isinstance(error, Exception) else future.result()
    return {"wall_s": round(time.perf_counter() - start, 4), "jobs": {k: results[k] for k in tasks}}
