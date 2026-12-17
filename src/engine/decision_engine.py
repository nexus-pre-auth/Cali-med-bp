"""
Decision Engine — Step 2: Intelligent Decision Mapping.

Orchestrates the full pipeline:
  1. Receives extracted ProjectConditions
  2. Runs RuleMatcher against HCAI dataset
  3. Returns prioritized MatchedViolation list
"""

from __future__ import annotations

from pathlib import Path

from src.parser.condition_extractor import ProjectConditions
from src.engine.rule_matcher import RuleMatcher, MatchedViolation
from src.engine.severity_scorer import Severity
import config


class DecisionEngine:
    """
    Core compliance decision engine.

    Usage
    -----
    engine = DecisionEngine()
    violations = engine.evaluate(conditions)
    """

    def __init__(self, rules_file: str | Path | None = None) -> None:
        rules_path = Path(rules_file) if rules_file else config.HCAI_RULES_FILE
        self._matcher = RuleMatcher(rules_path)

    def evaluate(self, conditions: ProjectConditions) -> list[MatchedViolation]:
        """
        Evaluate project conditions and return all applicable violations,
        sorted by severity (Critical first).

        Returns an empty list when the document did not establish enough
        conditions to support a review. Issuing comments from a document that
        states nothing but an occupancy type produces confident fabrications,
        which costs more credibility than silence does. Call `assess()` to get
        the reason alongside the result.
        """
        if not conditions.is_reviewable:
            return []
        return self._matcher.match(conditions)

    def assess(self, conditions: ProjectConditions) -> dict:
        """
        Evaluate, and report what the document supported.

        Keys: reviewable, established, missing, violations, reason.
        """
        reviewable = conditions.is_reviewable
        violations = self._matcher.match(conditions) if reviewable else []
        reason = None
        if not reviewable:
            reason = (
                "Insufficient document data for plan review. Established only: "
                f"{', '.join(conditions.established_signals) or 'nothing'}. "
                f"Missing: {', '.join(conditions.missing_signals)}. "
                "No comments issued — this document does not appear to be a "
                "reviewable construction document set."
            )
        return {
            "reviewable": reviewable,
            "established": conditions.established_signals,
            "missing": conditions.missing_signals,
            "violations": violations,
            "reason": reason,
        }

    def summary(self, violations: list[MatchedViolation]) -> dict:
        """Return a severity-count summary dict."""
        counts = {s.value: 0 for s in Severity}
        for v in violations:
            counts[v.severity.value] += 1
        return {
            "total": len(violations),
            "by_severity": counts,
            # Findings rest on a system/room/seismic trigger the document
            # stated. Verification items fired on occupancy alone and are not
            # evidenced — never report them as findings.
            "findings": sum(1 for v in violations if not v.is_verification_item),
            "verification_items": sum(1 for v in violations if v.is_verification_item),
        }
