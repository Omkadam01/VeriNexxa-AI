# Authoritative Public Policy & Dataset Provenance

VeriNexxa AI strictly separates **synthetic demonstration policies** from **authoritative public-domain government policy sources** and **license-gated third-party coding sets**.

## 1. Authoritative Public CMS Sources (Verified References)

| Source | Official URL | Identifier / Version | Rights & Redistribution | Limitations |
|---|---|---|---|---|
| **CMS National Coverage Determination (NCD) Manual** | https://www.cms.gov/regulations-and-guidance/guidance/manuals/downloads/ncd103c1_part4.pdf | CMS Pub. 100-03, Part 4 | U.S. government public domain (CMS guidance text) | PDF format; AMA CPT code descriptions embedded inside are **not** extracted or redistributed verbatim |
| **CMS Medicare Coverage Database (NCD/LCD Search)** | https://www.cms.gov/medicare-coverage-database/ | Live MCD portal | Public government guidance; verify individual LCD MAC contractor jurisdiction | Local Coverage Determinations (LCDs) vary by Medicare Administrative Contractor (MAC) jurisdiction |
| **CMS Practitioner MUE Archives** | https://www.cms.gov/medicare/coding-billing/ncci-medicare | `2026 Q4` (15,212 rows, SHA-256 `4574336755ba...`), `2027 Q1` (15,275 rows, SHA-256 `dae4b7a1c31c...`) | Public CMS practitioner MUE files | Evaluated previously against DE-SynPUF Carrier with documented date remapping & unit imputation |
| **CMS Hospital Price Transparency Resources** | https://www.cms.gov/priorities/key-initiatives/hospital-price-transparency/resources | CMS-1717-F2 / 45 CFR Part 180 | Public schema specification | Native hospital MRF files require normalization into `(hospital_name, ms_drg, rate_usd)` |
| **CMS DE-SynPUF Sample 1A Carrier** | https://www.cms.gov/data-research/statistics-trends-and-reports/medicare-claims-synthetic-public-use-files | Sample 1A (`2,370,667` records → `4,423,377` lines) | Public-use synthetic data (zero real PHI) | Legacy dates; units imputed for MUE testing |

## 2. License-Gated / Restricted Sources (NOT Included)

- **CMS NCCI Practitioner PTP Edit ZIPs (8 files):** Require interactive AMA CPT license agreement acceptance prior to download. **Not redistributed, not bypassed, and not fabricated.**

## 3. Shipped Synthetic Demonstration Policies

- The 6 bundled policy records inside `PolicyStore` (including Medicare-labeled baseline comparisons) are explicitly labeled **`SYNTHETIC_DEMO`**.
- They exist solely to demonstrate version tracking, conflict detection, temporal applicability (`effective_date <= as_of < expiration_date`), verbatim citation checking, and claim-to-policy linkage without redistributing proprietary payer criteria or AMA CPT text.

## 4. Retrieval Date & Verification Policy

- Provenance record updated: `2026-12-29`.
- Any newly uploaded public policy document automatically receives a **SHA-256 checksum**, **upload timestamp**, and **`provenance`** tag inside `PolicyStore`.
