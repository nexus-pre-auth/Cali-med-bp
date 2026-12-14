"""
Condition Extractor — Step 1 of the compliance engine.

Parses raw document text to identify:
  - Facility / occupancy type  (e.g., Occupied Hospital, Surgery Center)
  - Mechanical / electrical / plumbing systems
  - Room types and their adjacency
  - Seismic design data (zone, SDS, SD1, Ip factor)
  - Construction type and sprinkler status
  - Project location (county, city) for local amendments
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

from src.parser.pdf_parser import ParsedDocument


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------

@dataclass
class SeismicData:
    seismic_zone: Optional[str] = None      # e.g. "D", "E"
    sds: Optional[float] = None             # Design spectral response Ss
    sd1: Optional[float] = None             # Design spectral response S1
    importance_factor: Optional[float] = None  # Ip
    site_class: Optional[str] = None        # A–F


@dataclass
class ProjectConditions:
    """Structured conditions extracted from project documents."""
    # Occupancy
    occupancy_type: Optional[str] = None        # e.g. "Occupied Hospital"
    facility_type: Optional[str] = None         # e.g. "Acute Care", "Clinic"
    licensed_beds: Optional[int] = None

    # Construction
    construction_type: Optional[str] = None     # e.g. "Type I-A"
    sprinklered: Optional[bool] = None
    building_height_ft: Optional[float] = None
    stories_above_grade: Optional[int] = None

    # Systems identified
    hvac_systems: list[str] = field(default_factory=list)
    plumbing_systems: list[str] = field(default_factory=list)
    electrical_systems: list[str] = field(default_factory=list)
    medical_gas_systems: list[str] = field(default_factory=list)

    # Rooms
    room_types: list[str] = field(default_factory=list)

    # Seismic
    seismic: SeismicData = field(default_factory=SeismicData)

    # Location
    county: Optional[str] = None
    city: Optional[str] = None
    state: str = "California"

    # Raw extraction confidence
    raw_snippets: dict[str, list[str]] = field(default_factory=dict)

    # -- Document sufficiency -------------------------------------------
    #
    # A plan review is only defensible if the document actually established
    # the conditions the comments rest on. Without this check the engine will
    # happily issue a Critical comment about operating-room pressurization
    # for a document that never mentioned an operating room, because some
    # rules trigger on occupancy alone. A real plan checker handed five pages
    # of a form would say "this isn't a drawing set" — so does this.

    MIN_SIGNALS_FOR_REVIEW = 3

    def evidence_summary(self) -> dict[str, bool]:
        """Which groups of project conditions the document actually established."""
        return {
            "occupancy": self.occupancy_type is not None,
            "construction": any(
                v is not None
                for v in (self.construction_type, self.stories_above_grade, self.building_height_ft)
            ),
            "systems": any(
                (self.hvac_systems, self.plumbing_systems,
                 self.electrical_systems, self.medical_gas_systems)
            ),
            "rooms": bool(self.room_types),
            "seismic": self.seismic.seismic_zone is not None or self.seismic.sds is not None,
        }

    @property
    def established_signals(self) -> list[str]:
        return [name for name, found in self.evidence_summary().items() if found]

    @property
    def missing_signals(self) -> list[str]:
        return [name for name, found in self.evidence_summary().items() if not found]

    @property
    def is_reviewable(self) -> bool:
        """True when enough conditions were established to support a review."""
        return len(self.established_signals) >= self.MIN_SIGNALS_FOR_REVIEW


# ---------------------------------------------------------------------------
# Extraction patterns
# ---------------------------------------------------------------------------

OCCUPANCY_PATTERNS = [
    (r"\boccupied\s+hospital\b", "Occupied Hospital"),
    (r"\bacute[\s-]care\b", "Acute Care Hospital"),
    (r"\bsurgical?\s+center\b", "Surgical Center"),
    (r"\bambulatory\s+surgery\b", "Ambulatory Surgery Center"),
    (r"\bclinic\b", "Clinic"),
    (r"\bskilled\s+nursing\b", "Skilled Nursing Facility"),
    (r"\blong[\s-]term\s+care\b", "Long-Term Care Facility"),
    (r"\boutpatient\b", "Outpatient Facility"),
    (r"\bemergency\s+department\b", "Emergency Department"),
    (r"\bpsychiatric\b", "Psychiatric Facility"),
    (r"\brehabilitation\b", "Rehabilitation Facility"),
]

# Drawings write the construction type as a bare "Type II-A" far more often than
# as "Construction Type: II-A". Requiring the words "construction type" meant the
# field was almost never extracted from real sheet text, which in turn starved the
# sufficiency gate of a signal it should have had.
CONSTRUCTION_TYPE_PATTERN = re.compile(
    r"\b(?:construction\s+)?type\s*[:\s]\s*([IVX]{1,3})\s*[-\s]\s*([AB])\b", re.I
)
NOT_SPRINKLERED_PATTERN = re.compile(
    r"(non[\s-]*sprinklered|not\s+sprinklered|unsprinklered|no\s+sprinkler)", re.I
)
SPRINKLER_PATTERN = re.compile(
    r"(fully?\s+sprinklered|NFPA\s+13\b|automatic\s+sprinkler)", re.I
)
HEIGHT_PATTERN = re.compile(r"building\s+height[:=\s]+(\d+(?:\.\d+)?)\s*(?:ft|feet)", re.I)
STORIES_PATTERN = re.compile(r"(\d+)[\s-]+stor(?:y|ies)\s+(?:above\s+grade)?", re.I)
BEDS_PATTERN = re.compile(r"(?:(\d+)[\s-]+(?:licensed\s+)?beds?|(?:licensed\s+)?beds?[:\s]+(\d+))", re.I)

SEISMIC_ZONE_PATTERN = re.compile(r"seismic\s+(?:design\s+)?(?:category|zone)[:\s]+([A-F])", re.I)
# Separators must include "=", because schedules and general notes write
# "SDS = 1.45" as often as "SDS: 1.45". The leading \b matters too: without it
# IP_PATTERN matched the "ip" inside "equip 1.0" and set an importance factor
# from a pipe schedule.
SDS_PATTERN = re.compile(r"\bS[Dd][Ss]\s*[:=]?\s*(\d+(?:\.\d+)?)", re.I)
SD1_PATTERN = re.compile(r"\bS[Dd]1\s*[:=]?\s*(\d+(?:\.\d+)?)", re.I)
IP_PATTERN = re.compile(r"\bI[Pp]\s*[:=]?\s*(\d+(?:\.\d+)?)", re.I)
SITE_CLASS_PATTERN = re.compile(r"site\s+class[:\s]+([A-F])", re.I)

HVAC_KEYWORDS = [
    "AHU", "air handling unit", "VAV", "heat pump", "chiller", "boiler",
    "exhaust fan", "supply fan", "DOAS", "dedicated outdoor air",
    # "isolation room" deliberately NOT listed here: it is a room, matched by
    # ROOM_TYPES. Listing it in both let one phrase light up two of the three
    # condition groups the sufficiency gate requires. Its HVAC concern is
    # already covered by the pressure and infection-control keywords below.
    "negative pressure", "positive pressure",
    "infection control", "HEPA filter", "MERV",
]

PLUMBING_KEYWORDS = [
    "medical gas", "oxygen", "vacuum", "compressed air", "nitrous oxide",
    "WAGD", "waste anesthesia", "sanitary", "storm drain", "hot water",
    "water heater", "backflow preventer", "eye wash", "emergency shower",
]

ELECTRICAL_KEYWORDS = [
    "generator", "essential electrical system", "EES", "critical branch",
    "life safety branch", "equipment branch", "UPS", "transfer switch",
    "ATS", "panelboard", "emergency power", "NFPA 99",
]

MEDICAL_GAS_KEYWORDS = [
    "oxygen manifold", "liquid oxygen", "LOX", "medical air compressor",
    "WAGD system", "vacuum pump", "gas outlet", "zone valve",
]

ROOM_TYPES = [
    "operating room", "OR", "procedure room", "ICU", "intensive care",
    "patient room", "patient care", "pharmacy", "laboratory", "lab",
    "radiology", "imaging", "MRI", "CT scan", "emergency room", "ER",
    "trauma room", "clean room", "sterile processing", "SPD", "CSSD",
    "soiled utility", "clean utility", "medication room", "nurse station",
    "isolation room", "negative pressure room", "NICU", "PACU",
    "recovery room", "waiting room", "toilet room", "shower room",
    "janitor closet", "electrical room", "mechanical room",
    "loading dock", "kitchen", "dietary", "laundry",
]

COUNTY_PATTERN = re.compile(
    r"(?:county\s+of\s+|)([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\s+county", re.I
)
CITY_PATTERN = re.compile(r"(?:city\s+of\s+)([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)", re.I)


# ---------------------------------------------------------------------------
# Keyword matching
# ---------------------------------------------------------------------------
#
# Keywords MUST be matched on word boundaries, never as bare substrings.
# A naked `keyword.lower() in text.lower()` test made "OR" match the word
# "for", "ER" match "water" and "lab" match "available" — so every document
# containing ordinary English reported an operating room, an emergency room
# and a laboratory, which in turn fired the room-triggered rules. A recipe
# scored an operating room. Keep this boundary-aware.

def _keyword_regex(keyword: str) -> re.Pattern:
    """
    Build a word-boundary matcher for one keyword.

    Short all-caps tokens (OR, ER, ICU, SPD) are matched case-SENSITIVELY:
    lowercase "or" and "er" are common English words, while the uppercase
    forms are the abbreviations drawings actually use. Everything else is
    case-insensitive, with flexible whitespace so phrases still match across
    a line break in extracted PDF text.
    """
    parts = [re.escape(tok) for tok in keyword.split()]
    pattern = r"\b" + r"\s+".join(parts) + r"\b"
    is_short_acronym = keyword.isupper() and len(keyword) <= 5
    return re.compile(pattern, 0 if is_short_acronym else re.I)


# Negation and scope cues.
#
# Construction documents are full of statements that a condition is ABSENT or
# out of scope: "no medical gas this area", "existing OR to remain, N.I.C.",
# "isolation room: none on this floor". Matching keywords without reading
# these turned every such note into a positive finding — and renovation work
# in occupied hospitals, which is most HCAI work, is annotated this way
# throughout. A negated match is recorded rather than silently dropped, so
# the report can show what was excluded and why.

NEGATION_CUES = re.compile(
    r"\b(?:no|not|non|none|without|excluded?|omit(?:ted)?|deleted?|removed?)\b"
    r"|\bn\s*/\s*a\b|\bn\.?\s*i\.?\s*c\.?\b",
    re.I,
)

# A clause that is itself only a scope disclaimer applies to the clause before
# it: "Existing operating room to remain. Not in scope of this permit."
SCOPE_DISCLAIMER = re.compile(
    r"^\s*(?:not\s+in\s+(?:scope|contract)|n\.?\s*i\.?\s*c\.?|no\s+change|"
    r"existing\s+to\s+remain|future\s+phase)\b",
    re.I,
)

_CLAUSE_SPLIT = re.compile(r"[.;\n]")
_NIC_ABBREV = re.compile(r"\bN\s*\.\s*I\s*\.\s*C\s*\.?", re.I)


def _clauses(text: str) -> list[tuple[str, bool]]:
    """
    Split text into clauses, each flagged as negated or not.

    Newlines separate clauses, because drawing notes are one per line. But a
    keyword phrase can also be split BY a newline in extracted PDF text
    ("isolation\\nroom"), so each adjacent pair of clauses is also offered as a
    bridged segment. A phrase found in a bridged segment is negated only if
    both halves are — and because an unnegated single clause is checked too,
    a genuine positive on its own line always wins.
    """
    # "N.I.C." would otherwise be shredded into " N", "I", "C" by the period
    # split, so the scope-disclaimer rule would never see it.
    text = _NIC_ABBREV.sub("NIC", text)
    raw = _CLAUSE_SPLIT.split(text)
    flags = [bool(NEGATION_CUES.search(c)) for c in raw]
    # Carry a standalone scope disclaimer back onto the preceding clause.
    for i, clause in enumerate(raw):
        if i and SCOPE_DISCLAIMER.match(clause):
            flags[i - 1] = True

    return [(c, f) for c, f in zip(raw, flags) if c.strip()]


def _bridged(clauses: list[tuple[str, bool]]) -> list[tuple[str, bool]]:
    """
    Adjacent clause pairs, for phrases a newline split mid-way.

    Used only as a fallback when a keyword matches no single clause, so a
    genuine positive on its own line is never overridden. A bridged segment
    counts as negated if either half is, which is the conservative reading
    when we cannot tell which line the phrase really belonged to.
    """
    return [
        (f"{clauses[i][0]} {clauses[i + 1][0]}", clauses[i][1] or clauses[i + 1][1])
        for i in range(len(clauses) - 1)
    ]


def _match_keywords_detailed(
    text: str, keywords: list[str]
) -> tuple[list[str], list[tuple[str, str]]]:
    """
    Return (confirmed, negated) keyword matches.

    `negated` holds (keyword, clause) pairs so the caller can report what was
    excluded. A keyword confirmed anywhere in the document stays confirmed
    even if another clause negates it — a drawing set may well contain both.
    """
    confirmed: list[str] = []
    negated: list[tuple[str, str]] = []
    parsed = _clauses(text)
    bridged = _bridged(parsed)
    for kw in keywords:
        rx = _keyword_regex(kw)
        hits = [(clause, is_neg) for clause, is_neg in parsed if rx.search(clause)]
        if not hits:
            # Phrase may be split by a line break; fall back to bridged pairs.
            hits = [(clause, is_neg) for clause, is_neg in bridged if rx.search(clause)]
        if not hits:
            continue
        if any(not is_neg for _, is_neg in hits):
            confirmed.append(kw)
        else:
            negated.append((kw, hits[0][0].strip()[:120]))
    return confirmed, negated


def _match_keywords(text: str, keywords: list[str]) -> list[str]:
    """Keywords that genuinely appear as whole words and are not negated."""
    return _match_keywords_detailed(text, keywords)[0]


# ---------------------------------------------------------------------------
# Extractor
# ---------------------------------------------------------------------------

class ConditionExtractor:
    """Extract structured project conditions from parsed documents."""

    def extract(self, doc: ParsedDocument) -> ProjectConditions:
        text = doc.full_text
        conditions = ProjectConditions()

        self._extract_occupancy(text, conditions)
        self._extract_beds(text, conditions)
        self._extract_construction(text, conditions)
        self._extract_seismic(text, conditions)
        self._extract_systems(text, conditions)
        self._extract_rooms(text, conditions)
        self._extract_location(text, conditions)

        return conditions

    # ------------------------------------------------------------------
    def _extract_occupancy(self, text: str, c: ProjectConditions) -> None:
        """
        Take the occupancy from the first non-negated clause that states one.

        "This project is NOT an occupied hospital" must not set the occupancy
        to Occupied Hospital — that single field decides whether several rules
        apply at all.
        """
        parsed = _clauses(text)
        negated: list[tuple[str, str]] = []
        for pattern, label in OCCUPANCY_PATTERNS:
            rx = re.compile(pattern, re.I)
            hits = [(clause, is_neg) for clause, is_neg in parsed if rx.search(clause)]
            if not hits:
                continue
            if any(not is_neg for _, is_neg in hits):
                c.occupancy_type = label
                return
            negated.append((label, hits[0][0].strip()[:120]))
        self._record_negated(c, negated)

    def _extract_beds(self, text: str, c: ProjectConditions) -> None:
        m = BEDS_PATTERN.search(text)
        if m:
            c.licensed_beds = int(m.group(1) or m.group(2))

        m = BEDS_PATTERN.search(text)
        if m:
            c.licensed_beds = int(m.group(1) or m.group(2))

    def _extract_construction(self, text: str, c: ProjectConditions) -> None:
        m = CONSTRUCTION_TYPE_PATTERN.search(text)
        if m:
            # Normalise "II a", "II - A" and "II-A" to a single canonical form.
            c.construction_type = f"Type {m.group(1).upper()}-{m.group(2).upper()}"

        # Check the negative first: "non-sprinklered" also contains "sprinkler".
        if NOT_SPRINKLERED_PATTERN.search(text):
            c.sprinklered = False
        elif SPRINKLER_PATTERN.search(text):
            c.sprinklered = True

        m = HEIGHT_PATTERN.search(text)
        if m:
            c.building_height_ft = float(m.group(1))

        m = STORIES_PATTERN.search(text)
        if m:
            c.stories_above_grade = int(m.group(1))

    @staticmethod
    def _number(pattern: re.Pattern, text: str) -> Optional[float]:
        """
        Parse one numeric field, returning None rather than raising.

        A malformed capture must never abort a review: an unparseable seismic
        value is a missing condition, which the sufficiency gate already knows
        how to handle, not a crash.
        """
        m = pattern.search(text)
        if not m:
            return None
        try:
            return float(m.group(1))
        except (TypeError, ValueError):
            return None

    def _extract_seismic(self, text: str, c: ProjectConditions) -> None:
        s = c.seismic
        m = SEISMIC_ZONE_PATTERN.search(text)
        if m:
            s.seismic_zone = m.group(1).upper()

        s.sds = self._number(SDS_PATTERN, text)
        s.sd1 = self._number(SD1_PATTERN, text)
        s.importance_factor = self._number(IP_PATTERN, text)

        m = SITE_CLASS_PATTERN.search(text)
        if m:
            s.site_class = m.group(1).upper()

    def _extract_systems(self, text: str, c: ProjectConditions) -> None:
        excluded: list[tuple[str, str]] = []
        for attr, keywords in (
            ("hvac_systems", HVAC_KEYWORDS),
            ("plumbing_systems", PLUMBING_KEYWORDS),
            ("electrical_systems", ELECTRICAL_KEYWORDS),
            ("medical_gas_systems", MEDICAL_GAS_KEYWORDS),
        ):
            confirmed, negated = _match_keywords_detailed(text, keywords)
            setattr(c, attr, confirmed)
            excluded += negated
        self._record_negated(c, excluded)

    def _extract_rooms(self, text: str, c: ProjectConditions) -> None:
        c.room_types, negated = _match_keywords_detailed(text, ROOM_TYPES)
        self._record_negated(c, negated)

    @staticmethod
    def _record_negated(c: ProjectConditions, negated: list[tuple[str, str]]) -> None:
        """Keep excluded matches auditable instead of discarding them."""
        if not negated:
            return
        bucket = c.raw_snippets.setdefault("negated", [])
        for keyword, clause in negated:
            entry = f"{keyword} — excluded, negated by: {clause!r}"
            if entry not in bucket:
                bucket.append(entry)

    def _extract_location(self, text: str, c: ProjectConditions) -> None:
        m = COUNTY_PATTERN.search(text)
        if m:
            c.county = m.group(1).strip()

        m = CITY_PATTERN.search(text)
        if m:
            c.city = m.group(1).strip()
