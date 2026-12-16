import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from collectors.video import SPEC  # noqa: E402

SKILL = ROOT / "skills" / "video-collector" / "SKILL.md"


def test_spec_matches_team_convention():
    for key in ("key", "status", "name", "description", "model", "skill_dir",
                "output_file", "system", "tools"):
        assert key in SPEC
    assert SPEC["key"] == "video"
    assert SPEC["status"] == "beta"
    assert SPEC["model"] == {"id": "claude-haiku-5-5", "effort": "medium"}
    assert (ROOT / SPEC["skill_dir"] / "SKILL.md").is_file()
    assert SPEC["output_file"] == "video.json"
    assert SPEC["description"].strip()


def test_skill_has_header_and_contract_terms():
    text = SKILL.read_text(encoding="utf-8")
    header = re.match(r"---\n(.*?)\n---\n", text, re.S)
    assert header
    assert re.search(r"^name: video-collector$", header.group(1), re.M)
    assert re.search(r"^description: \S.+$", header.group(1), re.M)
    for term in ("WINDOW_START", "WINDOW_END", "OUTPUT_PATH", "story_key", "also_seen_at"):
        assert term in text


def test_skill_documents_duration_verified_and_not_ai_related():
    text = SKILL.read_text(encoding="utf-8")
    assert '"duration_verified": true' in text
    assert "not_ai_related" in text
    assert "description" in text


def test_video_is_registered_as_beta():
    from collectors import registry
    assert "video" in registry.COLLECTORS
    assert registry.load_specs()["video"]["status"] == "beta"


def test_skill_step3_keeps_traction_order():
    text = SKILL.read_text(encoding="utf-8")
    steps = text.split("## Steps")[1].split("## Filters")[0]
    assert "views per hour" in steps
    assert "below_top_5" in steps
    assert "`score` is a reporting field and never changes order or selection" in steps
