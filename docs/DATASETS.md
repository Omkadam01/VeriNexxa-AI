
# Data sources and methodology

The application loads practitioner tables for 2026 Q4 and 2027 Q1. The submission includes synthetic rule fixtures and aggregate measurement artifacts. Acquire source archives through CMS and keep them under the project's ignored `data/` directory.

## Exact inputs

| Source release | Files | Local placement |
|---|---|---|
| Practitioner PTP 2026 Q4 v323r0 | Four ZIPs named `medicare-ncci-2026q4-practitioner-ptp-edits-ccipra-v323r0-f1.zip` through `-f4.zip` | `data/raw/2026Q4/` |
| Practitioner PTP 2027 Q1 v330r0 | Four ZIPs named `medicare-ncci-q1-2027-practitioner-ptp-edits-ccipra-v330r0-f1.zip` through `-f4.zip` | `data/raw/2027Q1/` |
| Practitioner MUE, effective 2026-10-01 | `medicare-ncci-2026-q4-practitioner-services-mue-table.zip` | `data/raw/2026Q4/mue.zip` |
| Practitioner MUE, effective 2027-01-01, revision R1 | `medicare-ncci-q1-2027-practitioner-services-mue-table.zip` | `data/raw/2027Q1/mue.zip` |
| DE-SynPUF v1.0, 2008–2010 Carrier Claims Sample 1A | `DE1_0_2008_to_2010_Carrier_Claims_Sample_1A.zip` | `data/raw/synpuf/` |

[Practitioner PTP release index](https://www.cms.gov/medicare/coding-billing/national-correct-coding-initiative-ncci-edits/medicare-ncci-procedure-procedure-ptp-edits) · [Current MUE files](https://www.cms.gov/medicare/coding-billing/national-correct-coding-initiative-ncci-edits/medicare-ncci-medically-unlikely-edits-mues) · [Historical MUE files](https://www.cms.gov/medicare/coding-billing/national-correct-coding-initiative-ncci-edits/medicare-ncci-medically-unlikely-edit-mue-archive) · [Sample 1 index](https://www.cms.gov/data-research/statistics-trends-and-reports/medicare-claims-synthetic-public-use-files/cms-2008-2010-data-entrepreneurs-synthetic-public-use-file-de-synpuf/de10-sample-1) · [Carrier Sample 1A archive](https://downloads.cms.gov/files/DE1_0_2008_to_2010_Carrier_Claims_Sample_1A.zip)

Run these commands from the project directory.

```sh
python -m claimguard.ingest download
python -m claimguard.ingest licenses
```

The first command retrieves only the directly published MUE and DE-SynPUF archives. The second prints eight CMS AMA agreement links and their expected paths. Review any terms and place your permitted PTP files at the printed paths. No license-gated download is scripted.

```sh
python -m claimguard.ingest rules 2026Q4
python -m claimguard.ingest rules 2027Q1
python -m claimguard.ingest claims --quarters 2026Q4 2027Q1
python -m claimguard.app --profile cms --claims data/carrier.csv
```

For the MUE-only profile, pass `--mue-only` to both `rules` commands and launch the app with `--profile cms-mue`. Use `python -m claimguard.cms_pilot --profile cms-mue` to produce the integration report with the prepared claims. The app filters prepared bundles by profile during startup.

## Individual CMS PTP downloads

Review the AMA terms through each official CMS link. Save each approved ZIP with the exact name below. The archive parser checks published shard counts before a full profile is published.

| Save as | Expected directory | CMS download | Listed rows |
|---|---|---|---:|
| `medicare-ncci-2026q4-practitioner-ptp-edits-ccipra-v323r0-f1.zip` | `data/raw/2026Q4/` | [Review terms and download](https://www.cms.gov/license/ama?file=/files/zip/medicare-ncci-2026q4-practitioner-ptp-edits-ccipra-v323r0-f1.zip) | 675,157 |
| `medicare-ncci-2026q4-practitioner-ptp-edits-ccipra-v323r0-f2.zip` | `data/raw/2026Q4/` | [Review terms and download](https://www.cms.gov/license/ama?file=/files/zip/medicare-ncci-2026q4-practitioner-ptp-edits-ccipra-v323r0-f2.zip) | 674,914 |
| `medicare-ncci-2026q4-practitioner-ptp-edits-ccipra-v323r0-f3.zip` | `data/raw/2026Q4/` | [Review terms and download](https://www.cms.gov/license/ama?file=/files/zip/medicare-ncci-2026q4-practitioner-ptp-edits-ccipra-v323r0-f3.zip) | 675,035 |
| `medicare-ncci-2026q4-practitioner-ptp-edits-ccipra-v323r0-f4.zip` | `data/raw/2026Q4/` | [Review terms and download](https://www.cms.gov/license/ama?file=/files/zip/medicare-ncci-2026q4-practitioner-ptp-edits-ccipra-v323r0-f4.zip) | 612,539 |
| `medicare-ncci-q1-2027-practitioner-ptp-edits-ccipra-v330r0-f1.zip` | `data/raw/2027Q1/` | [Review terms and download](https://www.cms.gov/license/ama?file=/files/zip/medicare-ncci-q1-2027-practitioner-ptp-edits-ccipra-v330r0-f1.zip) | 675,047 |
| `medicare-ncci-q1-2027-practitioner-ptp-edits-ccipra-v330r0-f2.zip` | `data/raw/2027Q1/` | [Review terms and download](https://www.cms.gov/license/ama?file=/files/zip/medicare-ncci-q1-2027-practitioner-ptp-edits-ccipra-v330r0-f2.zip) | 674,880 |
| `medicare-ncci-q1-2027-practitioner-ptp-edits-ccipra-v330r0-f3.zip` | `data/raw/2027Q1/` | [Review terms and download](https://www.cms.gov/license/ama?file=/files/zip/medicare-ncci-q1-2027-practitioner-ptp-edits-ccipra-v330r0-f3.zip) | 675,176 |
| `medicare-ncci-q1-2027-practitioner-ptp-edits-ccipra-v330r0-f4.zip` | `data/raw/2027Q1/` | [Review terms and download](https://www.cms.gov/license/ama?file=/files/zip/medicare-ncci-q1-2027-practitioner-ptp-edits-ccipra-v330r0-f4.zip) | 616,753 |

## Normalization and provenance

- Rule preparation reads ZIP members in place. It selects CSV/TXT if provided and uses read-only XLSX otherwise. Rows are accumulated in bounded chunks before one quarter is validated and sealed. Rule IDs use the edit keys, with release and file member recorded separately.
- PTP data keeps column-one and column-two codes, effective and deletion dates, and modifier indicators. MUE data keeps code, units and MAI. CMS descriptions and rationale text are omitted from the output.
- Manifest entries carry the source URL, index, version, byte size and SHA-256. Normalized bundle manifests also carry checksums for the two canonical tables. Read errors, unexpected formats and invalid rules fail before publication.
- The Carrier converter expands nonblank `HCPCS_CD_n` procedure slots and preserves code strings. Each line uses its synthetic beneficiary ID, carrier claim ID with source-row suffix, and slot as a stable line ID.
- The source claim-from date substitutes for a line-specific service date. The original year/quarter index, beginning with 2008 Q1, rotates across the selected target quarters. Each line keeps its original within-quarter day offset, clamped to the target quarter end, and its original date for tracing.
- The matched `PRF_PHYSN_NPI_n` provides a provider identifier. A missing identifier receives a claim-scoped proxy. Units default to one, and a deterministic rule injects units from two to eight on about one line in twenty. No modifiers or supporting documentation are inferred from Carrier records.
- Remapping can coalesce distinct historical dates from different quarters. A prefix can omit later same-day related claims. Proxy providers and imputed units change measured outcomes. Use fixture labels for accuracy and the Carrier pilot for real-format rule ingestion and execution evidence.
- For the documented pilot, `claims --prefix-bytes 8388608 --max-claims 12000 --out data/carrier-pilot.csv` uses complete rows from the first 8 MiB of the public archive. It records the exact prefix checksum and marks the archive CRC as unverified. Running without the prefix option requires a complete, readable ZIP.

Source guidance for the typical NCCI table fields and public MUE scope. [CMS NCCI Tools](https://www.cms.gov/outreach-and-education/mln/educational-tools/mln901346-how-to-use-the-medicare-ncci/ncci-medicare/print_version/) · [CMS DE-SynPUF data users guide](https://www.cms.gov/Research-Statistics-Data-and-Systems/Downloadable-Public-Use-Files/SynPUFs/Downloads/SynPUF_DUG.pdf)

## Complete Carrier archive verification

The public ZIP was downloaded in full. All members passed ZIP CRC verification. The archive contains one CSV. Its source SHA-256 is `4b4038b5f6cd9c524fa3a655a3f467aef01af56c3cae0f08902a35a9945bed97`.

| Stage | Observed |
|---|---:|
| Source claims in the complete archive | 2,370,667 |
| Normalized procedure lines | 4,423,377 |
| 2026 Q4 mapped lines | 2,222,852 |
| 2027 Q1 mapped lines | 2,200,525 |
| Lines with a synthetic provider proxy | 9,567 |
| Lines with imputed units greater than one | 221,670 |

Original inputs include the synthetic beneficiary ID, claim identifier, source claim-from date and the HCPCS and provider slots. The service date used by the engine is quarter-mapped. Units, proxy providers and suffixed row keys are locally constructed. Modifier fields remain empty. The full run retains every normalized line in one adjudication batch to preserve same-beneficiary, provider and mapped-date context. Remapping and unit imputation affect findings.

Raw inputs and derived claims stay in ignored local data storage. The submission includes aggregate counts and checksums. [Full Carrier and MUE run](../evidence/cms-carrier-full.json)
