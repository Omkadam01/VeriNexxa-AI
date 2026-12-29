"""VeriNexxa — Unified Healthcare Intelligence & Payment Integrity Platform server.

Mounts four clean, modular product pillars on top of the verified ClaimGuard core:
  1. VeriNexxa Claims  (all 9 preserved PS3 workflows + timeline/priority)
  2. VeriNexxa Policy  (PDF/HTML/TXT ingestion, extraction, benchmarking, grounded RAG Q&A)
  3. VeriNexxa Risk    (MRF CSV/JSON ingestion, MS-DRG peer benchmarking, IQR/MAD/IForest anomalies)
  4. VeriNexxa Audit   (Unified review queue, comments/status workflow, printable branded report)

Preserves all existing security controls (read-only public demo mode, admin token auth,
rate limiting, daily AI cap, Host/Origin checks, CSP/XFO headers, safe error responses).
"""
import argparse
import csv
from email import policy as email_policy
from email.parser import BytesParser
import hmac
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from ipaddress import ip_address
import io
import json
import logging
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlsplit

import pandas as pd

from .ai import provider_status
from .app import (
    AI_ROUTES,
    MAX_JSON_BODY,
    SAFE_FILENAME,
    Workspace,
    _allowed_hosts,
    _env_int,
    iso,
    load_env,
)
from .audit import AuditStore, VALID_STATUSES
from .auth import AuthManager
from .demo import QUARTERS, demo_rules, traffic
from .engine import read_claims
from .i18n import SUPPORTED_LANGUAGES
from .patterns import PatternConfig, detect_patterns, export_patterns_csv
from .policy import PolicyStore
from .policy_intel import (
    detect_conflicts,
    link_findings_to_policies,
    retrieve_policies,
    simulate_policy_change,
)
from .registry import compare
from .risk import RiskStore
from .studio import Draft, author, explain
from .studio_ext import ExtendedDraft, detect_extended_conflicts, simulate_extended_rule

HERE = Path(__file__).resolve().parent
STATIC = HERE / "static"
BRAND = STATIC / "brand"

class VeriNexxaPlatform:
    """Composes all four modular VeriNexxa engines with lazy lightweight state."""

    def __init__(self, root: Path, profile: str, bundle_dir: Path, carrier=None, demo_mode=None):
        self.root = Path(root)
        self.claims = Workspace(self.root, profile, bundle_dir, carrier=carrier, demo_mode=demo_mode)
        self.policy = PolicyStore(self.root / profile)
        self.risk = RiskStore(self.root / profile)
        self.audit = AuditStore(self.root / profile / "audit.sqlite3")
        self.demo_mode = self.claims.demo_mode

    def overview(self) -> dict:
        c_state = self.claims.state()
        p_sum = self.policy.summary()
        r_lat = self.risk.latest()
        a_q = self.audit.build_queue(self.claims, self.policy, self.risk, limit=15)
        return {
            "brand": {
                "name": "VeriNexxa",
                "full_title": "VeriNexxa — Unified Healthcare Intelligence & Payment Integrity Platform",
                "tagline": "Turning Complex Data into Trusted Decisions.",
                "team": "VeriNexxa AI Engineering",
            },
            "mode": self.demo_mode,
            "admin_protected": self.demo_mode == "public",
            "admin_configured": bool(self.claims.admin_token),
            "profile": c_state["profile"],
            "languages": list(SUPPORTED_LANGUAGES.values()),
            "providers": c_state["providers"],
            "claims": {
                "generation": c_state["generation"],
                "quarters": len(c_state["versions"]),
                "latest_batch_lines": c_state["batches"][0]["lines"] if c_state["batches"] else 0,
                "latest_batch_review": (c_state["batches"][0]["status"].get("REVIEW", 0) if c_state["batches"] else 0),
                "official_mue_lines": c_state["cms_full"]["lines"] if c_state.get("cms_full") else None,
                "official_mue_leads": c_state["cms_full"]["findings"] if c_state.get("cms_full") else None,
                "ptp_status": "PENDING_LICENSED_ARCHIVES",
            },
            "policy": p_sum,
            "risk": {
                "rows_total": r_lat["rows_total"],
                "hospitals": r_lat["hospitals"],
                "drgs": len(r_lat["drgs"]),
                "findings": len(r_lat["findings"]),
                "data_quality_issues": r_lat["data_quality_issues"],
                "synthetic_validation": r_lat["synthetic_validation"],
                "provenance": r_lat.get("dataset", {}).get("provenance", "SYNTHETIC_DEMO"),
            },
            "audit": {
                "total_leads": a_q["total"],
                "by_module": a_q["by_module"],
                "by_status": a_q["by_status"],
                "recent_history": a_q["recent_history"][:8],
                "statuses": list(VALID_STATUSES),
            },
        }


def _multipart_file(content_type: str, body: bytes) -> tuple[str, bytes, dict[str, str]]:
    """Read exactly one file without altering its bytes."""
    if "\r" in content_type or "\n" in content_type:
        raise ValueError("Invalid multipart content type")
    message = BytesParser(policy=email_policy.default).parsebytes(
        b"Content-Type: " + content_type.encode("ascii") + b"\r\n\r\n" + body
    )
    boundary = message.get_boundary()
    if not message.is_multipart() or not boundary or len(boundary) > 70 or message.defects:
        raise ValueError("Invalid multipart boundary or body")
    upload = None
    fields: dict[str, str] = {}
    for part in message.iter_parts():
        name = part.get_param("name", header="content-disposition")
        if (part.defects or part.is_multipart() or part.get_content_disposition() != "form-data"
                or not name or part.get("Content-Transfer-Encoding")):
            raise ValueError("Invalid multipart field")
        data = part.get_payload(decode=True)
        filename = part.get_filename()
        if filename is not None:
            if name != "file" or upload is not None or not data:
                raise ValueError("Provide one nonempty file")
            filename = filename.replace("\\", "/").rsplit("/", 1)[-1]
            if not filename or len(filename) > 200 or not filename.isprintable():
                raise ValueError("Invalid upload filename")
            upload = filename, data
        else:
            if name in fields or len(fields) >= 8 or len(data) > 1024:
                raise ValueError("Invalid or duplicate multipart metadata")
            fields[name] = data.decode("utf-8").strip()
    if upload is None:
        raise ValueError("No file provided in upload")
    return *upload, fields


def create_server(port: int, platform: VeriNexxaPlatform, bind_host: str = "127.0.0.1", auth_manager: AuthManager | None = None):
    operator = platform.claims
    auth = auth_manager if auth_manager is not None else AuthManager()
    if operator.demo_mode == "local" and bind_host not in {"localhost", "127.0.0.1"}:
        raise ValueError("Local mode must bind to loopback. Use public or readonly mode for hosting.")
    synthetic_dir = None
    synthetic = None
    if operator.demo_mode != "local":
        synthetic_dir = TemporaryDirectory(prefix="verinexxa-public-", dir=platform.root)
        demo_root = Path(synthetic_dir.name)
        synthetic = VeriNexxaPlatform(demo_root, "demo", demo_root / "bundles", demo_mode="readonly")
    trust_proxy = os.getenv("CLAIMGUARD_TRUST_PROXY", "").strip().lower() in {"1", "true", "yes"}
    env_secure_cookie = (
        os.getenv("VERINEXXA_COOKIE_SECURE", "").strip().lower() in {"1", "true", "yes"}
        or os.getenv("RENDER", "").strip().lower() == "true"
    )

    class Handler(BaseHTTPRequestHandler):
        timeout = 20

        def log_request(self, code="-", size="-"):
            logging.info("%s %s %s", self.client_address[0], self.command, code)

        def log_error(self, fmt, *args):
            logging.warning("HTTP protocol error from %s", self.client_address[0])

        def client_ip(self):
            if trust_proxy and ip_address(self.client_address[0]).is_loopback:
                fwd = self.headers.get("X-Forwarded-For", "")
                if fwd:
                    try:
                        return str(ip_address(fwd.rsplit(",", 1)[-1].strip()))
                    except ValueError:
                        pass
            return self.client_address[0]

        def is_secure_request(self):
            if env_secure_cookie:
                return True
            return (self.headers.get("X-Forwarded-Proto") or "").strip().lower() == "https"

        def send_payload(self, data: bytes, content_type: str, status=200, attachment=None, extra_headers=None):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
            self.send_header("X-Robots-Tag", "noindex, nofollow, noarchive")
            self.send_header("Cache-Control", "no-store")
            if self.is_secure_request():
                self.send_header("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                "frame-ancestors 'none'; base-uri 'self'; form-action 'self'",
            )
            if attachment:
                safe_name = SAFE_FILENAME.sub("_", attachment)[:120]
                self.send_header("Content-Disposition", f'attachment; filename="{safe_name}"')
            if extra_headers:
                for k, v in extra_headers:
                    self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def json(self, data, status=200, extra_headers=None):
            self.send_payload(
                json.dumps(data, default=iso).encode("utf-8"),
                "application/json; charset=utf-8",
                status,
                extra_headers=extra_headers,
            )

        def redirect(self, location: str):
            self.send_response(302)
            self.send_header("Location", location)
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Robots-Tag", "noindex, nofollow, noarchive")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def allowed_request(self, modifying=False):
            allowed = _allowed_hosts(self.server.server_port)
            host_header = (self.headers.get("Host") or "").strip().lower()
            host_only = host_header.split(":", 1)[0]
            if len(self.headers.get_all("Host", [])) != 1 or not (
                host_header in allowed or (operator.demo_mode != "local" and host_only in allowed)
            ):
                self.json({"error": "Disallowed Host header."}, 403)
                return False
            if modifying:
                origin = (self.headers.get("Origin") or "").strip().lower()
                if origin:
                    try:
                        origin_url = urlsplit(origin)
                        same = (origin_url.scheme in {"http", "https"} and origin_url.netloc == host_header
                                and not (origin_url.path or origin_url.query or origin_url.fragment))
                    except ValueError:
                        same = False
                    if not same or len(self.headers.get_all("Origin", [])) != 1:
                        self.json({"error": "Cross-origin mutation blocked."}, 403)
                        return False
            return True

        def supplied_token(self):
            supplied = self.headers.get("X-Admin-Token", "").strip()
            if not supplied:
                auth = self.headers.get("Authorization", "")
                if auth.lower().startswith("bearer "):
                    supplied = auth[7:].strip()
            return supplied

        def header_admin_ok(self):
            supplied = self.supplied_token()
            return bool(operator.demo_mode == "public" and operator.admin_token and supplied
                        and hmac.compare_digest(supplied.encode("utf-8"), operator.admin_token.encode("utf-8")))

        def current_session(self):
            raw = auth.parse_cookie(self.headers.get("Cookie"))
            return auth.verify_session(raw)

        def authenticated(self):
            if operator.demo_mode == "local":
                return True
            if self.header_admin_ok():
                return True
            sess = self.current_session()
            return bool(sess and sess.get("role") == "admin")

        def evaluator_or_admin(self):
            if not auth.auth_required:
                return True
            if self.header_admin_ok():
                return True
            return self.current_session() is not None

        def do_GET(self):
            url = urlsplit(self.path)
            if url.path in {"/healthz", "/api/health"}:
                if auth.auth_required:
                    return self.json({"status": "ok"})
                return self.json({"status": "ok", "mode": operator.demo_mode, "platform": "VeriNexxa",
                                  "modules": ["claims", "policy", "risk", "audit"]})
            if url.path == "/robots.txt":
                return self.send_payload(b"User-agent: *\nDisallow: /\n", "text/plain; charset=utf-8")
            if not self.allowed_request():
                return
            if url.path == "/api/auth/session":
                sess = self.current_session()
                if self.header_admin_ok():
                    return self.json({
                        "auth_required": auth.auth_required,
                        "authenticated": True,
                        "role": "admin",
                        "csrf_token": sess["csrf"] if sess else "",
                    })
                if sess:
                    return self.json({
                        "auth_required": auth.auth_required,
                        "authenticated": True,
                        "role": sess["role"],
                        "csrf_token": sess["csrf"],
                        "expires_at": sess["exp"],
                    })
                return self.json({
                    "auth_required": auth.auth_required,
                    "authenticated": not auth.auth_required,
                    "role": "local" if operator.demo_mode == "local" and not auth.auth_required else "anonymous",
                    "csrf_token": "",
                })
            public_assets = {
                "/login": ("login.html", "text/html; charset=utf-8"),
                "/login.js": ("login.js", "text/javascript; charset=utf-8"),
                "/verinexxa.css": ("verinexxa.css", "text/css; charset=utf-8"),
                "/i18n.js": ("i18n.js", "text/javascript; charset=utf-8"),
                "/favicon.svg": ("brand/favicon.svg", "image/svg+xml"),
                "/brand/verinexxa-mark.svg": ("brand/verinexxa-mark.svg", "image/svg+xml"),
                "/brand/verinexxa-logo-dark.svg": ("brand/verinexxa-logo-dark.svg", "image/svg+xml"),
                "/brand/verinexxa-logo-light.svg": ("brand/verinexxa-logo-light.svg", "image/svg+xml"),
            }
            if url.path in public_assets:
                rel, mime = public_assets[url.path]
                return self.send_payload((STATIC / rel).read_bytes(), mime)
            if not self.evaluator_or_admin():
                if url.path == "/":
                    return self.redirect("/login")
                return self.json({"error": "Authentication required."}, 401)
            authenticated = self.authenticated()
            view = platform if authenticated else synthetic
            app = view.claims
            try:
                params = {k: v[0] for k, v in parse_qs(url.query, max_num_fields=20).items()}
                static_map = {
                    "/": ("verinexxa.html", "text/html; charset=utf-8"),
                    "/verinexxa.js": ("verinexxa.js", "text/javascript; charset=utf-8"),
                    "/report-print.js": ("report-print.js", "text/javascript; charset=utf-8"),
                }
                if url.path in static_map:
                    rel, mime = static_map[url.path]
                    return self.send_payload((STATIC / rel).read_bytes(), mime)
                if url.path == "/api/auth/check":
                    if operator.demo_mode != "public":
                        return self.json({"authenticated": authenticated, "mode": operator.demo_mode})
                    ok, msg = operator.auth_limiter.allow(self.client_ip())
                    if not ok:
                        return self.json({"error": msg}, 429)
                    if not operator.admin_token:
                        return self.json({"authenticated": False, "mode": "public", "token_configured": False})
                    return self.json({"authenticated": authenticated, "mode": "public"}, 200 if authenticated else 401)
                mode = {"mode": operator.demo_mode, "admin_configured": bool(operator.admin_token),
                        "admin_protected": operator.demo_mode == "public", "can_modify": authenticated}
                if url.path == "/api/platform/overview":
                    return self.json(view.overview() | mode)
                if url.path == "/api/state":
                    return self.json(app.state() | mode)
                if url.path == "/api/studio":
                    return self.json({"rules": app.studio.list(), "audit": app.studio.audit()})
                if url.path == "/api/claims":
                    return self.json(app.browse(params.get("batch"), params.get("q", ""),
                                                int(params.get("page", 0)), params.get("status", "")))
                if url.path == "/api/compare":
                    snap = app.registry.pin()
                    first, second = (snap.quarters.get(params.get(k)) for k in ("first", "second"))
                    if first is None or second is None:
                        raise ValueError("Choose two loaded quarters")
                    return self.json(compare(first, second))
                if url.path == "/api/export":
                    id_, kind = params.get("batch"), params.get("kind")
                    return self.send_payload(app.report(id_, kind), "text/csv; charset=utf-8",
                                             attachment=f"verinexxa-{id_}-{kind}.csv")
                if url.path == "/api/benchmark":
                    return self.json(app.state()["benchmark"])
                # Policy endpoints
                if url.path == "/api/policy/list":
                    return self.json({
                        "summary": view.policy.summary(),
                        "services": view.policy.services(),
                        "policies": view.policy.list_policies(params.get("service", ""), params.get("q", "")),
                    })
                if url.path == "/api/policy/detail":
                    return self.json(view.policy.get_policy(params.get("id", "")))
                if url.path == "/api/policy/compare":
                    svc = params.get("service") or next(iter(view.policy.services()), "")
                    return self.json(view.policy.compare(svc))
                if url.path == "/api/policy/retrieve":
                    all_pols = [view.policy.get_policy(p["id"]) for p in view.policy.list_policies()]
                    return self.json(retrieve_policies(
                        all_pols,
                        question=params.get("q", ""),
                        as_of=params.get("as_of") or None,
                        service=params.get("service", ""),
                        jurisdiction=params.get("jurisdiction") or None,
                        provider_type=params.get("provider_type") or None,
                        top_k=int(params.get("top_k", 5)),
                    ))
                if url.path == "/api/policy/conflicts":
                    all_pols = [view.policy.get_policy(p["id"]) for p in view.policy.list_policies()]
                    return self.json({
                        "as_of": params.get("as_of") or None,
                        "conflicts": detect_conflicts(all_pols, as_of=params.get("as_of") or None),
                    })
                if url.path == "/api/claims/policy-links":
                    bid = params.get("batch") or (app.batches()[0]["id"] if app.batches() else "")
                    if not bid:
                        return self.json({"batch_id": "", "links": []})
                    folder, bmeta = app.get_batch(bid)
                    pat = detect_patterns(read_claims(folder / "raw.csv.gz"), provenance=bmeta.get("provenance", "UNVERIFIED"))
                    all_pols = [view.policy.get_policy(p["id"]) for p in view.policy.list_policies()]
                    links = link_findings_to_policies(pat["findings"][:100], all_pols)
                    return self.json({"batch_id": bid, "total": len(links), "links": links})
                # Risk endpoints
                if url.path == "/api/risk/summary":
                    return self.json(view.risk.latest())
                if url.path == "/api/risk/export":
                    return self.send_payload(view.risk.export_csv(), "text/csv; charset=utf-8",
                                             attachment="verinexxa-risk-findings.csv")
                # Cross-claim pattern intelligence endpoints
                if url.path == "/api/patterns/analyze":
                    bid = params.get("batch") or (app.batches()[0]["id"] if app.batches() else "")
                    if not bid:
                        return self.json(detect_patterns(pd.DataFrame()))
                    folder, bmeta = app.get_batch(bid)
                    rep = detect_patterns(read_claims(folder / "raw.csv.gz"), provenance=bmeta.get("provenance", "UNVERIFIED"))
                    rep["batch_id"] = bid
                    return self.json(rep)
                if url.path == "/api/patterns/export":
                    bid = params.get("batch") or (app.batches()[0]["id"] if app.batches() else "")
                    folder, bmeta = app.get_batch(bid)
                    rep = detect_patterns(read_claims(folder / "raw.csv.gz"), provenance=bmeta.get("provenance", "UNVERIFIED"))
                    return self.send_payload(
                        export_patterns_csv(rep), "text/csv; charset=utf-8",
                        attachment=f"verinexxa-patterns-{bid}.csv",
                    )
                # Audit endpoints
                if url.path == "/api/audit/queue":
                    return self.json(view.audit.build_queue(
                        app, view.policy, view.risk,
                        module_filter=params.get("module", ""),
                        status_filter=params.get("status", ""),
                        disposition_filter=params.get("disposition", ""),
                        query=params.get("q", ""),
                        sort=params.get("sort", "priority_desc"),
                        page=int(params.get("page", 0)),
                        page_size=int(params.get("page_size", 120)),
                        batch_id=params.get("batch_id", ""),
                        max_batches=int(params.get("max_batches", 5)),
                        findings_per_batch=int(params.get("findings_per_batch", 500)),
                    ))
                if url.path == "/api/audit/feedback":
                    return self.json(view.audit.feedback_summary())
                if url.path == "/api/audit/priority-config":
                    return self.json({"weights": view.audit.priority_weights()})
                if url.path == "/api/audit/report":
                    q = view.audit.build_queue(app, view.policy, view.risk)
                    return self.send_payload(
                        view.audit.render_printable_report(q, {"scope": f"Profile {app.registry.profile} · source shown per item"}),
                        "text/html; charset=utf-8",
                    )
                if url.path == "/api/audit/export":
                    mode_q = params.get("mode", "")
                    q = view.audit.build_queue(
                        app, view.policy, view.risk,
                        module_filter=params.get("module", ""),
                        status_filter=params.get("status", ""),
                        disposition_filter=params.get("disposition", ""),
                        query=params.get("q", ""),
                        sort=params.get("sort", "priority_desc"),
                        page=0,
                        page_size=500,
                        batch_id=params.get("batch_id", ""),
                    )
                    inc_fb = mode_q == "feedback"
                    fname = "verinexxa-analyst-feedback.csv" if inc_fb else "verinexxa-unified-audit.csv"
                    return self.send_payload(
                        view.audit.export_csv(q["items"], include_feedback=inc_fb),
                        "text/csv; charset=utf-8",
                        attachment=fname,
                    )
                self.json({"error": "Route not found"}, 404)
            except (ValueError, KeyError, TypeError, pd.errors.ParserError) as exc:
                self.json({"error": str(exc)}, 400)
            except Exception:
                logging.exception("Unhandled GET error on %s", url.path)
                self.json({"error": "Internal server error"}, 500)

        def handle_login(self):
            ip = self.client_ip()
            allowed, retry_after = auth.login_limiter.check(ip)
            if not allowed:
                return self.json(
                    {"error": "Too many failed login attempts. Please wait and try again."},
                    429,
                    extra_headers=[("Retry-After", str(retry_after))],
                )
            try:
                lengths = self.headers.get_all("Content-Length", [])
                if len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdigit() or self.headers.get("Transfer-Encoding"):
                    raise ValueError
                length = int(lengths[0])
                if not 0 < length <= 4096:
                    return self.json({"error": "Invalid login payload size."}, 413)
                if self.headers.get_content_type() != "application/json":
                    return self.json({"error": "Expected JSON login request."}, 400)
                body = json.loads(self.read_body(length))
                password = body.get("password", "") if isinstance(body, dict) else ""
                if not isinstance(password, str) or not password or len(password) > 512:
                    return self.json({"error": "Invalid access credentials."}, 401)
            except (ValueError, json.JSONDecodeError, UnicodeDecodeError):
                return self.json({"error": "Invalid login request."}, 400)

            role = None
            if operator.admin_token and hmac.compare_digest(password.encode("utf-8"), operator.admin_token.encode("utf-8")):
                role = "admin"
            elif auth.verify_evaluator(password):
                role = "evaluator"

            if not role:
                auth.login_limiter.record_failure(ip)
                logging.warning("Failed login attempt from %s", ip)
                return self.json({"error": "Invalid access credentials."}, 401)

            auth.login_limiter.record_success(ip)
            token, payload = auth.create_session(role)
            cookie = auth.format_cookie(token, secure=self.is_secure_request())
            logging.info("Authenticated %s session issued for %s", role, ip)
            return self.json(
                {
                    "authenticated": True,
                    "role": role,
                    "csrf_token": payload["csrf"],
                    "expires_at": payload["exp"],
                },
                200,
                extra_headers=[("Set-Cookie", cookie)],
            )

        def handle_logout(self):
            sess = self.current_session()
            if sess:
                supplied_csrf = self.headers.get("X-CSRF-Token", "")
                if supplied_csrf and not auth.verify_csrf(sess, supplied_csrf):
                    return self.json({"error": "Invalid CSRF token."}, 403)
                auth.revoke_session(sess)
            cookie = auth.clear_cookie(secure=self.is_secure_request())
            return self.json({"authenticated": False}, 200, extra_headers=[("Set-Cookie", cookie)])

        def do_POST(self):
            if not self.allowed_request(modifying=True):
                return
            route = urlsplit(self.path).path
            if route == "/api/auth/login":
                return self.handle_login()
            if route == "/api/auth/logout":
                return self.handle_logout()
            app = operator
            if app.demo_mode == "readonly":
                return self.json({"error": "Read-only demo mode: modifications are disabled."}, 403)
            used_header_admin = self.header_admin_ok()
            sess = self.current_session()
            if app.demo_mode == "public" and not used_header_admin:
                if sess is not None:
                    if not auth.verify_csrf(sess, self.headers.get("X-CSRF-Token")):
                        return self.json({"error": "Invalid or missing CSRF token."}, 403)
                    if sess.get("role") != "admin":
                        return self.json({"error": "Administrator access required for this action."}, 403)
                else:
                    if auth.auth_required:
                        return self.json({"error": "Authentication required."}, 401)
                    if not app.admin_token:
                        return self.json({"error": "Interactive demo disabled."}, 403)
                    ok, msg = app.auth_limiter.allow(self.client_ip())
                    return self.json({"error": "Valid demo access token required." if ok else msg}, 401 if ok else 429)
            try:
                lengths = self.headers.get_all("Content-Length", [])
                if len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdigit() or self.headers.get("Transfer-Encoding"):
                    raise ValueError
                length = int(lengths[0])
            except ValueError:
                return self.json({"error": "Invalid Content-Length header"}, 400)
            ip = self.client_ip()
            if app.demo_mode == "public":
                ok, msg = app.mutation_limiter.allow(ip)
                if not ok:
                    return self.json({"error": msg}, 429)
            try:
                ctype = self.headers.get_content_type()
                full_ctype = self.headers.get("Content-Type", "")
                if route in {"/api/policy/upload", "/api/risk/upload"}:
                    limit = 10 * 1024 * 1024 if route == "/api/policy/upload" else 15 * 1024 * 1024
                    if not 0 < length <= limit:
                        return self.json({"error": f"Upload must be between 1 byte and {limit // (1024*1024)} MiB"}, 413)
                    raw_body = self.read_body(length)
                    if ctype == "multipart/form-data":
                        fname, fbytes, fields = _multipart_file(full_ctype, raw_body)
                    else:
                        raise ValueError("Use multipart/form-data for document upload")
                    if route == "/api/policy/upload":
                        rec = platform.policy.ingest_upload(
                            fname, fbytes, fields.get("payer", ""), fields.get("service", ""),
                            fields.get("title", ""), fields.get("version", "1.0"),
                        )
                        return self.json(rec)
                    return self.json(platform.risk.ingest_upload(fname, fbytes))
                if route == "/api/upload":
                    if not 0 < length <= app.max_upload:
                        return self.json({"error": f"CSV upload limit exceeded"}, 413)
                    if ctype != "text/csv":
                        raise ValueError("Upload a synthetic claims CSV")
                    return self.json(app.batch(read_claims(io.BytesIO(self.read_body(length))), "Uploaded synthetic CSV",
                                               provenance="USER_UPLOAD"))
                if not 0 <= length <= MAX_JSON_BODY:
                    return self.json({"error": "JSON request exceeds 256 KiB"}, 413)
                if ctype != "application/json":
                    raise ValueError("Expected a JSON request")
                data = json.loads(self.read_body(length) or b"{}")
                if not isinstance(data, dict):
                    raise ValueError("Expected a JSON object")
                default_mode = "auto" if route == "/api/explain" else "offline"
                if route in (AI_ROUTES | {"/api/policy/ask"}) and data.get("mode", default_mode) != "offline":
                    ok, msg = app.ai_limiter.allow(ip)
                    if not ok:
                        return self.json({"error": msg}, 429)
                actor = data.get("actor", "local operator")
                if not isinstance(actor, str) or not 1 <= len(actor.strip()) <= 80:
                    raise ValueError("Enter an actor name of 1 to 80 characters")
                return self.dispatch(route, data, actor.strip())
            except TimeoutError:
                self.json({"error": "Request body timed out."}, 408)
            except (ValueError, KeyError, TypeError, pd.errors.ParserError) as exc:
                self.json({"error": str(exc)}, 400)
            except Exception:
                logging.exception("Unhandled POST error on %s", route)
                self.json({"error": "Internal server error"}, 500)

        def read_body(self, length):
            body = self.rfile.read(length)
            if len(body) != length:
                raise ValueError("Incomplete request body")
            return body

        def dispatch(self, route, data, actor):
            app = operator
            # Claims routes
            if route == "/api/fixture":
                lines = int(data.get("lines", 240))
                if not 1 <= lines <= app.max_lines:
                    raise ValueError(f"Fixture line count must be 1 to {app.max_lines:,}")
                if app.registry.profile != "demo":
                    raise ValueError("Fixture traffic requires the demo profile")
                return self.json(app.batch(traffic(lines, include_next=True), "Synthetic fixture batch"))
            if route == "/api/carrier":
                return self.json(app.carrier_batch())
            if route == "/api/replay":
                folder, original = app.get_batch(data.get("batch"))
                req_gen = data.get("generation", original["generation"])
                selected = original["generation"] if req_gen is None else int(req_gen)
                return self.json(app.batch(read_claims(folder / "raw.csv.gz"), f"Replay / {original['name']}",
                                 selected, original["id"], original["custom"], original.get("provenance", "UNVERIFIED")))
            if route == "/api/reload":
                name = data.get("bundle")
                if name == "fixture-next" and app.registry.profile == "demo":
                    snap = app.registry.publish(demo_rules(QUARTERS[2]), actor=actor)
                elif isinstance(name, str) and name in app.bundles():
                    snap = app.registry.load(app.bundle_dir / name, actor=actor)
                else:
                    raise ValueError("Select a prepared bundle")
                return self.json({"generation": snap.generation})
            if route == "/api/rollback":
                return self.json({"generation": app.registry.rollback(actor=actor).generation})
            if route == "/api/draft":
                if data.get("structured") is not None:
                    spec, origin = Draft.model_validate(data["structured"]), "structured"
                else:
                    spec, origin = author(data.get("prompt", ""), data.get("mode", "offline"))
                return self.json(app.studio.draft(spec, actor, origin, data.get("revise_id") or None))
            if route == "/api/explain":
                rule = app.studio.get(data.get("id"), int(data.get("revision")))
                text, origin = explain(rule, data.get("mode", "auto"))
                return self.json({"id": rule["id"], "revision": rule["revision"], "explanation": text, "origin": origin})
            if route == "/api/studio/ext/simulate":
                spec = ExtendedDraft.model_validate(data.get("rule"))
                bid = data.get("batch") or (app.batches()[0]["id"] if app.batches() else "")
                claims_df = read_claims(app.get_batch(bid)[0] / "raw.csv.gz") if bid else pd.DataFrame()
                existing = app.studio.list()
                res = simulate_extended_rule(spec, claims_df)
                res["conflicts"] = detect_extended_conflicts(spec, existing)
                return self.json(res)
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
            # Policy RAG Q&A & Impact Simulation
            if route == "/api/policy/ask":
                return self.json(platform.policy.answer(
                    data.get("question", ""), data.get("service", ""), data.get("mode", "offline"),
                ))
            if route == "/api/policy/simulate":
                old_p = platform.policy.get_policy(data.get("policy_old_id", ""))
                new_p = platform.policy.get_policy(data.get("policy_new_id", ""))
                bid = data.get("batch") or (app.batches()[0]["id"] if app.batches() else "")
                claims_df = read_claims(app.get_batch(bid)[0] / "raw.csv.gz") if bid else pd.DataFrame()
                return self.json(simulate_policy_change(old_p, new_p, claims_df))
            # Risk reset
            if route == "/api/risk/reset":
                return self.json(platform.risk.reset_demo())
            # Pattern analysis with custom thresholds (admin)
            if route == "/api/patterns/analyze":
                bid = data.get("batch") or (app.batches()[0]["id"] if app.batches() else "")
                folder, bmeta = app.get_batch(bid)
                cfg = PatternConfig.from_dict(data.get("config"))
                rep = detect_patterns(read_claims(folder / "raw.csv.gz"), config=cfg, provenance=bmeta.get("provenance", "UNVERIFIED"))
                rep["batch_id"] = bid
                return self.json(rep)
            # Audit workflow & feedback update
            if route == "/api/audit/priority-config":
                return self.json(platform.audit.set_priority_weights(data.get("weights"), actor=actor))
            if route == "/api/audit/update":
                current = platform.audit.build_queue(
                    app, platform.policy, platform.risk, page=0, page_size=500, max_batches=10, findings_per_batch=1000
                )
                if not any(item["item_id"] == data.get("item_id") and item["module"] == data.get("module")
                           for item in current["items"]):
                    return self.json({"error": "Review item is unavailable in this workspace."}, 404)
                return self.json(platform.audit.update(
                    data.get("item_id", ""), data.get("module", ""), data.get("status", ""),
                    actor, data.get("comment", ""),
                    disposition=data.get("disposition"),
                    assignee=data.get("assignee"),
                ))
            self.json({"error": "Route not found"}, 404)

    class Server(ThreadingHTTPServer):
        def server_close(self):
            super().server_close()
            if synthetic_dir is not None:
                synthetic_dir.cleanup()

    return Server((bind_host, port), Handler)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_env()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default=os.getenv("CLAIMGUARD_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=_env_int("PORT", 8770))
    parser.add_argument("--profile", choices=["demo", "cms", "cms-mue"], default="demo")
    parser.add_argument("--mode", choices=["local", "public", "readonly"], default=None)
    parser.add_argument("--state", type=Path, default=Path(os.getenv("CLAIMGUARD_STATE", "runtime/verinexxa")))
    parser.add_argument("--bundles", type=Path, default=Path("data/rules"))
    parser.add_argument("--claims", type=Path)
    args = parser.parse_args()
    platform = VeriNexxaPlatform(args.state, args.profile, args.bundles, args.claims, demo_mode=args.mode)
    server = create_server(args.port, platform, bind_host=args.host)
    print(f"VeriNexxa · http://{args.host}:{server.server_port} · profile={args.profile} · mode={platform.demo_mode}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
