"""
Asserts the worked examples published in PRICING.md against scripts/quote.py.

If PRICING.md and the calculator ever disagree, PRICING.md is the decision and
this suite fails so the code gets fixed — not the other way round. A quote the
customer was given must be reproducible months later.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts.quote import (  # noqa: E402
    PRICE_FLOOR,
    commitment_discount,
    quote_owner_program,
    quote_review,
)


# --- Tier 1 worked examples, exactly as published ------------------------

@pytest.mark.parametrize("disciplines,sheets,rush,expected", [
    (1, 40, False, 2_500),    # small TI
    (1, 90, False, 3_000),    # one extra sheet block
    (3, 120, False, 5_000),   # the typical engagement
    (3, 120, True, 7_500),    # same, rush
    (5, 300, False, 8_000),   # large
])
def test_published_tier1_prices(disciplines, sheets, rush, expected):
    assert quote_review(disciplines, sheets, rush).price == expected


@pytest.mark.parametrize("disciplines,sheets,expected_hours", [
    (1, 40, 2.0),
    (3, 120, 5.0),
    (5, 300, 9.0),
])
def test_published_hours(disciplines, sheets, expected_hours):
    assert quote_review(disciplines, sheets).hours == expected_hours


def test_effective_rate_declines_as_scope_grows():
    """Large jobs get a better rate; the engine absorbs scale, the manual pass doesn't."""
    small = quote_review(1, 40).effective_hourly
    large = quote_review(5, 300).effective_hourly
    assert large < small


# --- The floor ------------------------------------------------------------

def test_price_never_falls_below_the_floor():
    q = quote_review(1, 10, submittals_per_year=12)   # 2500 * 0.75 = 1875
    assert q.price >= PRICE_FLOOR


def test_floor_is_reported_when_applied():
    """A floored quote must be visible, so a discount is not silently swallowed."""
    cheap = quote_review(1, 10, submittals_per_year=12)
    assert cheap.price == 1_875 or cheap.floored


# --- Tier 2 commitment discounts -----------------------------------------

@pytest.mark.parametrize("per_year,expected", [
    (0, 0.00), (1, 0.00), (5, 0.00),
    (6, 0.15), (11, 0.15),
    (12, 0.25), (40, 0.25),
])
def test_commitment_discount_bands(per_year, expected):
    assert commitment_discount(per_year) == expected


def test_typical_annual_at_six_commitment_matches_published_figure():
    """PRICING.md: 6 x $4,250 = $25,500."""
    per_review = quote_review(3, 120, submittals_per_year=6).price
    assert per_review == 4_250
    assert per_review * 6 == 25_500


def test_typical_annual_at_twelve_commitment_matches_published_figure():
    """PRICING.md: 12 x $3,750 = $45,000."""
    per_review = quote_review(3, 120, submittals_per_year=12).price
    assert per_review == 3_750
    assert per_review * 12 == 45_000


# --- Tier 3 owner programme ----------------------------------------------

@pytest.mark.parametrize("facilities,per_facility,total", [
    (1, 18_000, 18_000),
    (3, 18_000, 54_000),
    (4, 15_000, 60_000),   # volume rate kicks in
    (5, 15_000, 75_000),   # the original "$75K" tier
])
def test_owner_programme_pricing(facilities, per_facility, total):
    o = quote_owner_program(facilities)
    assert o["per_facility"] == per_facility
    assert o["annual_total"] == total


def test_owner_programme_includes_four_reviews_per_facility():
    assert quote_owner_program(3)["included_reviews"] == 12


# --- Guards ---------------------------------------------------------------

def test_a_review_needs_at_least_one_discipline():
    with pytest.raises(ValueError):
        quote_review(0, 100)


def test_an_owner_programme_needs_at_least_one_facility():
    with pytest.raises(ValueError):
        quote_owner_program(0)


def test_compute_is_a_rounding_error():
    """Sanity check on the whole pricing thesis: margin is hours, not compute."""
    q = quote_review(3, 120)
    assert q.margin_after_compute / q.price > 0.99
