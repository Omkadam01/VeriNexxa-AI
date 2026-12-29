# VeriNexxa AI — Technical Report (v1.0.0)

**Platform:** Independent Enterprise Healthcare Payment Integrity & Claims Intelligence Platform  
**Official Repository:** [Omkadam01/VeriNexxa-AI](https://github.com/Omkadam01/VeriNexxa-AI) (public)  
**Stable Release:** [v1.0.0](https://github.com/Omkadam01/VeriNexxa-AI/releases/tag/v1.0.0)  
**Live Public Demo:** [verinexxa-ai.onrender.com](https://verinexxa-ai.onrender.com/) (read-only synthetic demonstration)  
**Software License:** [MIT](../LICENSE) — Copyright © 2026 Om Kiran Kadam  
**Report Date:** 2026-12-29  

---

## 1. Executive Summary

VeriNexxa AI transforms fragmented healthcare claims, coding edits, policy documents, and utilization benchmarks into an explainable, auditable, human-in-the-loop payment integrity workbench. It operates strictly as a **decision-support system** — automated findings are review indicators, never proof of fraud and never grounds for automatic claim denial.

## 2. System Architecture

```text
Browser UI (EN / HI / MR / ES · Light/Dark · Mobile & Desktop)
        │
        ▼
Python ThreadingHTTPServer + AuthManager (platform_app.py, auth.py)
  ├─ PBKDF2-HMAC-SHA256 (260k), HttpOnly/SameSite/Secure cookies, CSRF, brute-force limiter
  ├─ CSP, HSTS, X-Frame-Options: DENY, X-Robots-Tag: noindex
  └─ Minimal unauthenticated /healthz
        │
        ├── Claims Engine (engine.py, registry.py)       — Integer-keyed PTP/MUE, atomic hot reload
        ├── Cross-Claim Patterns (patterns.py)            — Exact/near dupes, split billing, rolling freq, provider outliers
        ├── Policy Intelligence (policy.py, policy_intel.py) — Temporal applicability, conflicts, BM25 RAG, citation verifier, simulator
        ├── Risk Intelligence (risk.py)                   — MS-DRG peer benchmarking, IQR/MAD anomalies
        ├── Rule Studio (studio.py, studio_ext.py, ai.py) — line_units, same_day_pair, rolling_frequency, modifier_required + circuit breaker
        └── Analyst Audit Queue (audit.py)                — SQLite WAL, pre-sorted cache, dispositions, feedback stats, priority weights
```

## 3. Core Algorithms & Engineering

- **Claims Adjudication (`engine.py`):** Factorized integer-keyed CSR encounter/code indexing, binary-search PTP pair matching, single-pass `np.add.reduceat` MUE (`MAI 1–3`) aggregation, unique-map normalization, and optional PyArrow CSV export.
- **Cross-Claim Pattern Detection (`patterns.py`):** Deterministic sliding-window and grouping detectors for `EXACT_DUPLICATE`, `NEAR_DUPLICATE`, `SPLIT_BILLING`, `ROLLING_FREQUENCY`, and `PROVIDER_UTILIZATION_ANOMALY` (MAD Robust Z-score with zero-MAD ratio fallback). Legitimate repeat/distinct-site modifiers (`76/77/59/XE/XP/XS/XU` + `modifier_documented=True`) and `REPLACEMENT`/`CORRECTED` claim types suppress known false positives.
- **Temporal Policy Intelligence (`policy_intel.py`):** Enforces `effective_date <= as_of < expiration_date`, jurisdiction/provider matching, overlapping conflict detection, hybrid BM25 + exact-code retrieval, verbatim quotation verification, explicit abstention, claim-to-policy linkage, and hypothetical policy-change impact simulation.
- **Extended Rule Studio (`studio_ext.py`):** Adds `rolling_frequency` and `modifier_required` rules with strict Pydantic validation, temporal conflict detection, deterministic dry-run simulation, and mandatory human approval. External AI (`ai.py`) is protected by a TTL `ProviderCircuitBreaker` (2 failures → open 300 s, `<100 ms` failover to Groq/offline).
- **Scalable Audit Queue (`audit.py`):** SQLite WAL append-only `review_history`, separate workflow `status` vs. `disposition` (`Confirmed Issue`, `False Positive`, `Insufficient Documentation`, `Needs Policy Clarification`), analyst `assignee`, configurable priority weights, and pre-sorted `_base_items_cache` with live SQLite state overlay.

## 4. Data Provenance & Usage Rights

- **CMS Practitioner MUE (`2026 Q4`: 15,212 rows; `2027 Q1`: 15,275 rows):** Public CMS files, SHA-256 verified.
- **CMS DE-SynPUF Sample 1A Carrier (`4,423,377` normalized lines):** Public-use synthetic data (zero PHI); dates remapped & units imputed for MUE testing.
- **Shipped Policy & Risk Fixtures:** Explicitly labeled `SYNTHETIC_DEMO`.
- **Licensed CMS NCCI PTP Edit ZIPs (8 files):** Restricted by AMA CPT license terms; **not redistributed, bypassed, or fabricated**.
- See `docs/POLICY_PROVENANCE.md` for official CMS NCD/LCD and Hospital Price Transparency URLs and rights.

## 5. Verified Evaluation Results

| Metric | Measured Result | Scope / Basis |
|---|---|---|
| **12,164-finding Audit Queue latency** | **P50 `22.7 ms` · P95 `28.4 ms` · P99 `30.4 ms`** | 30 repeated paginated queries over 4 batches (`_base_items_cache` vs. uncached `1,263.4 ms` P50) |
| **True peak RSS (4×5k batches + queue)** | **`191.4 MiB`** | Windows `peak_wset`; safe headroom under Render 512 MB cap |
| **10k-line hosted-profile batch** | **`0.51 s`**, `6,573` findings (`+5.2 MiB` RSS delta) | Local Python 3.13 |
| **512 MiB / 0.5 CPU Docker container CI** | **PASSED** (`/healthz` + `/api/patterns/analyze` HTTP 200) | GitHub Actions Linux runner (`python:3.12-slim`) |
| **1,250-scenario 5-pattern synthetic eval** | **All 5 categories: 0 FP / 0 FN** (Wilson 95% CI reported) | Authored synthetic scenarios + 600 hard negatives (NOT real-world accuracy) |
| **Policy IR eval** | `0.53 ms` latency · Recall@1 = 1.00 · Recall@3 = 1.00 · MRR = 1.00 · Citation = 1.00 · Abstention = 1.00 | Labeled synthetic policy matrix incl. expired, future, OOS & injection |
| **Historical 1M-line claims benchmark** | `82.24 s` baseline → `16.29 s` enterprise repeat (`7.09 s` engine-only, `254 MiB` RSS) | Distinct Python/pandas stacks; single trial vs. `10.30 s` historical 3-trial median |
| **AI circuit-breaker failover** | **`< 100 ms`** open-circuit skip, 0 upstream calls | Deterministic offline fallback always available |

## 6. Security Architecture

- Configurable access modes: the public release provides a read-only synthetic demonstration; authenticated operator workflows support controlled review, mutations and optional live AI where authorized.
- PBKDF2-HMAC-SHA256 password hashing (260k iterations), HMAC-SHA256 signed `HttpOnly; SameSite=Lax; Secure` cookies, CSRF protection, server-side logout revocation, brute-force lockout (5 fails / 15 min).
- Strict `Host`/`Origin` validation, upload byte caps, formula-safe CSV exports, prompt-injection guards, zero PHI sent to external LLMs.
- Historical security audit: 31/31 HTTPS checks passed on an earlier authenticated demonstration configuration. The independent public release uses read-only mode; release verification reported successful health and read-only endpoints, with write routes returning HTTP 403.

## 7. Genuine Limitations & Non-Claims

1. **Not certified for PHI/HIPAA production** — synthetic & public-use data only.
2. **No real-world fraud detection accuracy claim** — synthetic benchmarks validate deterministic logic, not clinical outcomes.
3. **Licensed CMS PTP archives pending** — combined official PTP+MUE evaluation requires accepting AMA CPT license terms.
4. **Render free-tier constraints** — 15-minute idle spin-down (~50 s cold start) and ephemeral container SQLite storage.
5. **Gemini HTTP 503 observed during prior live test** — Groq (`openai/gpt-oss-20b`) passed live; circuit breaker + offline fallback protect reliability.

## 8. Software License & Third-Party Rights

VeriNexxa AI's original software is publicly released under the [MIT License](../LICENSE), Copyright © 2026 Om Kiran Kadam. Third-party dependencies, data and referenced materials retain their respective licensing and usage conditions; see [Third-Party Notices](../THIRD_PARTY_NOTICES.md) and [Policy Provenance](POLICY_PROVENANCE.md). Restricted CMS NCCI PTP archives and AMA CPT descriptions are not distributed.

## 9. Future Opportunities

- Persistent managed Postgres for multi-analyst audit durability.
- Integration of licensed CMS PTP archives and full native CMS Hospital MRF parsers.
- Multi-tenant SSO/RBAC identity & HIPAA BAA-eligible infrastructure.
- Calibrated real-world cohort studies under authorized data-use agreements.
