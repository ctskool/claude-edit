"""How even a planned split is, read from his words before anybody writes."""
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "templates/charcoal/build_kit"), str(ROOT / "tools")]
import split_load as sl  # noqa: E402

SEGMENTS = [[0, "Hook"], [50, "What it costs"], [100, "Game A"], [200, "Game B"], [300, "Game C"], [400, "Verdict on C"], [420, "The winner"], [500, "How to start"]]


@pytest.fixture
def home(tmp_path):
    """600 s, two words a second."""
    h = tmp_path / "work/demo"
    (h / "raw").mkdir(parents=True)
    (h / "full/tools").mkdir(parents=True)
    (h / "raw/cut_words.json").write_text(json.dumps([[f"w{k}", k / 2, k / 2 + .4, k] for k in range(1200)]))
    (h / "full/tools/segments.json").write_text(json.dumps(SEGMENTS))
    (h / "facts.json").write_text(json.dumps({"reveals": [{"at": 430, "what": "the winner's name"}]}))
    return h


def test_words_and_reveals_make_the_load(home):
    v = sl.Video(home)
    assert v.load(100, 200) == (pytest.approx(sl.START + 200 * sl.WORD), 200, 0)
    assert v.load(420, 500) == (pytest.approx(sl.START + 160 * sl.WORD + sl.REVEAL), 160, 1)


def test_an_uneven_split_is_named_and_an_even_one_is_offered(home, capsys):
    assert sl.main([str(home), "A=00-hook", "B=01-cost@0:50", "C=02-games@1:40,03-winner@420", "D=04-start@8:20"]) == 0
    out = capsys.readouterr().out
    line = next(x for x in out.splitlines() if x.startswith("  C "))
    assert "HEAVY" in line and "1 reveal" in line and "02-games,03-winner" in line
    assert "UNEVEN" in out and "Most even for 4" in out and "Yours to decide" in out
    even = sl.Video(home).spread(4)
    loads = [sl.Video(home).load(a, b)[0] for a, b in zip(even, [*even[1:], 601])]
    assert max(loads) < 19 + .015 * 800 and set(even) <= {t for t, _ in SEGMENTS}


def test_an_even_split_is_left_alone(home, capsys):
    (home / "facts.json").unlink()
    assert sl.main([str(home), "A=00-a", "B=01-b@200", "C=02-c@400"]) == 0
    out = capsys.readouterr().out
    assert "Even enough" in out and "Most even" not in out and 'names no "reveals"' in out
    assert "COMPARED: the seam A|B at 3:20 goes through Game A, Game B, Game C\n" in out


def test_what_he_compares_is_shown_with_its_price_not_decided(home):
    v = sl.Video(home)
    (name, a, b, starts), = v.groups
    assert (name, a, b, starts) == ("Game A, Game B, Game C", 100, 420, [100, 200, 300])      # until the last segment that names C
    assert v.cut(200) == [(name, True)] and v.cut(400) == [(name, False)] and v.cut(100) == v.cut(420) == []
    whole = v.spread(4, whole=True)
    assert len(whole) == 4 and not any(v.cut(t) for t in whole)
    assert any(v.cut(t) for t in v.spread(6)) and v.spread(6, whole=True) is None


def test_the_lead_can_keep_a_stretch_together(home, capsys):
    assert sl.main([str(home), "--writers", "3", "--together", "0:50-8:20"]) == 0
    out = capsys.readouterr().out
    assert "0:50 to 8:20, kept together by you" in out and out.count("  mean ") == 2


def test_the_opening_is_the_shortest_stretch(home):
    v = sl.Video(home)
    for n in (2, 3, 4, 5):
        s = [*v.spread(n), 601]
        words = [v.load(a, b)[1] for a, b in zip(s, s[1:])]
        assert len(words) == n and words[0] == min(words)


def test_built_sections_bring_their_own_starts(home):
    with pytest.raises(ValueError, match="01-cost@m:ss"):
        sl.planned(home, ["A=00-hook", "B=01-cost"])
    copy = home / "full-B/tools"
    copy.mkdir(parents=True)
    (copy / "selection.json").write_text(json.dumps({"sections": [{"file": "01-cost", "start": 50.0, "end": 100}]}))
    assert sl.planned(home, ["A=00-hook", "B=01-cost"]) == {"A": [(0.0, "00-hook")], "B": [(50.0, "01-cost")]}
    with pytest.raises(ValueError, match="order"):
        sl.planned(home, ["A=01-cost", "B=00-hook"])


def test_a_project_without_segments_uses_his_sentences(home, capsys):
    (home / "full/tools/segments.json").unlink()
    (home / "raw/edit.txt").write_text("".join(f"[{t:7.2f}] || Sentence {t}.\n" for t in range(0, 600, 40)))
    assert sl.main([str(home), "--writers", "4"]) == 0
    assert "seams on sentence starts" in capsys.readouterr().out
    assert sl.main([str(home), "A=wrong"]) == 2


def test_the_pages_name_the_tool_and_one_rule_for_better_points():
    page = lambda rel: (ROOT / rel).read_text(encoding="utf8")
    assert "split_load.py work/<id> A=" in page(".claude/skills/claude-edit/long.md")
    for rel in ("templates/charcoal/build_kit/BUILD-BRIEF.md", "templates/charcoal/build_kit/REVIEW-BRIEF.md", ".claude/agents/scene-writer.md"):
        text = page(rel)
        assert ("at most three" in text or "three at most" in text) and ("free choice" in text or "yours to choose" in text)
        assert "one or two BETTER" not in text and "answers in a line why not" not in text
