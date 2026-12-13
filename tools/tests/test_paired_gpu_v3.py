"""Test GPU queue selection in disposable roots without acquiring any locks."""
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

TOOLS = Path(__file__).resolve().parents[1]


def checkout(root):
    (root / "work").mkdir(parents=True)
    (root / "tools").mkdir()
    (root / "tools/__init__.py").touch()
    shutil.copyfile(TOOLS / "gpu_lock.py", root / "tools/gpu_lock.py")
    return root


def probe(root, package=False):
    # Fresh interpreter with a different cwd, as in a thread started in another folder.
    code = ("import sys, json; sys.path.insert(0, sys.argv[1]); "
            + ("import tools.gpu_lock as g; " if package else "import gpu_lock as g; ")
            + "print(json.dumps([str(g.LOCK), str(g.WAITERS), g.owner()]))")
    return subprocess.run([sys.executable, "-I", "-B", "-c", code, str(root if package else root / "tools")],
                          cwd=root.parent, capture_output=True, text=True, timeout=10)


def test_standalone_gpu_helper_without_router(tmp_path):
    solo = checkout(tmp_path / "standalone")
    result = probe(solo)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == [str(solo / "work/.gpu-lock"), str(solo / "work/.gpu-lock-waiters"), None]


@pytest.mark.parametrize("package", [False, True])
def test_paired_helper_uses_the_original_queue_and_rejects_a_moved_pair(tmp_path, package):
    original = checkout(tmp_path / "original editor")
    v3 = checkout(tmp_path / "new editor")
    for name in ("editor_route.py", "editor_config.py", "editor_defaults.json", "run_state.py", "edit_files.py"):
        shutil.copyfile(TOOLS / name, v3 / "tools" / name)
    config = v3 / ".claude-edit-pair.json"
    pair = {"schema": 1, "legacy_root": original.as_posix(), "v3_root": v3.as_posix()}
    config.write_text(json.dumps(pair), encoding="utf8")
    queue = original / "work/.gpu-lock"
    queue.mkdir()
    (queue / "owner.json").write_text('{"who":"existing render"}', encoding="utf8")
    result = probe(v3, package)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == [str(queue), str(original / "work/.gpu-lock-waiters"), {"who": "existing render"}]
    config.write_text(json.dumps(dict(pair, v3_root=str(tmp_path / "elsewhere"))), encoding="utf8")
    failed = probe(v3, package)
    assert failed.returncode != 0 and "ValueError" in failed.stderr
    assert not list((v3 / "work").iterdir())
