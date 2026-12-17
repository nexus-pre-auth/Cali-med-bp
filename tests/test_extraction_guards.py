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


# --------------------------------------------------------------------------
# 3. Negation and scope cues
# --------------------------------------------------------------------------
#
# Renovation work in occupied hospitals is most of HCAI's caseload, and those
# drawings are annotated with absences throughout: "no medical gas this area",
# "existing OR to remain, N.I.C.". Reading those as positive findings produced
# Critical comments about rooms the project does not contain.

def _extract(text: str):
    from src.parser.pdf_parser import PDFParser
    return ConditionExtractor().extract(PDFParser().parse_text_input(text))


@pytest.mark.parametrize("text", [
    "There is no isolation room on this level.",
    "Isolation room: none on this floor.",
    "This project contains no isolation room.",
    "Isolation room excluded from this scope.",
])
def test_negated_rooms_are_not_reported(text):
    assert _extract(text).room_types == []


@pytest.mark.parametrize("text", [
    "Existing operating room to remain. Not in scope of this permit.",
    "Existing operating room to remain. N.I.C.",
    "Existing operating room to remain. NIC",
])
def test_trailing_scope_disclaimer_negates_the_previous_clause(text):
    assert _extract(text).room_types == []


def test_negated_occupancy_is_not_recorded():
    c = _extract("This project is NOT an occupied hospital.")
    assert c.occupancy_type is None
    assert not c.is_reviewable


def test_negated_systems_are_not_reported():
    assert _extract("No emergency power provided in this area.").electrical_systems == []


def test_exclusions_are_recorded_for_audit():
    c = _extract("There is no isolation room on this level.")
    negated = c.raw_snippets.get("negated", [])
    assert any("isolation room" in entry for entry in negated)


def test_a_positive_elsewhere_outweighs_a_negation():
    """A drawing set may legitimately state both an absence and a presence."""
    c = _extract("No isolation room on level 1. Level 2 has an isolation room.")
    assert "isolation room" in c.room_types


def test_a_positive_on_its_own_line_survives_a_negated_neighbour():
    c = _extract("No medical gas this area\nOperating room 3 renovation")
    assert "operating room" in c.room_types


def test_phrase_split_by_a_newline_is_still_negated():
    assert _extract("There is no isolation\nroom on this level.").room_types == []


# --------------------------------------------------------------------------
# 4. Sprinkler status must be able to be False
# --------------------------------------------------------------------------

@pytest.mark.parametrize("text,expected", [
    ("Fully sprinklered per NFPA 13.", True),
    ("Non-sprinklered construction, Type V-B.", False),
    ("Not sprinklered.", False),
    ("Unsprinklered existing building.", False),
    ("Type I-A construction.", None),
])
def test_sprinkler_status(text, expected):
    assert _extract(text).sprinklered is expected


# --------------------------------------------------------------------------
# 5. One phrase must not satisfy two condition groups
# --------------------------------------------------------------------------

def test_isolation_room_counts_as_a_room_not_a_system():
    """
    "isolation room" was listed in both ROOM_TYPES and HVAC_KEYWORDS, so one
    phrase supplied two of the three signals the sufficiency gate needs.
    """
    c = _extract("Isolation room shown on plan.")
    assert "isolation room" in c.room_types
    assert c.hvac_systems == []
    assert c.established_signals == ["rooms"]
    assert not c.is_reviewable


# --------------------------------------------------------------------------
# 6. Occupancy-only matches are verification items, not findings
# --------------------------------------------------------------------------

def test_occupancy_only_rule_is_flagged_for_verification():
    """
    RULE-008 asserts corridor clear widths but triggers on occupancy alone —
    true of every hospital, measured on none of them. It must not be
    presented as an evidenced finding.
    """
    violations = DecisionEngine().evaluate(_full())
    by_id = {v.rule_id: v for v in violations}
    assert "RULE-008" in by_id, "expected the occupancy-only rule to match"
    assert by_id["RULE-008"].basis == "occupancy"
    assert by_id["RULE-008"].is_verification_item


def test_condition_matched_rules_are_findings():
    for v in DecisionEngine().evaluate(_full()):
        if v.rule_id != "RULE-008":
            assert v.basis == "condition"
            assert not v.is_verification_item


def test_summary_separates_findings_from_verification_items():
    engine = DecisionEngine()
    violations = engine.evaluate(_full())
    s = engine.summary(violations)
    assert s["findings"] + s["verification_items"] == s["total"]
    assert sum(s["by_severity"].values()) == s["total"]
    assert s["verification_items"] >= 1


# --------------------------------------------------------------------------
# 7. Numeric and construction-type parsing
# --------------------------------------------------------------------------
#
# Found by scripts/evaluate.py: a legitimate drawing set was refused review
# because neither its construction type nor its SDS value parsed.

@pytest.mark.parametrize("text,expected", [
    ("Medical Office Building, Type II-A, fully sprinklered.", "Type II-A"),
    ("Construction Type: I-A.", "Type I-A"),
    ("Occupied Hospital, Type I-A construction", "Type I-A"),
    ("Type III - B building.", "Type III-B"),
    ("No construction type stated here.", None),
])
def test_construction_type_parsing(text, expected):
    """Drawings write a bare "Type II-A" far more often than "Construction Type:"."""
    assert _extract(text).construction_type == expected


@pytest.mark.parametrize("text,expected", [
    ("Seismic Design Category E, SDS = 1.45.", 1.45),
    ("SDS: 1.2.", 1.2),
    ("SDS=0.9", 0.9),
    ("No seismic values given.", None),
])
def test_sds_parsing_handles_equals_and_trailing_period(text, expected):
    """
    "[\\d.]+" swallowed the sentence-ending period, so float("1.45.") raised an
    unhandled ValueError that aborted the whole review.
    """
    assert _extract(text).seismic.sds == expected


def test_importance_factor_requires_a_word_boundary():
    """IP_PATTERN matched the "ip" inside "equip 1.0" and set Ip from a pipe note."""
    assert _extract("New equip 1.0 and pipe racks only.").seismic.importance_factor is None
    assert _extract("Ip = 1.5 for this component.").seismic.importance_factor == 1.5


def test_a_malformed_number_does_not_abort_the_review():
    """An unparseable value is a missing condition, never a crash."""
    c = _extract("SDS = . and SD1 = .. with Ip = ...")
    assert c.seismic.sds is None
    assert c.seismic.sd1 is None
