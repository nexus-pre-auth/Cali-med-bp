# MedBlueprints / HCAI Engine — Offering, Cost and Evidence

Single source of truth for **what we sell, what it costs us, and what we can prove.**
Update this file when any of the three changes. If a claim is not in here with
evidence behind it, do not make it to a customer.

Last verified: 2026-12-13 · `scripts/evaluate.py` exit 0 · `pytest` 77 passed

---

## 1. What works today

Verified by `scripts/evaluate.py` and `pytest`. Reproduce both before any demo.

| Capability | State | Evidence |
|---|---|---|
| Extract project conditions from a PDF or text submittal | Works | `tests/test_parser.py`, eval positive cases |
| Draft HCAI-style review comments from matched rules | Works | `main.py review`, 15 rules |
| Ground comment language in HCAI's own published wording | Works | 286 KB docs, incl. 241 real HCAI Standard Review Comments |
| Refuse documents that establish too little to review | Works | eval `sufficiency_gate`, 2/2 |
| Ignore conditions the document says are absent | Works | eval `negation`, 4/4 |
| Stay silent on unrelated documents | Works | eval `negative_control`, 4/4 |
| Separate evidenced findings from unverified verification items | Works | `MatchedViolation.basis` |
| Report what was extracted, excluded and why | Works | JSON report `conditions` block |

**Current engine behaviour report** (`python scripts/evaluate.py`):

```
Cases passed                  16/16
Sufficiency-gate errors       0
Cases with false positives    0  (0 rule(s))
Expected-rule recall          100.0%  (22/22)
```

## 2. What does NOT work yet — never imply otherwise

| Gap | Status |
|---|---|
| **Agreement with real HCAI reviewers** | **Unmeasured.** No corpus of real comments paired with the drawings that produced them. 85% is a target, never a result. |
| Waiver / variance probability | **Not implemented.** No code anywhere produces one. |
| Rule coverage beyond 15 rules | Structural, geotech, MEP basics only. No architectural, fire & life safety, or full MEP. |
| Published corpus coverage | Structural and geotechnical only. HCAI publishes no standard comment set for architectural, mechanical, plumbing or FLS. |
| ML / feedback / continuous learning | Scaffolding. `data/feedback`, `data/metrics`, `data/models` are empty; the trainer needs 100 samples. |
| Multi-tenant SaaS API | PR #3, unmerged, two blockers (see §6). |
| Hosting | `railway.toml` is correct and unused. Not deployed. |

## 3. What it costs us to deliver

### Compute — measured, not estimated

A review sends **one API call per matched violation**. The drawing text is parsed
locally and **never sent to the API**, so cost scales with violation count, not
document size. Measured on a 10-violation hospital submittal: **10,322 input tokens**,
~400 output tokens per comment.

| Model | Per review (typical) | Per review (output at cap) | Per 100 reviews |
|---|---|---|---|
| Sonnet 4.6 — *currently pinned in `config.py`* | $0.091 | $0.185 | $9.10 |
| **Sonnet 5.5 — current, cheaper** | **$0.061** | $0.123 | **$6.06** |
| Haiku 5.5 | $0.003 | $0.006 | $0.30 |

Batch API halves all of the above. Prompt caching would cut input further, since
the system prompt and retrieved passages largely repeat across a review's calls.

**Action:** `config.CLAUDE_MODEL` is `claude-sonnet-4-6` at $3/$15 per MTok.
Sonnet 5.5 is $2/$10 — newer and ~33% cheaper. One-line change.

### The real cost is hours, not compute

At six cents a review, compute is a rounding error against any price we charge.
**Gross margin on compute is ~99.9% at any tier.** The binding constraint is
founder hours:

| Activity | Hours |
|---|---|
| Pilot setup, run, and comparison report | 2–4 |
| Per-project review with a manual pass over output | 3–6 |
| Adding a rule (with ground truth + test) | 1–2 |
| Onboarding a new facility | 1–2 |

Price against hours and value, never against compute.

## 4. What we offer

Structure follows the Dec 2026 decision: free pilot → per-submittal fee →
recurring per-facility subscription. **`PRICING.md` is the decided model;
quote with `scripts/quote.py`, never from memory.**

### Tier 0 — Pilot · no cost · 30 days · one project

- One past submittal plus its back-check correspondence.
- We run the engine, compare our output against what HCAI actually issued, and
  send back the comparison.
- **What we get:** ground truth. This is the only route to measuring accuracy.
- **Our cost:** 2–4 hours + ~$0.06 compute.
- **No obligation to continue.** Say so plainly.

### Tier 1 — Pre-submittal review · per project

Engine run plus a manual pass over every comment before delivery. A human checks
the output; we do not ship unreviewed machine comments.

- Deliverable: comment sheet by discipline, each item citing its code reference,
  with evidenced findings separated from items to verify.
- Scope: structural, geotechnical and MEP basics. State the coverage gap up front.
- Priced per submittal: **$2,500** base, +$750/discipline, +$500 per 50 sheets,
  +50% rush, **$1,500 floor**. Typical engagement **$5,000**.
- See `PRICING.md` for the decided model and `scripts/quote.py` for the quote.

### Tier 2 — Ongoing · per facility · annual

Keeps the workspace, evidence and audit trail live between surveys and projects.

- **$18,000 per facility per year** (1–3 facilities), **$15,000** at 4+.
  Includes 4 reviews per facility per year. See `PRICING.md`.

**Not offered, and do not sell:** waiver probability, compliance certification,
any accuracy figure, architectural or FLS review.

## 5. How we know it works

```bash
pytest -q                     # 77 unit tests, including false-positive guards
python scripts/evaluate.py    # 16 labelled cases; exit 0 means no false positives
```

`eval/cases.json` holds labelled cases in four categories: negative controls
(must stay silent), sufficiency gate (must refuse), negation (must respect a
stated absence), and positive (must fire the right rules). Expectations are
written from the rule definitions, not from observed output — a disagreement is
a defect to investigate, not a number to adjust.

**What this proves:** the engine fires the rules its own rule set says it should,
stays silent where a condition is absent or negated, and refuses documents that
establish too little. Reproducible on any machine, in seconds.

**What it does not prove:** agreement with real HCAI reviewers. That needs Tier 0
pilot data. Until then the honest claim is *"zero false positives across 16
labelled cases and 77 tests"* — not any percentage against HCAI.

The harness has already paid for itself: its first run found that `Type II-A`
never parsed, that `SDS = 1.45` did not parse, and that a malformed numeric value
crashed the entire review with an unhandled `ValueError`.

## 6. Why a customer should care — in HCAI's own words

HCAI publishes two project statuses that describe exactly what we prevent:

- **Open – Returned** — "Project has been moved back to Intake after triage.
  Reason: Incomplete documentation to do a meaningful review."
- **Open – Remarked** — "Project has been moved back to Intake after plan review.
  Reason: Plan Review revealed code deficiencies that require correction by the
  design professional."

Both send a project back to Intake awaiting resubmittal. HCAI also states that
its published review goal "includes HCAI's plan review time as well as the design
team's response times" — so a slow or incomplete response consumes the team's own
schedule allowance. HCAI's PIN 50 describes integrated review as shortening the
process "up to six months and minimizing the number of back checks."

Our analysis of HCAI's 241 published standard comments found **39% concern
nonstructural anchorage and bracing plus the pre-approval paperwork around it** —
not primary structural design.

Sources: [Plan Review Processes & Goals](https://hcai.ca.gov/construction-finance/building-and-construction-projects/plan-review-processes-goals) ·
[Project Statuses](https://hcai.ca.gov/document/project-statuses) ·
[Standard Project Process](https://hcai.ca.gov/facilities/building-safety/building-and-construction-projects/hcai-standard-project-process/) ·
[PIN 50](https://hcai.ca.gov/document/pin-50-integrated-review) ·
[Comments & Activities](https://hcai.ca.gov/facilities/building-safety/building-and-construction-projects/comments-activities)

## 7. Open items

| # | Item | Why it matters |
|---|---|---|
| 1 | Merge PR #6 then #5 (#6 contains #5) | Engine fixes + the only working CI |
| 2 | PR #3: silent local-store fallback returns 201 and loses data | Would lose a customer's upload |
| 3 | PR #3: RLS bypassed by service key — "defense in depth" is untrue | Comments promise a backstop that isn't there |
| 4 | PR #3: `citation_verified = bool(code_refs)` is presence, not verification | Same class as the 85% claim |
| 5 | Switch `CLAUDE_MODEL` to Sonnet 5.5 | 33% cheaper, newer |
| 6 | Disconnect Vercel from this project | Every PR shows red for a deploy that cannot work |
| 7 | Close stale branches (`feat/supabase-vercel-app`, `fix/vercel-app-entrypoint`, two `claude/*`) | 8 branches, 4 open PRs |
| 8 | Get one pilot's back-check correspondence | The only unblock for an accuracy claim |
