"""
Guards against the two failure modes that made the engine fabricate comments:

1. Bare-substring keyword matching, which made "OR" match "for" and "ER"
   match "water", so every document reported an operating room and fired the
   room-triggered rules.
2. Issuing comments from a document that established almost no conditions.
"""
import pytest

from src.engine.decision_engine import DecisionEngine
from src.parser.condition_extractor import (
    ConditionExtractor,
    ProjectConditions,
    _match_keywords,
)


@pytest.fixture
def extractor():
    return ConditionExtractor()


# --------------------------------------------------------------------------
# 1. Keyword matching must respect word boundaries
# --------------------------------------------------------------------------

@pytest.mark.parametrize("text", [
    "Combine flour or butter. Bake for thirty minutes.",
    "The tenant shall water the lawn and report other damage.",
    "This applies to one or more of the available rooms.",
    "Either the owner or the contractor may order the work.",
])
def test_ordinary_prose_yields_no_rooms(extractor, text):
    c = ProjectConditions()
    extractor._extract_rooms(text, c)
    assert c.room_types == [], f"false room match in: {text!r}"


def test_lowercase_or_is_not_an_operating_room(extractor):
    c = ProjectConditions()
    extractor._extract_rooms("Sheets for review or resubmittal.", c)
    assert "OR" not in c.room_types


def test_real_room_references_still_match(extractor):
    c = ProjectConditions()
    extractor._extract_rooms("OR Suite plan. Operating room 3 and PACU shown.", c)
    assert "OR" in c.room_types
    assert "operating room" in c.room_types
    assert "PACU" in c.room_types


def test_phrase_matches_across_a_line_break(extractor):
    """Extracted PDF text wraps mid-phrase; the matcher must tolerate it."""
    c = ProjectConditions()
    extractor._extract_rooms("The isolation\nroom shall be negative pressure.", c)
    assert "isolation room" in c.room_types


def test_short_acronyms_are_case_sensitive():
    assert _match_keywords("the OR is clean", ["OR"]) == ["OR"]
    assert _match_keywords("one or the other", ["OR"]) == []


def test_lowercase_abbreviation_needs_word_boundary():
    assert _match_keywords("the lab bench", ["lab"]) == ["lab"]
    assert _match_keywords("rooms are available", ["lab"]) == []


# --------------------------------------------------------------------------
# 2. Document sufficiency gate
# --------------------------------------------------------------------------

def _thin() -> ProjectConditions:
    """What a five-page HCAI form yields: an occupancy and nothing else."""
    c = ProjectConditions()
    c.occupancy_type = "Acute Care Hospital"
    return c


def _full() -> ProjectConditions:
    c = ProjectConditions()
    c.occupancy_type = "Occupied Hospital"
    c.construction_type = "Type I-A"
    c.hvac_systems = ["air handling unit"]
    c.room_types = ["operating room"]
    c.seismic.seismic_zone = "D"
    return c


def test_thin_document_is_not_reviewable():
    c = _thin()
    assert c.established_signals == ["occupancy"]
    assert not c.is_reviewable


def test_full_document_is_reviewable():
    assert _full().is_reviewable


def test_engine_issues_no_violations_for_a_thin_document():
    assert DecisionEngine().evaluate(_thin()) == []


def test_engine_still_issues_violations_for_a_real_document():
    assert len(DecisionEngine().evaluate(_full())) > 0


def test_assessment_explains_the_refusal():
    result = DecisionEngine().assess(_thin())
    assert result["reviewable"] is False
    assert result["violations"] == []
    assert "Insufficient document data" in result["reason"]
    for missing in ("systems", "rooms", "seismic"):
        assert missing in result["reason"]


def test_assessment_is_quiet_when_the_document_is_reviewable():
    result = DecisionEngine().assess(_full())
    assert result["reviewable"] is True
    assert result["reason"] is None
