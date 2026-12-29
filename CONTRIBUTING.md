# Contributing to VeriNexxa

Thank you for your interest in contributing to VeriNexxa. This project is structured as a verifiable, deterministic-first healthcare intelligence platform where external AI providers never adjudicate claims directly.

## Development Setup

```sh
python -m venv .venv
source .venv/bin/activate   # Windows PowerShell: .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

For reproducible PyArrow CSV and Parquet benchmark exports:

```sh
python -m pip install -r requirements-parquet.txt
```

Start the local platform server (offline synthetic workspace, no API keys required):

```sh
python -m claimguard.platform_app --port 8770
```

## Project Boundaries

- **Preserve the original hackathon submission:** Do not modify or overwrite the separate ClaimGuard AI submission directory or archive.
- **Keep datasets and secrets out of Git:** Never commit `.env`, API keys, access tokens, CMS licensed archives (`data/`), runtime SQLite databases (`runtime/`), or ZIP files.
- **Separate synthetic and production evidence:** Label synthetic fixtures and illustrative benchmarks explicitly. Never report synthetic accuracy or throughput as official CMS or production performance.
- **Deterministic core first:** AI-generated rules must pass strict Pydantic schema validation, conflict checks, shadow simulation, and explicit human approval before activation.

## Running Verification Checks

Before opening a pull request, run:

```sh
python -m compileall -q claimguard tests
python -m pytest -q --cov=claimguard --cov-report=term-missing
```

All tests must pass offline without requiring `GEMINI_API_KEY`, `GROQ_API_KEY`, or licensed CMS PTP archives.

## Submitting Changes

1. Create a focused branch from `main`.
2. Keep changes minimal, documented, and covered by automated tests in `tests/`.
3. Run the secret scan checklist (no credentials, tokens, or restricted datasets in staged files).
4. Update relevant documentation in `docs/` if routes, schemas, environment variables, or benchmark scopes change.
5. Open a pull request describing the change, verification commands run, and any remaining limitations.
