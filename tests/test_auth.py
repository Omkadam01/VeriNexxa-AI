"""Security and authentication regression tests for VeriNexxa AI."""
from http.client import HTTPConnection
import json
from threading import Thread
import time

from claimguard.auth import AuthManager, generate_evaluator_password, hash_password, verify_password
from claimguard.platform_app import VeriNexxaPlatform, create_server


def _start_gated_server(tmp_path, monkeypatch, eval_pw="Eval-Pass-123!", admin_tok="Adm1n-Tok-456!", max_fail=3, ttl=3600):
    eval_hash = hash_password(eval_pw, iterations=120_000)
    monkeypatch.setenv("CLAIMGUARD_ADMIN_TOKEN", admin_tok)
    monkeypatch.setenv("VERINEXXA_EVALUATOR_PASSWORD_HASH", eval_hash)
    monkeypatch.setenv("VERINEXXA_SESSION_SECRET", "test-session-secret-0123456789abcdef")
    monkeypatch.setenv("VERINEXXA_COOKIE_SECURE", "false")
    auth = AuthManager(
        evaluator_hash=eval_hash,
        session_secret="test-session-secret-0123456789abcdef",
        session_ttl=ttl,
        max_login_failures=max_fail,
        login_window_seconds=300,
    )
    platform = VeriNexxaPlatform(tmp_path / "vn", "demo", tmp_path / "bundles", demo_mode="public")
    srv = create_server(0, platform, auth_manager=auth)
    t = Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, auth, platform


def _req(port, method, path, body=None, headers=None):
    conn = HTTPConnection("127.0.0.1", port, timeout=15)
    hdrs = dict(headers or {})
    payload = body
    if isinstance(body, dict):
        hdrs.setdefault("Content-Type", "application/json")
        payload = json.dumps(body)
    conn.request(method, path, payload, hdrs)
    r = conn.getresponse()
    out = (r.status, dict(r.getheaders()), r.read())
    conn.close()
    return out


def _extract_cookie(headers):
    for k, v in headers.items():
        if k.lower() == "set-cookie":
            return v, v.split(";", 1)[0]
    return "", ""


def test_password_hashing_and_verification():
    pw = generate_evaluator_password()
    assert pw.startswith("VNX-") and len(pw) >= 20
    encoded = hash_password(pw, iterations=120_000)
    assert pw not in encoded
    assert encoded.startswith("pbkdf2_sha256$120000$")
    assert verify_password(pw, encoded) is True
    assert verify_password(pw + "x", encoded) is False
    assert verify_password("", encoded) is False
    assert verify_password(pw, "malformed") is False
    assert verify_password(pw, "sha256$100$aa$bb") is False


def test_gated_auth_lifecycle_roles_csrf_and_bruteforce(tmp_path, monkeypatch):
    eval_pw = "Eval-Pass-123!"
    admin_tok = "Adm1n-Tok-456!"
    srv, auth, platform = _start_gated_server(tmp_path, monkeypatch, eval_pw, admin_tok, max_fail=3)
    port = srv.server_port
    try:
        # 1. Minimal health check & robots.txt accessible without auth
        c, h, b = _req(port, "GET", "/healthz")
        assert c == 200 and json.loads(b) == {"status": "ok"}
        assert "noindex" in h.get("X-Robots-Tag", "").lower()
        c, _, rb = _req(port, "GET", "/robots.txt")
        assert c == 200 and b"Disallow: /" in rb

        # 2. Unauthenticated visitor redirected to /login and blocked from app/APIs
        c, h, _ = _req(port, "GET", "/")
        assert c == 302 and h.get("Location") == "/login"
        assert _req(port, "GET", "/verinexxa.js")[0] == 401
        for protected in (
            "/api/platform/overview",
            "/api/state",
            "/api/policy/list",
            "/api/risk/summary",
            "/api/audit/queue",
            "/api/audit/export",
        ):
            assert _req(port, "GET", protected)[0] == 401, protected

        # 3. Login screen & multilingual login JS accessible
        c, h, html = _req(port, "GET", "/login")
        assert c == 200 and b"VeriNexxa AI" in html and b"noindex" in html
        c, _, ljs = _req(port, "GET", "/login.js")
        assert c == 200
        for code in (b"en: {", b"hi: {", b"mr: {", b"es: {"):
            assert code in ljs

        # 4. Brute-force protection locks out after 3 failures
        for _ in range(3):
            c, _, body = _req(port, "POST", "/api/auth/login", {"password": "wrong-password"})
            assert c == 401
            assert eval_pw.encode() not in body and admin_tok.encode() not in body
        c, h, _ = _req(port, "POST", "/api/auth/login", {"password": eval_pw})
        assert c == 429 and int(h.get("Retry-After", "0")) >= 1

        # Reset limiter for functional role checks
        auth.login_limiter._by_ip.clear()
        auth.login_limiter._global.clear()

        # 5. HTTPS request sets Secure cookie & HSTS
        c, h, body = _req(port, "POST", "/api/auth/login", {"password": eval_pw}, {"X-Forwarded-Proto": "https"})
        assert c == 200
        raw_cookie, eval_cookie = _extract_cookie(h)
        assert "HttpOnly" in raw_cookie and "SameSite=Lax" in raw_cookie and "Secure" in raw_cookie
        assert "Strict-Transport-Security" in h
        eval_data = json.loads(body)
        assert eval_data["role"] == "evaluator" and eval_data["csrf_token"]

        # 6. Evaluator can read all 4 modules (synthetic, read-only), NO credential leak
        eh = {"Cookie": eval_cookie}
        assert _req(port, "GET", "/", headers=eh)[0] == 200
        assert _req(port, "GET", "/verinexxa.js", headers=eh)[0] == 200
        for p in ("/api/platform/overview", "/api/state", "/api/policy/list", "/api/risk/summary", "/api/audit/queue"):
            c, _, raw = _req(port, "GET", p, headers=eh)
            assert c == 200, p
            assert eval_pw.encode() not in raw and admin_tok.encode() not in raw
        ov = json.loads(_req(port, "GET", "/api/platform/overview", headers=eh)[2])
        assert ov["can_modify"] is False

        # 7. Evaluator blocked from ALL mutations and live AI (403)
        eh_csrf = {"Cookie": eval_cookie, "X-CSRF-Token": eval_data["csrf_token"]}
        for p, payload in (
            ("/api/reload", {"bundle": "fixture-next"}),
            ("/api/rollback", {}),
            ("/api/risk/reset", {}),
            ("/api/policy/ask", {"question": "sleep study?", "mode": "offline"}),
            ("/api/audit/update", {"item_id": "RISK-HOSP-02-470", "module": "risk", "status": "Resolved", "comment": "x"}),
        ):
            assert _req(port, "POST", p, payload, eh_csrf)[0] == 403, p
        # Missing CSRF returns 403 even before role check
        assert _req(port, "POST", "/api/risk/reset", {}, eh)[0] == 403

        # 8. Admin login succeeds, CSRF required on cookie POSTs
        c, h, body = _req(port, "POST", "/api/auth/login", {"password": admin_tok})
        assert c == 200
        _, admin_cookie = _extract_cookie(h)
        adm_data = json.loads(body)
        assert adm_data["role"] == "admin"
        # Missing CSRF blocked
        assert _req(port, "POST", "/api/audit/update",
                    {"item_id": "RISK-HOSP-02-470", "module": "risk", "status": "Under Review", "comment": "ok"},
                    {"Cookie": admin_cookie})[0] == 403
        # Valid CSRF succeeds
        c, _, raw = _req(port, "POST", "/api/audit/update",
                         {"item_id": "RISK-HOSP-02-470", "module": "risk", "status": "Under Review", "comment": "ok"},
                         {"Cookie": admin_cookie, "X-CSRF-Token": adm_data["csrf_token"]})
        assert c == 200 and json.loads(raw)["status"] == "Under Review"

        # 9. Logout revokes session immediately
        c, h, _ = _req(port, "POST", "/api/auth/logout", {},
                       {"Cookie": eval_cookie, "X-CSRF-Token": eval_data["csrf_token"]})
        assert c == 200
        raw_clear, _ = _extract_cookie(h)
        assert "Max-Age=0" in raw_clear
        assert _req(port, "GET", "/api/platform/overview", headers=eh)[0] == 401
    finally:
        srv.shutdown()
        srv.server_close()


def test_session_expiry():
    auth = AuthManager(
        evaluator_hash=hash_password("pw-12345", iterations=120_000),
        session_secret="exp-secret-value-0123456789",
        session_ttl=60,
    )
    tok, payload = auth.create_session("evaluator")
    assert auth.verify_session(tok) is not None
    # Tampered token rejected
    assert auth.verify_session(tok[:-1] + ("A" if tok[-1] != "A" else "B")) is None
    # Manually expired payload rejected
    import base64, hashlib, hmac
    old = dict(payload, exp=int(time.time()) - 5)
    enc = base64.urlsafe_b64encode(json.dumps(old, separators=(",", ":")).encode()).rstrip(b"=").decode()
    sig = base64.urlsafe_b64encode(hmac.new(b"exp-secret-value-0123456789", enc.encode(), hashlib.sha256).digest()).rstrip(b"=").decode()
    assert auth.verify_session(f"{enc}.{sig}") is None
