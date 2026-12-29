<div align="center">

<img src="claimguard/static/brand/verinexxa-mark.svg" width="92" alt="VeriNexxa AI logo">

# VeriNexxa AI

**Healthcare Payment Integrity & Claims Intelligence**

An explainable, human-in-the-loop workspace for investigating claims, policy applicability and utilization patterns.

[![Live demo](https://img.shields.io/badge/Launch-Live_Demo-0F766E?style=for-the-badge)](https://verinexxa-ai.onrender.com/)
[![Release](https://img.shields.io/badge/Release-v1.0.0-0F2A3A?style=for-the-badge)](https://github.com/Omkadam01/VeriNexxa-AI/releases/tag/v1.0.0)
[![MIT License](https://img.shields.io/badge/License-MIT-258B78?style=for-the-badge)](LICENSE)

[![CI](https://github.com/Omkadam01/VeriNexxa-AI/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Omkadam01/VeriNexxa-AI/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-512_MiB_tested-2496ED?logo=docker&logoColor=white)
![Languages](https://img.shields.io/badge/UI-4_languages-0F766E)

[Overview](#overview) · [Explore the product](#explore-the-product) · [Capabilities](#capabilities) · [Architecture](#architecture) · [Results](#evaluation-and-performance) · [Quick start](#quick-start) · [Documentation](#documentation)

</div>

## Overview

Payment integrity analysts often need to reconcile coding edits, policy versions, claim histories and utilization statistics across disconnected tools. VeriNexxa AI brings those tasks into a single, deterministic-first review workspace, with evidence-linked findings and optional AI-assisted rule authoring.

**Built for human review, not automated claim denial.** Findings are investigation indicators, not proof of fraud. The public demo uses synthetic and public-use demonstration data and is read-only.

## Explore the product

<div align="center">

<a href="https://github.com/Omkadam01/VeriNexxa-AI/releases/download/v1.0.0/VeriNexxa-AI-v1.0.0-Demo.mp4">
  <img src="docs/demo-thumbnail.png" width="820" alt="Watch the narrated VeriNexxa AI product demonstration">
</a>

**[▶ Watch the 1080p demonstration (2:37)](https://github.com/Omkadam01/VeriNexxa-AI/releases/download/v1.0.0/VeriNexxa-AI-v1.0.0-Demo.mp4)** · [English subtitles](https://github.com/Omkadam01/VeriNexxa-AI/releases/download/v1.0.0/VeriNexxa-AI-v1.0.0-Demo.srt)

[Open the live workspace](https://verinexxa-ai.onrender.com/) · [Check service health](https://verinexxa-ai.onrender.com/healthz)

</div>

> The free-tier demo may take about a minute to start after inactivity. If the first request returns a temporary gateway error, allow the service to wake and retry.

<details>
<summary><strong>View the workspace preview</strong></summary>

<br>

![VeriNexxa workspace overview](evidence/ui-redesign/overview-after.png)

*Interface captured using synthetic demonstration data.*

</details>

<details>
<summary><strong>How to explore the live demo</strong></summary>

1. Open the live workspace and explore its seeded claims and risk findings.
2. Inspect cross-claim patterns and their supporting evidence.
3. Examine policy retrieval, effective-date applicability and linked findings.
4. Open the audit queue and explore search, pagination and review dispositions.
5. Review the Rule Studio design and benchmark information. Mutation and simulation routes requiring privileged access are blocked in the public read-only deployment.

The local development workspace supports additional authorized review and simulation workflows.

</details>

## Capabilities

| Module | What it does |
| :--- | :--- |
| **Claims intelligence** | Quarter-aware PTP/MUE rule evaluation, modifier checks, fast integer-keyed indexing, atomic rule reload and historical replay. |
| **Cross-claim patterns** | Detects exact and near-duplicates, split-billing indicators, rolling frequency spikes and provider utilization anomalies. Shows related claims and legitimate alternative explanations. |
| **Policy intelligence** | Effective-date and jurisdiction-aware retrieval, hybrid BM25/code search, source quotation verification, conflict detection, explicit abstention and claim-to-policy linkage. |
| **Risk intelligence** | MS-DRG peer benchmarking, IQR/MAD outlier detection, data-quality checks and formula-safe exports. |
| **Rule Studio** | Structured rule validation, conflict checks, dry-run simulation, human approval and optional AI assistance with circuit-breaker/offline fallback. |
| **Analyst audit** | Cross-batch pagination and search, configurable priorities, assignment, separate workflow status and review disposition, feedback analytics and append-only history. |

The interface also includes English, Hindi, Marathi and Spanish localization, light/dark themes and responsive layouts.

## Architecture

<div align="center">
  <img src="docs/diagrams/architecture.png" width="900" alt="VeriNexxa AI system architecture">
</div>

```mermaid
flowchart LR
    A["Claims and policy inputs"] --> B["Validation and provenance"]
    B --> C["Claims and pattern engines"]
    B --> D["Temporal policy retrieval"]
    B --> E["Risk intelligence"]
    C --> F["Unified analyst audit queue"]
    D --> F
    E --> F
    F --> G["Human review and feedback"]
    H["Rule Studio"] --> I["Dry-run and human approval"]
    I --> C
```

**Stack:** Python 3.12 · pandas · NumPy · Pydantic · SQLite (WAL) · HTML/CSS/JavaScript · optional Groq/Gemini · pytest · GitHub Actions · Docker · Render.

The public deployment is a single Docker service in read-only mode. Core analysis and deterministic fallback workflows can run without external AI credentials.

[Architecture reference](docs/ARCHITECTURE.md) · [API reference](docs/API.md)

## Evaluation and performance

<div align="center">

| 71 | 84% | 28.4 ms | 191.4 MiB |
| :---: | :---: | :---: | :---: |
| Tests passed | Statement coverage | Audit queue P95 | Peak memory |

</div>

| Benchmark | Reported result | Evaluation scope |
| :--- | :--- | :--- |
| Paginated audit queue | P50 **22.7 ms** · P95 **28.4 ms** · P99 **30.4 ms** | 12,164 findings, 4 batches, 30 trials, local benchmark |
| Hosted-profile batch | **0.51 s** | 10,000 synthetic lines, local run |
| Peak RSS | **191.4 MiB** | Local 4×5k-batch and queue workload |
| Container verification | **Passed** | GitHub Actions Linux: 512 MiB RAM, 0.5 CPU |
| Regression tests | **71 passed**, 1 skipped | Release regression suite |

<details>
<summary><strong>Additional evaluation results and limitations</strong></summary>

- All five implemented cross-claim pattern categories were evaluated with authored synthetic cases and hard negatives. No false positives or false negatives were reported on that synthetic suite; this does **not** establish real-world fraud detection performance.
- The labeled synthetic policy retrieval matrix reported Recall@1, Recall@3, MRR, citation accuracy and abstention accuracy of 1.00. Real-world policy applicability requires further validation.
- Historical synthetic claims benchmarks reported 7.09 s engine-only and 16.29 s end-to-end for one million lines; these are single-trial local measurements, not hosted service latency.
- Official licensed PTP archive validation remains incomplete. The project does not distribute restricted AMA CPT descriptions or licensed PTP archives.

[Full technical report and methods](docs/TECHNICAL_REPORT.md)

</details>

<details>
<summary><strong>Coverage visualization</strong></summary>

![Test coverage by component](docs/diagrams/coverage.png)

</details>

## Quick start

Requires Python 3.12 and Git for cloning. No API keys are necessary for the seeded offline demo.

```bash
git clone https://github.com/Omkadam01/VeriNexxa-AI.git
cd VeriNexxa-AI
python -m venv .venv
```

Activate the environment:

- macOS/Linux: `source .venv/bin/activate`
- Windows PowerShell: `.\.venv\Scripts\Activate.ps1`

```bash
python -m pip install -r requirements.txt
python -m claimguard.platform_app --profile demo --mode local --port 8770
``` 

Open [http://127.0.0.1:8770](http://127.0.0.1:8770).

<details>
<summary><strong>Run tests or start the read-only Docker demo</strong></summary>

```bash
python -m pytest -q --cov=claimguard --cov-report=term-missing
```

```bash
docker build -t verinexxa-ai .
docker run --rm -p 127.0.0.1:8765:8765 -e CLAIMGUARD_DEMO_MODE=readonly verinexxa-ai
```

Open [http://127.0.0.1:8765](http://127.0.0.1:8765). For optional AI configuration, consult `.env.example`; never commit provider keys.

</details>

## Documentation

| Resource | Link |
| :--- | :--- |
| Technical report | [Illustrated PDF](https://github.com/Omkadam01/VeriNexxa-AI/releases/download/v1.0.0/VeriNexxa-AI-Technical-Report.pdf) · [Markdown](docs/TECHNICAL_REPORT.md) |
| Presentation | [PDF](https://github.com/Omkadam01/VeriNexxa-AI/releases/download/v1.0.0/VeriNexxa-AI-Presentation.pdf) · [Editable PPTX](https://github.com/Omkadam01/VeriNexxa-AI/releases/download/v1.0.0/VeriNexxa-AI-Presentation.pptx) |
| Demo media | [MP4](https://github.com/Omkadam01/VeriNexxa-AI/releases/download/v1.0.0/VeriNexxa-AI-v1.0.0-Demo.mp4) · [SRT](https://github.com/Omkadam01/VeriNexxa-AI/releases/download/v1.0.0/VeriNexxa-AI-v1.0.0-Demo.srt) |
| Data sources | [Dataset methodology](docs/DATASETS.md) · [Policy provenance](docs/POLICY_PROVENANCE.md) |
| Development | [Architecture](docs/ARCHITECTURE.md) · [API](docs/API.md) · [Contributing](CONTRIBUTING.md) |
| Security | [Security policy and reporting](SECURITY.md) |
| Release history | [Changelog](CHANGELOG.md) · [Stable release](https://github.com/Omkadam01/VeriNexxa-AI/releases/tag/v1.0.0) |

## Responsible use and limitations

This software is an engineering decision-support prototype and is not certified for processing identifiable patient data. It does not automatically deny healthcare claims or make final fraud determinations. Evaluation is predominantly synthetic, and official combined PTP/MUE corpus validation, broader payer-policy and hospital cohort validation remain incomplete. Free-tier container storage is ephemeral.

## License

VeriNexxa AI's original software is released under the **[MIT License](LICENSE)**.

Copyright © 2026 Om Kiran Kadam.

Third-party dependencies and data retain their respective usage rights; see [Third-Party Notices](THIRD_PARTY_NOTICES.md).

---

<div align="center">

Developed by **[Om Kiran Kadam](https://github.com/Omkadam01)**

[Live demo](https://verinexxa-ai.onrender.com/) · [Stable release](https://github.com/Omkadam01/VeriNexxa-AI/releases/tag/v1.0.0) · [Report an issue](https://github.com/Omkadam01/VeriNexxa-AI/issues)

</div>
