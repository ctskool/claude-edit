#!/usr/bin/env python3
"""Sets up work/<id>/v2/editorial from this kit, so a new raw builds a project run.py accepts. README.md beside this file says what the builder writes next.

python templates/ivory/build_kit/new_project.py <id> [--from-plan] [--full-face] [--work <folder>]

Keeps existing sources and fills in missing files on a retry. Hard-links work/<id>/shared/* and the face and voice files, and falls back to a copy.
The kit's fonts and GSAP are copied on setup and win over any in shared/.
"""
import argparse, json, os, shutil, sys, tempfile
from pathlib import Path

KIT = Path(__file__).resolve().parent
sys.path.insert(0, str(KIT.parents[2] / "tools"))
from paths import project_root
SHORTS = project_root()
KIT_ASSETS = ("fonts", "vendor")  # the kit's own, so a project never depends on an older project's copies


def local_folder(folder):
    """Setup must never populate a linked project or assets directory elsewhere."""
    if folder.resolve() != folder.absolute():
        raise ValueError(f"setup destination is redirected: {folder}")
    folder.mkdir(parents=True, exist_ok=True)
    if folder.resolve(strict=True) != folder.absolute():
        raise ValueError(f"setup destination changed: {folder}")


def install_new(dst, write, *, required=False):
    """Expose a complete local file once. Another writer always keeps its work."""
    if not required and dst.is_file():
        return
    local_folder(dst.parent)
    with tempfile.TemporaryDirectory(dir=dst.parent, prefix=".kit-") as temp:
        staged = Path(temp) / "part"
        write(staged)
        if (dst.parent.resolve(strict=True) != dst.parent.absolute()
                or staged.resolve(strict=True) != staged or staged.parent.parent != dst.parent):
            raise ValueError(f"setup destination changed: {dst}")
        try:
            if os.name == "nt":
                # On Windows rename refuses replacement, including on drives without hard links.
                staged.rename(dst)
            else:
                os.link(staged, dst)
        except FileExistsError:
            if required or not dst.is_file():
                raise


def copy_missing(src, dst):
    install_new(dst, lambda stage: shutil.copy2(src, stage))


def link(src, dst):
    if dst.is_file():
        return
    local_folder(dst.parent)
    try:
        os.link(src, dst)
    except FileExistsError:
        if not dst.is_file():
            raise
    except OSError:
        copy_missing(src, dst)


def install_missing(source, folder, *, shared=False):
    """An interrupted first setup may have created only some of the files in a directory."""
    for path in sorted(source.rglob("*")):
        if not path.is_file() or "__pycache__" in path.parts:
            continue
        target = folder / path.relative_to(source)
        if shared:
            link(path, target)
        else:
            copy_missing(path, target)


def setup(root, full_face=False, *, from_plan=False):
    """root: the work/<id> folder. Returns the project folder, or raises ValueError with what is missing."""
    root = Path(root).absolute() if from_plan else Path(root).resolve()
    inputs = ["metadata.json", "words.json", "assets/face_half.mp4", "assets/voice.m4a"]
    if full_face:
        inputs.append("assets/face_full.mp4")
    if not from_plan:
        inputs.append("beats.json")
    missing = [n for n in inputs if not (root / n).is_file()]
    if missing:
        action = "finish the prepared media first" if from_plan else "run the spine and write beats.json first"
        raise ValueError(f"{root} is missing {', '.join(missing)}: {action} (short-build.md, section 3)")
    if from_plan:
        sys.path.insert(0, str(SHORTS / "tools"))
        from kit_plan import first_beats
        first_beats(root, full_face, install_new)
    project = root / "v2" / "editorial"
    local_folder(project)
    install_missing(KIT / "tools_local", project / "tools_local")
    install_missing(KIT / "project", project)
    meta = json.dumps({"id": f"{root.name}-editorial", "name": f"{root.name}-editorial"}, indent=2) + "\n"
    install_new(project / "meta.json", lambda stage: stage.write_text(meta, encoding="utf8", newline="\n"))
    for name in KIT_ASSETS:
        install_missing(KIT / "assets" / name, project / "assets" / name)
    for font in sorted((KIT / "looks").glob("*/fonts/*")):  # every look's fonts, so plan.json "look" can change without a second setup
        copy_missing(font, project / "assets" / "fonts" / font.name)
    for look_assets in sorted((KIT / "looks").glob("*/assets")):  # and every look's own images (looks/collage/assets/vox), for the same reason. Never over a file the project has
        install_missing(look_assets, project / "assets")
    shared = root / "shared"
    if shared.is_dir():
        for path in sorted(shared.iterdir()):
            if path.is_dir() and path.name not in KIT_ASSETS:
                install_missing(path, project / "assets" / path.name, shared=True)
    for name in ("face_half.mp4", "voice.m4a") + (("face_full.mp4",) if full_face else ()):
        link(root / "assets" / name, project / "assets" / name)
    return project


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("id")
    p.add_argument("--full-face", action="store_true", help="only when the run has allow_full_face true")
    p.add_argument("--from-plan", action="store_true",
                   help="first V3 kit setup only, derive a new beats.json from v2/editorial/plan.json")
    p.add_argument("--work", default=str(SHORTS / "work"))
    args = p.parse_args()
    try:
        if args.from_plan and (Path(args.id).name != args.id or args.id in ("", ".", "..")):
            raise ValueError("--from-plan expects a project ID")
        print(setup(Path(args.work) / args.id, args.full_face, from_plan=args.from_plan))
    except (ValueError, OSError) as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
