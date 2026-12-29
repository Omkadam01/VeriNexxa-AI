# VeriNexxa Deployment Guide

## Verified Local Startup

The independent audit verified execution on Python 3.12 (Windows 11). Python 3.13 also supports the declared dependencies. Install requirements and start the platform from the repository root:

```sh
python -m venv .venv
source .venv/bin/activate   # Windows PowerShell: .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m claimguard.platform_app --port 8770
```

Open <http://127.0.0.1:8770/>. For reproducible PyArrow CSV/Parquet exports, install `requirements-parquet.txt`. Provider credentials and external CMS datasets are optional for the offline synthetic workspace.

To run the standalone legacy PS3 dashboard instead:

```sh
python -m claimguard.app --port 8765
```

## Public Synthetic Demo Mode

Use `--profile demo` with `CLAIMGUARD_DEMO_MODE=public`. Anonymous requests resolve to an isolated synthetic temporary workspace. Setting `CLAIMGUARD_ADMIN_TOKEN` enables authenticated operator reads, exports, and write routes. In `readonly` mode the operator workspace is inaccessible over HTTP and all writes return `403`.

- Keep remote demonstrations synthetic unless dedicated identity, multi-tenancy, and PHI controls are added.
- Run a **single writer process** per `CLAIMGUARD_STATE` directory.
- Mount a durable private volume at `CLAIMGUARD_STATE` if review history, approved local rules, or uploaded policies must persist across restarts.

## Database and State Initialization

No external database server is required. On startup, `VeriNexxaPlatform` initializes state automatically inside `<CLAIMGUARD_STATE>/<profile>/`:

- `registry-<profile>.json` and immutable gzipped rule bundles (`ptp.csv.gz`, `mue.csv.gz`, `manifest.json`).
- `studio.sqlite3` — Rule Studio revisions and approval audit log (created automatically).
- `audit.sqlite3` — SQLite WAL database holding `reviews` and `review_history` tables (created automatically).
- `policies.json` — Atomic Policy document index and extracted metadata.
- `latest.json` — Latest Risk analysis report and cohort summary.

All runtime state directories (`runtime/`, `data/`, `*.sqlite3*`) are ignored by Git.

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `PORT` | `8770` (local), `8765` (Docker) | HTTP listen port (overridden by host platforms such as Render). |
| `CLAIMGUARD_HOST` | `127.0.0.1` (local), `0.0.0.0` (Docker) | Bind interface. Keep loopback for local use. |
| `CLAIMGUARD_DEMO_MODE` | `local` (local), `public` (Docker) | Access boundary mode: `local`, `public`, or `readonly`. |
| `CLAIMGUARD_STATE` | `runtime/verinexxa` (local), `/app/runtime` (Docker) | Writable state directory for SQLite databases and JSON/bundle storage. |
| `CLAIMGUARD_ADMIN_TOKEN` | *(empty)* | Secret operator token for `public` mode. Leave empty to disable writes entirely. |
| `CLAIMGUARD_ALLOWED_HOSTS` | *(empty)* | Comma-separated allowed hostnames. Render/Railway hostname env vars are also recognized. |
| `CLAIMGUARD_TRUST_PROXY` | `false` | Keep `false` unless behind a verified loopback reverse proxy rewriting client IP headers. |
| `CLAIMGUARD_AI_RPM` | `10` | Per-client requests/minute limit for live AI calls. |
| `CLAIMGUARD_AI_DAILY_CAP` | `200` | Daily live AI request cap in `public` mode. |
| `CLAIMGUARD_MUTATION_RPM` | `30` | Per-client requests/minute limit for mutating endpoints. |
| `CLAIMGUARD_AUTH_RPM` | `10` | Per-client requests/minute limit for authentication checks. |
| `GROQ_API_KEY` | *(empty)* | Optional Groq secret key for live Rule Studio authoring/explanation. |
| `GROQ_MODEL` | `openai/gpt-oss-20b` | Groq model ID. |
| `GEMINI_API_KEY` | *(empty)* | Optional Gemini secret key. |
| `GEMINI_MODEL` | `gemini-3.8-flash` | Gemini model ID. |

## Health Endpoint

Configure platform health checks against `GET /healthz` (alias: `GET /api/health`):

```json
{
  "status": "ok",
  "mode": "public",
  "platform": "VeriNexxa",
  "modules": ["claims", "policy", "risk", "audit"]
}
```

## Render Blueprint Deployment

The repository includes [render.yaml](../render.yaml) and [Dockerfile](../Dockerfile) (non-root `claimguard` user, `python:3.12-slim`, built-in `HEALTHCHECK` against `/healthz`).

1. In Render, choose **New → Blueprint** and connect `omkadam78/VeriNexxa-AI` (no paid plan or deployment is started automatically).
2. `render.yaml` specifies `plan: free`, `runtime: docker`, `healthCheckPath: /healthz`, and `sync: false` placeholders for `CLAIMGUARD_ADMIN_TOKEN`, `GEMINI_API_KEY`, and `GROQ_API_KEY`.
3. Supply secrets in the Render dashboard only — never commit them to Git.
4. Note: Render free web services use ephemeral filesystems; review history and uploaded state reset on container restart unless attached to a persistent disk.
5. After deployment, verify:
   - `GET /healthz` returns `200` with `"status": "ok"`.
   - Anonymous visitors see only the isolated synthetic workspace.
   - Authenticated operator actions, exports, and printable reports function correctly.

## Container Validation Commands (Pending Execution)

Docker was unavailable on the audit host, so container execution remains pending verification. On a Docker-enabled host run:

```sh
docker build -t verinexxa .
docker run --rm -p 127.0.0.1:8765:8765 -e CLAIMGUARD_DEMO_MODE=readonly verinexxa
curl http://127.0.0.1:8765/healthz
```

For production hardening, terminate TLS and enforce upstream connection limits at a reverse proxy, keep `CLAIMGUARD_TRUST_PROXY=false` unless the proxy is verified, and avoid committing raw datasets, runtime SQLite files, or credentials.
