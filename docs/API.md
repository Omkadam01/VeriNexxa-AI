# VeriNexxa HTTP API Reference

The unified platform server (`claimguard.platform_app`) exposes HTML/static UI assets alongside JSON and CSV endpoints over Python's standard-library `ThreadingHTTPServer`.

- **Default local URL:** `http://127.0.0.1:8770`
- **Container default port:** `8765` (overridden via `PORT`)

## Authentication and Demo Modes

| Mode | Behavior |
|---|---|
| `local` | Binds loopback (`127.0.0.1`). Operator workspace is unlocked locally. |
| `public` | Anonymous `GET` requests resolve to an isolated synthetic workspace. All `POST` routes and operator reads/exports require `CLAIMGUARD_ADMIN_TOKEN` via `Authorization: Bearer <token>` or `X-Admin-Token: <token>`. |
| `readonly` | Serves the synthetic workspace and rejects all `POST` requests with `403`. |

Host/Origin validation, `Content-Length` enforcement, CSP/security headers, and rate limits apply across requests.

## Health & Auth Endpoints

| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/healthz`, `/api/health` | None | Returns `{"status": "ok", "mode": "...", "platform": "VeriNexxa", "modules": ["claims", "policy", "risk", "audit"]}`. |
| `GET` | `/api/auth/check` | Token in `public` | Checks whether the supplied operator token is valid (`200` vs `401`; throttled by `CLAIMGUARD_AUTH_RPM`). |

## Platform & Claims Endpoints

| Method | Path | Auth (`public`) | Parameters / Payload | Description |
|---|---|---|---|---|
| `GET` | `/api/platform/overview` | Optional (scoped) | — | Aggregated summary across Claims, Policy, Risk, Audit, supported languages, and provider status (never returns API keys). |
| `GET` | `/api/state` | Optional (scoped) | — | Current Claims registry generation, rule versions, batches, provider status, and benchmark state. |
| `GET` | `/api/studio` | Optional (scoped) | — | Rule Studio draft/approved rules and SQLite audit log. |
| `GET` | `/api/claims` | Optional (scoped) | `batch`, `q`, `page`, `status` | Paginated claim-line explorer with search, status filter, and explanation timelines. |
| `GET` | `/api/compare` | Optional (scoped) | `first`, `second` | Compares two loaded quarterly rule snapshots. |
| `GET` | `/api/export` | Optional (scoped) | `batch`, `kind` | Downloads Claims outcomes or findings as formula-safe CSV. |
| `GET` | `/api/benchmark` | Optional (scoped) | — | Returns latest benchmark run state and telemetry. |
| `POST` | `/api/fixture` | Required | `{"lines": 240}` | Generates and adjudicates a synthetic fixture batch (capped at `10,000` lines in `public`, `200,000` in `local`). |
| `POST` | `/api/upload` | Required | `text/csv` body | Uploads and adjudicates a synthetic claims CSV (`10 MiB` cap in `public`, `24 MiB` in `local`). |
| `POST` | `/api/carrier` | Required | `{}` | Runs the optional prepared DE-SynPUF Carrier cohort if available locally. |
| `POST` | `/api/replay` | Required | `{"batch": "<id>", "generation": <int>}` | Replays a stored batch at its original or selected rule generation. |
| `POST` | `/api/reload` | Required | `{"bundle": "fixture-next" \| "<bundle>"}` | Atomically validates and publishes a quarterly rule bundle as a new generation. |
| `POST` | `/api/rollback` | Required | `{}` | Publishes the prior quarter mapping as a new generation. |
| `POST` | `/api/draft` | Required | `{"prompt": "...", "mode": "offline\|gemini\|groq\|auto"}` or `{"structured": {...}}` | Creates or revises a strictly schema-validated (`Draft`) local policy rule. |
| `POST` | `/api/explain` | Required | `{"id": "...", "revision": <int>, "mode": "..."}` | Generates a deterministic or live-provider analyst explanation for a draft/rule. |
| `POST` | `/api/simulate` | Required | `{"batch": "<id>", "id": "...", "revision": <int>}` | Shadow-simulates a draft rule against a stored batch without activating it. |
| `POST` | `/api/approve` | Required | `{"id": "...", "revision": <int>, "confirmed": true, "actor": "..."}` | Records explicit human approval in SQLite (`studio.sqlite3`). |
| `POST` | `/api/benchmark` | Required | `{"lines": 20000}` | Starts a background synthetic benchmark (`202 Accepted`). |

## Policy Endpoints

| Method | Path | Auth (`public`) | Parameters / Payload | Description |
|---|---|---|---|---|
| `GET` | `/api/policy/list` | Optional (scoped) | `service`, `q` | Summary counts, services, and indexed policies. |
| `GET` | `/api/policy/detail` | Optional (scoped) | `id` | Full extracted metadata, SHA-256 checksum, version, and source sections. |
| `GET` | `/api/policy/compare` | Optional (scoped) | `service` | Side-by-side comparison across reference and payer policy versions. |
| `POST` | `/api/policy/upload` | Required | `multipart/form-data` (`.pdf`, `.html`, `.txt`, `.md`; max `10 MiB`) | Ingests a policy document preserving original upload bytes, SHA-256, and version provenance. Optional form fields: `payer`, `service`, `title`, `version`. |
| `POST` | `/api/policy/ask` | Required | `{"question": "...", "service": "...", "mode": "offline\|gemini\|groq\|auto"}` | Grounded retrieval Q&A with section citations and abstention on unsupported questions. |

## Risk Endpoints

| Method | Path | Auth (`public`) | Parameters / Payload | Description |
|---|---|---|---|---|
| `GET` | `/api/risk/summary` | Optional (scoped) | — | Latest MS-DRG peer comparison, IQR/MAD anomalies, data-quality checks, and synthetic validation score. |
| `GET` | `/api/risk/export` | Optional (scoped) | — | Downloads Risk findings as CSV. |
| `POST` | `/api/risk/upload` | Required | `multipart/form-data` (`.csv`, `.json`; max `15 MiB`) | Normalizes and scores uploaded hospital rate rows. |
| `POST` | `/api/risk/reset` | Required | `{}` | Restores the seeded synthetic Risk demo dataset. |

## Audit Endpoints

| Method | Path | Auth (`public`) | Parameters / Payload | Description |
|---|---|---|---|---|
| `GET` | `/api/audit/queue` | Optional (scoped) | `module`, `status` | Unified cross-module review queue with heuristic priority scores and persisted reviewer state. |
| `GET` | `/api/audit/report` | Optional (scoped) | — | Printable CSP-compatible HTML audit report (uses external `/report-print.js`). |
| `GET` | `/api/audit/export` | Optional (scoped) | — | Downloads the unified audit queue as formula-safe CSV. |
| `POST` | `/api/audit/update` | Required | `{"item_id": "...", "module": "...", "status": "...", "actor": "...", "comment": "..."}` | Updates review status (`Open`, `Under Review`, `Escalated`, `Resolved`, `Dismissed`) and appends to SQLite history. Rejects unknown IDs or module mismatches (`404`). |

## Payload Limits and Error Responses

- JSON request bodies: max `256 KiB` (`413` if exceeded).
- Policy uploads: `1` byte to `10 MiB`.
- Risk uploads: `1` byte to `15 MiB`.
- Claims CSV uploads: max `10 MiB` (`public`) / `24 MiB` (`local`).
- Standard status codes: `200` OK, `202` Accepted, `400` validation error (no tracebacks), `401` missing/invalid token, `403` disabled/read-only, `404` route/item not found, `408` body timeout, `413` payload too large, `429` rate limit exceeded, `500` generic internal error.
