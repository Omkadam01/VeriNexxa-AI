# VeriNexxa requirements and evidence

| Requirement | Verified evidence | Open dependency |
|---|---|---|
| PS3 fixture adjudication, replay, export, reload | 310 claim lines, 97 expected PTP/MUE edits, no false positives or false negatives. Current million-line fixture benchmark 16.29 s E2E. | Combined full CMS timing pending official PTP shards. |
| CMS official MUE and DE-SynPUF | Two normalized official MUE releases and historical full Carrier result with 4,423,377 lines. Official MUE regression ran in the current project. | Public MUE thresholds and mapped fixture fields limit clinical generalization. |
| Policy formats and evidence | Four formats, checksums, versions and grounded offline Q&A. Six synthetic seeds and a public PDF excerpt. | Representative 10–15 independently labeled payer policies. |
| Risk anomaly triage | Exact synthetic 4 TP, 1 FP, 0 FN. Normalized CSV/JSON, cohort and data-quality tests. | Native MRF normalization and representative real hospital cohort. |
| Audit, privacy and deploy | Chrome workflow and separate anonymous synthetic workspace. Clean ZIP smoke verification. | Docker runtime and hosting capacity tests. |
| AI and language | Live Groq structured draft and explanation; Hindi and Spanish semantic match. UI language and tour Chrome checks. | Live Gemini generation and Marathi semantic match. Reports and some interface text use English or source language. |

[Current full audit](INDEPENDENT_AUDIT.md) · [Historical ClaimGuard results](RESULTS.md) · [Source files and licensing](DATASETS.md) · [AI provider audit](AI_VERIFICATION.md)

