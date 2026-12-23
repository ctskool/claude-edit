"""A lock folder without owner.json: its job died before signing. The queue waited on it for good (2026-12-23)."""
import json, os, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gpu_lock


def test_an_unsigned_lock_is_cleared_once_it_is_old(monkeypatch, tmp_path):
    lock = tmp_path / ".gpu-lock"; lock.mkdir()
    monkeypatch.setattr(gpu_lock, "LOCK", lock)
    assert not gpu_lock.unsigned() and lock.is_dir()            # just taken: about to be signed
    os.utime(lock, (time.time() - 120,) * 2)
    gpu_lock.take("next", os.getpid())
    assert gpu_lock.owner()["who"] == "next"


def test_a_signed_lock_is_never_cleared_as_unsigned(monkeypatch, tmp_path):
    lock = tmp_path / ".gpu-lock"; lock.mkdir()
    (lock / "owner.json").write_text(json.dumps({"who": "render", "pid": os.getpid()}))
    os.utime(lock, (time.time() - 120,) * 2)
    monkeypatch.setattr(gpu_lock, "LOCK", lock)
    assert not gpu_lock.unsigned() and (lock / "owner.json").is_file()
