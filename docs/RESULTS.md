# Verified results

## Results at a glance

- **Current independent fixture run:** 10.30 seconds median (9.85–23.41) for three one-million-line trials with complete CSV export.
- **Historical fixture handoff:** 45.24 seconds end-to-end on Antigravity’s software stack. The chart and phase table below preserve that run.
- **Complete Carrier:** 4,423,377 normalized lines evaluated with two official practitioner MUE releases. This is the full public archive. The earlier 8 MiB prefix is a separate pilot.

[Independent comparison and scope](AUDIT_REPORT.md) · [Submission checklist](SUBMISSION_CHECKLIST.md)

## Historical one-million-line fixture benchmark (Antigravity handoff)

The benchmark processes 1,000,000 synthetic claim lines in batches of 100,000 (every encounter kept whole within one batch). It exercises historical service dates, documented and undocumented modifier exceptions, PTP conflicts, and line-level/daily MUE overages, producing **571,591 PTP and MUE findings** (309,091 MUE + 262,500 PTP).

Host: Windows 11, Intel Core i5-8350U (4 physical / 8 logical cores), 7.85 GiB RAM, Python 3.13.0, pandas 2.3.3, NumPy 2.1.3, PyArrow 18.1.0.

### Before vs. after optimization

| Phase (1,000,000 lines) | Initial baseline (Codex) | Optimized (final) | Speedup |
|---|---:|---:|---:|
| Engine only, normalized inputs | 23.92 s (41,800 lines/s) | **12.57 s (79,554 lines/s)** | **1.90×** |
| **End-to-end CSV (read + normalize + adjudicate + export)** | 82.24 s (12,160 lines/s) | **45.24 s (22,106 lines/s)** | **1.82×** |
| — CSV read | 4.18 s | 4.77 s | — |
| — Normalize | 21.54 s | 15.30 s | 1.41× |
| — Adjudicate (engine) | 21.66 s | 11.81 s | 1.83× |
| — Full CSV export (1M lines + 571k findings) | 34.66 s (pandas) | 12.90 s (PyArrow CSV) | 2.69× |
| Concurrent processing & durable reload | 49.79 s (20,086 lines/s) | **22.20 s (45,037 lines/s)** | **2.24×** |

### Key optimizations implemented

1. **Integer-keyed encounter/code CSR indexing & binary-search PTP matching** (`claimguard/engine.py`): eliminates string-keyed Cartesian pair self-joins inside encounters and reuses a single factorized index across both PTP and daily MUE (`MAI 2/3`) aggregation via `np.add.reduceat`.
2. **Pre-indexed `code_one` lookup for large PTP tables** (`claimguard/registry.py`): lazily indexes active PTP rows (>10,000 rows) by `code_one` at bundle creation so batch evaluations never scan non-observed rules across full CMS corpora.
3. **Unique-map normalization & fast duplicate detection** (`claimguard/engine.py`): validates regexes, dates, quarters, units, and casing once per distinct value, eliminating redundant DataFrame passes and `FutureWarning` concat overhead.
4. **Fast CSV serialization** (`claimguard/export.py`): uses optional PyArrow CSV (`--writer pyarrow`, clean `YYYY-MM-DD` date formatting, `quoting_style="needed"`) with automatic fallback to buffered stdlib `csv.writer` (`--writer buffered`).
5. **Memory telemetry** (final run): engine-only peak RSS **256.4 MiB**; end-to-end CSV peak RSS **404.6 MiB**; concurrent reload peak RSS **460.8 MiB**. Pre-generating the 1M-line CSV fixture took 11.81 s and is reported separately.

### Concurrent reload reconciliation

- Durable registry journal with atomic pointer swap: 1 release validated and published in **870.0 ms**, overlapping 1 active adjudication batch (median batch engine time **1.01 s**, max finish gap **5.07 s**).
- Generation 2 processed **100,000 lines** (20,000 Q2 lines correctly flagged `NO_VERSION`).
- Generation 3 processed **900,000 lines** (18,000 findings from the newly loaded Q2 rule `PTP:A1001:A1008`).
- Reconciliation across **200,000 claim IDs** and **1,000,000 line IDs**: **0 dropped claims, 0 duplicate claims, 0 dropped lines, 0 duplicate lines**.

[Benchmark telemetry](../evidence/benchmark.json)

## Scale hot-reload verification

Measured separately in [evidence/reload-scale.json](../evidence/reload-scale.json):

| Scenario | Prepare / Index | Save | Load, validate & publish | Eval 10k lines |
|---|---:|---:|---:|---:|
| **Official CMS MUE 2026Q4** (15,212 rows) | 0.62 s | — | 0.54 s | — |
| **Official CMS MUE 2027Q1** (15,275 rows) | 0.53 s | — | 0.49 s | — |
| **Synthetic 100k PTP/quarter** (200k total rules) | 0.86 s | 3.00 s (both) | 3.28 s (Q4) / 2.53 s (Q1) | **0.12 s** (1,091 findings) |

## Expected-edit accuracy (310 independently authored lines)

Expected labels were written directly from the documented rule specification — never by running `engine.py`:

| Suite | Lines | Adjudication TP | Precision | Recall | F1 | FP / FN | Status mismatches | Diagnostic mismatches |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [Baseline fixture](../tests/expected_claims.csv) | 51 | 15 | **100.0%** | **100.0%** | **100.0%** | 0 / 0 | 0 | 0 |
| [Extended suite](../tests/expected_claims_extended.csv) | 259 | 82 | **100.0%** | **100.0%** | **100.0%** | 0 / 0 | 0 | 0 |
| **Combined total** | **310** | **97** | **100.0%** | **100.0%** | **100.0%** | **0 / 0** | **0** | **0** |

In addition, `test_independent_python_reference_oracle` cross-checks the vectorized engine against an independent pure-Python textbook adjudicator across 180 randomized encounters with mixed providers, beneficiaries, dates, modifiers, and documentation markers (exact match).

- **Scope caveat**: Accuracy scores measure behavior against our documented synthetic fixture rules, not full licensed CMS PTP corpus labels.

[Baseline accuracy JSON](../evidence/accuracy.json) · [Extended accuracy JSON](../evidence/accuracy-extended.json)

## Automated tests & coverage

- **24 passed, 0 failed** (`pytest -q --cov=claimguard`).
- **85% total package statement coverage** (1,585 / 1,868 statements).
- Module highlights: `demo.py` 97%, `engine.py` 94%, `registry.py` 93%, `studio.py` 93%, `model.py` 90%, `bench.py` 89%.
- 14 live HTTP/API workflow checks passed against an isolated server instance (HTML/JS/CSS, state, filtering, comparison, fixture run, AI draft→simulate→approve, hot reload, historical replay, CSV exports).

[Coverage report JSON](../evidence/coverage.json)

## Official CMS MUE integration

- Both official practitioner MUE ZIPs verified locally with matching SHA-256 checksums:
  - `2026Q4/mue.zip` (`4574336755ba4e49b7c8ec07de5b74d3f0b8593e3e6192013631724981180d00`, **15,212 rows**)
  - `2027Q1/mue.zip` (`dae4b7a1c31c9932bfb49f60fffdd8f823f65735b8b92f4561aad5e68476fcc9`, **15,275 rows**)
- DE-SynPUF 8 MiB Carrier archive prefix pilot yielded **22,706 normalized lines** from 12,000 source records and **2,603 review leads** (2,116 MAI 3 + 487 MAI 2) using documented quarter remapping and imputed units.
- The prefix figures describe the earlier pilot. The complete Carrier run is reported in the independent audit below. The eight licensed practitioner PTP ZIPs remain pending.

[CMS pilot report](../evidence/cms-pilot.json) · [Dataset limitations](DATASETS.md)

## Independent audit after the Antigravity handoff

The independently reproduced 1M-line fixture run measured **15.09 s engine-only**, **23.41 s end-to-end** and **21.50 s concurrent with durable reload**. The CSV writer was PyArrow and both output tables were written. The runtime used Python 3.12.13, pandas 3.0.1 and NumPy 2.3.5. The handoff numbers above describe a separate Python and PyArrow stack.

The complete Carrier archive yielded **4,423,377 lines**, **2,354,608 distinct represented claims** and **494,029 MUE review findings**. Parsing the normalized CSV and evaluating both official MUE snapshots took **47.36 s**. This scope includes read, normalization and engine execution. The fixture benchmark separately includes output serialization. The release reload audit selected 72 synthetic validation lines from actual source MUE limits and matched all 28 expected findings across MAI 1, 2 and 3.

[Independent benchmark](../evidence/audit-benchmark.json) · [Complete Carrier run](../evidence/cms-carrier-full.json) · [Official MUE accuracy and reload](../evidence/audit-mue.json) · [Final audit report](AUDIT_REPORT.md)

Three independent end-to-end fixture CSV trials measured **10.30 s median** (9.85–23.41 s). The latest suite passed **32 tests** with **85.3%** statement coverage. See the [repeat runs and writer comparison](../evidence/audit-repeat.json).
## Evidence scope

This document preserves the historical ClaimGuard run. Use the [current enterprise audit](INDEPENDENT_AUDIT.md) for VeriNexxa measurements.

