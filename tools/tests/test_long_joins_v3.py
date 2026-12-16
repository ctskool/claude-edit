"""Long-form pilot and full join checks use the same real cut clock."""
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "templates/charcoal/build_kit"))
import joins_check as joins


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf8")


@pytest.fixture
def intro(tmp_path):
    raw = tmp_path / "raw"
    # 45.033 is printed to the operator. The true boundary is frame 1351, outside the pilot.
    save(raw/"edl.json", {"fps": 30, "keeps": [[0, 231], [400, 1520], [1600, 1749]]})
    save(raw/"cut_words.json", [["Listen", 0, .2, 0]])
    save(raw/"cuts.json", [{"big": True, "t": 7.7}, {"big": True, "t": 45.033}])
    save(tmp_path / "full/tools/slices.json", [{"frame0": 0, "frames": 231}, {"frame0": 231, "frames": 1120}])
    return tmp_path


def test_first_frame_outside_pilot_is_excluded_but_missing_final_sections_fail(intro):
    assert joins.check(intro, True) == dict(big=1, bad=[], late=[], joins=1, frames=1351, outside=1)
    assert joins.main([str(intro)]) == 2
    assert joins.main([str(intro), "--partial"]) == 0
    sl = intro / "full/tools/slices.json"
    save(sl, json.loads(sl.read_text()) + [{"frame0": 1351, "frames": 149}])
    assert joins.main([str(intro)]) == 0
    assert joins.check(intro)["big"] == 2


@pytest.mark.parametrize("file", ["edl.json", "cut_words.json", "cuts.json"])
def test_missing_cut_metadata_is_not_a_clean_result(intro, file):
    (intro / "raw" / file).unlink()
    assert joins.main([str(intro), "--partial"]) == 2


@pytest.mark.parametrize("first,bad,late", [(231, 0, 0), (222, 0, 0), (221, 1, 0), (232, 0, 1), (244, 1, 0)])
def test_boundary_and_twelve_frame_lateness_are_independent(intro, first, bad, late):
    save(intro / "full/tools/slices.json", {"slices": [{"frame0": 0, "frames": first},
                                                        {"frame0": first, "frames": 1351 - first}]})
    r = joins.check(intro, True)
    assert len(r["bad"]) == bad and len(r["late"]) == late
    assert joins.main([str(intro), "--partial"]) == int(bool(bad or late))


def test_60fps_half_frames_snap_forward_and_small_joins_are_checked(intro):
    save(intro / "raw/edl.json", {"fps": 60, "keeps": [[0, 61], [100, 139]]})
    save(intro / "raw/cuts.json", [{"big": False, "t": 1.017}])
    save(intro / "full/tools/slices.json", [{"frame0": 0, "frames": 32}, {"frame0": 32, "frames": 18}])
    r = joins.check(intro)
    assert r["big"] == 0 and r["late"][0][1:] == (31, 32)


def test_stale_ranges_missing_slices_and_malformed_joins_are_refused(intro):
    sl = intro / "full/tools/slices.json"
    save(sl, [{"frame0": 1, "frames": 1351}])
    with pytest.raises(ValueError, match="contiguous"):
        joins.check(intro, True)
    save(sl, [{"frame0": 0, "frames": 1351}])
    cuts = intro / "raw/cuts.json"
    save(cuts, [{"big": True, "t": 7.77}, {"big": True, "t": 45.033}])
    with pytest.raises(ValueError, match="join 1"):
        joins.check(intro, True)
    save(cuts, [])
    with pytest.raises(ValueError, match="cuts.json"):
        joins.check(intro, True)


def test_declared_film_after_spoken_cut_has_two_independent_boundaries(intro):
    tools = intro / "full/tools"
    save(tools / "retime.json", [[5, 1]])
    cfg = {"fps": 30, "dialogueEnd0": 49, "end0": 51}
    save(tools / "video.json", cfg)
    assert joins.check(intro, True)["frames"] == 1351
    path = tools / "slices.json"
    scenes = json.loads(path.read_text()) + [{"frame0": 1351, "frames": 149}, {"frame0": 1500, "frames": 60}]
    save(path, scenes)
    assert joins.check(intro) == dict(big=2, bad=[], late=[], joins=2, frames=1560, outside=0)
    for changes in ({"dialogueEnd0": 48}, {"dialogueEnd0": None}, {"end0": 50.9},
                    {"end0": 51.1}, {"dialogueEnd0": 51}, {"fps": 60}):
        save(tools / "video.json", {**cfg, **changes})
        assert joins.main([str(intro)]) == 2
    save(tools / "video.json", {"fps": 30, "end0": 51})
    assert joins.main([str(intro)]) == 2
    save(tools / "video.json", cfg)
    save(path, scenes[:2] + [{"frame0": 1351, "frames": 209}])
    with pytest.raises(ValueError, match="separate post-roll"):
        joins.check(intro)
