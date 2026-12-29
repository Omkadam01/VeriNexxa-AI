
# Architecture and adjudication

```mermaid
flowchart LR
    A[Public CMS ZIP archives] --> B[Streaming normalization and checksums]
    B --> C[Immutable quarterly bundles]
    C --> D[Atomic single-process rule registry]
    E[Synthetic claim lines] --> F[Normalize and group encounters]
    D --> G[Pin one registry generation per batch]
    G --> H[Deterministic PTP and MUE evaluation]
    F --> H
    I[Local rule studio] --> J[Validate, simulate and approve]
    J --> H
    H --> K[Archived outcomes, findings and replay]
```

## Processing semantics

- Each row receives an outcome. Missing identifiers, impossible dates, malformed codes, invalid unit counts and duplicate claim-line IDs produce data-quality findings. Uncovered dates produce a version-unavailable outcome. Valid peers in incomplete cohorts may have incomplete PTP or daily-MUE context.
- PTP checks directed code pairs for a provider, beneficiary and service date. The column-two service receives a finding when the pair is active. Start dates are inclusive and deletion dates exclusive. Indicator 0 disables supported exceptions and indicator 9 is inactive.
- For indicator 1, the prototype accepts a supported modifier on a matching line when the input explicitly marks its documentation as verified. Supported codes are 59, XE, XP, XS and XU, plus 25 on supported E/M code families. If several column-one lines match, a remaining unexcepted pairing can generate a finding. A human supplies the documentation marker. The prototype does not infer clinical appropriateness, code-specific policy or modifier 25 eligibility outside the supported ranges.
- MAI 1 evaluates each line. MAI 2 and 3 sum units for the provider, beneficiary, date and code across the complete supplied cohort. A breach generates a finding on each contributing line for retrospective review. MAI 3 review text calls for medical-necessity documentation. Real payer processing may depend on finalized claim status, sequencing, appeals and adjustments. Public MUE files omit confidential thresholds. [CMS FAQ](https://www.cms.gov/medicare/coding-billing/national-correct-coding-initiative-ncci-edits/medicare-ncci-faq-library) · [CMS MUE adjudication guidance](https://edit.cms.gov/regulations-and-guidance/guidance/transmittals/downloads/r1421otn.pdf)
- Code integers are never inferred on claims. Import scripts retain leading zeros. Pandas and NumPy perform vectorized filters, grouping and joins. PTP deduplicates codes within encounters and joins candidate pairs against a code-filtered, date-effective rule table. Larger encounters switch to a rule-first join. Synthetic benchmark batches preserve full encounters by construction. Arbitrarily slicing a chronological input stream can split care cohorts and distort results.

## Versioning and operator workflow

A request captures one immutable registry generation. Loading, checksumming and validating a candidate happens before publishing. The registry serializes mutation in a single process, persists an atomic index and swaps one in-memory pointer. Rejected bundles leave the current generation active and write a rejection event. Rollback publishes an earlier quarter mapping as a new generation. A quarter cannot be silently overwritten. Replay can use its original generation or a selected generation, using the same local rule revisions archived with the original run.

The rule studio validates an allowlisted JSON schema with Pydantic. An operator may draft a line-unit or same-day-pair rule, detect duplicate or conflicting local predicates, and shadow it against a prior synthetic batch. SQLite serializes approval and records revisions, simulation summaries and actor names. Local policy findings are additive. Actor names are self-reported in this local prototype. The adjudicator uses the approved revision and its effective interval. Reports from earlier runs use the archived revision on replay.

The frontend uses a lightweight loopback HTTP server, HTML, CSS and JavaScript. This keeps setup small and gives the browser a functional interface for nine workflows. The archive persists raw input, line outcomes and explanations as compressed CSV, with result metadata in JSON. The approach targets a trusted local operator and one server process. Cross-process distributed rollout, authentication, multi-tenant access and online finalized-claim state are outside this prototype.

## Verification and boundary handling

The optimized integer encounter index groups by provider, beneficiary and service date. Its code index groups duplicate service codes within each encounter for PTP and daily MAI. The complete Carrier run used a single input batch. For CSV uploads, include complete encounters with each submission. Separate requests do not share adjudication context. The optional dashboard Carrier run selects complete beneficiary cohorts within its line limit.

The audit added checks for nullable claim values, unsupported nanosecond dates and sparse internal row keys. PTP preparation records observed shard row totals, modifier indicator counts, effective date range and deletion presence. A published-count mismatch prevents the bundle from being sealed.
# VeriNexxa enterprise integration

`claimguard.platform_app` composes Claims, Policy, Risk and Audit. Operator state lives in a profile directory. Anonymous and read-only sessions use a distinct synthetic state directory. HTTP GET routes, report generation and CSV exports resolve the same authenticated view. Policy and Risk reports publish JSON atomically, and Audit persists reviewer changes in SQLite. ClaimGuard engine behavior and registry generations remain the shared deterministic foundation. [Enterprise methodology](METHODOLOGY.md) · [Current audit](INDEPENDENT_AUDIT.md)

