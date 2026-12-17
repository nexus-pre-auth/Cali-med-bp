# Autonomous HCAI Compliance Engine

> Streamlining California Healthcare Construction Plan Reviews

An AI-powered compliance engine that drafts HCAI-style plan review comments for California healthcare construction projects. It combines condition extraction from drawings, a structured rule set, and a RAG (Retrieval-Augmented Generation) layer grounded in Title 24 passages, PINs, CANs, and HCAI/OSHPD's own published Standard Review Comments.

### Current status — read before quoting any numbers

This is a working prototype in an invite-only pilot. Measured against real AHJ output, it has **not** been validated.

| | Count |
|---|---|
| Matching rules (`data/hcai_rules.json`) | 15 |
| Knowledge-base passages indexed for RAG | 286 |
| — of which HCAI/OSHPD published Standard Review Comments | 263 (241 comments, structural and geotechnical, OSHPD 1 and 2, 2010/2013/2016 CBSC) |
| — Title 24 passages | 12 |
| — PINs / CANs | 11 |
| Ground-truth violations for validation (`data/sample_violations.json`) | 6 |

**Accuracy against real HCAI review comments is currently unmeasured.** A meaningful figure needs a ground-truth corpus of real plan review comments paired with the drawings that produced them; six sample violations cannot support an accuracy claim. 85% is the project's target, not a result.

The validation report deliberately separates two numbers. *Ground truth* measures output against known AHJ findings. *Self-consistency* checks internal wiring — that severities are assigned, that violations are sorted — and passes by construction. Only the first is accuracy. Do not blend them into one figure.

### What the engine will not claim

Three guards keep output defensible, because a fabricated comment costs more
credibility than a missed one:

- **Word-boundary keyword matching.** Earlier versions matched keywords as bare
  substrings, so `"OR"` matched "for" and `"ER"` matched "water" — every
  document reported an operating room.
- **Negation and scope awareness.** "No emergency power in this area",
  "Existing OR to remain, N.I.C." and "Isolation room: none" are read as
  absences. Excluded matches are listed in the report rather than dropped.
- **Evidenced findings separated from verification items.** A rule that fires
  on occupancy type alone is reported as a point to verify, not a violation,
  because nothing in the document evidenced it.

### Document sufficiency

The engine refuses to issue comments when a document established fewer than
three groups of project conditions (occupancy, construction, systems, rooms,
seismic). A document that states only an occupancy type cannot support a
plan review, and issuing comments from one produces confident fabrications.
`DecisionEngine.assess()` returns the reason alongside the result.

Coverage is also uneven: the published standard comments cover structural and geotechnical review. Architectural, mechanical, plumbing, and fire & life safety are not yet represented.

---

## How It Works

```
Raw Project Drawings & Specs (PDF/DWG)
          │
          ▼
┌─────────────────────────────────────┐
│  Step 1: Automated Data Extraction  │
│  • Occupancy / facility type        │
│  • MEP systems (HVAC, electrical,   │
│    plumbing, medical gas)           │
│  • Room types and adjacencies       │
│  • Seismic design data (zone, SDS)  │
└─────────────────────────────────────┘
          │
          ▼
┌─────────────────────────────────────┐
│  Step 2: Intelligent Decision       │
│          Mapping                    │
│  • Matches conditions against the   │
│    structured HCAI rule set         │
│  • Severity scoring:                │
│    Critical / High / Medium / Low   │
└─────────────────────────────────────┘
          │
          ▼
┌─────────────────────────────────────┐
│  Step 3: RAG-Backed Reporting       │
│  • Retrieves Title 24, PIN, CAN     │
│    passages relevant to each issue  │
│  • Claude API generates AHJ-style   │
│    plan review comments             │
│  • Step-by-step compliance fixes    │
└─────────────────────────────────────┘
          │
          ▼
    HCAI-Style Report
    (Text / JSON / HTML)
```

---

## Features

- **PDF Parser** — extracts text, tables, and metadata from project drawings and specifications
- **Condition Extractor** — identifies occupancy type, MEP systems, room types, seismic data, and location
- **Decision Engine** — matches conditions against a structured HCAI rules dataset with 15+ rule categories
- **Severity Scoring** — prioritizes issues as Critical, High, Medium, or Low based on life-safety impact
- **RAG Knowledge Base** — ChromaDB vector store of Title 24 passages, PINs, CANs, and HCAI's published Standard Review Comments
- **AHJ Comment Generator** — Claude-powered generation of accurate plan review comments with citations
- **Report Generator** — outputs Text, JSON, and HTML reports with prioritized violations and fixes
- **Validation Checklist** — harness for benchmarking accuracy against known AHJ findings (awaiting a real ground-truth corpus)

---

## Installation

```bash
# Clone the repository
git clone <repo-url>
cd Cali-med-bp

# The CLI needs only the core layer
pip install -r requirements.txt

# Set your Anthropic API key (optional — fallback mode available without it)
export ANTHROPIC_API_KEY=sk-ant-...
```

Dependencies are layered, because the CLI genuinely does not need the web
server, the ML pipeline or the vector store — CI proves that by running a real
review with none of them installed:

| File | Adds | Needed for |
|---|---|---|
| `requirements.txt` | core | `review`, `demo`, `batch`, `validate`, `doctor` |
| `requirements-web.txt` | FastAPI, Supabase | `serve`, `asgi:app` |
| `requirements-ml.txt` | scikit-learn, pandas | retraining jobs |
| `requirements-rag.txt` | ChromaDB, torch (~1.2 GB) | `index-kb`, retrieval |
| `requirements-dev.txt` | pytest, flake8, pip-audit | tests and lint |

Python 3.12 or newer is required for the ML layer (numpy 2.5.3 requires it).
The core CLI also runs on 3.11.

Without the RAG layer the knowledge base reports a **degraded** — not failed —
state and comment generation falls back to templates. The service still
answers.

### Check the configuration before trusting a deployment

```bash
python main.py doctor
```

It prints every setting with secrets masked, the active generation and
persistence modes, and a per-check readiness report. It **exits non-zero when
the configuration would stop a server starting**, so it can gate a release in
CI. Run it first whenever something behaves strangely.

### Run the server

```bash
pip install -r requirements-web.txt
uvicorn asgi:app --host 0.0.0.0 --port 8000
```

| Endpoint | Purpose |
|---|---|
| `/healthz` | Liveness. Touches no dependency, so it answers while the index warms. |
| `/readyz` | Readiness, per check. Returns 503 when the service should not take traffic. |

The server **refuses to start** if nothing can be persisted. Either configure
`SUPABASE_URL` with a key, or set `ALLOW_LOCAL_STORE_FALLBACK=1` to state
explicitly that state may be written to the container filesystem and lost on
every redeploy. The earlier behaviour — accepting a submission, returning 201
and silently dropping it — is gone.

### Container

```bash
docker build -t hcai:api .                                  # core + web, 452 MB
docker build -t hcai:cli --build-arg LAYERS="requirements.txt" .
docker run -e ALLOW_LOCAL_STORE_FALLBACK=1 -p 8000:8000 hcai:api
```

Runs as a non-root user, carries no compiler, and works with a read-only root
filesystem (mount a volume or tmpfs over `/app/output`). Behind a TLS-inspecting
proxy, drop the proxy's root certificate in as `ca-bundle.crt` before building;
it is used in the build stage only and never ships in the image.

---

## Usage

### Run a compliance review on a PDF

```bash
python main.py review --input project_drawings.pdf --name "Valley Hospital" --format html
```

### Run the built-in demo

```bash
python main.py demo
```

### Index the regulatory knowledge base

```bash
python main.py index-kb
```

### Run validation against known violations

```bash
python main.py validate --input project.pdf --ground-truth data/sample_violations.json
```

### Available options

```
review [OPTIONS]
  -i, --input PATH          PDF or text file to review
  -t, --text TEXT           Inline project description text
  -n, --name TEXT           Project name for report
  -f, --format [text|json|html|all]   Output format (default: all)
  -o, --output-dir PATH     Output directory
  --no-rag                  Skip RAG/Claude enrichment (faster)
  --validate                Run validation checklist after review
  --ground-truth PATH       Ground truth JSON for validation
```

---

## Project Structure

```
Cali-med-bp/
├── main.py                        # CLI entrypoint
├── config.py                      # Configuration settings
├── requirements.txt
├── data/
│   ├── hcai_rules.json            # HCAI-specific compliance rules
│   ├── title24_references.json    # Title 24 regulatory passages
│   ├── pins_cans.json             # HCAI Policy Intent Notices & CANs
│   ├── hcai_standard_comments.json # HCAI/OSHPD published Standard Review Comments
│   └── sample_violations.json     # Ground truth for validation
├── src/
│   ├── parser/
│   │   ├── pdf_parser.py          # PDF/text document parser
│   │   └── condition_extractor.py # Extracts structured project conditions
│   ├── engine/
│   │   ├── decision_engine.py     # Main compliance decision orchestrator
│   │   ├── rule_matcher.py        # Matches conditions to HCAI rules
│   │   └── severity_scorer.py     # Assigns Critical/High/Medium/Low
│   ├── rag/
│   │   ├── knowledge_base.py      # ChromaDB vector store for regulations
│   │   └── generator.py           # Claude-powered AHJ comment generation
│   ├── reports/
│   │   └── report_generator.py    # Text / JSON / HTML report output
│   └── validation/
│       └── checklist.py           # Accuracy measurement checklist
└── tests/
    ├── test_parser.py
    ├── test_engine.py
    └── test_rag.py
```

---

## Compliance Coverage

| Discipline | Example Rules | Severity |
|---|---|---|
| Infection Control | Isolation room negative pressure, OR positive pressure, HEPA filtration | Critical |
| Structural / Seismic | OSHPD anchorage (Zone D/E, Ip=1.5), seismic ceiling systems | Critical |
| Essential Electrical System | EES branch separation, NFPA 99, transfer time | Critical |
| Medical Gas | NFPA 99 compliance, zone valves, alarm panels | Critical |
| Fire Protection | Smoke compartmentalization, smoke barriers | Critical |
| Ventilation | ICU/OR/SPD ACH rates, pressure differentials | High |
| Plumbing | ASSE 1070 mixing valves, scrub sinks, Legionella control | High |
| Electrical | Patient care circuits, isolated ground receptacles | High |
| Accessibility | CBC Chapter 11B, turning radii, grab bars | Medium |

---

## Regulatory References

- **Title 24 Part 2** — California Building Code (CBC)
- **Title 24 Part 3** — California Electrical Code (CEC / NFPA 70 Article 517)
- **Title 24 Part 4** — ASHRAE Standard 170 (Ventilation in Healthcare)
- **Title 24 Part 5** — California Plumbing Code (CPC)
- **NFPA 99** — Health Care Facilities Code
- **NFPA 101** — Life Safety Code
- **HCAI PINs** — Policy Intent Notices (18-01 through 25-04)
- **HCAI CANs** — Construction Advisory Notices
- **FGI Guidelines 2018** — Facility Guidelines Institute

---

## License

MIT License — Copyright 2026 Mason
