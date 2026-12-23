"""Kit faults that cost a repeat: an empty first frame in a footage card, and segments written after the render."""
import json, re, subprocess, sys
from pathlib import Path

KIT = Path(__file__).resolve().parents[2] / "templates/charcoal/build_kit"
sys.path[:0] = [str(KIT), str(KIT.parents[2] / "tools")]


def test_a_footage_start_moves_only_when_its_first_picture_would_land_on_frame_two():
    line = re.search(r"^const onFrame = .*$", (KIT / "tools/build.mjs").read_text(encoding="utf8"), re.M)[0]
    want = {10: 10, 10.02: 10.02, 10.033: 10.033, 10.004: 10.029, 10.015: 10.029, 10.05: 10.063,
            51.667: 51.663, 0: 0, 938.167: 938.163}          # the last kind: rounded up past its own frame 1550
    out = subprocess.run(["node", "-e", f"{line}\nconsole.log(JSON.stringify({list(want)}.map(onFrame)))"], capture_output=True, text=True, check=True)
    assert json.loads(out.stdout) == list(want.values())


def test_a_moved_start_gets_its_own_key():
    text = (KIT / "tools/build.mjs").read_text(encoding="utf8")
    assert "t0: onFrame(" in text and 'key: moved ? crypto' in text


def test_a_screen_card_stands_still_unless_asked():
    text = (KIT / "tools/kit.mjs").read_text(encoding="utf8")
    assert "push = [50, 50, 1], enter" in text and 'push[2] === 1 ? ""' in text
