"""Large-scale (1,200-scenario) independent synthetic evaluation for Cross-Claim Patterns.

Reports per-pattern TP/FP/FN/TN confusion metrics, Precision, Recall, F1, FPR, and
95% Wilson score confidence intervals.

Scope caveat: synthetic evaluation validates deterministic behavior against authored
test scenarios only — NOT clinical, regulatory, or real-world fraud detection accuracy.
"""
from datetime import date, timedelta
import math
import time

import pandas as pd

from claimguard.patterns import PatternConfig, detect_patterns


def _wilson_ci(successes: int, total: int, z: float = 1.96) -> tuple[float, float]:
    if total == 0:
        return (0.0, 0.0)
    p = successes / total
    denom = 1.0 + z * z / total
    center = (p + z * z / (2.0 * total)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + z * z / (4.0 * total)) / total)) / denom
    return (max(0.0, round(center - half, 4)), min(1.0, round(center + half, 4)))


def _r(cid, lid, prov, bene, code, dos, units=1, mods="", doc=False, ctype="ORIGINAL"):
    return {
        "claim_id": cid, "line_id": lid, "provider_id": prov, "beneficiary_id": bene,
        "service_date": dos.isoformat(), "code": code, "units": str(units),
        "modifiers": mods, "modifier_documented": "true" if doc else "false",
        "claim_type": ctype,
    }


def _build_1200_scenarios():
    rows = []
    expected: dict[tuple[str, str, str], str] = {}
    negatives: set[tuple[str, str, str]] = set()
    base = date(2027, 1, 5)

    # 150 Exact duplicates
    for i in range(150):
        k = (f"PX{i}", f"BX{i}", "99214")
        d = base + timedelta(days=i % 60)
        rows.append(_r(f"EX-{i}-A", "1", *k, d, units=1 + (i % 2)))
        rows.append(_r(f"EX-{i}-B", "1", *k, d, units=1 + (i % 2)))
        expected[k] = "EXACT_DUPLICATE"

    # 150 Near duplicates (1-day shift, same units >= 2)
    for i in range(150):
        k = (f"PN{i}", f"BN{i}", "93000")
        d = base + timedelta(days=i % 60)
        rows.append(_r(f"NR-{i}-A", "1", *k, d, units=3))
        rows.append(_r(f"NR-{i}-B", "1", *k, d + timedelta(days=1), units=3))
        expected[k] = "NEAR_DUPLICATE"

    # 150 Split billing (3-day gap inside 7-day window, total 5 units)
    for i in range(150):
        k = (f"PS{i}", f"BS{i}", "97110")
        d = base + timedelta(days=i % 60)
        rows.append(_r(f"SP-{i}-A", "1", *k, d, units=2))
        rows.append(_r(f"SP-{i}-B", "1", *k, d + timedelta(days=3), units=3))
        expected[k] = "SPLIT_BILLING"

    # 150 Rolling frequency spikes (6 claims spaced 4 days apart in 30 days)
    for i in range(150):
        k = (f"PF{i}", f"BF{i}", "90834")
        d = base + timedelta(days=i % 30)
        for j in range(6):
            rows.append(_r(f"FR-{i}-{j}", "1", *k, d + timedelta(days=j * 4), units=1))
        expected[k] = "ROLLING_FREQUENCY"

    # 600 Hard Negatives
    # 150 documented repeats (mod 76/77 + documented)
    for i in range(150):
        k = (f"HR{i}", f"HBR{i}", "93000")
        d = base + timedelta(days=i % 60)
        rows.append(_r(f"HR-{i}-A", "1", *k, d, units=1))
        rows.append(_r(f"HR-{i}-B", "1", *k, d, units=1, mods="76" if i % 2 == 0 else "77", doc=True))
        negatives.add(k)

    # 150 documented distinct-site (XS/XE/XP/XU)
    for i in range(150):
        k = (f"HX{i}", f"HBX{i}", "20610")
        d = base + timedelta(days=i % 60)
        mod = ("XS", "XE", "XP", "XU")[i % 4]
        rows.append(_r(f"HX-{i}-A", "1", *k, d, units=1))
        rows.append(_r(f"HX-{i}-B", "1", *k, d, units=1, mods=mod, doc=True))
        negatives.add(k)

    # 150 replacement/corrected claims
    for i in range(150):
        k = (f"HA{i}", f"HBA{i}", "99213")
        d = base + timedelta(days=i % 60)
        rows.append(_r(f"HA-{i}-A", "1", *k, d, units=1))
        rows.append(_r(f"HA-{i}-B", "1", *k, d, units=1, ctype="REPLACEMENT" if i % 2 == 0 else "CORRECTED"))
        negatives.add(k)

    # 150 legitimate spaced monthly recurring visits (30+ days apart, 1 unit each)
    for i in range(150):
        k = (f"HM{i}", f"HBM{i}", "99213")
        d = base + timedelta(days=i % 20)
        rows.append(_r(f"HM-{i}-A", "1", *k, d, units=1))
        rows.append(_r(f"HM-{i}-B", "1", *k, d + timedelta(days=35), units=1))
        negatives.add(k)

    return pd.DataFrame(rows), expected, negatives


def test_1200_scenario_pattern_benchmark():
    df, expected, negatives = _build_1200_scenarios()
    t0 = time.perf_counter()
    rep = detect_patterns(df, PatternConfig(max_findings=5000), provenance="SYNTHETIC_DEMO")
    elapsed = time.perf_counter() - t0

    got_by_key: dict[tuple[str, str, str], set[str]] = {}
    for f in rep["findings"]:
        if f["pattern_type"] == "PROVIDER_UTILIZATION_ANOMALY":
            continue
        k = (f["provider_id"], f["beneficiary_id"], f["code"])
        got_by_key.setdefault(k, set()).add(f["pattern_type"])

    # Per-pattern confusion metrics
    print(f"\n[1200-SCENARIO EVAL] lines={len(df)} elapsed={elapsed:.3f}s ({len(df)/elapsed:.0f} lines/s)")
    for pt in ("EXACT_DUPLICATE", "NEAR_DUPLICATE", "SPLIT_BILLING", "ROLLING_FREQUENCY"):
        exp_set = {k for k, v in expected.items() if v == pt}
        tp = sum(1 for k in exp_set if pt in got_by_key.get(k, set()))
        fn = len(exp_set) - tp
        fp = sum(1 for k in negatives if pt in got_by_key.get(k, set()))
        tn = len(negatives) - fp
        p_ci = _wilson_ci(tp, tp + fp)
        r_ci = _wilson_ci(tp, tp + fn)
        print(f"  {pt:18s}: TP={tp:3d} FN={fn:2d} FP={fp:2d} TN={tn:3d} | P_CI95={p_ci} R_CI95={r_ci}")
        assert tp / len(exp_set) >= 0.95, f"{pt} recall < 0.95"
        assert fp == 0, f"{pt} false positives on hard negatives: {fp}"

    # Overall summary
    tp_all = sum(1 for k, pt in expected.items() if pt in got_by_key.get(k, set()))
    fp_all = sum(1 for k in negatives if got_by_key.get(k))
    prec = tp_all / (tp_all + fp_all)
    rec = tp_all / len(expected)
    fpr = fp_all / len(negatives)
    print(f"  OVERALL (600 pos / 600 hard neg): P={prec:.4f} R={rec:.4f} FPR={fpr:.4f}")
    assert prec >= 0.90 and rec >= 0.95 and fpr == 0.0
