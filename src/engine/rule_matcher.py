"""
Rule Matcher — matches extracted project conditions against the HCAI rules dataset.

Each rule in hcai_rules.json has:
  {
    "id": "RULE-001",
    "discipline": "Infection Control",
    "trigger_occupancies": ["Occupied Hospital", "Acute Care Hospital"],
    "trigger_systems": [],           // empty = applies to all
    "trigger_rooms": [],
    "trigger_seismic_zones": [],
    "description": "...",
    "violation_template": "...",
    "fix_template": "...",
    "code_references": ["Title 24 Part 2 Section 420.3", "PIN 25-04"],
    "severity_override": null        // null = auto-scored
  }
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from src.parser.condition_extractor import ProjectConditions
from src.engine.severity_scorer import Severity, score_violation


@dataclass
class MatchedViolation:
    rule_id: str
    discipline: str
    severity: Severity
    trigger_condition: str
    description: str
    violation_text: str
    fix_text: str
    code_references: list[str] = field(default_factory=list)
    # Populated later by RAG layer
    ahj_comment: Optional[str] = None
    rag_citations: list[str] = field(default_factory=list)

    # What the match actually rests on.
    #
    # "condition" — a specific system, room or seismic trigger was matched, so
    #   the finding is grounded in something the document stated.
    # "occupancy" — the rule fired on occupancy type alone. The engine has NOT
    #   established the condition the comment describes, so this is a point to
    #   verify, not a violation to assert. RULE-008 claims corridor clear
    #   widths this way: true of every hospital, measured on none of them.
    #
    # Reports and generated comments must not present an occupancy-only match
    # as a finding. Asserting a violation the document never evidenced is what
    # loses a reviewer's trust in the whole output.
    basis: str = "condition"

    @property
    def is_verification_item(self) -> bool:
        return self.basis == "occupancy"


class RuleMatcher:
    """Loads HCAI rules and returns violations that apply to the given conditions."""

    def __init__(self, rules_file: str | Path) -> None:
        rules_path = Path(rules_file)
        if not rules_path.exists():
            raise FileNotFoundError(f"Rules file not found: {rules_file}")
        with open(rules_path) as f:
            self._rules: list[dict] = json.load(f)

    def match(self, conditions: ProjectConditions) -> list[MatchedViolation]:
        violations: list[MatchedViolation] = []

        for rule in self._rules:
            if not self._applies(rule, conditions):
                continue

            trigger = conditions.occupancy_type or "General Healthcare"
            description = rule.get("description", "")
            discipline  = rule.get("discipline", "General")

            # A rule with no system, room or seismic trigger matched on
            # occupancy alone, so nothing in the document evidences the
            # condition its text describes.
            has_specific_trigger = any(
                rule.get(key)
                for key in ("trigger_systems", "trigger_rooms", "trigger_seismic_zones")
            )
            basis = "condition" if has_specific_trigger else "occupancy"

            # Resolve severity
            if rule.get("severity_override"):
                severity = Severity(rule["severity_override"])
            else:
                severity = score_violation(
                    discipline=discipline,
                    trigger_condition=trigger,
                    code_section=" ".join(rule.get("code_references", [])),
                    description=description,
                )

            violations.append(
                MatchedViolation(
                    rule_id=rule["id"],
                    discipline=discipline,
                    severity=severity,
                    trigger_condition=trigger,
                    description=description,
                    violation_text=self._render(rule.get("violation_template", description), conditions),
                    fix_text=self._render(rule.get("fix_template", "Refer to code section."), conditions),
                    code_references=rule.get("code_references", []),
                    basis=basis,
                )
            )

        # Sort: Critical → High → Medium → Low
        violations.sort(key=lambda v: v.severity.order)
        return violations

    # ------------------------------------------------------------------
    def _applies(self, rule: dict, c: ProjectConditions) -> bool:
        # Occupancy filter
        occ_filter = rule.get("trigger_occupancies", [])
        if occ_filter and c.occupancy_type not in occ_filter:
            return False

        # System filter (any match = include)
        sys_filter = rule.get("trigger_systems", [])
        if sys_filter:
            all_systems = c.hvac_systems + c.plumbing_systems + c.electrical_systems + c.medical_gas_systems
            all_systems_lower = [s.lower() for s in all_systems]
            if not any(sf.lower() in all_systems_lower for sf in sys_filter):
                return False

        # Room filter
        room_filter = rule.get("trigger_rooms", [])
        if room_filter:
            rooms_lower = [r.lower() for r in c.room_types]
            if not any(rf.lower() in rooms_lower for rf in room_filter):
                return False

        # Seismic zone filter
        seismic_filter = rule.get("trigger_seismic_zones", [])
        if seismic_filter and c.seismic.seismic_zone not in seismic_filter:
            return False

        return True

    def _render(self, template: str, c: ProjectConditions) -> str:
        """Simple template substitution for rule text."""
        replacements = {
            "{occupancy}": c.occupancy_type or "the facility",
            "{construction_type}": c.construction_type or "the building",
            "{seismic_zone}": c.seismic.seismic_zone or "N/A",
            "{county}": c.county or "the county",
            "{city}": c.city or "the jurisdiction",
        }
        result = template
        for placeholder, value in replacements.items():
            result = result.replace(placeholder, value)
        return result
