# CLAUDE.md — AI Assistant Guide for Cali-med-bp

## Project Overview

**Autonomous HCAI Compliance Engine** — A Python CLI tool (with optional FastAPI server) that analyzes California healthcare construction documents (PDFs, text) and generates professional plan review comments in the style of the California Department of Health Care Access and Information (HCAI). It combines rule-based matching, AI-powered text generation (Claude), RAG retrieval over regulatory documents, and a **real-time AHJ feedback loop** that continuously retrains ML models from plan checker corrections.

---

## Repository Structure

```
/
├── main.py                          # CLI entry point (review, demo, batch, serve, …)
├── config.py                        # Centralized configuration (paths, model, RAG, alerts)
├── requirements.txt                 # Python dependencies
├── README.md                        # User-facing documentation
├── scripts/
│   ├── setup_monitoring.py         # Interactive wizard: webhook + email alert setup
│   └── weekly_retrain.py           # Standalone cron script for weekly model retraining
├── data/                            # Regulatory knowledge datasets + runtime data
│   ├── hcai_rules.json             # 15 structured matching rules
│   ├── title24_references.json     # Title 24 regulatory passages for RAG
│   ├── pins_cans.json              # HCAI Policy Intent Notices / CANs
│   ├── hcai_standard_comments.json # HCAI/OSHPD published Standard Review
│   │                               #   Comments (RAG corpus, NOT matching
│   │                               #   rules — see note below)
│   ├── sample_violations.json      # Ground-truth for validation tests
│   ├── feedback/                   # AHJ feedback JSON files (one per submission)
│   ├── metrics/                    # Aggregated accuracy metrics (JSON)
│   │   ├── violation_accuracy.json
│   │   ├── waiver_accuracy.json
│   │   ├── comment_quality.json
│   │   ├── rule_accuracy.json
│   │   └── audit_log.json
│   └── models/                     # Versioned ML model artifacts (joblib)
│       ├── version.txt             # Active model version pointer
│       ├── feature_importance.json
│       ├── model_metrics.json      # Training history
│       └── v1.0.0/                 # Model directory per version
│           ├── waiver_model.pkl
│           ├── violation_model.pkl
│           └── severity_model.pkl
├── src/
│   ├── parser/
│   │   ├── pdf_parser.py           # PDF/text extraction (pdfplumber)
│   │   └── condition_extractor.py  # Regex-based structured data extraction
│   ├── engine/
│   │   ├── decision_engine.py      # Main orchestrator: loads rules, runs evaluation
│   │   ├── rule_matcher.py         # Rule matching logic + MatchedViolation dataclass
│   │   ├── severity_scorer.py      # Severity enum + keyword-based scoring
│   │   └── batch_processor.py      # Concurrent batch PDF review (ThreadPoolExecutor)
│   ├── rag/
│   │   ├── knowledge_base.py       # ChromaDB vector store for regulatory docs
│   │   ├── generator.py            # Claude API + fallback template comment generation
│   │   └── nl_query.py             # Natural-language compliance query (RAG + Claude)
│   ├── reports/
│   │   └── report_generator.py     # Text, JSON, and HTML report writers
│   ├── validation/
│   │   └── checklist.py            # Accuracy measurement vs. ground truth
│   ├── feedback/
│   │   ├── __init__.py
│   │   ├── models.py               # AHJFeedback + FeedbackBatch Pydantic models
│   │   └── processor.py            # Storage, metric update, retraining gate
│   ├── api/
│   │   ├── __init__.py
│   │   ├── feedback_endpoints.py   # /feedback/* REST endpoints
│   │   └── query_endpoints.py      # /query/* natural-language REST endpoints
│   └── ml/
│       ├── __init__.py
│       ├── trainer.py              # RandomForest/GBM/LogReg model training
│       ├── continuous_learning.py  # APScheduler-driven retraining + digest jobs
│       └── alerting.py             # Webhook (Slack/Teams) + email alert delivery
├── templates/
│   ├── feedback_dashboard.html     # Real-time metrics dashboard (Chart.js)
│   └── feedback_widget.html        # Embeddable reviewer feedback widget
└── migrations/
│   └── 003_feedback_tables.sql     # PostgreSQL schema for feedback + model registry
└── tests/
    ├── test_parser.py
    ├── test_engine.py
    └── test_rag.py
```

---

## Technology Stack

| Component | Technology |
|---|---|
| Language | Python 3.9+ |
| CLI | Click + Rich |
| PDF parsing | pdfplumber |
| AI generation | Anthropic Claude (`claude-sonnet-4-6`) |
| Vector DB (RAG) | ChromaDB + sentence-transformers |
| Data validation | Pydantic v2 |
| HTML templates | Jinja2 |
| Testing | pytest |
| **API server** | **FastAPI + Uvicorn** |
| **ML models** | **scikit-learn (RandomForest, GBM, LogisticRegression)** |
| **Scheduler** | **APScheduler 3.x** |
| **Model persistence** | **joblib** |

---

## Data Flow Pipeline

### Compliance Review (CLI)

```
INPUT (PDF or text string)
    ↓
[PDFParser]              — Extract raw text and tables per page
    ↓
[ConditionExtractor]     — Regex patterns → ProjectConditions dataclass
    ↓
[DecisionEngine]         — Load hcai_rules.json, apply RuleMatcher
    ↓
[SeverityScorer]         — Assign Critical / High / Medium / Low
    ↓
[HCAIKnowledgeBase]      — Semantic search for relevant regulatory passages
    ↓
[AHJCommentGenerator]    — Claude API (or template fallback) → AHJ-style text
    ↓
[ReportWriter]           — Emit .txt, .json, .html to output/
    ↓
[ComplianceChecklist]    — Optional: score accuracy vs. sample_violations.json
```

### Continuous Learning Loop (API server)

```
AHJ Reviewer submits feedback  (POST /feedback/submit)
    ↓
[FeedbackProcessor.store_feedback]   — JSON file written to data/feedback/
    ↓
[FeedbackProcessor.process_feedback_batch]  — Metric files updated
    ↓
[should_retrain?]   — True when ≥ 50 submissions in last 24 h
    ↓ (yes)
[ModelTrainer.trigger_retraining]   — Load metrics → train → evaluate
    ↓
[_is_improvement?]  — New F1 must beat current by ≥ 0.02
    ↓ (yes)
[_save_models]      — Persist to data/models/<version>/
    ↓
[ContinuousLearningPipeline]  — APScheduler also fires:
    • Daily at 02:00  (if ≥ 25 new feedback entries)
    • Weekly Sunday 03:00 (full retrain)
    • Hourly metric roll-up (emergency retrain if avg F1 < 0.70)
```

---

## Configuration (`config.py`)

```python
CLAUDE_MODEL = "claude-sonnet-4-6"   # Change to update AI model
RAG_TOP_K = 5                         # Regulatory passages retrieved per violation
RAG_COLLECTION_NAME = "hcai_compliance_kb"
CHROMA_DB_DIR = BASE_DIR / "chroma_db"
DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "output"
```

Environment variables (loaded via `.env`):
- `ANTHROPIC_API_KEY` — Required for Claude-powered comments; omit for template fallback.
- `ALERT_WEBHOOK_URL` — Slack/Teams incoming webhook for performance alerts.
- `ALERT_EMAIL_FROM/TO` + `ALERT_SMTP_*` — SMTP settings for daily email digest.
- `BATCH_MAX_WORKERS` — Parallel threads for batch reviews (default: 4).
- `BATCH_CHUNK_SIZE` — Files per async chunk (default: 10).

Run `python scripts/setup_monitoring.py` to configure alert settings interactively.

---

## CLI Commands

```bash
# Full compliance review from PDF or text
python main.py review --input project.pdf --format html
python main.py review --text "Occupied hospital, seismic zone D..." --name "Sample Project"

# Batch review — all PDFs in a directory (parallel)
python main.py batch --input-dir /drawings --output-dir /reports --workers 8

# Demo run with synthetic hospital data (no input needed)
python main.py demo

# Index regulatory documents into ChromaDB for RAG
python main.py index-kb

# Validate output accuracy against ground truth
python main.py validate --input project.pdf

# Start FastAPI server with real-time feedback loop
python main.py serve
python main.py serve --host 127.0.0.1 --port 9000 --no-learning

# Configure monitoring alerts (interactive wizard)
python scripts/setup_monitoring.py
python scripts/setup_monitoring.py --check   # test existing config

# Standalone weekly retrain (for cron use)
python scripts/weekly_retrain.py
```

**`serve` endpoints:**

| Method | Path | Purpose |
|---|---|---|
| POST | `/feedback/submit` | Submit single AHJ feedback |
| POST | `/feedback/batch` | Submit multiple feedback entries |
| GET | `/feedback/metrics?days=30` | Aggregated accuracy metrics |
| GET | `/feedback/dashboard` | Dashboard JSON data |
| GET | `/feedback/dashboard/ui` | Browser dashboard (HTML) |
| POST | `/feedback/retrain` | Manually trigger retraining |
| GET | `/feedback/model/version` | Active model version |
| POST | `/query/ask` | Natural-language compliance question |
| POST | `/query/checklist` | Generate back-check prevention checklist |
| POST | `/query/violations/summarise` | Filter/summarise violation list |
| GET | `/docs` | Swagger UI |

---

## Key Conventions

### Rule Schema (`data/hcai_rules.json`)
Each rule object must have:
```json
{
  "id": "RULE-NNN",
  "discipline": "Infection Control",
  "description": "Short description",
  "trigger_occupancies": ["Occupied Hospital"],
  "trigger_systems": [],
  "trigger_rooms": ["isolation room"],
  "trigger_seismic_zones": [],
  "violation_template": "Text with {occupancy} placeholders",
  "fix_template": "Remediation steps with {county} placeholders",
  "code_references": ["Title 24 Part 4 ASHRAE 170 Table 7.1"],
  "severity_override": "Critical"
}
```
Supported template variables: `{occupancy}`, `{construction_type}`, `{seismic_zone}`, `{county}`, `{city}`.

### Feedback Schema (`src/feedback/models.py`)
Key fields on `AHJFeedback`:
- `feedback_type` — one of `FeedbackType` enum values
- `false_positives` / `false_negatives` — lists of `rule_id` strings
- `ahj_actual_violations` — what the real AHJ cited (list of dicts)
- `waiver_predicted_probability` / `waiver_actual_outcome` — for waiver feedback

### Severity Levels
Ordered: `CRITICAL > HIGH > MEDIUM > LOW`

Keyword triggers (in `severity_scorer.py`):
- **Critical:** life safety, fire protection, emergency power, seismic, isolation, infection control
- **High:** HVAC, ventilation, operating room, electrical, ICU
- **Medium:** plumbing, accessibility, ADA

### ML Model Versioning
- Models live under `data/models/<vX.Y.Z>/`
- `data/models/version.txt` holds the active version string
- `ModelTrainer._increment_version()` bumps the patch number
- A new model only replaces the current one if F1 improves by ≥ 0.02 on at least one model type
- Minimum 100 training samples required before retraining runs

### Standard Comments are RAG content, not rules

`data/hcai_standard_comments.json` holds HCAI/OSHPD's own published Standard Review
Comments, parsed from the department's PDFs. They are indexed into the RAG knowledge
base so generated comments echo HCAI's actual phrasing and citations.

**Do not move these into `hcai_rules.json`.** In `RuleMatcher._applies()`, empty
`trigger_*` arrays mean "applies to all", so loading ~241 unconditional standard
comments as rules would fire every one of them on every project. They are reference
language, not conditions.

Entry shape matches the knowledge-base loader (`id`, `text`, `source`, `section`,
`type`, `discipline`) plus provenance: `title`, `code_edition`, `oshpd_level`,
`code_references`, `source_document`, `part`/`parts`. Comments over 1,800 characters
are split into `-pN` chunks so embeddings stay sharp.

### Keyword matching must respect word boundaries

`condition_extractor.py` matches system and room keywords with
`_keyword_regex()` / `_match_keywords()`, never a bare
`keyword.lower() in text.lower()` test. The substring version made `"OR"`
match "for" and `"ER"` match "water", so any document containing ordinary
English reported an operating room and an emergency room — which fired the
room-triggered rules and produced Critical comments about operating-room
pressurization for documents with no operating rooms. A recipe scored an OR.

Short all-caps tokens (`OR`, `ER`, `ICU`, `SPD`) match case-sensitively;
longer phrases are case-insensitive with `\s+` between words so they still
match across a line break in extracted PDF text. Guarded by
`tests/test_extraction_guards.py` — do not revert to substring matching.

### Negation and scope cues

`_clauses()` splits text on `.`, `;` and newlines and flags any clause holding
a negation cue (`no`, `not`, `non`, `none`, `without`, `excluded`, `omitted`,
`N/A`, `N.I.C.`). A clause that is only a scope disclaimer
(`not in scope`, `N.I.C.`, `existing to remain`, `no change`, `future phase`)
flags the clause BEFORE it, because drawings annotate that way:
"Existing operating room to remain. N.I.C."

Why this exists: renovation work in occupied hospitals is most of HCAI's
caseload, and those drawings state absences constantly. Without this,
"No emergency power provided in this area" registered emergency power, and
"Isolation room: none on this floor" registered an isolation room — each then
firing a Critical rule about equipment the project does not contain.

Rules of the implementation:
- A keyword confirmed in ANY non-negated clause stays confirmed. A drawing set
  may legitimately state both an absence and a presence on different levels.
- Matching checks single clauses first; only if a keyword matches none does it
  fall back to bridged adjacent pairs, which catch a phrase split by a line
  break. A bridged segment counts as negated if either half is.
- `N.I.C.` is normalised to `NIC` before splitting, or its periods shred it.
- Excluded matches are recorded in `conditions.raw_snippets["negated"]` and
  surfaced in the CLI and the JSON report. Never discard them silently — a
  wrongly suppressed condition must stay visible.

Guarded by `tests/test_extraction_guards.py`.

### Occupancy-only matches are verification items

`MatchedViolation.basis` is `"condition"` when a system, room or seismic
trigger matched, and `"occupancy"` when the rule fired on occupancy type
alone. `is_verification_item` is True for the latter.

An occupancy-only match means the engine has NOT established the condition the
comment describes. RULE-008 asserts corridor clear widths this way: true of
every hospital, measured on none of them. Reports, the CLI and generated
comments must present these as points to verify, never as findings.
`DecisionEngine.summary()` returns `findings` and `verification_items`
separately; `by_severity` still covers every match, so the counts reconcile.

When adding a rule, give it triggers as specific as its text claims. If the
text names a room or a system, put that in `trigger_rooms` / `trigger_systems`.

### Document sufficiency gate

`ProjectConditions.is_reviewable` is True only when at least
`MIN_SIGNALS_FOR_REVIEW` (3) of the five condition groups — occupancy,
construction, systems, rooms, seismic — were established.
`DecisionEngine.evaluate()` returns `[]` below that threshold, and
`DecisionEngine.assess()` returns `reviewable`, `established`, `missing`,
`violations` and a human-readable `reason`.

Some rules trigger on occupancy alone while their comment text asserts
something narrower (RULE-008 claims corridor widths; RULE-002 and RULE-010
describe operating rooms). Until those rules carry triggers as specific as
their claims, this gate is what stops the engine from fabricating. Prefer
`assess()` over `evaluate()` in any new caller so the reason reaches the user.

### Adding New Rules
1. Add a JSON object to `data/hcai_rules.json` following the schema above.
2. Add supporting regulatory passages to `data/title24_references.json` or `data/pins_cans.json`.
3. Re-run `python main.py index-kb` to rebuild the ChromaDB collection.
4. Add a ground-truth entry in `data/sample_violations.json` for validation.

### Adding New Occupancy/System/Room Keywords
Edit the regex patterns in `src/parser/condition_extractor.py`:
- `OCCUPANCY_PATTERNS` — list of (regex, occupancy_string) tuples
- `MEP_KEYWORDS` — dict of system category → keyword list
- `ROOM_KEYWORDS` — list of room type strings

---

## Offering, cost and evidence

`OFFERING.md` is the single source of truth for what is sold, what it costs to
deliver, and what can be proven. Before stating any capability or number to a
customer, check it there. If a claim is not in that file with evidence, it is
not a claim we make.

## Pricing

`PRICING.md` is the decided pricing model. `scripts/quote.py` is its canonical
arithmetic, and `tools/quote-calculator.html` is the same maths as a page for
use on a call.

```bash
python scripts/quote.py -d 3 -s 120            # typical engagement -> $5,000
python scripts/quote.py -d 3 -s 120 --rush -c 6
python scripts/quote.py --owner-facilities 5   # -> $75,000/yr
```

**If PRICING.md and the calculator disagree, PRICING.md is the decision and the
code is the bug.** `tests/test_quote.py` asserts every worked example published
in PRICING.md against the module, so drift fails the build. Changing a rate
means editing the constants, the document and the tests in one commit.

A quote given to a customer must still be reproducible months later — that is
why the arithmetic is in version control rather than in a spreadsheet.

## Evaluation harness

```bash
python scripts/evaluate.py          # 16 labelled cases; exit 0 = no false positives
python scripts/evaluate.py --quiet  # summary only
```

`eval/cases.json` holds labelled cases in four categories: `negative_control`
(must stay silent), `sufficiency_gate` (must refuse), `negation` (must respect a
stated absence), `positive` (must fire the named rules).

**Expectations are written from the rule definitions in `data/hcai_rules.json`,
not from observed engine output.** When the harness disagrees with the engine,
investigate the engine — do not edit the expectation to match. Its first run
found three real defects this way.

Exit code is 0 only when there are no false positives and no sufficiency-gate
errors, because those are the failures that cost credibility in front of a
customer. Add a case whenever a new rule or extraction pattern lands.

This measures engine behaviour against known inputs. It does **not** measure
agreement with real HCAI reviewers, which needs real plan review correspondence.
Never present a number from this harness as accuracy against HCAI.

## Configuration, logging and health

`src/settings.py` is the only place the environment is read into typed values.
It has **no side effects at import**: nothing is created, nothing is coerced
that could raise. `problems(mode)` returns every fault at once rather than the
first; `require(mode)` raises `SettingsError` naming them; `redacted()` renders
the whole configuration with secrets as `set (N chars)`, so it is safe to paste
into a support thread.

CLI mode is permissive on purpose — template fallback with no API key is a
documented feature. **Server mode refuses to run with no persistence
configured** unless `ALLOW_LOCAL_STORE_FALLBACK=1` states explicitly that state
goes to a container filesystem and is lost on redeploy. Accepting a submission
and silently dropping it is the failure this prevents; do not reintroduce a
default that makes it quiet again.

`config.py` must keep creating nothing at import. Directory creation lives with
the writers (`ReportWriter.__init__`), and a malformed integer falls back via
`_int_env` and is reported by `doctor`. Importing a module must not touch the
filesystem, or a read-only root makes even `--help` a traceback.

`src/logging_config.py` emits JSON to stdout with a request id on a contextvar.
Third-party chatter is filtered by **prefix, not exact name** — httpx 0.29
registers both `httpx` and `httpx2`, and an exact-name list misses the second.
Warnings from those libraries are never filtered. Every module logs through
`get_logger(__name__)`.

**An `extra` key may not shadow a field the formatter owns** (`ts`, `level`,
`logger`, `msg`, `request_id`, `exception`). `logging` does not reserve
`level` — it stores severity as `levelname` — so `extra={"level": "critical"}`
on an INFO record rendered that record as critical, a severity an aggregator
would page on, invented by a caller describing something else. Colliding keys
are re-keyed with a `ctx_` prefix so no context is lost and the real severity
wins. Name alert severities `alert_level`.

The only surviving `print()` calls in `src/` are in
`BatchSummary.print_summary()`, which is user-facing CLI output, not a log.
Operational lines in the same file (start, per-file error, progress) are logs.
Do not convert `print_summary()`; do not add `print()` anywhere else.

`src/health.py` is deliberately separate from `src/app_factory.py` and imports
no web framework, so `doctor` runs with FastAPI absent. A missing vector index
is **degraded, not fatal** (generation falls back to templates); missing rules
are fatal. `/healthz` touches no dependency; `/readyz` returns 503 when not
ready.

### The dependency layering is an invariant, not a preference

`requirements.txt` is the core layer. The CLI must keep running with fastapi,
chromadb, sentence-transformers, sklearn and joblib all absent — the `cli-core`
CI job asserts none of them is importable and then runs a real review.

This is enforced because it already broke once: `src/ml/trainer.py` imported
`joblib` unguarded while guarding sklearn, and `feedback_endpoints` imports
`ModelTrainer` at module scope, so the whole API refused to boot without the ML
layer. **Guard optional imports in the same `try` block as the layer they ship
with**, and keep heavy imports out of module scope in anything the server
imports at startup.

Pins in these files are versions that were actually tested. Do not pin a
version that has not been run; keep a floor instead. `supabase` constrains
`httpx>=0.26,<0.29`, so pinning httpx above that makes the web and dev layers
unresolvable together.

## Testing

```bash
# Run all tests
pytest

# Run with verbose output
pytest -v

# Run specific test file
pytest tests/test_engine.py
```

Tests use pytest fixtures and do **not** require an `ANTHROPIC_API_KEY` (RAG tests use template fallback mode).

**Target accuracy:** 85%+ match with real HCAI review comments, to be measured by `ComplianceChecklist`. This target has **not** been met or measured — `data/sample_violations.json` holds only 6 ground-truth entries, which is far too few to support an accuracy figure. Do not state an accuracy number in docs, code comments, or user-facing copy until a real ground-truth corpus exists.

---

## Output Files

Reports are written to `output/` (created at runtime):
- `hcai_report.txt` — Plain-text AHJ comment sheet
- `hcai_report.json` — Machine-readable structured report
- `hcai_report.html` — Styled interactive HTML with severity badges

Runtime data directories (created automatically, excluded from git):
- `data/feedback/` — One JSON file per AHJ feedback submission
- `data/metrics/` — Rolling accuracy metric files
- `data/models/` — Versioned ML model artifacts
- `chroma_db/` — ChromaDB vector store

---

## Important Notes for AI Assistants

1. **Optional web server** — FastAPI is only active when `python main.py serve` is used. The `review`, `demo`, `index-kb`, and `validate` commands remain pure CLI and have no web dependency.
2. **Fallback mode** — All Claude API calls in `generator.py` have a template-based fallback. Preserve this pattern when modifying AI integration.
3. **`--no-rag` behavior** — The `--no-rag` flag disables ChromaDB retrieval context only; the Claude API is still called when `ANTHROPIC_API_KEY` is set. To get fully template-based output (no API calls), omit `ANTHROPIC_API_KEY` as well.
4. **Pydantic v2** — The project uses Pydantic v2 syntax throughout (`model_dump()`, `model_validate()`, `@field_validator`). Do not revert to v1 patterns.
5. **Data files are source of truth** — Business logic lives in `data/*.json`, not hardcoded in Python. Prefer editing JSON rules over adding Python conditionals.
6. **No database migrations required** — The feedback/metrics/models pipeline uses JSON files by default. `migrations/003_feedback_tables.sql` is provided for teams that want PostgreSQL persistence; it is not required to run the system.
7. **ChromaDB collection** — If changing `RAG_COLLECTION_NAME` in `config.py`, delete `chroma_db/` and re-run `index-kb`.
8. **Regex-heavy extraction** — `condition_extractor.py` uses case-insensitive regex. Test new patterns against varied capitalization.
9. **Template variables** — `violation_template` and `fix_template` strings use `{key}` placeholders replaced in `rule_matcher.py`. Adding new placeholders requires updating the substitution dict in that file.
10. **ML retraining gate** — `ModelTrainer._is_improvement()` must return `True` for a new model to be saved. The threshold is 0.02 absolute F1. When writing tests, mock `_is_improvement` to `True` to force saves.
11. **Scheduler graceful degradation** — `ContinuousLearningPipeline` checks `HAS_SCHEDULER` at import time; if APScheduler is missing the pipeline silently disables itself — it does not crash the server.
