# Changelog

All notable changes to **VeriNexxa AI** are documented in this file.

## [1.0.0] — 2026-12-29

### Added
- **High-Throughput Deterministic Claims Engine:** Factorized integer-keyed CSR indexing, vectorized MUE (`MAI 1–3`) aggregation, modifier exception checks, quarter-aware snapshots, atomic hot reload, and exact historical replay.
- **Cross-Claim Pattern Detection (`claimguard/patterns.py`):** Exact duplicates, near-duplicates, split billing, rolling frequency spikes, and provider utilization anomalies (with zero-MAD ratio fallback) with explainable evidence and legitimate explanations.
- **Temporal Policy Intelligence (`claimguard/policy_intel.py`):** Effective/expiration applicability checks, jurisdiction/provider filtering, conflict detection, hybrid BM25 + exact-code retrieval, verbatim citation verification, abstention, claim-to-policy linkage, and hypothetical impact simulator.
- **Extended Rule Studio (`claimguard/studio_ext.py`):** `rolling_frequency` and `modifier_required` rules with strict Pydantic validation, conflict detection, dry-run simulation, and mandatory human approval.
- **AI Resilience (`claimguard/ai.py`):** Thread-safe TTL `ProviderCircuitBreaker` (`<100 ms` open-circuit failover) with deterministic offline fallback.
- **Scalable Analyst Work Queue (`claimguard/audit.py`):** Pre-sorted cache with live SQLite overlay (12,164 findings: P50 `22.7 ms`, P95 `28.4 ms`, P99 `30.4 ms`, peak RSS `191.4 MiB`), cross-batch pagination/search/sorting, separate workflow `status` vs. `disposition`, `assignee`, configurable priority weights, feedback analytics, and formula-safe CSV exports.
- **Enterprise Authentication & Security (`claimguard/auth.py`):** PBKDF2-HMAC-SHA256 hashing, signed `HttpOnly`/`SameSite=Lax`/`Secure` cookies, CSRF protection, brute-force lockout, `X-Robots-Tag: noindex`, HSTS, and CSP.
- **Dedicated Cross-Claim Patterns UI (`#claims-patterns`)** and **4-language responsive UI** (`en`, `hi`, `mr`, `es`, light/dark themes).
- **CI & Container Verification:** Automated `compileall`, `ruff`, `bandit`, forbidden-file scan, `pytest` (`71 passed, 1 skipped`, `84%` coverage), `pip check`, and **512 MiB / 0.5 CPU Docker container test**.

### Changed
- Established standalone **VeriNexxa AI** product identity, added MIT `LICENSE`, `THIRD_PARTY_NOTICES.md`, `docs/TECHNICAL_REPORT.md`, and `docs/VeriNexxa-AI-Technical-Report.pdf`.
