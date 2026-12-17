# Pricing Model — decided

Companion to `OFFERING.md`. That file says what we can prove; this one says what
we charge and why. **Quote from this file, not from memory.** Use
`scripts/quote.py` or the quote calculator so two calls never produce two prices.

Decided 2026-12-15. Review when accuracy against real HCAI output is measured,
or when discipline coverage changes — both change what we can defend.

---

## The decision that mattered

The earlier figures — $12K / $28K / $75K — were attached to the wrong unit.
**Per project**, $75K is unsellable to the buyer who moves fastest: a design firm
whose entire design fee on a mid-size hospital renovation may be a few hundred
thousand dollars. A hospital owner can pay it; a design firm cannot.

The same numbers are correct as **annual relationships**, and that is where they
now sit. Nothing about the earlier judgement was wrong except the denominator.

| Earlier figure | Where it belongs now |
|---|---|
| ~$12K | A small firm's first year, roughly 3 reviews, pay-as-you-go |
| ~$28K | A firm committing to 6+ reviews a year (6 × $4,250 = $25,500) |
| ~$75K | An owner program across 4–5 facilities |

## Unit of sale: one submittal reviewed

Not per seat, not per project, not per sheet. One submittal is one plan-check
package — the thing that gets Returned or Remarked, the thing the customer is
about to send, and the unit our own effort scales with.

It is also legible to a design firm's project accounting, which matters: an
engineer can expense a per-submittal fee against a job number without going to
procurement.

## Tier 0 — Calibration Review · $0 · priced in data

One past submittal plus the HCAI back-check correspondence it received. We run
the engine and return a comparison: what we flagged, what HCAI flagged, where we
overlapped, where we missed.

- **They pay in data, not money.** That is the point. Ground truth is the only
  thing standing between us and a defensible accuracy figure.
- **Zero risk for them** — the project is finished, so there is no schedule
  exposure in letting us look at it.
- Our cost: 2–4 hours + ~$0.06 compute.
- **Cap: 10.** This is a measurement programme, not a business line. Past 10,
  either the comparison is good enough to sell on or the product is wrong.
- Say plainly that there is no obligation to continue, and mean it.

## Tier 1 — Pre-Submittal Review · per submittal

Engine run plus a manual pass over every comment before delivery. We do not ship
unreviewed machine output, and we say so — it is a selling point, not a caveat.

| Component | Amount |
|---|---|
| Base (1 discipline, up to 50 sheets) | **$2,500** |
| Each additional discipline | **+$750** |
| Each additional 50-sheet block | **+$500** |
| Rush, delivered in under 5 business days | **+50%** |
| **Floor — never quote below** | **$1,500** |

Worked examples:

| Scope | Price | Our hours | Effective |
|---|---|---|---|
| Small TI — 1 discipline, 40 sheets | $2,500 | 2.0 | $1,250/hr |
| Typical — structural + geotech + MEP, 120 sheets | **$5,000** | 5.0 | $1,000/hr |
| Same, rush | $7,500 | 5.0 | $1,500/hr |
| Large — 5 disciplines, 300 sheets | $8,000 | 9.0 | $889/hr |

The effective rate falls as scope grows. That is deliberate: large jobs get a
better rate, and we stay profitable because the engine absorbs the scale while
the manual pass does not grow linearly.

## Tier 2 — Annual commitment · the recurring layer

Same per-submittal pricing, discounted against a committed annual volume. This
is how a design firm becomes recurring revenue without inventing a subscription
they don't want.

| Commitment | Discount | Typical annual |
|---|---|---|
| Pay as you go | — | ~$15,000 at 3 reviews |
| 6+ submittals per year | **15% off every review** | ~$25,500 |
| 12+ submittals per year | **25% off every review** | ~$45,000 |

Billed per review as used. If they finish the year under the committed count,
the discount stands — chasing a clawback costs more goodwill than it recovers.

## Tier 3 — Owner / capital programme · per facility per year

For hospital owners and capital programmes, where the buyer is protecting
schedule rather than their own labour.

| | Per facility / year |
|---|---|
| 1–3 facilities | **$18,000** |
| 4+ facilities | **$15,000** |

Includes up to 4 pre-submittal reviews per facility per year, the workspace with
its evidence records and audit trail maintained between projects, and a review
when the code edition changes. Additional reviews at Tier 1 less 25%.

## Why a buyer pays this

Grounded in HCAI's own published process, not our opinion:

- **Open – Returned** — "Incomplete documentation to do a meaningful review."
- **Open – Remarked** — "Plan Review revealed code deficiencies that require
  correction by the design professional."

Both send a project back to Intake awaiting resubmittal. HCAI also states its
published review goal "includes HCAI's plan review time as well as the design
team's response times" — so the team's own slow or incomplete response consumes
the allowance they are being measured against.

For a design firm, one avoided back-check cycle saves tens of hours of
coordination and response. At a blended billing rate, a single avoided cycle
covers a $5,000 review several times over — which is why the pitch is
*avoided cycles*, never *hours of our time*.

## Rules for quoting

1. **Never quote from memory.** Run the calculator. Two calls must not produce
   two prices for the same scope.
2. **Never go below the $1,500 floor.** Below it our hours lose against doing a
   Tier 0 calibration instead, which at least buys ground truth.
3. **Discount structure, not price.** If they push, move them to an annual
   commitment and give the published 15% or 25%. Do not invent a one-off number.
4. **Scope changes re-price.** A discipline added mid-engagement is +$750. Say
   this when quoting, not afterwards.
5. **Price before the pilot ends, not after.** Quote Tier 1 in the same
   conversation as the calibration result, while the comparison is in front of
   them.
6. **State the coverage gap when quoting.** Structural, geotechnical and MEP
   basics. No architectural, no fire & life safety. A customer who discovers the
   gap after paying is a refund and a bad reference.

## Not sold, at any price

Waiver or variance probability. Compliance certification. Any accuracy
percentage. Architectural or fire & life safety review. Anything in
`OFFERING.md` §2.

## Payment terms

- Tier 1: 50% on engagement, 50% on delivery. Net 15.
- Tier 2 / Tier 3: quarterly in advance.
- First paying customer at any tier: whatever terms close it. Note the exception
  here so it does not silently become the standard.

## Our cost basis

Compute is ~$0.06 per review (`OFFERING.md` §3) — a rounding error at every
price above. **Gross margin is effectively 100% of price minus founder hours.**
Guard the hours, not the compute.
