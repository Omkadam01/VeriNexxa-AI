# ClaimGuard AI final verification

This report archives the original ClaimGuard PS3 work. See the [VeriNexxa independent audit](INDEPENDENT_AUDIT.md) for current application, benchmark and provider outcomes.

## Requirements fully satisfied

- Preserved the Antigravity submission byte-for-byte before editing. Its SHA-256 is 42699abac9c9b2307659b7c4f21f0797700c9a64b4c452d54638dce46b6a0a80. Compared the working tree with the original backup and retained Antigravity’s optimized engine, the extended oracle suite and the existing presentation design.
- Downloaded the complete CMS DE-SynPUF Carrier Sample 1A archive. Verified ZIP CRC and SHA-256, converted every source record and evaluated all normalized lines against both official practitioner MUE releases.
- Independently verified the fixture throughput requirement with complete CSV output. Reconciled claim and line IDs during fixture reload and checked generation isolation, invalid-update retention, rollback and replay using the official MUE releases.
- Exercised the nine dashboard pages on the current application, including fixture validation, filters and explanations, rule drafting and approval, release comparison and publication, audit replay, both CSV exports and the official-data dashboard cohort. Checked desktop and mobile layouts.
- Ran 32 automated tests. Combined fixture results and source-derived MUE results have separate denominators. Reviewed project documentation and rendered the ten-slide PowerPoint. The final submission contains only the project, synthetic fixtures and aggregate evidence.

## Requirements partially satisfied and remaining limitations

| Requirement | Current evidence | Remaining dependency |
|---|---|---|
| Official practitioner PTP corpus | Parser, modifier indicators, effective/deletion bounds and synthetic reload are tested, including 100,000 rules per quarter. The source intake records tiered counts and dates and checks each shard against the CMS published count. | Eight AMA license-gated ZIPs are absent. Complete PTP ingestion, corpus accuracy, temporal evaluation and end-to-end timings remain unverified. |
| Combined CMS PTP and MUE benchmark | Full Carrier evaluation with both official MUE quarters is verified. | Combined official adjudication requires the licensed PTP bundles. |
| Gemini live verification | Offline authoring, rule approval, malformed responses, HTTP and timeout behavior and the model lookup/check contract are tested. | Operator API key and model access are required for live metadata and structured generation. |
| Clinical or operational generalization | Provider, beneficiary and mapped-date grouping, supported modifiers and MAI 1–3 are evidenced. | Results are review leads. Units are imputed, dates are mapped, confidential MUE thresholds are unavailable and the engine sees only the supplied cohort. Separate requests do not carry forward finalized-claim state. |

[Exact licensed filenames and download links](DATASETS.md#individual-cms-ptp-downloads)

## Measured benchmark results

| Measurement | Independent result | Scope |
|---|---:|---|
| Engine only | 15.09 s at 66,280 lines/s | 1,000,000 fixture lines |
| End to end | 23.41 s | First independent CSV run, including full input parse and both exports |
| Repeated end to end | 10.30 s median, 9.85–23.41 s range | Three measured CSV runs, fixture setup timed separately |
| Sampled peak memory | 259.5 MiB median, 252.0–266.6 MiB range | Three end-to-end fixture runs |
| Concurrent fixture evaluation | 21.50 s, 1120.6 ms publication | 1,000,000 lines, 1 overlapping batch, zero dropped or duplicate IDs |
| Full Carrier MUE read and evaluation | 47.36 s | 4,423,377 normalized lines and both official MUE quarters, excluding export |

Independent host was Windows 11, 4 physical and 8 logical cores, 7.85 GiB RAM, Python 3.12.13, pandas 3.0.1, NumPy 2.3.5 and PyArrow 27.0.0. The Antigravity handoff recorded 12.57 s engine-only, 45.24 s CSV end-to-end and 22.20 s concurrent on a separate software stack. Their timing records agree with the archived JSON. Trials varied on this laptop, so the table reports the measured range.

The official-MUE reload audit processed 72,000 lines per batch. Q1 bundle load and validation took 64.2 ms and durable publication took 642.1 ms. The old batch kept its original generation during the publication. Both old and new batches reconciled all IDs.

[Million-line phase telemetry](../evidence/audit-benchmark.json) · [Repeat trials and writer comparison](../evidence/audit-repeat.json) · [Official MUE reload](../evidence/audit-mue.json)

## Dataset row counts and provenance

| Source | Observed |
|---|---:|
| Complete Carrier archive | 113,217,928 compressed bytes, ZIP CRC verified |
| Source claim records | 2,370,667 |
| Distinct claims represented in the expanded output | 2,354,608 |
| Normalized lines | 4,423,377 |
| 2026 Q4 practitioner MUE | 15,212 normalized rules |
| 2027 Q1 practitioner MUE R1 | 15,275 normalized rules |
| Official MUE review findings on the full Carrier run | 494,029 |

The source archive SHA-256 is `4b4038b5f6cd9c524fa3a655a3f467aef01af56c3cae0f08902a35a9945bed97`. Dataset lineage and archive links are in the data guide. Raw claims, source tables and normalized private artifacts stay out of the submission. [Full Carrier evidence](../evidence/cms-carrier-full.json) · [Source lineage](DATASETS.md)

## Test results and discrepancies resolved

| Independent fixture category | Expected edits matched | Precision | Recall | F1 | False positives / negatives |
|---|---:|---:|---:|---:|---:|
| PTP | 54 | 100% | 100% | 100% | 0 / 0 |
| MUE | 43 | 100% | 100% | 100% | 0 / 0 |

The fixture denominator is 310 lines. A separate 72-line source-derived MUE suite matched 28 expected findings across MAI 1, 2 and 3. The unchanged Antigravity suite reproduced 24 passes and 82.0% statement coverage in this runtime, compared with its reported 85%. The updated suite passed 32 tests with 85.3% statement coverage. These are measured runs of different project revisions and environments.

The initial handoff ZIP differed from the working tree in the optional dependency guidance. The audit also reproduced three optimized-path input crashes and fixed their handling. It repaired invalid signed axis references in the PowerPoint chart while preserving the editable deck, and tested both CSV writers and optional Parquet export. Security review covered loopback access, formula-safe audit CSVs, explicit rule approval, ignored credentials and the project-only packaging allowlist.

[Separate PTP and MUE fixture scores](../evidence/audit-accuracy.json) · [Final statement coverage](../evidence/audit-coverage.json)

## Files ready for submission

- Source, fixtures, automated tests and dependency files.
- Updated technical guides, [five-minute demonstration](DEMO.md) and [judge presentation](../ClaimGuard-AI-Presentation.pptx).
- Aggregate evidence and current screenshots. [Official MUE dashboard](../evidence/cms-mue-overview.png) · [Benchmark Lab](../evidence/benchmark-lab.png).
- Final ZIP with the application, deck and reports. Clean-extraction verification uses the available local Python and dependencies.
