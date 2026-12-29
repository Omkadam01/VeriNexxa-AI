"""Milestone 1 (Phase 1 & Phase 2) verification tests:
- AI provider circuit breaker (<100 ms failover & half-open recovery)
- Resource-constrained 10k-line hosted-profile memory budget (<512 MiB)
- Uncapped cross-batch analyst work queue (pagination, filtering, sorting)
- Dispositions, false-positive feedback analytics, configurable priority weights
- Safe SQLite schema migration and formula-safe feedback CSV export
"""
from contextlib import closing
from http.client import HTTPConnection
import json
import sqlite3
from threading import Thread
import time
from urllib.error import URLError

import psutil
import pytest

from claimguard import ai
from claimguard.audit import AuditStore
from claimguard.demo import traffic
from claimguard.platform_app import VeriNexxaPlatform, create_server
from claimguard.studio import Draft, offline


def test_ai_circuit_breaker_failover_and_recovery(monkeypatch):
    clock = [100.0]
    breaker = ai.ProviderCircuitBreaker(failure_threshold=2, cooldown_seconds=300.0, clock=lambda: clock[0])
    monkeypatch.setattr(ai, "CIRCUIT_BREAKER", breaker)
    monkeypatch.setenv("GEMINI_API_KEY", "dummy-key")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)

    calls = [0]

    def dead_opener(req, timeout=20):
        calls[0] += 1
        raise URLError("simulated outage")

    rule = {
        "kind": "line_units", "code": "99213", "other_code": None,
        "limit": 2, "effective": "2026-01-01", "expires": "2026-04-01",
    }
    # First two failures trip the circuit open
    _, o1 = ai.explain_rule(rule, "auto", opener=dead_opener)
    assert "offline" in o1 and calls[0] == 1
    assert breaker.status("gemini")["state"] == "closed"

    _, o2 = ai.explain_rule(rule, "auto", opener=dead_opener)
    assert "offline" in o2 and calls[0] == 2
    assert breaker.status("gemini")["state"] == "open"

    # Subsequent call skips upstream completely and fails over in < 100 ms
    t0 = time.perf_counter()
    _, o3 = ai.explain_rule(rule, "auto", opener=dead_opener)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert "circuit open" in o3
    assert calls[0] == 2
    assert elapsed_ms < 100.0, f"Expected <100 ms failover, got {elapsed_ms:.2f} ms"

    # provider_status exposes circuit state without secret values
    st = ai.provider_status()
    assert st["gemini"]["circuit"]["state"] == "open"
    assert "dummy-key" not in json.dumps(st)

    # After cooldown expires, breaker allows probe and closes on success
    clock[0] += 301.0
    assert breaker.allow("gemini") is True
    breaker.record_success("gemini")
    assert breaker.status("gemini")["state"] == "closed"


def test_resource_budget_10k_lines_under_render_cap(tmp_path):
    platform = VeriNexxaPlatform(tmp_path / "vn", "demo", tmp_path / "bundles", demo_mode="public")
    t0 = time.perf_counter()
    batch = platform.claims.batch(traffic(10_000, include_next=True), "10k hosted-budget batch", provenance="SYNTHETIC_DEMO")
    elapsed = time.perf_counter() - t0
    rss_mib = psutil.Process().memory_info().rss / (1024 * 1024)
    assert batch["lines"] == 10_000
    assert elapsed < 15.0, f"10k lines took {elapsed:.2f}s"
    assert rss_mib < 400.0, f"RSS {rss_mib:.1f} MiB exceeded 400 MiB Render free-tier headroom"


def test_cross_batch_queue_pagination_feedback_and_priority_weights(tmp_path):
    platform = VeriNexxaPlatform(tmp_path / "vn", "demo", tmp_path / "bundles", demo_mode="public")
    # Ingest two extra batches so queue has findings well beyond old 40-row latest-batch cap
    b1 = platform.claims.batch(traffic(600, include_next=True), "Batch Alpha", provenance="SYNTHETIC_DEMO")
    b2 = platform.claims.batch(traffic(600, include_next=True), "Batch Beta", provenance="SYNTHETIC_DEMO")
    assert b1["id"] != b2["id"]

    t0 = time.perf_counter()
    q_all = platform.audit.build_queue(
        platform.claims, platform.policy, platform.risk, page=0, page_size=50, max_batches=5, findings_per_batch=1000
    )
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert q_all["total"] > 100, f"Expected uncapped findings across batches, got {q_all['total']}"
    assert len(q_all["items"]) == 50
    assert q_all["total_pages"] >= 3
    assert elapsed_ms < 2000.0

    # Batch filter restricts cleanly to one batch
    q_b1 = platform.audit.build_queue(platform.claims, platform.policy, platform.risk, batch_id=b1["id"], page_size=500)
    assert all(i["batch_id"] == b1["id"] for i in q_b1["items"])

    # Separate status vs disposition + assignee + append-only history
    sample = q_all["items"][0]
    u1 = platform.audit.update(
        sample["item_id"], sample["module"], "Under Review", "Analyst A", "Checking docs",
        disposition="False Positive", assignee="Analyst B",
    )
    assert u1["disposition"] == "False Positive" and u1["assignee"] == "Analyst B"
    # No-op duplicate write does not add extra history row
    hist_len = len(platform.audit.history(item_id=sample["item_id"]))
    platform.audit.update(
        sample["item_id"], sample["module"], "Under Review", "Analyst A", "Checking docs",
        disposition="False Positive", assignee="Analyst B",
    )
    assert len(platform.audit.history(item_id=sample["item_id"])) == hist_len

    sample2 = q_all["items"][1]
    platform.audit.update(
        sample2["item_id"], sample2["module"], "Resolved", "Analyst A", "=HYPERLINK(\"evil\")",
        disposition="Confirmed Issue", assignee="Analyst A",
    )
    fb = platform.audit.feedback_summary()
    assert fb["decided_records"] == 2
    assert fb["overall_false_positive_rate"] == 0.5
    assert fb["overall_precision"] == 0.5

    # Disposition filter & formula-safe feedback CSV export
    q_fp = platform.audit.build_queue(platform.claims, platform.policy, platform.risk, disposition_filter="False Positive")
    assert q_fp["total"] == 1 and q_fp["items"][0]["item_id"] == sample["item_id"]
    csv_bytes = platform.audit.export_csv(
        platform.audit.build_queue(platform.claims, platform.policy, platform.risk, disposition_filter="Confirmed Issue")["items"],
        include_feedback=True,
    )
    assert b"'=HYPERLINK" in csv_bytes
    assert b"disposition" in csv_bytes.splitlines()[0]

    # Configurable priority weights validation & reordering
    with pytest.raises(ValueError, match="Unknown priority weight"):
        platform.audit.set_priority_weights({"bogus": 50})
    with pytest.raises(ValueError, match="between 0 and 100"):
        platform.audit.set_priority_weights({"claims_mue": 150})
    platform.audit.set_priority_weights({"claims_mue": 99, "risk_high": 20}, actor="Lead")
    assert platform.audit.priority_weights()["claims_mue"] == 99
    q_re = platform.audit.build_queue(platform.claims, platform.policy, platform.risk, sort="priority_desc", page_size=5)
    assert q_re["items"][0]["priority_score"] == 99


def test_sqlite_legacy_schema_migration(tmp_path):
    db_path = tmp_path / "legacy_audit.sqlite3"
    with closing(sqlite3.connect(db_path)) as db:
        db.executescript("""
            CREATE TABLE reviews(
                item_id TEXT PRIMARY KEY, module TEXT NOT NULL, status TEXT NOT NULL,
                reviewer TEXT NOT NULL, comment TEXT NOT NULL, updated_at TEXT NOT NULL
            );
            CREATE TABLE review_history(
                seq INTEGER PRIMARY KEY AUTOINCREMENT, item_id TEXT NOT NULL, module TEXT NOT NULL,
                status TEXT NOT NULL, reviewer TEXT NOT NULL, comment TEXT NOT NULL, updated_at TEXT NOT NULL
            );
            INSERT INTO reviews VALUES('OLD-1', 'risk', 'Open', 'QA', 'Legacy note', '2026-01-01T00:00:00+00:00');
        """)
        db.commit()
    store = AuditStore(db_path)
    st = store.states()["OLD-1"]
    assert st["comment"] == "Legacy note"
    assert st["disposition"] == "Unreviewed"
    assert st["assignee"] == ""


def test_new_audit_api_endpoints_and_auth_boundary(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAIMGUARD_ADMIN_TOKEN", "m1-admin-tok")
    platform = VeriNexxaPlatform(tmp_path / "vn", "demo", tmp_path / "bundles", demo_mode="public")
    srv = create_server(0, platform)
    t = Thread(target=srv.serve_forever, daemon=True)
    t.start()
    conn = HTTPConnection("127.0.0.1", srv.server_port, timeout=15)
    auth = {"X-Admin-Token": "m1-admin-tok", "Content-Type": "application/json"}
    try:
        # Anonymous cannot modify priority weights
        conn.request("POST", "/api/audit/priority-config", json.dumps({"weights": {"claims_mue": 90}}), {"Content-Type": "application/json"})
        assert conn.getresponse().status == 401
        conn.close()

        conn = HTTPConnection("127.0.0.1", srv.server_port, timeout=15)
        conn.request("POST", "/api/audit/priority-config", json.dumps({"weights": {"claims_mue": 91}}), auth)
        r = conn.getresponse()
        body = json.loads(r.read())
        assert r.status == 200 and body["claims_mue"] == 91

        conn.request("GET", "/api/audit/feedback", headers={"X-Admin-Token": "m1-admin-tok"})
        r = conn.getresponse()
        assert r.status == 200 and "by_disposition" in json.loads(r.read())

        conn.request("GET", "/api/audit/export?mode=feedback", headers={"X-Admin-Token": "m1-admin-tok"})
        r = conn.getresponse()
        assert r.status == 200 and b"disposition" in r.read()
    finally:
        conn.close()
        srv.shutdown()
        srv.server_close()
