"""Regression tests for dual-provider AI (Gemini/Groq/failover/offline) and hosted security."""
from http.client import HTTPConnection
import io
import json
import os
from threading import Thread
from urllib.error import HTTPError, URLError

import pytest

from claimguard import ai, ai_check, studio
from claimguard.app import Workspace, load_env, local_server

PROMPT = "Flag A1002 above 3 units per line from 2026-10-01 through 2026-12-31"
NON_TEMPLATE = "Apply a maximum of 3 units per line for A1002 during Q4 2026."


def test_groq_structured_draft_and_validation(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-groq-key")
    monkeypatch.setenv("GROQ_MODEL", "openai/gpt-oss-20b")
    spec = studio.offline(PROMPT)

    def fake_open(request, timeout):
        assert request.full_url == "https://api.groq.com/openai/v1/chat/completions"
        assert request.get_header("Authorization") == "Bearer test-groq-key"
        body = json.loads(request.data)
        assert body["model"] == "openai/gpt-oss-20b"
        assert body["response_format"]["type"] == "json_schema"
        assert PROMPT in body["messages"][1]["content"]
        # Verify fenced JSON is cleanly stripped and validated
        wrapped = "```json\n" + spec.model_dump_json() + "\n```"
        return io.BytesIO(json.dumps({"choices": [{"message": {"content": wrapped}}]}).encode())

    monkeypatch.setattr(studio, "urlopen", fake_open)
    draft, origin = studio.author(PROMPT, "groq")
    assert draft == spec
    assert origin == "Groq openai/gpt-oss-20b"


def test_auto_failover_gemini_to_groq_and_offline(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "g-key")
    monkeypatch.setenv("GROQ_API_KEY", "q-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.8-flash")
    monkeypatch.setenv("GROQ_MODEL", "openai/gpt-oss-20b")
    spec = studio.offline(PROMPT)
    calls = []

    def gemini_429_groq_ok(request, timeout):
        calls.append(request.full_url)
        if "generativelanguage.googleapis.com" in request.full_url:
            raise HTTPError(request.full_url, 429, "Rate Limited", {}, None)
        return io.BytesIO(json.dumps({"choices": [{"message": {"content": spec.model_dump_json()}}]}).encode())

    monkeypatch.setattr(studio, "urlopen", gemini_429_groq_ok)
    draft, origin = studio.author(NON_TEMPLATE, "auto")
    assert draft == spec
    assert origin == "Groq openai/gpt-oss-20b"
    assert len(calls) == 2

    # Both fail -> offline fallback for template, clean error for non-template
    def both_fail(request, timeout):
        raise URLError("offline")

    monkeypatch.setattr(studio, "urlopen", both_fail)
    draft2, origin2 = studio.author(PROMPT, "auto")
    assert draft2 == spec and "offline" in origin2
    with pytest.raises(ValueError, match="AI drafting failed"):
        studio.author(NON_TEMPLATE, "auto")


def test_groq_invalid_model_and_extra_field_rejection(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "q-key")
    monkeypatch.setenv("GROQ_MODEL", "bad model! with spaces")
    with pytest.raises(ValueError, match="Invalid GROQ_MODEL"):
        studio.author(PROMPT, "groq")

    monkeypatch.setenv("GROQ_MODEL", "openai/gpt-oss-20b")
    bad_payload = {
        "kind": "line_units", "code": "A1002", "limit": 3,
        "effective": "2026-10-01", "expires": "2027-01-01",
        "description": "Valid description", "exec": "rm -rf /",
    }
    monkeypatch.setattr(
        studio, "urlopen",
        lambda req, timeout: io.BytesIO(json.dumps(
            {"choices": [{"message": {"content": json.dumps(bad_payload)}}]}
        ).encode()),
    )
    with pytest.raises(ValueError, match="AI drafting failed"):
        studio.author(NON_TEMPLATE, "groq")


def test_policy_explanation_and_offline_fallback(monkeypatch):
    spec = studio.offline(PROMPT).model_dump(mode="json")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    text, origin = studio.explain(spec, "auto")
    assert "A1002" in text and "review leads" in text.lower()
    assert origin.startswith("offline")

    # Never expose keys in provider_status
    monkeypatch.setenv("GEMINI_API_KEY", "super-secret-gemini")
    monkeypatch.setenv("GROQ_API_KEY", "super-secret-groq")
    status = ai.provider_status()
    dumped = json.dumps(status)
    assert "super-secret" not in dumped
    assert status["gemini"]["configured"] is True
    assert status["groq"]["configured"] is True


def test_ai_check_groq_catalog_and_verification(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-groq-key")
    monkeypatch.setenv("GROQ_MODEL", "openai/gpt-oss-20b")
    spec = studio.offline(PROMPT)

    def fake_open(req, timeout):
        if req.full_url.endswith("/models"):
            return io.BytesIO(json.dumps({"data": [{"id": "openai/gpt-oss-20b"}]}).encode())
        if "response_format" in json.loads(req.data):
            return io.BytesIO(json.dumps({"choices": [{"message": {"content": spec.model_dump_json()}}]}).encode())
        return io.BytesIO(json.dumps(
            {"choices": [{"message": {"content": "Flags A1002 when units exceed 3 as a review lead."}}]}
        ).encode())

    res = ai_check.check_groq(opener=fake_open)
    assert res["status"] == "verified" and res["structured_draft"] is True

    monkeypatch.setenv("GROQ_MODEL", "missing-model")
    res_bad = ai_check.check_groq(opener=fake_open)
    assert res_bad["status"] == "failed" and "not in active" in res_bad["error"]


def test_public_demo_mode_security_and_rate_limiting(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAIMGUARD_ADMIN_TOKEN", "admin-secret-token-xyz")
    monkeypatch.setenv("CLAIMGUARD_ALLOWED_HOSTS", "demo.example.com")
    monkeypatch.setenv("CLAIMGUARD_AI_RPM", "2")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)

    app = Workspace(tmp_path / "rt", "demo", tmp_path / "bundles", demo_mode="public")
    srv = local_server(0, app)
    t = Thread(target=srv.serve_forever, daemon=True)
    t.start()
    conn = HTTPConnection("127.0.0.1", srv.server_port, timeout=15)

    def call(method, path, body=None, headers=None):
        hdrs = dict(headers or {})
        payload = body
        if isinstance(body, dict):
            hdrs.setdefault("Content-Type", "application/json")
            payload = json.dumps(body)
        conn.request(method, path, payload, hdrs)
        resp = conn.getresponse()
        raw = resp.read()
        return resp.status, dict(resp.getheaders()), raw

    try:
        # 1. Health endpoint works even with arbitrary Host header + emits security headers
        code, hdrs, raw = call("GET", "/healthz", headers={"Host": "internal-probe:8080"})
        assert code == 200
        h = json.loads(raw)
        assert h["status"] == "ok" and h["mode"] == "public"
        assert hdrs["X-Frame-Options"] == "DENY"
        assert hdrs["Referrer-Policy"] == "no-referrer"
        assert "X-Content-Type-Options" in hdrs

        # 2. Disallowed Host rejected
        code, _, _ = call("GET", "/api/state", headers={"Host": "evil.example.net"})
        assert code == 403

        # 3. Allowed host accepted; state never leaks admin token
        code, _, raw = call("GET", "/api/state", headers={"Host": "demo.example.com"})
        assert code == 200
        assert b"admin-secret-token-xyz" not in raw
        st = json.loads(raw)
        assert st["admin_protected"] is True and st["max_lines"] == 10_000
        batch_id = st["batches"][0]["id"]

        # 4. ALL state-changing routes blocked without valid token (401) -> read-only public demo!
        for path, body in (
            ("/api/reload", {"bundle": "fixture-next"}),
            ("/api/rollback", {}),
            ("/api/benchmark", {"lines": 20_000}),
            ("/api/fixture", {"lines": 20}),
            ("/api/draft", {"prompt": PROMPT, "mode": "offline"}),
            ("/api/replay", {"batch": batch_id, "generation": 2}),
        ):
            code, _, _ = call("POST", path, body)
            assert code == 401, f"Expected 401 unauthenticated for {path}, got {code}"

        # Auth check rejects wrong token and accepts valid token
        code, _, _ = call("GET", "/api/auth/check", headers={"X-Admin-Token": "wrong-token"})
        assert code == 401
        code, _, raw = call("GET", "/api/auth/check", headers={"X-Admin-Token": "admin-secret-token-xyz"})
        assert code == 200 and json.loads(raw)["authenticated"] is True

        auth_hdr = {"Authorization": "Bearer admin-secret-token-xyz"}
        code, _, _ = call("POST", "/api/reload", {"bundle": "fixture-next"}, {"X-Admin-Token": "wrong-token"})
        assert code == 401
        code, _, raw = call("POST", "/api/reload", {"bundle": "fixture-next"}, auth_hdr)
        assert code == 200 and json.loads(raw)["generation"] == 3

        # 5. Public fixture batch size capped at 10,000 (even when authenticated)
        code, _, _ = call("POST", "/api/fixture", {"lines": 50_000}, auth_hdr)
        assert code == 400

        # 6. Oversized JSON payload rejected with 413
        code, _, _ = call("POST", "/api/draft",
                          b'{"prompt":"' + b"x" * (300 * 1024) + b'"}',
                          {"Content-Type": "application/json", **auth_hdr})
        assert code == 413

        # 7. Malformed JSON returns 400 without traceback
        code, _, raw = call("POST", "/api/draft", b"{not-json",
                            {"Content-Type": "application/json", **auth_hdr})
        assert code == 400 and b"Traceback" not in raw

        # 8. Invalid status filter & oversized page rejected with 400
        code, _, _ = call("GET", f"/api/claims?batch={batch_id}&status=DROP_TABLE")
        assert code == 400
        code, _, _ = call("GET", f"/api/claims?batch={batch_id}&page=999999")
        assert code == 400

        # 9. Cross-origin POST blocked
        code, _, _ = call("POST", "/api/fixture", {"lines": 20}, {"Origin": "https://evil.site", **auth_hdr})
        assert code == 403

        # 10. AI endpoint rate-limited per client (RPM=2) even when authenticated
        c1, _, _ = call("POST", "/api/draft", {"prompt": PROMPT, "mode": "auto"}, auth_hdr)
        c2, _, _ = call("POST", "/api/draft", {"prompt": PROMPT, "mode": "auto"}, auth_hdr)
        c3, _, raw3 = call("POST", "/api/draft", {"prompt": PROMPT, "mode": "auto"}, auth_hdr)
        assert c1 == 200 and c2 == 200 and c3 == 429
        assert b"Rate limit" in raw3

        # 11. Policy explain works offline cleanly
        rule = json.loads(call("GET", "/api/studio")[2])["rules"][0]
        code, _, raw = call("POST", "/api/explain",
                            {"id": rule["id"], "revision": rule["revision"], "mode": "offline"}, auth_hdr)
        assert code == 200 and json.loads(raw)["explanation"]
    finally:
        conn.close()
        srv.shutdown()
        srv.server_close()
        t.join(5)


def test_readonly_mode_blocks_all_mutations(tmp_path):
    app = Workspace(tmp_path / "ro", "demo", tmp_path / "bundles", demo_mode="readonly")
    srv = local_server(0, app)
    t = Thread(target=srv.serve_forever, daemon=True)
    t.start()
    conn = HTTPConnection("127.0.0.1", srv.server_port, timeout=10)
    try:
        conn.request("GET", "/healthz")
        r0 = conn.getresponse()
        r0.read()
        assert r0.status == 200
        conn.request("POST", "/api/fixture", json.dumps({"lines": 20}), {"Content-Type": "application/json"})
        r = conn.getresponse()
        r.read()
        assert r.status == 403
    finally:
        conn.close()
        srv.shutdown()
        srv.server_close()
        t.join(5)


def test_load_env_reads_groq_and_gemini(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text(
        'GEMINI_API_KEY="g-123"\nGROQ_API_KEY=\'q-456\'\nGROQ_MODEL=llama-3.3-70b-versatile\nUNRELATED=no\n'
    )
    monkeypatch.chdir(tmp_path)
    for k in ("GEMINI_API_KEY", "GROQ_API_KEY", "GROQ_MODEL", "UNRELATED"):
        monkeypatch.delenv(k, raising=False)
    load_env()
    assert os.environ["GEMINI_API_KEY"] == "g-123"
    assert os.environ["GROQ_API_KEY"] == "q-456"
    assert os.environ["GROQ_MODEL"] == "llama-3.3-70b-versatile"
    assert "UNRELATED" not in os.environ
