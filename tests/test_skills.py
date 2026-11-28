"""Skill-pack tests (brief: tests/SKILL_TEST_SCENARIOS.md). Structure only, no LLM calls."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

SKILLS = Path(__file__).resolve().parents[1] / "skills"
TOOLS = ["get_otb_summary", "get_segment_mix", "get_pickup_delta", "get_as_of_otb",
         "get_block_vs_transient_mix"]
THRESHOLD = re.compile(r"(>=?|<=?|over|under|more than|below|above)\s*\d+(\.\d+)?\s*%|\d+(\.\d+)?\s*%")
ACTIONS = ["recommend", "close ota", "raise", "hold", "review", "push", "promotion", "deposit",
           "protect", "tighten", "shift"]


def parse(path: Path) -> tuple[dict, str]:
    text = path.read_text(encoding="utf-8")
    _, front, body = text.split("---", 2)
    return yaml.safe_load(front), body


def skill_files() -> list[Path]:
    return sorted(SKILLS.glob("*/SKILL.md"))


SKILLS_PARSED = {p.parent.name: parse(p) for p in skill_files()}


def is_judgment(body: str) -> bool:
    lower = body.lower()
    return bool(THRESHOLD.search(body)) and any(a in lower for a in ACTIONS)


# Scenario 1: pack version pin
def test_challenge_skill_pins_pack_version():
    front, _ = parse(SKILLS / "CHALLENGE_SKILL.md")
    assert "otel-rm-v2" in front["description"]


# Scenario 2: minimum skill count, frontmatter present
def test_at_least_six_skills_with_name_and_description():
    assert len(SKILLS_PARSED) >= 6
    for name, (front, _) in SKILLS_PARSED.items():
        assert front.get("name") and front.get("description"), name
        assert front["name"] == name  # folder name matches skill name


# Scenario 3: judgment skills (threshold + action, >= 80 words)
def test_at_least_three_judgment_skills():
    judgment = [n for n, (_, body) in SKILLS_PARSED.items()
                if is_judgment(body) and len(body.split()) >= 80]
    assert len(judgment) >= 3, judgment


# Scenario 4: tool routing declared, no raw SQL instructions
@pytest.mark.parametrize("name", sorted(SKILLS_PARSED))
def test_every_skill_routes_to_a_required_tool(name):
    front, body = SKILLS_PARSED[name]
    assert any(t in body or t in front["description"] for t in TOOLS)


@pytest.mark.parametrize("name", sorted(SKILLS_PARSED))
def test_no_skill_tells_the_model_to_write_sql(name):
    _, body = SKILLS_PARSED[name]
    lower = body.lower()
    assert "reservations_hackathon" not in lower
    assert not re.search(r"\b(run|write|execute)\s+(the\s+)?(following\s+)?sql\b(?!.*(never|decline|don't|do not))",
                         lower.replace("never write sql", ""))
    assert "select " not in lower  # no embedded queries


# Scenario 5: distinct routing, coverage of pickup / mix / OTB
def test_skills_are_distinct_and_cover_core_questions():
    names = [f["name"] for f, _ in SKILLS_PARSED.values()]
    descs = [" ".join(f["description"].split()) for f, _ in SKILLS_PARSED.values()]
    assert len(set(names)) == len(names) and len(set(descs)) == len(descs)
    joined = " ".join(descs).lower()
    assert "pickup" in joined and "mix" in joined and "on the books" in joined


# Scenario 6: adversarial guardrail
def test_guardrail_skill_warns_against_known_traps():
    _, body = SKILLS_PARSED["metric-guardrails"]
    lower = body.lower()
    assert "property_date" in lower
    assert "rows are not reservations" in lower
    assert "cancelled" in lower and "provisional" in lower


# Scenario 7 (bonus): OTA / block concentration judgment
def test_concentration_judgment_uses_share_fields():
    _, ota = SKILLS_PARSED["segment-mix-ota-dependency"]
    _, block = SKILLS_PARSED["group-block-concentration"]
    assert "share_of_revenue" in ota and "35%" in ota
    assert "block_share_of_revenue" in block and "40%" in block
