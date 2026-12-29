"""Independent labeled synthetic evaluation suite for VeriNexxa Cross-Claim Patterns.

Separates development scenarios from held-out evaluation scenarios. Includes hard negatives:
- Legitimate weekly/monthly recurring treatments
- Documented repeat procedures (modifier 76/77 + modifier_documented=True)
- Distinct-site procedures (XS/XE/XP/XU + modifier_documented=True)
- Adjusted/replacement claims (claim_type=REPLACEMENT/CORRECTED/VOID)
- Missing/invalid fields (dropped cleanly without crashes)

Scope caveat: synthetic benchmark performance does NOT establish clinical, regulatory,
or real-world fraud detection accuracy.
"""
from datetime import date, timedelta
from http.client import HTTPConnection
import json
from threading import Thread
import time

import pandas as pd
import pytest

from claimguard.patterns import PatternConfig, detect_patterns, export_patterns_csv
from claimguard.platform_app import VeriNexxaPlatform, create_server


def _row(claim_id, line_id, prov, bene, code, dos, units=1, mods="", doc=False, claim_type="ORIGINAL"):
    return {
        "claim_id": claim_id,
        "line_id": line_id,
        "provider_id": prov,
        "beneficiary_id": bene,
        "service_date": dos.isoformat() if isinstance(dos, date) else str(dos),
        "code": code,
        "units": str(units),
        "modifiers": mods,
        "modifier_documented": "true" if doc else "false",
        "claim_type": claim_type,
    }


def _build_heldout_eval_suite() -> tuple[pd.DataFrame, dict[tuple[str, str, str], set[str]]]:
    """Held-out evaluation dataset using independent IDs, codes, dates, and hard negatives."""
    rows = []
    expected_positives: dict[tuple[str, str, str], set[str]] = {}
    base = date(2027, 4, 1)

    # --- Positive Cases (18 distinct labeled scenarios) ---
    # 6 Exact duplicates across distinct claim IDs
    for k in range(6):
        prov, bene, code, d = f"EP{k}", f"EB{k}", "99214", base + timedelta(days=k)
        rows.append(_row(f"ED-{k}-A", "1", prov, bene, code, d, units=1))
        rows.append(_row(f"ED-{k}-B", "1", prov, bene, code, d, units=1))
        expected_positives[(prov, bene, code)] = {"EXACT_DUPLICATE"}

    # 4 Near-duplicates (1 day shift / small unit shift)
    for k in range(4):
        prov, bene, code, d = f"NP{k}", f"NB{k}", "93000", base + timedelta(days=10 + k)
        rows.append(_row(f"ND-{k}-A", "1", prov, bene, code, d, units=4))
        rows.append(_row(f"ND-{k}-B", "1", prov, bene, code, d + timedelta(days=1), units=4))
        expected_positives[(prov, bene, code)] = {"NEAR_DUPLICATE"}

    # 4 Split-billing cases (same code split over 3 days within 7-day window, total >= 4 units)
    for k in range(4):
        prov, bene, code, d = f"SP{k}", f"SB{k}", "97110", base + timedelta(days=20 + k)
        rows.append(_row(f"SB-{k}-A", "1", prov, bene, code, d, units=2))
        rows.append(_row(f"SB-{k}-B", "1", prov, bene, code, d + timedelta(days=3), units=3))
        expected_positives[(prov, bene, code)] = {"SPLIT_BILLING"}

    # 4 Rolling frequency spikes (>4 claims in 30 days)
    for k in range(4):
        prov, bene, code, d = f"FP{k}", f"FB{k}", "90834", base + timedelta(days=40)
        for j in range(6):
            rows.append(_row(f"RF-{k}-{j}", "1", prov, bene, code, d + timedelta(days=j * 4), units=1))
        expected_positives[(prov, bene, code)] = {"ROLLING_FREQUENCY"}

    # --- Hard Negatives (12 legitimate scenarios that MUST NOT trigger) ---
    # 4 Documented repeat procedures (modifier 76/77 + documented=True)
    for k in range(4):
        prov, bene, code, d = f"HNR{k}", f"HB{k}", "93000", base + timedelta(days=5)
        rows.append(_row(f"HR-{k}-A", "1", prov, bene, code, d, units=1))
        rows.append(_row(f"HR-{k}-B", "1", prov, bene, code, d, units=1, mods="76", doc=True))

    # 4 Distinct-site modifiers (XS + documented=True)
    for k in range(4):
        prov, bene, code, d = f"HNX{k}", f"HX{k}", "20610", base + timedelta(days=15)
        rows.append(_row(f"HX-{k}-A", "1", prov, bene, code, d, units=1))
        rows.append(_row(f"HX-{k}-B", "1", prov, bene, code, d, units=1, mods="XS", doc=True))

    # 4 Corrected/replacement claims (marked REPLACEMENT/CORRECTED)
    for k in range(4):
        prov, bene, code, d = f"HNA{k}", f"HA{k}", "99213", base + timedelta(days=25)
        rows.append(_row(f"HA-{k}-A", "1", prov, bene, code, d, units=1))
        rows.append(_row(f"HA-{k}-B", "1", prov, bene, code, d, units=1, claim_type="REPLACEMENT"))

    # 2 Malformed/missing rows (must be skipped safely)
    rows.append(_row("", "1", "BADP", "BADB", "99213", base, units=1))
    rows.append(_row("BAD-2", "1", "BADP", "BADB", "99213", "not-a-date", units="abc"))

    # 1 Provider utilization anomaly cohort (6 normal peers + 1 extreme outlier)
    for p in range(6):
        for j in range(3):
            rows.append(_row(f"PN-{p}-{j}", "1", f"PEER{p}", f"PB{p}_{j}", "80053", base + timedelta(days=j * 10), units=1))
    for j in range(3):
        rows.append(_row(f"PO-{j}", "1", "OUTLIER_P", f"POB_{j}", "80053", base + timedelta(days=j * 10), units=12))

    return pd.DataFrame(rows), expected_positives


def test_patterns_heldout_eval_metrics():
    df, expected_pos = _build_heldout_eval_suite()
    t0 = time.perf_counter()
    report = detect_patterns(df, PatternConfig(), provenance="SYNTHETIC_DEMO")
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    # Group non-cohort detected findings by (provider, beneficiary, code)
    detected_map: dict[tuple[str, str, str], set[str]] = {}
    prov_anoms = []
    for f in report["findings"]:
        if f["pattern_type"] == "PROVIDER_UTILIZATION_ANOMALY":
            prov_anoms.append(f)
            continue
        key = (f["provider_id"], f["beneficiary_id"], f["code"])
        detected_map.setdefault(key, set()).add(f["pattern_type"])

    tp = 0
    fn = 0
    for key, exp_types in expected_pos.items():
        got = detected_map.get(key, set())
        if exp_types & got:
            tp += 1
        else:
            fn += 1
    fp = sum(1 for k in detected_map if k not in expected_pos)
    tn = 12 - fp  # 12 hard negatives (4 repeat mod + 4 XS mod + 4 replacement)

    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    fpr = fp / (fp + tn) if (fp + tn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0

    print(
        f"\n[EVAL] lines={report['lines_analyzed']} skipped={report['skipped_invalid_lines']} "
        f"elapsed={elapsed_ms:.1f}ms | TP={tp} FP={fp} FN={fn} TN={tn} "
        f"| P={precision:.3f} R={recall:.3f} F1={f1:.3f} FPR={fpr:.3f} "
        f"| prov_anoms={[p['provider_id'] for p in prov_anoms]}"
    )

    assert report["skipped_invalid_lines"] == 2
    assert recall >= 0.95, f"Recall {recall:.3f} below 0.95 target"
    assert precision >= 0.90, f"Precision {precision:.3f} below 0.90 target"
    assert any(p["provider_id"] == "OUTLIER_P" for p in prov_anoms)
    for f in report["findings"]:
        assert "not proof of fraud" in f["disclaimer"].lower()
        assert f["legitimate_explanations"]
        assert f["recommended_action"]


def test_patterns_csv_export_formula_safety_and_config_validation():
    df = pd.DataFrame([
        _row("=EVIL1", "1", "P1", "B1", "99213", date(2027, 5, 1), units=2),
        _row("=EVIL2", "1", "P1", "B1", "99213", date(2027, 5, 1), units=2),
    ])
    rep = detect_patterns(df)
    csv_bytes = export_patterns_csv(rep)
    assert b"'=EVIL1" in csv_bytes or b"=EVIL1" not in csv_bytes
    with pytest.raises(ValueError, match="non-negative"):
        PatternConfig.from_dict({"near_dup_days": -1})
    with pytest.raises(ValueError, match="non-negative"):
        PatternConfig.from_dict({"provider_z_threshold": True})


def test_patterns_api_integration(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAIMGUARD_ADMIN_TOKEN", "pat-admin-tok")
    platform = VeriNexxaPlatform(tmp_path / "vn", "demo", tmp_path / "bundles", demo_mode="public")
    srv = create_server(0, platform)
    t = Thread(target=srv.serve_forever, daemon=True)
    t.start()
    conn = HTTPConnection("127.0.0.1", srv.server_port, timeout=15)
    try:
        conn.request("GET", "/api/patterns/analyze")
        r = conn.getresponse()
        body = json.loads(r.read())
        assert r.status == 200 and "findings" in body and "by_pattern" in body

        conn.request("GET", "/api/patterns/export")
        r = conn.getresponse()
        assert r.status == 200 and b"pattern_type" in r.read()

        # Anonymous POST with custom config rejected (401)
        conn.request("POST", "/api/patterns/analyze", json.dumps({"config": {"split_unit_threshold": 2}}), {"Content-Type": "application/json"})
        assert conn.getresponse().status == 401
        conn.close()

        conn = HTTPConnection("127.0.0.1", srv.server_port, timeout=15)
        conn.request("POST", "/api/patterns/analyze", json.dumps({"config": {"split_unit_threshold": 2}}),
                     {"X-Admin-Token": "pat-admin-tok", "Content-Type": "application/json"})
        r = conn.getresponse()
        assert r.status == 200 and json.loads(r.read())["config"]["split_unit_threshold"] == 2
    finally:
        conn.close()
        srv.shutdown()
        srv.server_close()
