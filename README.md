# VeriNexxa AI

**Healthcare Payment Integrity & Decision-Support Platform** — *Turning Complex Data into Trusted Decisions.*

> **Official Release:** `v1.0.0` (Public · MIT License · Copyright © 2026 Om Kiran Kadam)  
> **Live Public Demo:** [https://verinexxa-ai.onrender.com](https://verinexxa-ai.onrender.com) · **Release Assets:** [v1.0.0](https://github.com/Omkadam01/VeriNexxa-AI/releases/tag/v1.0.0)

## Product Demonstration

[![VeriNexxa AI v1.0.0 Demonstration](docs/demo-thumbnail.png)](https://github.com/Omkadam01/VeriNexxa-AI/releases/download/v1.0.0/VeriNexxa-AI-v1.0.0-Demo.mp4)

- **Watch / Download Video (1080p MP4, 02:37):** [VeriNexxa-AI-v1.0.0-Demo.mp4](https://github.com/Omkadam01/VeriNexxa-AI/releases/download/v1.0.0/VeriNexxa-AI-v1.0.0-Demo.mp4) · [Subtitles (SRT)](https://github.com/Omkadam01/VeriNexxa-AI/releases/download/v1.0.0/VeriNexxa-AI-v1.0.0-Demo.srt)
- **Technical Report (8-page PDF):** [VeriNexxa-AI-Technical-Report.pdf](https://github.com/Omkadam01/VeriNexxa-AI/releases/download/v1.0.0/VeriNexxa-AI-Technical-Report.pdf)
- **Presentation (16-slide deck):** [PDF](https://github.com/Omkadam01/VeriNexxa-AI/releases/download/v1.0.0/VeriNexxa-AI-Presentation.pdf) · [PPTX](https://github.com/Omkadam01/VeriNexxa-AI/releases/download/v1.0.0/VeriNexxa-AI-Presentation.pptx)

## Core Capabilities

- **High-Throughput Claims Engine (`claimguard/engine.py`, `registry.py`):** Quarter-aware PTP & MUE (`MAI 1–3`) adjudication with integer-keyed CSR indexing, vectorized aggregation, atomic hot reload, and exact historical replay.
- **Cross-Claim Pattern Detection (`claimguard/patterns.py`):** Deterministic detection of exact duplicates, near-duplicates, split billing, rolling frequency spikes, and provider utilization anomalies (with zero-MAD ratio fallback) — strictly review indicators, never auto-denials.
- **Temporal Policy Intelligence (`claimguard/policy.py`, `policy_intel.py`):** Strict effective/expiration applicability, jurisdiction checks, conflict detection, hybrid BM25 + exact-code retrieval, verbatim citation verification, abstention, claim-to-policy linkage, and hypothetical impact simulation.
- **Extended Rule Studio (`claimguard/studio.py`, `studio_ext.py`, `ai.py`):** Supports `line_units`, `same_day_pair`, `rolling_frequency`, and `modifier_required` rules with Pydantic validation, conflict detection, dry-run simulation, mandatory human approval, and a TTL AI provider circuit breaker (Groq verified live, offline deterministic fallback always available).
- **Scalable Analyst Audit Queue (`claimguard/audit.py`):** SQLite WAL append-only history, pre-sorted cache with live state overlay, cross-batch pagination/search/sorting, separate workflow `status` vs. `disposition` (false-positive feedback), `assignee`, configurable priority weights, and formula-safe CSV exports.
- **Security & Access Control (`claimguard/auth.py`):** PBKDF2-HMAC-SHA256 authentication, signed `HttpOnly`/`SameSite=Lax`/`Secure` cookies, CSRF protection, brute-force lockout, `X-Robots-Tag: noindex`, HSTS, and CSP.

## Verified Metrics (Development Release Candidate)

- **12,164-finding Audit Queue:** P50 `22.7 ms` · P95 `28.4 ms` · P99 `30.4 ms` · Peak RSS `191.4 MiB`.
- **10k-line hosted-profile batch:** `0.51 s` (`+5.2 MiB` RSS delta).
- **512 MiB / 0.5 CPU Docker container CI:** Passed on GitHub Actions Linux runner (`python:3.12-slim`).
- **1,250-scenario 5-pattern synthetic eval:** P=1.000, R=1.000, FPR=0.000 *(synthetic logic verification only — not real-world fraud accuracy)*.
- **Full Technical Report:** [docs/TECHNICAL_REPORT.md](docs/TECHNICAL_REPORT.md) · **Policy Provenance:** [docs/POLICY_PROVENANCE.md](docs/POLICY_PROVENANCE.md) · **Git Migration Plan:** [docs/MIGRATION_PLAN.md](docs/MIGRATION_PLAN.md)

## Quick Start

```sh
python -m venv .venv
python -m pip install -r requirements.lock
python -m pytest -q --cov=claimguard
python -m claimguard.platform_app --port 8770
```

## Important Disclaimers

VeriNexxa AI is a **decision-support platform** for human analysts. It uses synthetic and public-use data only, is **not HIPAA-certified for identifiable patient data**, and does **not** automatically deny healthcare claims.

---


**Unified Healthcare Intelligence & Payment Integrity Platform** — *Turning Complex Data into Trusted Decisions.*

Developed by **Team Innovexxa**. VeriNexxa is an Enterprise MVP integrating claims adjudication, policy provenance and Q&A, hospital rate anomaly analysis, and a unified cross-module audit workflow on top of the audited ClaimGuard AI engine.

> **Hackathon submission separation:** This repository (`VeriNexxa`) contains the expanded Enterprise MVP. The original **EXL × IIT Madras Shaastra 2027 Problem Statement 3** submission (`ClaimGuard-AI`) is preserved separately and unmodified.

## Vision and Core Capabilities

Payment-integrity teams typically work across disconnected tools for coding edits, payer policy PDFs, hospital price files, and audit queues. VeriNexxa brings those workflows into one deterministic-first, human-in-the-loop platform:

| Module | Purpose | Current Data Scope |
|---|---|---|
| **VeriNexxa Claims** | Quarter-aware PTP & MUE adjudication, hot reload, historical replay, and AI Rule Studio (all 9 PS3 workflows) | 310-line fixture suite; historical 4,423,377 DE-SynPUF Carrier lines against official MUE 2026Q4 & 2027Q1; 8 licensed PTP ZIPs pending |
| **VeriNexxa Policy** | PDF/HTML/TXT/Markdown ingestion, SHA-256 checksum and version provenance, policy comparison, and grounded cited Q&A | MVP: 6 synthetic policies and 1 public CMS PDF excerpt check |
| **VeriNexxa Risk** | Normalized CSV/JSON rate ingestion, MS-DRG peer benchmarking by payer and plan, IQR/MAD anomaly detection, and data-quality checks | MVP: 60 synthetic rates (12 hospitals × 5 DRGs) |
| **VeriNexxa Audit** | Unified cross-module review queue, heuristic priority scores, SQLite reviewer workflow & history, printable HTML/PDF & formula-safe CSV reports | Live integration across Claims, Policy, and Risk findings |

Shared platform features:
- Custom VeriNexxa geometric SVG branding (dark, light, monogram, favicon).
- Multilingual UI supporting **English (`en`)**, **Hindi (`hi`)**, **Marathi (`mr`)**, and **Spanish (`es`)** with English fallback; medical codes, rule IDs, and metrics remain invariant.
- Persistent light and dark themes and an 8-step guided demo tour.
- Explicit demo isolation (`local`, `public`, and `readonly` modes) — anonymous `public` visitors receive a separate synthetic workspace while operator data and all write routes require `CLAIMGUARD_ADMIN_TOKEN`.
- Optional AI authoring via Groq and Gemini with strict Pydantic schema validation, conflict checks, shadow simulation, human approval, and full offline fallback.

## Architecture

```mermaid
flowchart LR
    UI["Web UI (en/hi/mr/es, Light/Dark)"] --> HTTP["ThreadingHTTPServer (platform_app.py)"]
    HTTP --> Auth["Demo Mode & Auth Boundary (local / public / readonly)"]
    Auth --> Claims["Claims Engine & Rule Registry (engine.py, registry.py)"]
    Auth --> Studio["AI Rule Studio (studio.py, ai.py)"]
    Auth --> Policy["Policy Ingestion & Cited Q&A (policy.py)"]
    Auth --> Risk["Risk Peer Benchmarking (risk.py)"]
    Claims --> Audit["Unified Audit Queue (audit.py)"]
    Policy --> Audit
    Risk --> Audit
    Studio --> DB1[("studio.sqlite3")]
    Audit --> DB2[("audit.sqlite3 (WAL)")]
    Policy --> Store1["policies.json"]
    Risk --> Store2["latest.json"]
    Claims --> Store3["registry-*.json + gzip bundles"]
```

For processing semantics, encounter grouping, and generation pinning, see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Technology Stack

- **Backend:** Python 3.12+ (audited on 3.12.13), standard-library `ThreadingHTTPServer`, SQLite (WAL mode)
- **Data & Validation:** pandas, NumPy, Pydantic v2, openpyxl, pypdf, psutil; optional PyArrow for fast CSV/Parquet export
- **AI Providers (optional):** Groq (`openai/gpt-oss-20b`), Google Gemini (`gemini-3.8-flash`), plus offline deterministic templates
- **Frontend:** Vanilla HTML, CSS, JavaScript, custom SVG brand assets
- **Testing & CI:** pytest, pytest-cov, GitHub Actions
- **Packaging & Deployment:** Dockerfile (`python:3.12-slim`, non-root user), Render Blueprint (`render.yaml`)

## Interface Previews

The workspace opens on claim outcomes, prioritized findings, and recent audit activity. Rule administration, data provenance and measured benchmarks are under **Rule tools**. The captures use the seeded synthetic workspace.

![VeriNexxa workspace overview](evidence/ui-redesign/overview-after.png)

[Before and after, browser verification, and workflow map](docs/UI_REDESIGN.md)

## Independently Verified Results vs. Pending Work

All measurements below come from the independent technical audit dated 24 December 2026 ([docs/INDEPENDENT_AUDIT.md](docs/INDEPENDENT_AUDIT.md)). **Synthetic fixture benchmarks are distinct from official CMS production evaluations.**

### Verified Results

- **Automated tests:** **52 passed, 0 failed** (`pytest -q --cov=claimguard`). See [evidence/verinexxa-test-results.txt](evidence/verinexxa-test-results.txt).
- **Statement coverage:** **82.46%** (`2,811 / 3,409` statements). See [evidence/verinexxa-current-coverage.json](evidence/verinexxa-current-coverage.json).
- **1M-line synthetic fixture benchmark** (Windows 11, 4 cores / 8 logical, 7.85 GiB RAM, Python 3.12.13, pandas 3.0.1, NumPy 2.3.5, single trial, [evidence/verinexxa-claims-benchmark.json](evidence/verinexxa-claims-benchmark.json)):
  - Engine only: **7.09 s** (`141,085 lines/s`)
  - Complete end-to-end CSV (read, normalize, adjudicate, PyArrow export): **16.29 s** (`61,401 lines/s`, `2.46 s` export, `254.0 MiB` peak RSS)
- **Concurrent rules reload (1M fixture lines):** **18.67 s** total, **0.995 s** durable atomic publication, 1 overlapping batch, `200,000` claim IDs and `1,000,000` line IDs reconciled with **0 dropped and 0 duplicate IDs**.
- **Live AI verification (Groq):** `openai/gpt-oss-20b` passed catalog lookup, live schema-constrained rule generation, semantic verification, and explanation; Hindi and Spanish instructions returned matching rules ([docs/AI_VERIFICATION.md](docs/AI_VERIFICATION.md)).
- **Fixture & synthetic accuracy:**
  - Claims PTP (310 shared fixture lines): 54 TP, 0 FP, 0 FN (100% / 100% / 100%)
  - Claims MUE (same 310 fixture lines): 43 TP, 0 FP, 0 FN (100% / 100% / 100%)
  - Official MUE reference cases (72 source-derived synthetic lines, MAI 1–3): 28 TP, 0 FP, 0 FN (100% / 100% / 100%)
  - Risk statistical anomalies (60 synthetic rates): 4 TP, 1 FP, 0 FN (80% precision, 100% recall, 88.89% F1)
- **Historical ClaimGuard DE-SynPUF Carrier run (MUE only):** 4,423,377 normalized lines evaluated against official practitioner MUE 2026Q4 (15,212 rules) and 2027Q1 (15,275 rules) in 47.36 s (input read + adjudication, excluding export), producing 494,029 review findings. Carrier uses mapped dates and imputed units; see [evidence/cms-carrier-full.json](evidence/cms-carrier-full.json).
- **Browser & startup:** 4.22 s server startup to `/healthz`; 44 browser checks and 15 viewport checks (1,440 / 820 / 390 px) with 0 uncaught JS errors ([evidence/verinexxa-browser/verification.json](evidence/verinexxa-browser/verification.json)).

### Pending / Unverified Work

- **Official CMS practitioner PTP verification:** Eight AMA license-gated practitioner PTP ZIPs are not included and must be downloaded manually by an authorized user ([docs/DATASETS.md](docs/DATASETS.md#individual-cms-ptp-downloads)). Combined official PTP + MUE evaluation remains pending.
- **Gemini live generation verification:** Model metadata returned `generateContent`, but `gemini-3.8-flash` returned HTTP 503 and timeout, and catalog-listed `gemini-2.5-flash` returned HTTP 404 during the bounded audit.
- **Marathi semantic AI matching:** Marathi UI localization works, but live Groq authoring for Marathi did not return a verified rule match during the audit.
- **Docker execution:** `Dockerfile` and `render.yaml` are provided and reviewed, but container runtime execution was not verified because Docker was unavailable on the audit host.
- **Broader payer-policy and hospital MRF validation:** Native CMS MRF layouts require normalization; the 10–15 independently labeled payer-policy benchmark and real hospital cohort validation remain incomplete.

## Quick Start

```sh
python -m venv .venv
source .venv/bin/activate   # Windows PowerShell: .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m claimguard.platform_app --port 8770
```

Open <http://127.0.0.1:8770/>. Offline mode requires no credentials or external datasets.

To enable optional live AI authoring, copy `.env.example` to `.env` (git-ignored) and set your own provider key(s):

```sh
cp .env.example .env
# Edit .env with your own GEMINI_API_KEY and/or GROQ_API_KEY
```

To install optional PyArrow acceleration for fast CSV/Parquet benchmark exports:

```sh
python -m pip install -r requirements-parquet.txt
```

To run the test suite and coverage report locally:

```sh
python -m pytest -q --cov=claimguard --cov-report=term-missing
```

To run the legacy PS3-only ClaimGuard dashboard inside this repo:

```sh
python -m claimguard.app --port 8765
```

## Deployment Readiness

VeriNexxa includes a non-root `Dockerfile`, `.dockerignore`, and a free-tier Render Blueprint (`render.yaml`) configured with `healthCheckPath: /healthz` and `CLAIMGUARD_DEMO_MODE=public`. See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for environment variables, SQLite state initialization, and post-deployment verification steps. No paid services or production deployments have been initiated.

## Known Limitations and Roadmap

Current limitations:
- Combined official PTP + MUE evaluation requires the eight licensed CMS PTP archives.
- Audit queue samples up to 40 findings from the latest Claims batch and 40 current Risk leads (older review history persists).
- Claims completeness requires complete encounter grouping inside each submitted batch.
- OCR for scanned policy PDFs is external.
- Some source passages, diagnostic strings, and printable reports remain in English or their source language.
- Multi-tenant identity, PHI/HIPAA certification, and production load testing are outside the current MVP scope.

Planned roadmap:
1. Complete official CMS practitioner PTP intake and combined PTP + MUE evaluation (after licensed archive download).
2. Add native CMS Hospital Price Transparency MRF (tall/wide JSON & CSV) normalization adapters and evaluate against real hospital cohorts.
3. Expand independently labeled payer-policy benchmark set (target: 10–15 policies).
4. Re-verify Gemini live generation once model endpoint availability stabilizes and improve Marathi rule-authoring prompts.
5. Verify Docker container execution, load-test hosted deployments, and add optional multi-tenant authentication.

## Documentation Index

- [Independent audit & benchmarks](docs/INDEPENDENT_AUDIT.md)
- [Architecture & adjudication semantics](docs/ARCHITECTURE.md)
- [HTTP API reference](docs/API.md)
- [Deployment guide (Render / Docker)](docs/DEPLOYMENT.md)
- [Dataset acquisition & provenance](docs/DATASETS.md)
- [Five-minute demo guide](docs/DEMO.md)
- [Verification methodology](docs/METHODOLOGY.md)
- [Live AI verification](docs/AI_VERIFICATION.md)
- [Security audit](docs/SECURITY_AUDIT.md)
- [Security policy](SECURITY.md)
- [AI usage disclosure](docs/AI_DISCLOSURE.md)
- [Historical ClaimGuard PS3 results](docs/RESULTS.md)
- [Submission checklist](docs/SUBMISSION_CHECKLIST.md)
- [Requirements traceability](docs/TRACEABILITY.md)
- [Contributing guide](CONTRIBUTING.md)
- [Presentation deck](VeriNexxa-Presentation.pptx)

## License

License selection is pending repository owner confirmation. No `LICENSE` file has been added yet; all rights remain reserved by default until a license is explicitly chosen.
