"""Read the current revision without opening (or creating) a store. No prose parsing."""
import hashlib
import json
import re
from pathlib import Path

OK = frozenset(("APPROVED", "PASS", "RECONCILED"))
FIELDS = ("file_sha256", "composition_rev", "lock_revision")


def read(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return default
    except ValueError as e:
        raise ValueError(f"cannot read {path}: {e}") from e


def object_at(path):
    obj = read(path, {})
    if not isinstance(obj, dict):
        raise ValueError(f"expected an object at {path}")
    return obj


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda: f.read(1024 * 512), b""):
            h.update(block)
    return h.hexdigest()


def digest(data):
    return hashlib.sha256(json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def inside(parent, rel):
    """Resolve only owned, relative paths. Old records often contain paths from a different checkout."""
    if not isinstance(rel, str) or not rel or Path(rel).is_absolute() or ":" in rel:
        raise ValueError(f"expected a relative path under {parent}")
    path = Path(parent) / rel
    if not path.resolve().is_relative_to(Path(parent).resolve()):
        raise ValueError(f"path leaves {parent}: {rel}")
    return path


def latest(home):
    for name in ("last_attempt", "current"):
        entry = object_at(home / "beat" / f"{name}.json").get("review")
        if not entry:
            continue
        if not isinstance(entry, dict) or not re.fullmatch("[a-f0-9]{64}", entry.get("file_sha256", "")):
            raise ValueError(f"bad review picture in {name}.json")
        for key in ("stitched", "composition_rev", "lock_revision"):
            if not re.fullmatch(r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]*", entry.get(key, "")):
                raise ValueError(f"bad {key} in {name}.json")
        return {k: entry[k] for k in FIELDS} | {
            "source": name, "status": entry.get("status"), "stitched": entry["stitched"]}
    return {}


def binds(record, pic, *, active=False):
    if not pic or not isinstance(record, dict):
        return False
    return all(pic.get(k) and record.get("approved_file_sha256" if k == "file_sha256" and not active else k)
               == pic[k] for k in FIELDS) and (active or record.get("result") in OK)


def picture_ok(record, pic):
    """Legacy partial approvals are bound to file bytes only. Newly written ones bind all fields."""
    if not pic or not isinstance(record, dict) or record.get("result") != "PICTURE_OK":
        return False
    if "composition_rev" in record or "lock_revision" in record:
        return binds({**record, "result": "APPROVED"}, pic)
    return record.get("approved_file_sha256") == pic.get("file_sha256")


def approval_of(home, pic):
    if not pic:
        return "none"
    folder = home / "beat/approvals"
    tag = pic["file_sha256"][:16]
    active = object_at(folder / "active.json")
    rec = object_at(folder / f"{tag}.json")
    if rec.get("result") == "FAIL":
        return "failed"
    if binds(active, pic, active=True) and binds(rec, pic):
        return "approved"
    for name in ("running", "reconcile", "blocked", "error"):
        if (folder / f"{name}-{tag}.json").is_file():
            return name
    partial = object_at(folder / f"picture-ok-{tag}.json")
    if picture_ok(partial, pic):
        return "picture_ok"
    return "inactive" if active or rec else "none"


def inputs(project, picture_sha, spec):
    """Match delivery to what Chase reviewed. Changes to a sound asset count even under the same name."""
    project = Path(project).resolve()
    home = project.parents[1]
    pic = latest(home)
    if not pic or pic["file_sha256"] != picture_sha or approval_of(home, pic) != "approved":
        raise ValueError("this picture no longer has an active matching approval")
    identity = {k: pic[k] for k in FIELDS}
    identity.update(style=project.name, spec=spec)
    for key, file in (("waivers", home / "waivers.json"), ("fixture", home / "fixture.json"),
                      ("sound_text", project / "sound.txt"), ("voice", project / "assets/voice.m4a"),
                      ("cue_stem", project / "assets/cues.wav")):
        if file.is_file():
            identity[key] = sha(file)
    if (project / "engine.json").is_file():
        marker = object_at(project / "engine.json")
        identity["look_spec"] = sha(local_spec(project, marker))
        identity["engine"] = digest(marker)
    if spec == "4k30" and (home / "assets/face_half_4k.mp4").is_file():
        identity["face_half_4k"] = sha(home / "assets/face_half_4k.mp4")
    if (project / "sound.json").is_file():
        import sound_mix
        identity["sound"] = sound_mix.sound_identity(project)
        if "engine" not in identity:
            import listening
            identity["mix"] = listening.mix_id(project, picture_sha, identity["sound"])
    return identity


def output_record(file):
    file = Path(file)
    before = file.stat()
    if before.st_size <= 0:
        raise ValueError("empty delivery")
    h = sha(file)
    after = file.stat()
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise ValueError("delivery changed during verification")
    return {"name": file.name, "size": after.st_size, "mtime_ns": after.st_mtime_ns, "sha256": h}


def check_output(path, receipt, verify):
    if not path.is_file() or not path.stat().st_size:
        return "missing"
    if receipt.get("name") != path.name or receipt.get("size") != path.stat().st_size:
        return "changed"
    if verify or receipt.get("mtime_ns") != path.stat().st_mtime_ns:
        return "verified" if sha(path) == receipt.get("sha256") else "changed"
    return "recorded"


# These are emitted by tools/build.mjs, even on the first pilot build.
_GENERATED_TIMING = ("faces.json", "tools/sections.json", "tools/clips.json", "tools/slices.json")


def long_build_sources(home):
    """Authored chapter inputs, including document text and layout read outside full/."""
    home = Path(home)
    full = home / "full"
    files = {}
    for p in (full / "tools").rglob("*"):
        key = p.relative_to(full).as_posix()
        # A writer's temporary selection never describes an assembled picture.
        if key == "tools/selection.json":
            continue
        if key not in _GENERATED_TIMING and p.is_file() and p.suffix in (".mjs", ".js", ".json", ".css", ".py", ".html"):
            files[key] = sha(p)
    for rel in ("assets/words.json", "hyperframes.json", "package.json"):
        if (full / rel).is_file():
            files[rel] = sha(full / rel)
    # A chapter can quote a Markdown report or map highlights from a JSON
    # pull. Either can change without changing the module that reads it.
    for p in (home / "docs").rglob("*"):
        if p.suffix.lower() in (".md", ".json", ".txt", ".html", ".csv", ".tsv") and p.is_file():
            rel = p.relative_to(home).as_posix()
            files["../" + rel] = sha(inside(home, rel))
    return files


def long_sources(home, *, before=None):
    """Fingerprint authored sources, generated clip recipes and voice. No video traversal."""
    full = Path(home) / "full"
    files = long_build_sources(home)
    if before is not None and files != before:
        raise ValueError("Source changed during chapter build. Rebuild the current chapters.")
    for rel in (*_GENERATED_TIMING, "assets/voice.m4a"):
        if (full / rel).is_file():
            files[rel] = sha(full / rel)
    return digest(files) if files else None


def local_spec(project, marker):
    """A copied custom look must be rebuilt locally before starting its Python entry point."""
    project = Path(project).resolve()
    name = marker.get("spec")
    if not isinstance(name, str) or not name:
        raise ValueError("engine.json names no spec file")
    spec = Path(name)
    if not spec.is_absolute():
        spec = project / spec
    spec = spec.resolve()
    if not spec.is_relative_to(project) or spec.suffix.lower() != ".py" or not spec.is_file():
        raise ValueError("engine spec must be a Python file in this project. Rebuild its local player first.")
    return spec


def output_base(project, spec, *, long=False):
    project = Path(project)
    name = project.parents[1].name
    if long:
        return name + "-final"
    if spec not in ("1080p30", "4k30", "4k60"):
        raise ValueError("unsupported export spec")
    return f"{name}_{project.name}_final" + ("" if spec == "1080p30" else "_" + spec)


REVISION = r"(?:_r(?:[2-9]|[1-9][0-9]+))?"


def recorded_file(project, final, *, long=False):
    """Resolve only this project's conventional output, even if a copied receipt names an old drive."""
    project = Path(project).resolve()
    name = str(final.get("file", "")).replace("\\", "/").split("/")[-1]
    base = output_base(project, final.get("spec", "1080p30"), long=long)
    if not re.fullmatch(re.escape(base) + REVISION + r"\.mp4", name):
        raise ValueError("delivery filename does not match project, style and export spec")
    folder = (project.parents[1] if long else project.parents[3]) / "out"
    if folder.resolve() != folder:
        raise ValueError("delivery folder points outside this checkout")
    return inside(folder, name)


def free_base(project, out, spec, *, renders=None):
    """Look at every output deliver.py refuses to overwrite, including a partial failed export."""
    stem = output_base(project, spec)
    renders = Path(renders) if renders is not None else Path(project) / "renders"
    if renders.resolve() != renders.absolute():
        raise ValueError("refuse a redirected render folder")
    out = Path(out)
    if out.resolve() != out.absolute():
        raise ValueError("refuse a redirected output folder")
    for n in range(1, 10000):
        base = stem if n == 1 else f"{stem}_r{n}"
        paths = [out / (base + suffix) for suffix in (".mp4", "-delivery.json", "-gates.json", "-sheet.jpg")]
        paths.append(out / "preview" / (base + "_preview.mp4"))
        paths.extend(renders / (base + suffix) for suffix in (".mix.wav", ".mux.mov", ".render.json", ".proxy-1080.mp4"))
        if not any(p.exists() or p.is_symlink() for p in paths):
            return base
    raise ValueError("too many delivery revisions. Check earlier outputs.")
