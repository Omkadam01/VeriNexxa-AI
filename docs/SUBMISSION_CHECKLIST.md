# VeriNexxa submission checklist

- [x] Separate VeriNexxa presentation and enterprise ZIP.
- [x] Ten-slide deck rendered and its Open XML package checked.
- [x] Credential placeholders verified and known credential values scanned across the ZIP and nested presentation.
- [x] Restricted CMS source tables, raw Carrier data, runtime state, credentials, caches and virtual environments excluded.
- [x] ZIP CRC and fresh extraction checked. Declared dependencies installed in a clean Python environment.
- [x] Extracted CLI startup and offline Claims, Policy, Risk and Audit smoke workflows exercised.
- [x] Expanded source test run includes both local official MUE ZIPs. Clean archive tests skip optional PyArrow and the dataset-only MUE integration when those dependencies are absent.
- [x] Original ClaimGuard ZIP, final ZIP and presentation match their pre-audit hashes.
- [x] Original enterprise state backed up before the audit, with credentials excluded.
- [ ] Complete official licensed PTP intake and combined corpus testing. [Exact source links and paths](DATASETS.md#individual-cms-ptp-downloads)
- [ ] Gemini generation verification and representative PS1/PS2 datasets. [Live provider verification](AI_VERIFICATION.md)
- [ ] Docker runtime test on a Docker-enabled host.

[Independent audit](INDEPENDENT_AUDIT.md) · [Five-minute demo](DEMO.md) · [Deployment](DEPLOYMENT.md)

