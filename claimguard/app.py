"""ClaimGuard dashboard and JSON/CSV API with local loopback and hardened hosted-demo modes."""
import argparse
from collections import deque
from datetime import date, datetime
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import logging
import os
from pathlib import Path
import re
from threading import Lock, Thread
import time
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import pandas as pd

from . import bench
from .ai import provider_status
from .demo import QUARTERS, demo_rules, seed, traffic
from .engine import read_claims, validate
from .ingest import MUE_ARCHIVE, MUE_PAGE, PTP_PAGE, SYNP
from .model import records
from .registry import Registry, compare, timestamp, write_json
from .studio import Draft, Studio, author, compile_rules, explain

HERE = Path(__file__).resolve().parent
EVIDENCE = HERE.parent / "evidence"
MAX_UPLOAD_LOCAL = 24 * 1024 * 1024
MAX_UPLOAD_PUBLIC = 10 * 1024 * 1024
MAX_JSON_BODY = 256 * 1024
MAX_LINES_LOCAL = 200_000
MAX_LINES_PUBLIC = 10_000
MAX_BATCHES_PUBLIC = 50
MAX_REVISIONS_PUBLIC = 500
MAX_PAGE = 10_000
ID = re.compile(r"^[a-f0-9]{12}$")
BUNDLE = re.compile(r"^20\d{2}Q[1-4]-[a-f0-9]{20}$")
SAFE_FILENAME = re.compile(r"[^A-Za-z0-9._-]+")
# In hosted public mode, ALL state-changing routes require a valid admin/demo token
# so unauthenticated visitors see a spotless read-only synthetic demonstration.
ADMIN_ROUTES = frozenset({
    "/api/reload", "/api/rollback", "/api/approve", "/api/benchmark", "/api/carrier",
})
PUBLIC_MUTATION_ROUTES = frozenset({
    "/api/fixture", "/api/upload", "/api/replay", "/api/draft", "/api/explain", "/api/simulate",
})
AI_ROUTES = frozenset({"/api/draft", "/api/explain"})
ENV_KEYS = frozenset({
    "GEMINI_API_KEY", "GEMINI_MODEL", "GROQ_API_KEY", "GROQ_MODEL",
    "CLAIMGUARD_HOST", "PORT", "CLAIMGUARD_DEMO_MODE", "CLAIMGUARD_ADMIN_TOKEN",
    "CLAIMGUARD_ALLOWED_HOSTS", "CLAIMGUARD_TRUST_PROXY",
    "CLAIMGUARD_AI_RPM", "CLAIMGUARD_AI_DAILY_CAP", "CLAIMGUARD_MUTATION_RPM",
    "VERINEXXA_EVALUATOR_PASSWORD_HASH", "VERINEXXA_SESSION_SECRET",
    "VERINEXXA_REQUIRE_AUTH", "VERINEXXA_SESSION_TTL_SECONDS",
    "VERINEXXA_COOKIE_SECURE", "VERINEXXA_LOGIN_MAX_FAILURES",
    "VERINEXXA_LOGIN_WINDOW_SECONDS",
})


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def iso(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    raise TypeError(type(value).__name__)


def _env_int(name: str, default: int, minimum: int = 1) -> int:
    raw = os.getenv(name)
    if not raw:
        return default
    try:
        return max(minimum, int(raw))
    except ValueError:
        return default


class RateLimiter:
    """Thread-safe sliding-window per-client rate limiter with optional global daily cap."""

    def __init__(self, rpm: int, daily_cap: int | None = None):
        self.rpm = max(1, rpm)
        self.daily_cap = daily_cap
        self._lock = Lock()
        self._hits: dict[str, deque[float]] = {}
        self._daily_day = date.today()
        self._daily_count = 0

    def allow(self, client_key: str) -> tuple[bool, str | None]:
        now = time.monotonic()
        cutoff = now - 60.0
        with self._lock:
            today = date.today()
            if today != self._daily_day:
                self._daily_day = today
                self._daily_count = 0
            if self.daily_cap is not None and self._daily_count >= self.daily_cap:
                return False, "Daily hosted AI quota reached. Offline templates remain available."
            bucket = self._hits.get(client_key)
            if bucket is None:
                # Bound dictionary growth on public demos
                if len(self._hits) > 4096:
                    stale = [k for k, v in self._hits.items() if not v or v[-1] < cutoff]
                    for k in stale:
                        del self._hits[k]
                bucket = deque()
                self._hits[client_key] = bucket
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= self.rpm:
                return False, "Rate limit exceeded. Wait a minute and try again."
            bucket.append(now)
            self._daily_count += 1
            return True, None


class Workspace:
    def __init__(self, root, profile, bundle_dir, carrier=None, demo_mode=None):
        self.root = Path(root) / profile
        self.root.mkdir(parents=True, exist_ok=True)
        self.directory = self.root / "batches"
        self.directory.mkdir(exist_ok=True)
        self.demo_mode = (demo_mode or os.getenv("CLAIMGUARD_DEMO_MODE", "local")).strip().lower()
        if self.demo_mode not in {"local", "public", "readonly"}:
            raise ValueError("CLAIMGUARD_DEMO_MODE must be local, public, or readonly")
        self.max_lines = MAX_LINES_PUBLIC if self.demo_mode == "public" else MAX_LINES_LOCAL
        self.max_upload = MAX_UPLOAD_PUBLIC if self.demo_mode == "public" else MAX_UPLOAD_LOCAL
        self.admin_token = os.getenv("CLAIMGUARD_ADMIN_TOKEN", "").strip()
        self.registry = seed(Registry(self.root, profile))
        self.studio = Studio(self.root / "studio.sqlite3")
        self.bundle_dir, self.carrier = bundle_dir, carrier
        self._bench_lock = Lock()
        self.bench_status = {"state": "idle"}
        self.ai_limiter = RateLimiter(
            _env_int("CLAIMGUARD_AI_RPM", 10),
            _env_int("CLAIMGUARD_AI_DAILY_CAP", 200) if self.demo_mode == "public" else None,
        )
        self.mutation_limiter = RateLimiter(_env_int("CLAIMGUARD_MUTATION_RPM", 30))
        self.auth_limiter = RateLimiter(_env_int("CLAIMGUARD_AUTH_RPM", 10))
        if profile != "demo" and not self.registry.pin().generation:
            for name in self.bundles():
                manifest = read_json(self.bundle_dir / name / "manifest.json")
                if manifest.get("profile") == profile:
                    self.registry.load(self.bundle_dir / name, actor="startup")
        if profile == "demo" and not self.batches():
            self.batch(traffic(240, include_next=True), "Synthetic demo encounter batch")

    def bundles(self):
        if not self.bundle_dir.is_dir():
            return []
        return sorted(path.name for path in self.bundle_dir.iterdir()
                      if path.is_dir() and BUNDLE.fullmatch(path.name) and (path / "manifest.json").is_file())

    def batches(self):
        return sorted((read_json(p / "manifest.json") for p in self.directory.iterdir()
                       if ID.fullmatch(p.name) and (p / "manifest.json").is_file()),
                      key=lambda record: (record["time"], record["id"]), reverse=True)

    def carrier_batch(self):
        if not self.carrier or not self.carrier.is_file():
            raise ValueError("Start with --claims pointing to a prepared Carrier CSV")
        prefixes = ("0", "00")
        selections = {prefix: [] for prefix in prefixes}
        counts = dict.fromkeys(prefixes, 0)
        for chunk in read_claims(self.carrier, chunksize=50_000):
            for prefix in prefixes:
                if counts[prefix] > self.max_lines:
                    continue
                cohort = chunk[chunk["beneficiary_id"].str.startswith(prefix)]
                counts[prefix] += len(cohort)
                if counts[prefix] > self.max_lines:
                    selections[prefix].clear()
                elif not cohort.empty:
                    selections[prefix].append(cohort)
        prefix = next((p for p in prefixes if 0 < counts[p] <= self.max_lines), None)
        if prefix is None:
            raise ValueError("No complete beneficiary prefix fits the dashboard batch limit.")
        raw = pd.concat(selections[prefix], ignore_index=True)
        return self.batch(raw, f"DE-SynPUF Sample 1A / beneficiary prefix {prefix}", provenance="CMS_DE_SYNPUF")

    def batch(self, raw, name, generation=None, replay=None, rules=None, provenance=None):
        if not 1 <= len(raw) <= self.max_lines:
            raise ValueError(f"A dashboard batch must contain 1 to {self.max_lines:,} synthetic lines")
        if self.demo_mode == "public" and len(self.batches()) >= MAX_BATCHES_PUBLIC:
            raise ValueError(f"Hosted demo batch retention limit ({MAX_BATCHES_PUBLIC}) reached.")
        snapshot = self.registry.pin(generation)
        policy = self.studio.active() if rules is None else rules
        result = validate(raw, snapshot, compile_rules(policy))
        id_ = uuid4().hex[:12]
        folder = self.directory / id_
        folder.mkdir()
        raw.to_csv(folder / "raw.csv.gz", index=False, date_format="%Y-%m-%d")
        result.lines.to_csv(folder / "lines.csv.gz", index=False, date_format="%Y-%m-%d")
        result.findings.to_csv(folder / "findings.csv.gz", index=False, date_format="%Y-%m-%d")
        products = [r.info() for r in snapshot.quarters.values()]
        record = result.counts() | {
            "id": id_, "name": str(name)[:120], "time": timestamp(),
            "generation": result.generation, "profile": self.registry.profile,
            "rules": products, "custom": policy, "replay_of": replay,
            "provenance": provenance or ("SYNTHETIC_DEMO" if str(name).startswith("Synthetic ") else "UNVERIFIED"),
        }
        write_json(folder / "manifest.json", record)
        return record

    def get_batch(self, id_):
        if not isinstance(id_, str) or not ID.fullmatch(id_):
            raise ValueError("Select a batch")
        folder = self.directory / id_
        if not (folder / "manifest.json").is_file():
            raise ValueError("Batch not found")
        return folder, read_json(folder / "manifest.json")

    def browse(self, id_, query, page, status):
        folder, record = self.get_batch(id_)
        lines = read_claims(folder / "lines.csv.gz")
        if query:
            search = query[:100].upper()
            mask = pd.Series(False, index=lines.index)
            for col in ("claim_id", "line_id", "provider_id", "beneficiary_id", "code"):
                mask |= lines[col].str.upper().str.contains(search, regex=False)
            lines = lines[mask]
        if status:
            if status not in {"REVIEW", "NO_EDIT", "NO_PUBLIC_MUE_FLAG", "INVALID", "NO_VERSION"}:
                raise ValueError("Invalid status filter")
            lines = lines.loc[lines["status"].eq(status)]
        if page < 0 or page > MAX_PAGE:
            raise ValueError("Invalid page")
        limit = 40
        rows = lines.iloc[page * limit:(page + 1) * limit]
        hits = read_claims(folder / "findings.csv.gz")
        hits = hits.loc[hits["row"].isin(rows["row"])].sort_values(["row", "category", "rule_id"])
        for col in ("indicator", "observed_units", "unit_limit"):
            hits[col] = pd.to_numeric(hits[col], errors="coerce").astype("Int64")
        hits["modifier_documented"] = hits["modifier_documented"].str.lower().eq("true")
        return {"batch": record["id"], "total": len(lines), "page_size": limit,
                "lines": records(rows.assign(units=pd.to_numeric(rows["units"], errors="coerce"))),
                "findings": records(hits)}

    def report(self, id_, kind):
        folder, _ = self.get_batch(id_)
        if kind not in {"findings", "lines"}:
            raise ValueError("Choose findings or line outcomes")
        frame = read_claims(folder / f"{kind}.csv.gz")
        for column in frame:
            values = frame[column]
            unsafe = values.str.match(r"^(?:\s*[=+@\-]|[\t\r\n])")
            frame.loc[unsafe, column] = "'" + values[unsafe]
        return frame.to_csv(index=False).encode("utf-8")

    def first_findings(self, id_, limit):
        folder, _ = self.get_batch(id_)
        frame = pd.read_csv(folder / "findings.csv.gz", dtype=str, keep_default_na=False, nrows=limit)
        frame["indicator"] = pd.to_numeric(frame["indicator"], errors="coerce").astype("Int64")
        return records(frame)

    def start_benchmark(self, lines):
        if lines not in {20_000, 100_000, 1_000_000}:
            raise ValueError("Choose one of the displayed benchmark sizes")
        if self.demo_mode == "public" and lines > 100_000:
            raise ValueError("1,000,000-line benchmarks are disabled on the memory-limited hosted demo.")
        with self._bench_lock:
            if self.bench_status.get("state") == "running":
                raise ValueError("A benchmark is already running")
            self.bench_status = {"state": "running", "lines": lines, "started": timestamp()}

        def work():
            try:
                result = bench.run(lines, min(100_000, lines // 2))
                write_json(self.root / "bench-latest.json", result)
                self.bench_status = {"state": "complete"}
            except Exception:
                logging.exception("Benchmark failed")
                self.bench_status = {"state": "failed", "error": "Benchmark execution failed. Check server logs."}

        Thread(target=work, daemon=True).start()

    def health(self):
        snapshot = self.registry.pin()
        return {
            "status": "ok",
            "mode": self.demo_mode,
            "profile": self.registry.profile,
            "generation": snapshot.generation,
            "quarters": sorted(snapshot.quarters.keys()),
            "providers": provider_status(),
        }

    def state(self):
        snapshot = self.registry.pin()
        local_bench = self.root / "bench-latest.json"
        evidence = EVIDENCE / "verinexxa-claims-benchmark.json"
        if not evidence.is_file():
            evidence = EVIDENCE / "audit-benchmark.json"
        if not evidence.is_file():
            evidence = EVIDENCE / "benchmark.json"
        accuracy = EVIDENCE / "accuracy.json"
        accuracy_ext = EVIDENCE / "accuracy-extended.json"
        cms_pilot = EVIDENCE / "cms-pilot.json"
        cms_full = EVIDENCE / "cms-carrier-full.json"
        providers = provider_status()
        return {
            "profile": self.registry.profile,
            "mode": self.demo_mode,
            "admin_protected": self.demo_mode == "public",
            "admin_configured": bool(self.admin_token),
            "max_lines": self.max_lines,
            "generation": snapshot.generation,
            "versions": [r.info() for _, r in sorted(snapshot.quarters.items())],
            "batches": self.batches()[:50],
            "reloads": self.registry.events()[-40:][::-1],
            "bundles": self.bundles(),
            "next_fixture": self.registry.profile == "demo" and QUARTERS[2] not in snapshot.quarters,
            "carrier": bool(self.carrier and self.carrier.is_file()),
            "gemini": providers["gemini"]["configured"],
            "groq": providers["groq"]["configured"],
            "providers": providers,
            "benchmark_status": self.bench_status,
            "benchmark": read_json(local_bench) if local_bench.is_file() else
                         (read_json(evidence) if evidence.is_file() else None),
            "accuracy": read_json(accuracy) if accuracy.is_file() else None,
            "accuracy_extended": read_json(accuracy_ext) if accuracy_ext.is_file() else None,
            "cms_pilot": read_json(cms_pilot) if cms_pilot.is_file() else None,
            "cms_full": read_json(cms_full) if cms_full.is_file() else None,
            "sources": {"PTP": PTP_PAGE, "MUE": MUE_PAGE, "MUE archive": MUE_ARCHIVE, "DE-SynPUF": SYNP},
        }


def _allowed_hosts(server_port: int) -> set[str]:
    hosts = {f"127.0.0.1:{server_port}", f"localhost:{server_port}", "127.0.0.1", "localhost"}
    extra = os.getenv("CLAIMGUARD_ALLOWED_HOSTS", "")
    for item in extra.split(","):
        cleaned = item.strip().lower()
        if cleaned:
            hosts.add(cleaned)
    for platform_var in ("RENDER_EXTERNAL_HOSTNAME", "RAILWAY_PUBLIC_DOMAIN"):
        value = os.getenv(platform_var, "").strip().lower()
        if value:
            hosts.add(value)
    return hosts


def local_server(port, app, bind_host="127.0.0.1"):
    trust_proxy = os.getenv("CLAIMGUARD_TRUST_PROXY", "").strip().lower() in {"1", "true", "yes"}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            # Avoid logging raw query strings that could carry search terms.
            logging.info("%s - %s", self.client_address[0], format % args)

        def client_ip(self):
            if trust_proxy:
                forwarded = self.headers.get("X-Forwarded-For", "")
                if forwarded:
                    return forwarded.split(",")[0].strip()[:64]
            return self.client_address[0]

        def send_payload(self, data, content_type, status=200, attachment=None):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
            self.send_header("Cache-Control", "no-store")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                "frame-ancestors 'none'; base-uri 'self'; form-action 'self'",
            )
            if attachment:
                safe_name = SAFE_FILENAME.sub("_", attachment)[:120]
                self.send_header("Content-Disposition", f'attachment; filename="{safe_name}"')
            self.end_headers()
            self.wfile.write(data)

        def json(self, data, status=200):
            self.send_payload(json.dumps(data, default=iso).encode("utf-8"), "application/json; charset=utf-8", status)

        def allowed_request(self, modifying=False):
            allowed = _allowed_hosts(self.server.server_port)
            host_header = (self.headers.get("Host") or "").strip().lower()
            host_only = host_header.split(":", 1)[0]
            host_ok = host_header in allowed or (app.demo_mode != "local" and host_only in allowed)
            if not host_ok:
                self.json({"error": "Disallowed Host header."}, 403)
                return False
            if modifying:
                origin = (self.headers.get("Origin") or "").strip().lower()
                if origin:
                    origin_host = urlsplit(origin).netloc.lower()
                    origin_only = origin_host.split(":", 1)[0]
                    origin_ok = origin_host in allowed or (app.demo_mode != "local" and origin_only in allowed)
                    if not origin_ok:
                        self.json({"error": "Cross-origin mutation blocked."}, 403)
                        return False
            return True

        def check_admin(self):
            if app.demo_mode != "public":
                return True
            if not app.admin_token:
                self.json({"error": "Admin action disabled in public demo mode."}, 403)
                return False
            supplied = self.headers.get("X-Admin-Token", "").strip()
            if not supplied:
                auth = self.headers.get("Authorization", "")
                if auth.lower().startswith("bearer "):
                    supplied = auth[7:].strip()
            if not supplied or not hmac.compare_digest(supplied, app.admin_token):
                self.json({"error": "Valid admin token required for this operation."}, 401)
                return False
            return True

        def do_GET(self):
            url = urlsplit(self.path)
            # Container/platform health probes must succeed regardless of Host header.
            if url.path in {"/healthz", "/api/health"}:
                return self.json(app.health())
            if not self.allowed_request():
                return
            if url.path == "/api/auth/check":
                if app.demo_mode != "public":
                    return self.json({"authenticated": True, "mode": app.demo_mode})
                ok, msg = app.auth_limiter.allow(self.client_ip())
                if not ok:
                    return self.json({"error": msg}, 429)
                if not app.admin_token:
                    return self.json({"authenticated": False, "mode": "public", "token_configured": False})
                supplied = self.headers.get("X-Admin-Token", "").strip()
                if not supplied:
                    auth = self.headers.get("Authorization", "")
                    if auth.lower().startswith("bearer "):
                        supplied = auth[7:].strip()
                valid = bool(supplied) and hmac.compare_digest(supplied, app.admin_token)
                return self.json({"authenticated": valid, "mode": "public", "token_configured": True},
                                 status=200 if valid else 401)
            params = {k: v[0] for k, v in parse_qs(url.query).items()}
            try:
                if url.path in {"/", "/app.js", "/style.css"}:
                    name = {"/": "index.html", "/app.js": "app.js", "/style.css": "style.css"}[url.path]
                    mime = {"index.html": "text/html", "app.js": "text/javascript", "style.css": "text/css"}[name]
                    return self.send_payload((HERE / "static" / name).read_bytes(), f"{mime}; charset=utf-8")
                if url.path == "/api/state":
                    return self.json(app.state())
                if url.path == "/api/studio":
                    return self.json({"rules": app.studio.list(), "audit": app.studio.audit()})
                if url.path == "/api/claims":
                    page = int(params.get("page", 0))
                    return self.json(app.browse(params.get("batch"), params.get("q", ""), page, params.get("status", "")))
                if url.path == "/api/compare":
                    snapshot = app.registry.pin()
                    first, second = (snapshot.quarters.get(params.get(k)) for k in ("first", "second"))
                    if first is None or second is None:
                        raise ValueError("Choose two loaded quarters")
                    return self.json(compare(first, second))
                if url.path == "/api/export":
                    id_, kind = params.get("batch"), params.get("kind")
                    return self.send_payload(app.report(id_, kind), "text/csv; charset=utf-8",
                                             attachment=f"{id_}-{kind}.csv")
                if url.path == "/api/benchmark":
                    return self.json(app.state()["benchmark"])
                self.json({"error": "Route not found"}, 404)
            except (ValueError, KeyError, TypeError, pd.errors.ParserError) as exc:
                self.json({"error": str(exc)}, 400)
            except Exception:
                logging.exception("Unhandled GET error on %s", url.path)
                self.json({"error": "Internal server error"}, 500)

        def do_POST(self):
            if not self.allowed_request(modifying=True):
                return
            route = urlsplit(self.path).path
            if app.demo_mode == "readonly":
                return self.json({"error": "Read-only demo mode: modifications are disabled."}, 403)
            if route in ADMIN_ROUTES and not self.check_admin():
                return
            if app.demo_mode == "public" and route in PUBLIC_MUTATION_ROUTES and not self.check_admin():
                return
            try:
                raw_len = self.headers.get("Content-Length", "0")
                length = int(raw_len)
            except ValueError:
                return self.json({"error": "Invalid Content-Length header"}, 400)
            ip = self.client_ip()
            if app.demo_mode == "public":
                ok, msg = app.mutation_limiter.allow(ip)
                if not ok:
                    return self.json({"error": msg}, 429)
            try:
                if route == "/api/upload":
                    if not 0 < length <= app.max_upload:
                        return self.json({"error": f"CSV upload must be between 1 byte and {app.max_upload // (1024*1024)} MiB"}, 413)
                    if self.headers.get_content_type() != "text/csv":
                        raise ValueError("Upload a synthetic claims CSV")
                    return self.json(app.batch(read_claims(io.BytesIO(self.rfile.read(length))), "Uploaded synthetic CSV"))
                if not 0 <= length <= MAX_JSON_BODY:
                    return self.json({"error": "JSON request exceeds 256 KiB"}, 413)
                if self.headers.get_content_type() != "application/json":
                    raise ValueError("Expected a JSON request")
                data = json.loads(self.rfile.read(length) or b"{}")
                if not isinstance(data, dict):
                    raise ValueError("Expected a JSON object")
                if route in AI_ROUTES and data.get("mode", "offline") != "offline" and app.demo_mode == "public":
                    ok, msg = app.ai_limiter.allow(ip)
                    if not ok:
                        return self.json({"error": msg}, 429)
                actor = data.get("actor", "local operator")
                if not isinstance(actor, str) or not 1 <= len(actor.strip()) <= 80:
                    raise ValueError("Enter an actor name of 1 to 80 characters")
                return self.dispatch(route, data, actor.strip())
            except (ValueError, KeyError, TypeError, OSError, pd.errors.ParserError) as exc:
                self.json({"error": str(exc)}, 400)
            except Exception:
                logging.exception("Unhandled POST error on %s", route)
                self.json({"error": "Internal server error"}, 500)

        def dispatch(self, route, data, actor):
            if route == "/api/fixture":
                if app.registry.profile != "demo":
                    raise ValueError("Fixture traffic requires demo mode")
                lines = int(data.get("lines", 240))
                if not 1 <= lines <= app.max_lines:
                    raise ValueError(f"Fixture line count must be 1 to {app.max_lines:,}")
                return self.json(app.batch(traffic(lines, include_next=True), "Synthetic fixture batch"))
            if route == "/api/carrier":
                return self.json(app.carrier_batch())
            if route == "/api/replay":
                folder, original = app.get_batch(data.get("batch"))
                requested = data.get("generation", original["generation"])
                selected = original["generation"] if requested is None else int(requested)
                return self.json(app.batch(read_claims(folder / "raw.csv.gz"), f"Replay / {original['name']}",
                                 selected, original["id"], original["custom"]))
            if route == "/api/reload":
                name = data.get("bundle")
                if name == "fixture-next" and app.registry.profile == "demo":
                    snapshot = app.registry.publish(demo_rules(QUARTERS[2]), actor=actor)
                elif isinstance(name, str) and name in app.bundles():
                    snapshot = app.registry.load(app.bundle_dir / name, actor=actor)
                else:
                    raise ValueError("Select a prepared bundle")
                return self.json({"generation": snapshot.generation})
            if route == "/api/rollback":
                return self.json({"generation": app.registry.rollback(actor=actor).generation})
            if route == "/api/draft":
                if app.demo_mode == "public" and len(app.studio.list()) >= MAX_REVISIONS_PUBLIC:
                    raise ValueError(f"Hosted demo rule revision limit ({MAX_REVISIONS_PUBLIC}) reached.")
                if data.get("structured") is not None:
                    specification, origin = Draft.model_validate(data["structured"]), "structured"
                else:
                    specification, origin = author(data.get("prompt", ""), data.get("mode", "offline"))
                return self.json(app.studio.draft(specification, actor, origin, data.get("revise_id") or None))
            if route == "/api/explain":
                rule = app.studio.get(data.get("id"), int(data.get("revision")))
                text, origin = explain(rule, data.get("mode", "auto"))
                return self.json({"id": rule["id"], "revision": rule["revision"], "explanation": text, "origin": origin})
            if route == "/api/simulate":
                folder, batch = app.get_batch(data.get("batch"))
                rule = app.studio.get(data.get("id"), int(data.get("revision")))
                return self.json(app.studio.simulate(rule, read_claims(folder / "raw.csv.gz"),
                                 app.registry.pin(batch["generation"]), actor, batch["id"]))
            if route == "/api/approve":
                if data.get("confirmed") is not True:
                    raise ValueError("Confirm activation to approve")
                return self.json(app.studio.approve(data.get("id"), int(data.get("revision")), actor))
            if route == "/api/benchmark":
                app.start_benchmark(int(data.get("lines", 20_000)))
                return self.json({"state": "running"}, 202)
            self.json({"error": "Route not found"}, 404)

    return ThreadingHTTPServer((bind_host, port), Handler)


def load_env():
    path = Path(".env")
    if path.exists():
        for raw_line in path.read_text(encoding="utf-8-sig").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            key, separator, value = line.partition("=")
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if separator and key in ENV_KEYS and value:
                os.environ.setdefault(key, value)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_env()
    default_port = _env_int("PORT", 8765)
    default_host = os.getenv("CLAIMGUARD_HOST", "127.0.0.1")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default=default_host)
    parser.add_argument("--port", type=int, default=default_port)
    parser.add_argument("--profile", choices=["demo", "cms", "cms-mue"], default="demo")
    parser.add_argument("--mode", choices=["local", "public", "readonly"], default=None)
    parser.add_argument("--state", type=Path, default=Path(os.getenv("CLAIMGUARD_STATE", "runtime")))
    parser.add_argument("--bundles", type=Path, default=Path("data/rules"))
    parser.add_argument("--claims", type=Path)
    args = parser.parse_args()
    mode = args.mode or os.getenv("CLAIMGUARD_DEMO_MODE", "local").strip().lower()
    if mode != "local" or args.host not in {"127.0.0.1", "localhost"}:
        parser.error("Use python -m claimguard.platform_app for public or read-only hosting.")
    app = Workspace(args.state, args.profile, args.bundles, args.claims, demo_mode=args.mode)
    server = local_server(args.port, app, bind_host=args.host)
    print(
        f"ClaimGuard AI · http://{args.host}:{server.server_port} · profile={args.profile} · mode={app.demo_mode}",
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
