#!/usr/bin/env python3
"""
Evaluation harness for the HCAI compliance engine.

Runs every labelled case in eval/cases.json through the real extraction and
decision pipeline and reports, per category:

  - whether the sufficiency gate agreed with the label
  - whether every rule that should have fired did fire   (recall)
  - whether any rule that must NOT fire did fire         (false positives)

WHAT THIS MEASURES, AND WHAT IT DOES NOT

This measures engine behaviour against known inputs: does it fire the rules its
own rule set says it should, stay silent where a condition is absent or negated,
and refuse documents that establish too little. That is a real, reproducible
claim and it is the one to make.

It does NOT measure agreement with real HCAI plan reviewers. That needs a corpus
of real plan review comments paired with the drawings that produced them. Until
that exists, no number from this harness may be presented as "accuracy against
HCAI".

Exit code is 0 when there are no false positives and no gate errors, else 1 —
false positives and wrongly-reviewed documents are the failures that cost
credibility in front of a customer.

Usage:
    python scripts/evaluate.py            # full report
    python scripts/evaluate.py --quiet    # summary only
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.engine.decision_engine import DecisionEngine          # noqa: E402
from src.parser.condition_extractor import ConditionExtractor   # noqa: E402
from src.parser.pdf_parser import PDFParser                     # noqa: E402

CASES_PATH = REPO_ROOT / "eval" / "cases.json"


class CaseResult:
    def __init__(self, case: dict) -> None:
        self.id: str = case["id"]
        self.category: str = case["category"]
        self.note: str = case.get("note", "")
        self.gate_ok: bool = False
        self.missing: list[str] = []       # expected to fire, did not
        self.false_positives: list[str] = []  # must not fire, did
        self.fired: list[str] = []
        self.reviewable: bool = False
        self.expected_reviewable: bool = case["expect_reviewable"]

    @property
    def passed(self) -> bool:
        return self.gate_ok and not self.missing and not self.false_positives

    @property
    def is_hard_failure(self) -> bool:
        """A false positive or a wrongly-reviewed document."""
        return bool(self.false_positives) or not self.gate_ok


def run_case(case: dict, parser: PDFParser, extractor: ConditionExtractor,
             engine: DecisionEngine) -> CaseResult:
    result = CaseResult(case)
    conditions = extractor.extract(parser.parse_text_input(case["text"]))
    assessment = engine.assess(conditions)

    result.reviewable = assessment["reviewable"]
    result.gate_ok = result.reviewable == result.expected_reviewable
    result.fired = sorted(v.rule_id for v in assessment["violations"])

    fired = set(result.fired)
    result.missing = sorted(set(case.get("expect_rules", [])) - fired)
    result.false_positives = sorted(fired & set(case.get("expect_absent", [])))

    # On a document the gate should have refused, ANY finding is a false positive.
    if not result.expected_reviewable and result.fired:
        result.false_positives = sorted(set(result.false_positives) | fired)

    return result


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--quiet", action="store_true", help="summary only")
    args = ap.parse_args()

    cases = json.loads(CASES_PATH.read_text())["cases"]
    parser, extractor, engine = PDFParser(), ConditionExtractor(), DecisionEngine()

    results = [run_case(c, parser, extractor, engine) for c in cases]

    by_category: dict[str, list[CaseResult]] = defaultdict(list)
    for r in results:
        by_category[r.category].append(r)

    if not args.quiet:
        for category in sorted(by_category):
            rows = by_category[category]
            print(f"\n{category.replace('_', ' ').upper()}  "
                  f"({sum(r.passed for r in rows)}/{len(rows)} passed)")
            print("-" * 72)
            for r in rows:
                mark = "PASS" if r.passed else "FAIL"
                print(f"  [{mark}] {r.id}")
                if not r.gate_ok:
                    print(f"         gate: expected reviewable="
                          f"{r.expected_reviewable}, got {r.reviewable}")
                if r.false_positives:
                    print(f"         FALSE POSITIVE: {', '.join(r.false_positives)}")
                if r.missing:
                    print(f"         missing: {', '.join(r.missing)}")
                if not r.passed and r.note:
                    print(f"         note: {r.note}")

    total = len(results)
    passed = sum(r.passed for r in results)
    gate_errors = sum(1 for r in results if not r.gate_ok)
    fp_cases = sum(1 for r in results if r.false_positives)
    fp_rules = sum(len(r.false_positives) for r in results)
    expected_total = sum(len(c.get("expect_rules", [])) for c in cases)
    missing_total = sum(len(r.missing) for r in results)
    recall = (expected_total - missing_total) / expected_total if expected_total else 1.0

    print("\n" + "=" * 72)
    print("ENGINE BEHAVIOUR REPORT")
    print("=" * 72)
    print(f"  Cases passed                  {passed}/{total}")
    print(f"  Sufficiency-gate errors       {gate_errors}")
    print(f"  Cases with false positives    {fp_cases}  ({fp_rules} rule(s))")
    print(f"  Expected-rule recall          {recall * 100:.1f}%  "
          f"({expected_total - missing_total}/{expected_total})")
    print()
    print("  Measures engine behaviour against known inputs. NOT agreement with")
    print("  real HCAI reviewers — that needs real plan review correspondence.")
    print("=" * 72)

    return 0 if (fp_rules == 0 and gate_errors == 0) else 1


if __name__ == "__main__":
    raise SystemExit(main())
