"""A stored hash is only as good as the evidence that nobody wrote to the file since."""
import json
import mmap
import os
from pathlib import Path
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import edit_evidence as evidence
import file_proof as proof

pytestmark = pytest.mark.skipif(os.name != "nt", reason="proofs need the Windows change journal; elsewhere every byte is read")


@pytest.fixture
def reads(tmp_path, monkeypatch):
    """Count real reads. Every other answer came from a proof."""
    monkeypatch.setenv(proof.SWITCH, str(tmp_path / "proofs"))
    monkeypatch.setattr(proof, "MIN", 0)
    seen, real = [], proof.read_all

    def read_all(path):
        seen.append(Path(path).name)
        return real(path)

    monkeypatch.setattr(proof, "read_all", read_all)
    probe = tmp_path / "probe"
    probe.write_bytes(b"x")
    if proof._state(probe) is None:
        pytest.skip("no change journal on this volume")
    return seen


def fresh(path, data=b"first picture"):
    path.write_bytes(data)
    return path


def test_one_read_then_reuse_through_every_name(tmp_path, reads):
    f = fresh(tmp_path / "a.mp4")
    want = proof.read_all(f)
    reads.clear()
    assert [evidence.sha(f) for _ in range(3)] == [want] * 3 and reads == ["a.mp4"]
    assert evidence.output_record(f)["sha256"] == want and reads == ["a.mp4"]


@pytest.mark.parametrize("how", ["overwrite", "same_time", "append", "replace", "alias", "mapped", "truncate_and_restore"])
def test_any_write_is_a_miss_even_with_size_and_time_restored(tmp_path, reads, how):
    f = fresh(tmp_path / "a.mp4")
    before, st = evidence.sha(f), f.stat()
    alias = tmp_path / "alias.mp4"
    if how in ("overwrite", "same_time"):
        f.write_bytes(b"other picture")
    elif how == "append":
        with f.open("ab") as h:
            h.write(b".")
    elif how == "replace":
        os.replace(fresh(tmp_path / "b.mp4", b"other picture"), f)
    elif how == "alias":
        os.link(f, alias)
        evidence.sha(f)
        with alias.open("r+b") as h:
            h.write(b"other")
    elif how == "mapped":
        with f.open("r+b") as h, mmap.mmap(h.fileno(), 0) as m:
            m[0:5] = b"other"
    else:
        with f.open("r+b") as h:
            h.truncate(3)
            h.write(b"zzz picture")
    if how != "append":
        os.utime(f, ns=(st.st_atime_ns, st.st_mtime_ns))
        assert (f.stat().st_size, f.stat().st_mtime_ns) == (st.st_size, st.st_mtime_ns) or how == "truncate_and_restore"
    reads.clear()
    after = evidence.sha(f)
    assert reads == ["a.mp4"] and after != before
    assert after == evidence.hashlib.sha256(f.read_bytes()).hexdigest()


def test_a_closed_memory_map_is_noticed_at_once(tmp_path, reads):
    """Without os.utime: setting the times back is a change of its own and would hide a miss here."""
    for n in range(5):
        f = fresh(tmp_path / f"{n}.mp4", os.urandom(300_000))
        before = evidence.sha(f)
        with f.open("r+b") as h, mmap.mmap(h.fileno(), 0) as m:
            m[1000:1005] = b"other"
        assert proof.known(f) is None
        after = evidence.sha(f)
        assert after != before and after == evidence.hashlib.sha256(f.read_bytes()).hexdigest()


def test_no_proof_beside_an_open_writer(tmp_path, reads):
    f = fresh(tmp_path / "a.mp4")
    evidence.sha(f)
    reads.clear()
    with f.open("r+b") as h:
        evidence.sha(f)
        h.write(b"other")
        h.flush()
        assert evidence.sha(f) == evidence.hashlib.sha256(b"other picture").hexdigest()
        assert len(reads) == 2
    evidence.sha(f)
    assert len(reads) == 3
    evidence.sha(f)
    assert len(reads) == 3


def test_a_write_during_the_read_is_never_remembered(tmp_path, reads, monkeypatch):
    f = fresh(tmp_path / "a.mp4")
    real = proof.read_all

    def slow(path):
        value = real(path)
        fresh(f, b"arrived late!")
        return value

    monkeypatch.setattr(proof, "read_all", slow)
    evidence.sha(f)
    monkeypatch.setattr(proof, "read_all", real)
    assert proof.known(f) is None
    assert evidence.sha(f) == evidence.hashlib.sha256(b"arrived late!").hexdigest()


def test_carry_follows_our_own_links_and_refuses_everybody_else(tmp_path, reads):
    f = fresh(tmp_path / "a.mp4")
    want = evidence.sha(f)
    final = tmp_path / "final.mp4"
    with proof.Carry() as c:
        c.add(f)
        os.link(f, tmp_path / "staged.mp4")
        c.stamp()
        assert proof.known(tmp_path / "staged.mp4") == want
        os.replace(tmp_path / "staged.mp4", final)
        with pytest.raises(PermissionError):
            final.open("r+b")
        f.unlink()
    reads.clear()
    assert evidence.sha(final) == want and not reads
    final.write_bytes(b"other picture")
    assert evidence.sha(final) != want and reads == ["final.mp4"]


def test_carry_survives_a_plain_move_to_another_folder(tmp_path, reads):
    """A candidate is moved, not linked. Windows closes its journal entry for that only at the end."""
    f = fresh(tmp_path / "a.mp4")
    want = evidence.sha(f)
    (tmp_path / "kept").mkdir()
    with proof.Carry() as c:
        c.add(f)
        os.replace(f, tmp_path / "kept/b.mp4")
    reads.clear()
    assert evidence.sha(tmp_path / "kept/b.mp4") == want and not reads


def test_carry_never_invents_a_proof(tmp_path, reads):
    f = fresh(tmp_path / "a.mp4")
    with proof.Carry() as c:
        c.add(f)
        c.add(tmp_path / "absent.mp4")
        assert not c.held
    assert proof.known(f) is None


def test_edited_or_foreign_proofs_are_ignored(tmp_path, reads):
    f = fresh(tmp_path / "a.mp4")
    want = evidence.sha(f)
    record, = (tmp_path / "proofs").glob("*.json")
    row = json.loads(record.read_text())
    for bad in (json.dumps(row | {"sha256": "0" * 64}), "{", "[]", json.dumps(row | {"layout": "0"})):
        record.write_text(bad)
        reads.clear()
        assert evidence.sha(f) == want and reads == ["a.mp4"]


def test_switch_off_small_files_and_other_file_systems_read_every_byte(tmp_path, reads, monkeypatch):
    f = fresh(tmp_path / "a.mp4")
    evidence.sha(f)
    monkeypatch.setenv(proof.SWITCH, "0")
    reads.clear()
    evidence.sha(f), evidence.sha(f)
    assert len(reads) == 2
    monkeypatch.setenv(proof.SWITCH, str(tmp_path / "proofs"))
    monkeypatch.setattr(proof, "MIN", 1000)
    evidence.sha(f), evidence.sha(f)
    assert len(reads) == 4
    monkeypatch.setattr(proof, "MIN", 0)
    monkeypatch.setattr(proof, "_state", lambda path: None)
    evidence.sha(f), evidence.sha(f)
    assert len(reads) == 6
    with pytest.raises(FileNotFoundError):
        evidence.sha(tmp_path / "absent")


def test_warm_reads_each_file_once_and_reports_nothing(tmp_path, reads):
    files = [fresh(tmp_path / f"{i}.mp4", bytes([i]) * 50) for i in range(9)]
    proof.warm([*files, *files, tmp_path / "absent.mp4"])
    assert sorted(reads) == sorted(f.name for f in files)
    reads.clear()
    assert [evidence.sha(f) for f in files] == [evidence.hashlib.sha256(f.read_bytes()).hexdigest() for f in files]
    assert not reads


def test_status_reread_ignores_proofs(tmp_path, reads):
    f = fresh(tmp_path / "a.mp4")
    code = ("import os, sys; sys.path.insert(0, sys.argv[1]); import project, file_proof; "
            "project.main(['status', 'absent-project', '--verify', '--reread']); print(file_proof.store())")
    out = subprocess.run([sys.executable, "-B", "-c", code, str(Path(proof.__file__).parent)], capture_output=True, text=True)
    assert out.stdout.strip() == "None", out.stderr
