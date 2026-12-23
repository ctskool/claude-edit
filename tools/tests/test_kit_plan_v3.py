"""First-kit projection and word offsets on a retained take with a gap in source IDs."""
import copy
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "templates/ivory/build_kit")]
import editor_config
from edit_files import write_json
from kit_plan import word_problems
sys.modules.pop("new_project", None)          # both kits have one, and another test file may have loaded the other
import new_project


def snapshot(folder):
    return {p.relative_to(folder): (p.stat().st_mtime_ns, p.read_bytes())
            for p in folder.rglob("*") if p.is_file()}


@pytest.fixture
def fresh(tmp_path):
    home = tmp_path / "work/demo"
    plan = {"look": "charcoal", "bottom": "split", "allow_full_face": False, "allow_full_face_source": "template",
            "duration": 3.0, "cta_start": None, "cta_start_source": "No CTA",
            "beats": [{"id": "b01", "start": 0, "end": 3.0, "layout": "split",
                       "anchor": {"event_id": "b01.e1", "word_i": 1, "t": 1.0},
                       "copy": ["ink"], "assets": ["receipt.png"]}],
            "captions": {"chunks": [{"words": [0, 1, 2], "text": "one two three"}]},
            "composition_files": ["tools_local/build.py"], "custom": {"paper": 12}}
    write_json(home / "run.json", {"id": home.name, "editor": editor_config.resolve("short")})
    write_json(home / "metadata.json", {"duration": 3.0})
    words = [{"i": 0, "text": "one", "start": 0}, {"i": 2, "text": "two", "start": 1.0},
             {"i": 3, "text": "three", "start": 2.0}]
    write_json(home / "words.json", words)
    write_json(home / "v2/editorial/plan.json", plan)
    (home / "assets").mkdir()
    for name in ("face_half.mp4", "voice.m4a"):
        (home / "assets" / name).write_bytes(b"fixture")
    return home, plan, words


def test_initial_setup_derives_only_the_beat_contract_without_rewriting_input(fresh):
    home, plan, words = fresh
    before = snapshot(home)
    folder = new_project.setup(home, from_plan=True)
    after = snapshot(home)
    assert all(after[f] == val for f, val in before.items())
    assert (folder / "tools_local/build.py").is_file()
    assert json.loads((home / "beats.json").read_text()) == {
        k: v for k, v in plan.items() if k not in ("captions", "composition_files")}
    with pytest.raises(ValueError, match="already exists"):
        new_project.setup(home, from_plan=True)
    assert snapshot(home) == after
    assert not (home / "beat").exists()


def test_retry_after_setup_interruption_keeps_authored_files(fresh):
    home, plan, words = fresh
    folder = home / "v2/editorial"
    write_json(home / "beats.json", {"from": "a handmade contract"})
    (folder / "tools_local").mkdir()
    (folder / "tools_local/scenes.py").write_bytes(b"my work")
    (folder / "meta.json").write_bytes(b"{}")
    (folder / "CLAUDE.md").write_bytes(b"my handoff")
    before = snapshot(home)
    new_project.setup(home)
    after = snapshot(home)
    assert all(after[f] == val for f, val in before.items())
    assert (folder / "tools_local/timeline.js").is_file()
    assert (folder / "assets/vendor/gsap.min.js").is_file()
    assert (folder / "package.json").is_file()


@pytest.mark.parametrize("existing", ["beats.json", "beat/current.json", "beat/approvals/active.json",
                                      "v2/editorial/tools_local/owners.py", "bundle.json"])
def test_projection_leaves_existing_edit_alone(fresh, existing):
    home = fresh[0]
    write_json(home / existing, {"preserve": True})
    before = snapshot(home)
    with pytest.raises(ValueError):
        new_project.setup(home, from_plan=True)
    assert before == snapshot(home)


@pytest.mark.parametrize("issue", ["legacy", "wrong_id", "sky", "long", "duration", "face", "look", "missing_media"])
def test_projection_refuses_wrong_setup_or_unauthorized_face(fresh, issue):
    home, plan, words = fresh
    cfg = editor_config.resolve("short")
    if issue == "legacy":
        cfg = {}
    if issue == "sky":
        cfg = editor_config.resolve("short", look="sky")
    if issue == "long":
        cfg = editor_config.resolve("long")
    if issue == "duration":
        plan["duration"] = 3.2
    if issue == "face":
        plan["beats"][0]["layout"] = "full-face"
    if issue == "look":
        plan["look"] = "ivory"
    if issue == "missing_media":
        (home / "assets/voice.m4a").unlink()
    write_json(home / "run.json", {"id": "other" if issue == "wrong_id" else home.name, "editor": cfg})
    write_json(home / "v2/editorial/plan.json", plan)
    before = snapshot(home)
    with pytest.raises(ValueError):
        new_project.setup(home, from_plan=True)
    assert before == snapshot(home)


@pytest.mark.parametrize("bad", [-1, True, 3, 1.5, "1"])
def test_non_offsets_cannot_pick_the_wrong_word(fresh, bad):
    home, plan, words = fresh
    assert not word_problems(plan, words)
    plan["beats"][0]["anchor"]["word_i"] = bad
    plan["captions"]["chunks"][0]["words"] = [bad]
    original = copy.deepcopy(plan)
    messages = word_problems(plan, words)
    assert len(messages) == 2 and original == plan
    assert any("b01.e1.word_i" in row for row in messages)
    assert any("chunks[0]" in row for row in messages)


def test_gap_in_source_ids_points_to_actual_positions(fresh):
    home, plan, words = fresh
    plan["captions"]["chunks"][0] = {"words": [2], "text": "TWO"}
    assert "offsets [1]" in word_problems(plan, words)[0]
    plan["captions"]["chunks"][0] = {"words": [2], "text": "three"}
    assert word_problems(plan, words) == []
    plan["captions"]["chunks"][0] = {"words": [0, 2, 3], "text": "One two three"}
    write_json(home / "v2/editorial/plan.json", plan)
    with pytest.raises(ValueError, match=r"offsets \[0, 1, 2\]"):
        new_project.setup(home, from_plan=True)
    assert not (home / "beats.json").exists()


def test_event_and_cta_source_id_can_cross_check_an_in_range_offset(fresh):
    _, plan, words = fresh
    plan["beats"][0]["anchor"].update(word_i=2, source_word_id=2)
    plan["cta_start_source"] = {"word_i": 2, "source_id": 2}
    rows = word_problems(plan, words)
    assert len(rows) == 2 and all("array offset 1" in row for row in rows)
    plan["beats"][0]["anchor"]["word_i"] = 1
    plan["cta_start_source"]["word_i"] = 1
    assert word_problems(plan, words) == []


@pytest.mark.parametrize("fallback", [False, True])
def test_interrupted_copy_never_publishes_a_partial_kit_file(fresh, monkeypatch, fallback):
    home, _, _ = fresh
    folder = home / "v2/editorial"
    write_json(home / "beats.json", {"beats": []})
    authored = folder / "tools_local/my_scene.py"
    authored.parent.mkdir()
    authored.write_bytes(b"handmade")
    copy = new_project.shutil.copy2
    link = new_project.os.link
    source = (home / "assets/voice.m4a" if fallback else new_project.KIT / "tools_local/build.py")
    dest = folder / ("assets/voice.m4a" if fallback else "tools_local/build.py")

    def fail_copy(src, stage):
        if src == source:
            stage.write_bytes(b"only the first few bytes")
            raise OSError("disk full")
        return copy(src, stage)

    def no_link(src, target):
        if src == source:
            raise OSError("different volumes")
        return link(src, target)

    if fallback:
        monkeypatch.setattr(new_project.os, "link", no_link)
    monkeypatch.setattr(new_project.shutil, "copy2", fail_copy)
    with pytest.raises(OSError, match="disk full"):
        new_project.setup(home)
    assert not dest.exists()
    assert not list(home.rglob(".kit-*"))
    monkeypatch.setattr(new_project.shutil, "copy2", copy)
    new_project.setup(home)
    assert dest.read_bytes() == source.read_bytes()
    assert authored.read_bytes() == b"handmade"


def test_competing_writer_always_keeps_its_file(fresh, monkeypatch):
    home, _, _ = fresh
    target = home / "beats.json"

    def writer(stage):
        stage.write_bytes(b"from the kit")
        target.write_bytes(b"authored during setup")

    with pytest.raises(FileExistsError):
        new_project.install_new(target, writer, required=True)
    assert target.read_bytes() == b"authored during setup"
    assert not list(home.glob(".kit-*"))

    media = home / "voice.m4a"

    def arrive(src, dst):
        dst.write_bytes(b"arrived during link")
        raise FileExistsError

    monkeypatch.setattr(new_project.os, "link", arrive)
    new_project.link(home / "assets/voice.m4a", media)
    assert media.read_bytes() == b"arrived during link"


def test_removed_word_id_and_misplaced_quoted_cta(fresh):
    _, plan, words = fresh
    event = plan["beats"][0]["anchor"]
    event["source_word_id"] = 1  # removed in the cut
    plan.update(cta_start=1.0, cta_start_source={"word_i": 2, "quote": "Two three"})
    errors = word_problems(plan, words)
    assert len(errors) == 2 and any("array offset 1" in row for row in errors)
    assert any("source_word_id 1" in row for row in errors)
    event["source_word_id"] = 2
    plan["cta_start_source"]["word_i"] = 1
    assert word_problems(plan, words) == []
    plan["cta_start_source"]["word_i"] = 2
    plan["cta_start"] = 1.5  # custom timing alone is not proof
    assert word_problems(plan, words) == []
