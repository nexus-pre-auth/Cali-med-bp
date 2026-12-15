#!/usr/bin/env python3
"""
Quote calculator — the canonical implementation of the pricing model.

PRICING.md is the decision; this file is the arithmetic. If they ever disagree,
PRICING.md wins and this file is the bug. tests/test_quote.py asserts the worked
examples in PRICING.md against this module, so drift fails the build.

Never quote from memory. Run this.

    python scripts/quote.py --disciplines 3 --sheets 120
    python scripts/quote.py -d 3 -s 120 --rush --commitment 6
    python scripts/quote.py --owner-facilities 4
"""
from __future__ import annotations

import argparse
import math
from dataclasses import dataclass

# ---------------------------------------------------------------------------
# Published rates. Changing a number here changes what we charge — update
# PRICING.md in the same commit.
# ---------------------------------------------------------------------------

BASE_PRICE = 2_500            # 1 discipline, up to 50 sheets
PER_EXTRA_DISCIPLINE = 750
PER_EXTRA_SHEET_BLOCK = 500   # each additional 50 sheets
SHEETS_PER_BLOCK = 50
RUSH_MULTIPLIER = 1.5         # delivered in under 5 business days
PRICE_FLOOR = 1_500           # never quote below this

COMMITMENT_DISCOUNTS = {0: 0.00, 6: 0.15, 12: 0.25}   # submittals/year -> discount

OWNER_PER_FACILITY = 18_000           # 1-3 facilities, per facility per year
OWNER_PER_FACILITY_VOLUME = 15_000    # 4+ facilities
OWNER_VOLUME_THRESHOLD = 4
OWNER_INCLUDED_REVIEWS = 4            # per facility per year

# Founder hours — the real cost. See OFFERING.md §3.
BASE_HOURS = 2.0
HOURS_PER_EXTRA_DISCIPLINE = 0.5
HOURS_PER_EXTRA_SHEET_BLOCK = 1.0
COMPUTE_COST_PER_REVIEW = 0.06        # measured, Sonnet-class


@dataclass
class Quote:
    price: float
    hours: float
    discount: float
    floored: bool

    @property
    def effective_hourly(self) -> float:
        return self.price / self.hours if self.hours else 0.0

    @property
    def margin_after_compute(self) -> float:
        return self.price - COMPUTE_COST_PER_REVIEW


def _blocks(sheets: int) -> int:
    """Extra 50-sheet blocks beyond the first."""
    return max(0, math.ceil(max(sheets, 1) / SHEETS_PER_BLOCK) - 1)


def commitment_discount(submittals_per_year: int) -> float:
    """The published discount for a committed annual volume."""
    applicable = [n for n in COMMITMENT_DISCOUNTS if submittals_per_year >= n]
    return COMMITMENT_DISCOUNTS[max(applicable)]


def quote_review(disciplines: int = 1, sheets: int = 50, rush: bool = False,
                 submittals_per_year: int = 0) -> Quote:
    """Price one pre-submittal review (Tier 1), with any Tier 2 commitment discount."""
    if disciplines < 1:
        raise ValueError("a review covers at least one discipline")

    price = (
        BASE_PRICE
        + PER_EXTRA_DISCIPLINE * (disciplines - 1)
        + PER_EXTRA_SHEET_BLOCK * _blocks(sheets)
    )
    if rush:
        price *= RUSH_MULTIPLIER

    discount = commitment_discount(submittals_per_year)
    price *= (1 - discount)

    floored = price < PRICE_FLOOR
    price = max(price, PRICE_FLOOR)

    hours = (
        BASE_HOURS
        + HOURS_PER_EXTRA_DISCIPLINE * (disciplines - 1)
        + HOURS_PER_EXTRA_SHEET_BLOCK * _blocks(sheets)
    )
    return Quote(price=price, hours=hours, discount=discount, floored=floored)


def quote_owner_program(facilities: int = 1) -> dict:
    """Price a Tier 3 owner / capital-programme subscription."""
    if facilities < 1:
        raise ValueError("an owner programme covers at least one facility")
    per = (OWNER_PER_FACILITY_VOLUME if facilities >= OWNER_VOLUME_THRESHOLD
           else OWNER_PER_FACILITY)
    return {
        "facilities": facilities,
        "per_facility": per,
        "annual_total": per * facilities,
        "included_reviews": OWNER_INCLUDED_REVIEWS * facilities,
        "extra_review_discount": 0.25,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="MedBlueprints quote calculator")
    ap.add_argument("-d", "--disciplines", type=int, default=1)
    ap.add_argument("-s", "--sheets", type=int, default=50)
    ap.add_argument("--rush", action="store_true", help="under 5 business days (+50%%)")
    ap.add_argument("-c", "--commitment", type=int, default=0,
                    metavar="N", help="committed submittals per year (6 or 12)")
    ap.add_argument("--owner-facilities", type=int, default=0,
                    metavar="N", help="quote a Tier 3 owner programme instead")
    args = ap.parse_args()

    if args.owner_facilities:
        o = quote_owner_program(args.owner_facilities)
        print(f"\n  TIER 3 — Owner / capital programme")
        print(f"  {'-' * 52}")
        print(f"  Facilities               {o['facilities']}")
        print(f"  Per facility / year      ${o['per_facility']:,}")
        print(f"  ANNUAL TOTAL             ${o['annual_total']:,}")
        print(f"  Included reviews         {o['included_reviews']} "
              f"({OWNER_INCLUDED_REVIEWS}/facility)")
        print(f"  Extra reviews            Tier 1 less 25%\n")
        return 0

    q = quote_review(args.disciplines, args.sheets, args.rush, args.commitment)
    print(f"\n  TIER 1 — Pre-submittal review")
    print(f"  {'-' * 52}")
    print(f"  Disciplines              {args.disciplines}")
    print(f"  Sheets                   {args.sheets}  "
          f"({_blocks(args.sheets)} extra block(s))")
    if args.rush:
        print(f"  Rush                     yes (+50%)")
    if q.discount:
        print(f"  Commitment discount      {q.discount:.0%} "
              f"({args.commitment}+/yr)")
    print(f"  QUOTE                    ${q.price:,.0f}")
    if q.floored:
        print(f"  (raised to the ${PRICE_FLOOR:,} floor)")
    print()
    print(f"  Our hours                {q.hours:.1f}")
    print(f"  Effective rate           ${q.effective_hourly:,.0f}/hr")
    print(f"  Compute cost             ${COMPUTE_COST_PER_REVIEW:.2f}")
    print()
    print(f"  Quote the avoided back-check cycle, never our hours.")
    print(f"  State the coverage gap: structural, geotech, MEP basics only.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
