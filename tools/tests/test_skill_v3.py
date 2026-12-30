"""Guard the shared, repo-local route and its install checks without calling a host."""
import json
from pathlib import Path
import re
import sys
import wave

ROOT = Path(__file__).resolve().parents[2]
CLAUDE = ROOT / ".claude/skills/claude-edit"
CODEX = ROOT / ".agents/skills/claude-edit-v3"
KIT = ROOT / "templates/ivory/build_kit"
sys.path.insert(0, str(ROOT / "tools"))
import doctor
import editor_config
import paths


def text(p):
    return p.read_text(encoding="utf-8-sig")


def test_hosts_share_one_canonical_router():
    for skill in (CODEX, CLAUDE):
        front = text(skill / "SKILL.md").split("---", 2)
        assert not front[0].strip()
        fields = dict(line.split(": ", 1) for line in front[1].strip().splitlines())
        assert fields["name"] == skill.name and 20 < len(fields["description"]) <= 1024
        if skill == CLAUDE:
            assert fields["disable-model-invocation"] == "true"
            assert "$ARGUMENTS" in front[2]
        else:
            assert set(fields) == {"name", "description"}
            links = re.findall(r"\]\(([^)]+SKILL.md)\)", front[2])
            assert [(skill / url).resolve() for url in links] == [CLAUDE / "SKILL.md"]
    assert CLAUDE.parents[2] == CODEX.parents[2] == ROOT
    assert (ROOT / "tools/project.py").is_file()


def test_local_routes_and_tools_are_present():
    pages = [*CLAUDE.rglob("*.md"), CODEX / "SKILL.md", *(ROOT / "docs/v3").rglob("*.md"),
             *(KIT / "looks").glob("*/LOOK.md"), ROOT / "templates/charcoal/CARD.md"]
    for page in pages:
        data = text(page)
        for url in re.findall(r"\]\(([^)]+)\)", data):
            if url.startswith(("https:", "http:", "mailto:", "#")):
                continue
            file = (page.parent / url.split("#")[0]).resolve()
            assert file.is_relative_to(ROOT) and file.is_file(), (page, file)
        if not page.is_relative_to(CLAUDE) or page.name in {"trials.md", "status.md"}:
            continue
        for source in re.findall(r"(?<![/:\w-])((?:templates|tools)/[\w/.-]+\.(?:py|js|mjs|md))\b", data):
            assert any((base / source).exists() for base in (ROOT, ROOT / "templates/charcoal/build_kit")), (page, source)


def test_brief_precedes_the_kit_and_both_media_hosts_keep_their_route():
    router = text(CLAUDE / "SKILL.md")
    direct = text(CLAUDE / "creative/direction.md")
    assert router.index("(creative/direction.md)") < router.index("(short-build.md)")
    assert "(editorial.md)" in router and "(application.md)" in router
    assert "before looking at the library" in direct and "No new artifact" in direct
    assert "Proof first" not in direct
    assert "post performance" in router
    variants = text(CLAUDE / "hook-variants.md")
    assert "1114-tools/" not in variants and "duplicate filter" not in variants
    assert "built-in image tool" in text(CODEX / "SKILL.md")
    assert 'codex exec --skip-git-repo-check -s workspace-write -c service_tier="ultrafast"' in text(CLAUDE / "intake.md")


def test_defaults_point_to_implementations_and_look_tables():
    assert editor_config.resolve("short")["look"] == "charcoal"
    assert editor_config.resolve("long")["template"] == "charcoal"
    assert editor_config.resolve("short")["allow_full_face"] is False
    for look in editor_config.looks():
        cfg = editor_config.resolve("short", look=look)
        card = KIT / "looks" / look
        if cfg["style"] == "editorial":
            if look != "ivory":
                assert (card / "look.css").is_file()
                if (card / "look.json").exists():
                    assert isinstance(json.loads(text(card / "look.json")).get("remap", {}), dict)
        else:
            assert (card / {"blueprint": "bp.py", "sky": "sky.py", "prism": "prism.py"}[cfg["style"]]).is_file()


def test_installation_uses_its_feature_interpreters_and_no_private_example_dependency(tmp_path):
    assert doctor.check_layout(ROOT).status == "PASS"
    assert paths.runtime_python(tmp_path, "matte") == sys.executable
    assert doctor.PACKAGES["scipy"][1] is False
    pin = json.loads(text(ROOT / "package.json"))["devDependencies"]["hyperframes"]
    assert pin == doctor.HF_PIN and pin in text(ROOT / "INSTALL.md")
    assert "scipy" in text(ROOT / "requirements.txt").splitlines()
    for role, folder in [("matte", ".venv-matte"), ("earshot", "_ext/earshot/.venv")]:
        binary = tmp_path / folder / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
        binary.parent.mkdir(parents=True)
        binary.write_bytes(b"never executed")
        assert Path(paths.runtime_python(tmp_path, role)) == binary


def test_sound_readiness_checks_the_actual_local_slice(tmp_path):
    sound = tmp_path / "templates/ivory/sfx"
    sound.mkdir(parents=True)
    (sound / "sfx.json").write_text(json.dumps({"sounds": {"one": {"file": "missing-original.wav"}}}))

    def state():
        return next(r.status for r in doctor.check_optional_assets(tmp_path) if r.name == "sound palette")

    assert state() == "WARN"
    (sound / "one.wav").write_bytes(b"bad bytes")
    assert state() == "WARN"
    for rate, status in ((16000, "WARN"), (48000, "PASS")):
        with wave.open(str(sound / "one.wav"), "wb") as w:
            w.setparams((1, 2, rate, 0, "NONE", ""))
            w.writeframes(b"\0" * 1024)
        assert state() == status
