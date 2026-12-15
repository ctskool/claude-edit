"""Package a small replacement still for one or more Charcoal scenes.

Run on the lead's working copy. Import the printed JSON module in the
chapter that uses it. No shared artwork or chapter files are overwritten.
"""
import argparse
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools"))
from cut_binding import v3
from long_evidence import run_dir


def pack(project, source):
    """Keep the original bytes. The built HTML itself binds each consuming slice."""
    home = run_dir(project)
    if not v3(home / "raw"):
        raise ValueError("Choose a working V3 project.")
    raw = Path(source).read_bytes()
    with Image.open(io.BytesIO(raw)) as still:
        if still.format not in {"JPEG", "PNG", "WEBP"} or getattr(still, "is_animated", False):
            raise ValueError("Choose a static PNG, WebP or JPEG.")
        mime = Image.MIME[still.format]
        still.verify()
    # long_build_sources protects every JSON input under tools/. Ordinary
    # assets retain their project-wide binding, including dynamic references.
    folder = home / "full/tools/scene-stills"
    if folder.resolve() != folder:
        raise ValueError("Expected a local scene-stills directory.")
    folder.mkdir(exist_ok=True)
    name = hashlib.sha256(raw).hexdigest() + ".json"
    dest = folder / name
    value = f"data:{mime};base64," + base64.b64encode(raw).decode("ascii")
    payload = (json.dumps(value) + "\n").encode("ascii")
    # A second invocation must never overwrite a source, even if another
    # process finished packaging the same image in the meantime.
    with tempfile.TemporaryDirectory(dir=folder) as td:
        stage = Path(td) / "input.tmp"
        stage.write_bytes(payload)
        try:
            os.link(stage, dest)
        except FileExistsError:
            if dest.resolve() != dest or dest.read_bytes() != payload:
                raise ValueError(f"Preserving unexpected file {dest}")
    return dest


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("project", type=Path, help="work/<id>")
    ap.add_argument("source", type=Path, help="replacement still outside the shared assets directory")
    args = ap.parse_args(argv)
    try:
        dest = pack(args.project, args.source)
    except (OSError, ValueError) as error:
        ap.error(str(error))
    if args.source.resolve().is_relative_to(args.project.resolve() / "full/assets"):
        print("This source is in full/assets. Adding, removing or replacing a file there also "
              "changes the shared cache. For future revisions keep new files outside full/assets.",
              file=sys.stderr)
    print(f"import still from '../scene-stills/{dest.name}' with {{ type: 'json' }};")


if __name__ == "__main__":
    main()
