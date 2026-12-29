# VeriNexxa independent technical audit

Audit date 24 December 2026. The original ClaimGuard AI submission SHA-256 matched `182447815EC98A4B63B9AFB2F3F599891F764607E45C5D9D99AD439C9E2264B7`.

## 1. Functional requirements verified

| Requirement | Independent evidence |
|---|---|
| Platform and browser | Chrome exercised all 12 routes, four locale selections, both themes, all eight tour steps, uploads, rule approval, replay, registry comparison, reload, rollback, filtering and reports. Five representative pages checked at 1,440, 820 and 390 px. [Browser record](../evidence/verinexxa-browser/verification.json) |
| Claims | Separate fixture score, reference oracle, temporal edits, modifiers, MAI 1–3, ID reconciliation and durable snapshots. [Current benchmark](../evidence/verinexxa-claims-benchmark.json) |
| Policy | PDF, HTML, TXT and Markdown processing, checksum, version, duplicate checks, citation integrity and abstention. [Module verification](../evidence/verinexxa-module-verification.json) |
| Risk | Normalized CSV/JSON, minimum cohort, duplicate/invalid/non-case separation and synthetic score. [Module verification](../evidence/verinexxa-module-verification.json) |
| Audit and authorization | Cross-module findings, status, history, report and export. Operator-only source and review records unavailable in the anonymous synthetic workspace. [Security audit](SECURITY_AUDIT.md) |

## 2. Bugs identified and corrected

The public API previously resolved to the operator's store. Anonymous reads now resolve to synthetic stores. Public writes require a token. Authenticated report and CSV links use the same access boundary. The printable report uses an external script compatible with the webpage CSP. Multipart uploads preserve their original bytes. The guided interface updates the HTML language when the locale changes.

## 3. Improvements implemented

Policy extraction tracks per-field references, effective dates and explicit authorization or waiver, excludes instruction-like chunks and stores versions atomically. Risk separates compatible case rates by DRG, payer and plan, excludes ambiguous duplicate charges and labels synthetic rate references. Audit reads a bounded slice of findings and rejects wrong-module or unknown IDs. Provider response sizes, upload limits and HTTP access checks are enforced.

## 4. Tests and coverage

The baseline returned 42 passes and one skip. The final expanded run passed 52 tests with 82.46% statement coverage. Browser verification recorded 44 check entries, 15 page/viewport checks, and zero uncaught JavaScript errors. [Test log](../evidence/verinexxa-test-results.txt) · [Coverage JSON](../evidence/verinexxa-current-coverage.json)

## 5. Independent accuracy

| Dataset | Scope | TP | FP | FN | Precision / Recall / F1 |
|---|---|---:|---:|---:|---|
| Claims PTP | 310 shared fixture lines | 54 | 0 | 0 | 100% / 100% / 100% |
| Claims MUE | Same 310 fixture lines | 43 | 0 | 0 | 100% / 100% / 100% |
| Official MUE reference cases | 72 source-derived synthetic claim lines, MAI 1–3 | 28 | 0 | 0 | 100% / 100% / 100% |
| Statistical rate anomalies | 60 synthetic rates, 12 hospitals × 5 DRGs | 4 | 1 | 0 | 80% / 100% / 88.89% |

The Risk fixture also contains one separate data-quality placeholder. Replacing rate anomaly truth labels produced identical findings and cohort statistics. [Module scoring](../evidence/verinexxa-module-verification.json) · [MUE case evidence](../evidence/audit-mue.json)

## 6. Real and synthetic scope

The earlier whole-Carrier run evaluated 4,423,377 normalized DE-SynPUF lines from 2,370,667 source claim records against 15,212 Q4 and 15,275 Q1 official practitioner MUE rules. It produced 494,029 findings in 47.36 s including input read and adjudication. Carrier is CMS synthetic public-use data with mapped dates and imputed units. This audit exercised both official MUE releases again locally. Eight license-gated practitioner PTP ZIPs remain required for combined CMS evaluation. [Exact filenames and official terms links](DATASETS.md#individual-cms-ptp-downloads) · [Full Carrier record](../evidence/cms-carrier-full.json)

The six shipped policies are synthetic, including the Medicare-labeled baselines. The public source attempt and template check are recorded in the module verification evidence. Wider hospital MRF validation and the 10–15 independently labeled payer-policy target remain pending. [CMS coverage manual](https://www.cms.gov/regulations-and-guidance/guidance/manuals/downloads/ncd103c1_part4.pdf) · [CMS price transparency resources](https://www.cms.gov/priorities/key-initiatives/hospital-price-transparency/resources)

## 7. Measured performance

| Workload | Current enterprise result |
|---|---|
| One million fixture lines, engine only | 7.09 s, 141,085 lines/s |
| One million fixture lines, complete CSV path | 16.29 s, 61,401 lines/s, 2.46 s export, 254.0 MiB sampled peak RSS |
| One-million-line concurrent fixture reload | 18.67 s total, 0.995 s durable publication, one overlapping batch, zero missing or duplicate claim and line IDs |
| Public startup and first browser view | 4.22 s from process launch to health poll, 651 ms from Chrome navigation to heading |
| Browser navigation | 12.3 ms response end, 272.2 ms DOMContentLoaded, 416.9 ms load |
| Serving RSS | 85.6 MiB after the workflow and 86.3 MiB after 24 concurrent reads |
| Concurrent read responses | 24 requests, mean 264.6 ms, range 86–478 ms, including report generation |
| Policy and Risk operations | Policy text ingest 40.14 ms median, cited retrieval 1.27 ms median, 60-row Risk scoring 44.87 ms |

Windows 11, 4 cores and 8 logical cores, 7.85 GiB RAM, Python 3.12.13, pandas 3.0.1 and NumPy 2.3.5. The current 16.29 s measurement is a single trial. Antigravity's 45.24 s and the earlier ClaimGuard 10.30 s three-trial median are historical. [Current phase telemetry](../evidence/verinexxa-claims-benchmark.json) · [Prior repeats](../evidence/audit-repeat.json) · [Per-request latencies](../evidence/verinexxa-browser/verification.json)

## 8. Live AI verification

Groq passed its catalog, structured semantic verification and live explanation. Hindi and Spanish returned matching rules. Marathi did not return a verified match. Gemini model metadata passed, followed by a generation HTTP 503 and timeout. Catalog-listed Gemini 2.5 Flash returned HTTP 404 during generation. Offline rule authoring and explanation remain available. [Sanitized live report](AI_VERIFICATION.md)

## 9. Security findings

The previous VeriNexxa release contained live credential values in the example environment file. That ZIP was quarantined outside release outputs. The new example contains empty credential slots. Rotate both provider keys if the previous archive was shared. [Security audit](SECURITY_AUDIT.md)

## 10. Deployment readiness

Local startup and read-only public behavior were verified. The non-root image and Render blueprint were reviewed. Docker is unavailable on the audit host. No hosting or repository was published. [Deployment instructions](DEPLOYMENT.md)

## 11. Remaining limitations

- Combined CMS PTP and MUE claims evaluation requires the eight licensed PTP files.
- Native CMS MRF layouts require normalization. Real hospital cohort validation and the 10–15 payer-policy labeling scope are incomplete. OCR for scanned policies is external.
- The review queue samples up to 40 findings from the latest Claims batch and 40 current Risk leads. Older review history persists. Claims completeness depends on complete encounter grouping within the supplied batch.
- Navigation, core actions and tour are translated. Original source passages, some values, diagnostics and printable reports retain English or their source language.
- Gemini generation, Marathi semantic matching, optional Isolation Forest execution, container runtime and production capacity are unverified.

## 12. Deliverables

See `outputs/VeriNexxa/`, `outputs/VeriNexxa-Presentation.pptx`, `outputs/VeriNexxa-Enterprise-MVP.zip`, and `outputs/VeriNexxa-Release-Verification.md`.

