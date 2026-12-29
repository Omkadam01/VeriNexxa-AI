"""VeriNexxa Cross-Claim Intelligence & Deterministic Pattern Detection Engine.

Detects explainable payment-integrity review indicators across distinct claims:
  - EXACT_DUPLICATE: identical service billed on distinct claim IDs
  - NEAR_DUPLICATE: same provider/beneficiary/code within short day window & close units
  - SPLIT_BILLING: same code split across multiple claims inside a short window exceeding threshold
  - ROLLING_FREQUENCY: excessive claim/unit frequency over a rolling multi-day window
  - PROVIDER_UTILIZATION_ANOMALY: provider units/claim outliers vs. peer providers (MAD / IQR)

All detections are deterministic, explainable REVIEW INDICATORS — never proof of fraud
and never grounds for automatic claim denial. Legitimate repeat-service indicators
(modifiers 76, 77, 59, XE, XP, XS, XU or modifier_documented=True) suppress false positives.
"""
from collections import defaultdict
from dataclasses import asdict, dataclass
import csv
import io
import math
from typing import Any

import numpy as np
import pandas as pd

from .engine import normalize

REPEAT_OR_DISTINCT_MODS = frozenset({"59", "XE", "XP", "XS", "XU", "76", "77", "78", "79", "91"})
VALID_PATTERN_TYPES = (
    "EXACT_DUPLICATE",
    "NEAR_DUPLICATE",
    "SPLIT_BILLING",
    "ROLLING_FREQUENCY",
    "PROVIDER_UTILIZATION_ANOMALY",
)


@dataclass(frozen=True)
class PatternConfig:
    near_dup_days: int = 1
    near_dup_unit_ratio: float = 0.25
    split_window_days: int = 7
    split_min_claims: int = 2
    split_unit_threshold: int = 4
    freq_window_days: int = 30
    freq_max_claims: int = 4
    freq_max_units: int = 10
    provider_min_peers: int = 5
    provider_z_threshold: float = 3.5
    max_findings: int = 5000

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "PatternConfig":
        if not data:
            return cls()
        defaults = asdict(cls())
        kwargs = {}
        for k, dv in defaults.items():
            if k not in data or data[k] is None:
                kwargs[k] = dv
                continue
            val = data[k]
            if isinstance(dv, int):
                if isinstance(val, bool) or not isinstance(val, int) or val < 0:
                    raise ValueError(f"Pattern config '{k}' must be a non-negative integer.")
                kwargs[k] = val
            else:
                if isinstance(val, bool) or not isinstance(val, (int, float)) or val < 0 or math.isnan(val):
                    raise ValueError(f"Pattern config '{k}' must be a non-negative number.")
                kwargs[k] = float(val)
        kwargs["near_dup_days"] = min(30, max(0, kwargs["near_dup_days"]))
        kwargs["split_window_days"] = min(90, max(1, kwargs["split_window_days"]))
        kwargs["split_min_claims"] = max(2, kwargs["split_min_claims"])
        kwargs["freq_window_days"] = min(365, max(1, kwargs["freq_window_days"]))
        kwargs["provider_min_peers"] = max(3, kwargs["provider_min_peers"])
        kwargs["max_findings"] = min(25_000, max(10, kwargs["max_findings"]))
        return cls(**kwargs)


def _has_distinct_or_repeat_mod(mod_str: str) -> bool:
    if not mod_str:
        return False
    parts = {p.strip().upper() for p in str(mod_str).split("|") if p.strip()}
    return bool(parts & REPEAT_OR_DISTINCT_MODS)


def _safe_csv_cell(val: Any) -> str:
    s = "" if val is None else str(val)
    if s.startswith(("\t", "\r", "\n")) or s.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + s
    return s


def _make_finding(
    finding_id: str,
    pattern_type: str,
    severity: str,
    priority_score: int,
    provider_id: str,
    beneficiary_id: str,
    code: str,
    related_claim_ids: list[str],
    service_dates: list[str],
    triggered_thresholds: dict[str, Any],
    supporting_evidence: str,
    risk_rationale: str,
    legitimate_explanations: list[str],
    recommended_action: str,
    provenance: str = "SYNTHETIC_DEMO",
) -> dict[str, Any]:
    return {
        "finding_id": finding_id,
        "pattern_type": pattern_type,
        "severity": severity,
        "priority_score": priority_score,
        "provider_id": provider_id,
        "beneficiary_id": beneficiary_id,
        "code": code,
        "related_claim_ids": related_claim_ids[:20],
        "service_dates": service_dates[:20],
        "triggered_thresholds": triggered_thresholds,
        "supporting_evidence": supporting_evidence,
        "risk_rationale": risk_rationale,
        "legitimate_explanations": legitimate_explanations,
        "recommended_action": recommended_action,
        "provenance": provenance,
        "disclaimer": "Automated review indicator only — not proof of fraud or grounds for automatic denial.",
    }


def detect_patterns(
    raw_df: pd.DataFrame,
    config: PatternConfig | None = None,
    provenance: str = "SYNTHETIC_DEMO",
) -> dict[str, Any]:
    """Run deterministic cross-claim pattern detection on raw or normalized claim lines."""
    cfg = config or PatternConfig()
    if raw_df is None or len(raw_df) == 0:
        return {
            "lines_analyzed": 0,
            "total_findings": 0,
            "by_pattern": {},
            "by_severity": {},
            "config": asdict(cfg),
            "findings": [],
            "provenance": provenance,
            "disclaimer": "Automated review indicators only — never proof of fraud or automatic denials.",
        }

    # Normalize cleanly if raw; reuse required columns directly if already normalized
    needed_norm = {"claim_id", "line_id", "provider_id", "beneficiary_id", "code", "service_date", "units", "modifiers", "modifier_documented"}
    if needed_norm.issubset(raw_df.columns) and pd.api.types.is_datetime64_any_dtype(raw_df["service_date"]):
        df = raw_df.copy()
    else:
        df = normalize(raw_df)

    # Filter out structurally unusable rows (missing keys, invalid date/units)
    valid_mask = (
        df["provider_id"].astype(str).str.len().gt(0)
        & df["beneficiary_id"].astype(str).str.len().gt(0)
        & df["code"].astype(str).str.len().gt(0)
        & df["claim_id"].astype(str).str.len().gt(0)
        & df["service_date"].notna()
        & df["units"].notna()
    )
    if "issue" in df.columns:
        valid_mask &= df["issue"].astype(str).eq("")
    work = df.loc[valid_mask].copy()
    invalid_rows = int(len(df) - len(work))
    if work.empty:
        return {
            "lines_analyzed": int(len(df)),
            "valid_lines": 0,
            "skipped_invalid_lines": invalid_rows,
            "total_findings": 0,
            "by_pattern": {},
            "by_severity": {},
            "config": asdict(cfg),
            "findings": [],
            "provenance": provenance,
            "disclaimer": "Automated review indicators only — never proof of fraud or automatic denials.",
        }

    work["units_int"] = work["units"].astype(np.int64)
    work["mod_str"] = work["modifiers"].fillna("").astype(str).str.strip().str.upper()
    work["doc_flag"] = work["modifier_documented"].fillna(False).astype(bool)
    work["has_repeat_mod"] = [
        _has_distinct_or_repeat_mod(m) for m in work["mod_str"].tolist()
    ]
    # Replacement/void claim marker (optional column in real or synthetic inputs)
    if "claim_type" in raw_df.columns:
        ct = raw_df.loc[work.index, "claim_type"].fillna("").astype(str).str.strip().str.upper()
        work["is_adjustment"] = ct.isin({"REPLACEMENT", "ADJUSTMENT", "VOID", "CORRECTED"})
    else:
        work["is_adjustment"] = False

    work["date_str"] = work["service_date"].dt.strftime("%Y-%m-%d")
    work["date_ord"] = work["service_date"].dt.floor("D").astype("int64") // 86_400_000_000_000
    work = work.sort_values(["provider_id", "beneficiary_id", "code", "date_ord", "claim_id", "line_id"])

    findings: list[dict[str, Any]] = []
    # Track exact/near duplicate claim-pairs so split-billing doesn't double-count exact dupes
    dup_groups: set[tuple[str, str, str, str]] = set()
    seen_exact_pairs: set[tuple[str, ...]] = set()

    # Fast grouping by (provider_id, beneficiary_id, code) using plain Python dicts over sorted arrays
    provs = work["provider_id"].tolist()
    benes = work["beneficiary_id"].tolist()
    codes = work["code"].tolist()
    cids = work["claim_id"].tolist()
    dords = work["date_ord"].tolist()
    dstrs = work["date_str"].tolist()
    units = work["units_int"].tolist()
    mods = work["mod_str"].tolist()
    docs = work["doc_flag"].tolist()
    rmods = work["has_repeat_mod"].tolist()
    adjs = work["is_adjustment"].tolist()

    groups: dict[tuple[str, str, str], list[int]] = defaultdict(list)
    for idx in range(len(work)):
        if adjs[idx]:
            continue
        groups[(provs[idx], benes[idx], codes[idx])].append(idx)

    for (prov, bene, code), idxs in groups.items():
        if len(findings) >= cfg.max_findings:
            break
        if len(idxs) < 2:
            continue

        # Exclude lines clearly carrying documented repeat/distinct-service exceptions
        unexcused = [i for i in idxs if not (rmods[i] and docs[i])]
        if len(unexcused) < 2:
            continue

        # 1. Exact duplicate detection across DISTINCT claim_ids
        exact_buckets: dict[tuple[int, int, str], list[int]] = defaultdict(list)
        for i in unexcused:
            exact_buckets[(dords[i], units[i], mods[i])].append(i)

        exact_flagged_claims: set[str] = set()
        for (dord, uval, mval), b_idxs in exact_buckets.items():
            distinct_claims = sorted({cids[i] for i in b_idxs})
            if len(distinct_claims) >= 2:
                pair_key = (prov, bene, code, str(dord), *distinct_claims)
                if pair_key not in seen_exact_pairs:
                    seen_exact_pairs.add(pair_key)
                    exact_flagged_claims.update(distinct_claims)
                    dup_groups.add((prov, bene, code, str(dord)))
                    findings.append(_make_finding(
                        finding_id=f"PAT-EXDUP-{prov}-{bene}-{code}-{dstrs[b_idxs[0]]}"[:96],
                        pattern_type="EXACT_DUPLICATE",
                        severity="High",
                        priority_score=88,
                        provider_id=prov,
                        beneficiary_id=bene,
                        code=code,
                        related_claim_ids=distinct_claims,
                        service_dates=[dstrs[b_idxs[0]]],
                        triggered_thresholds={"distinct_claims": len(distinct_claims), "min_required": 2, "exact_unit_match": True},
                        supporting_evidence=(
                            f"{len(distinct_claims)} distinct claims billed identical code {code}, "
                            f"{uval} unit(s), modifier '{mval or 'none'}' on {dstrs[b_idxs[0]]}."
                        ),
                        risk_rationale="Identical line items submitted under separate claim IDs carry high accidental-duplicate payment risk.",
                        legitimate_explanations=[
                            "Separate documented encounter/session on the same date missing repeat modifier (76/77/XS).",
                            "Unmarked replacement or rebilling submission pending void of prior claim.",
                        ],
                        recommended_action="Verify encounter notes and check whether the duplicate claim is a rebilling or legitimate repeat service.",
                        provenance=provenance,
                    ))

        # 2. Near-duplicate detection (distinct claim_ids, date within near_dup_days, units close)
        near_flagged_claims: set[str] = set()
        n_u = len(unexcused)
        for a in range(n_u):
            ia = unexcused[a]
            for b in range(a + 1, n_u):
                ib = unexcused[b]
                if dords[ib] - dords[ia] > cfg.near_dup_days:
                    break
                if cids[ia] == cids[ib]:
                    continue
                if cids[ia] in exact_flagged_claims and cids[ib] in exact_flagged_claims:
                    continue
                # Skip identical day+units+mods (already handled above)
                if dords[ia] == dords[ib] and units[ia] == units[ib] and mods[ia] == mods[ib]:
                    continue
                max_u = max(1, units[ia], units[ib])
                ratio = abs(units[ia] - units[ib]) / max_u
                if ratio <= cfg.near_dup_unit_ratio:
                    claims_pair = sorted({cids[ia], cids[ib]})
                    dates_pair = sorted({dstrs[ia], dstrs[ib]})
                    near_flagged_claims.update(claims_pair)
                    findings.append(_make_finding(
                        finding_id=f"PAT-NRDUP-{prov}-{bene}-{code}-{claims_pair[0]}-{claims_pair[1]}"[:96],
                        pattern_type="NEAR_DUPLICATE",
                        severity="High",
                        priority_score=78,
                        provider_id=prov,
                        beneficiary_id=bene,
                        code=code,
                        related_claim_ids=claims_pair,
                        service_dates=dates_pair,
                        triggered_thresholds={
                            "day_gap": int(dords[ib] - dords[ia]),
                            "max_day_gap": cfg.near_dup_days,
                            "unit_diff_ratio": round(ratio, 3),
                            "max_unit_ratio": cfg.near_dup_unit_ratio,
                        },
                        supporting_evidence=(
                            f"Claims {claims_pair[0]} ({dstrs[ia]}, {units[ia]}u) and "
                            f"{claims_pair[1]} ({dstrs[ib]}, {units[ib]}u) share provider, beneficiary, and code {code}."
                        ),
                        risk_rationale="Small date or unit shifts across distinct claims can bypass exact-key duplicate checks.",
                        legitimate_explanations=[
                            "Follow-up or consecutive-day clinically necessary treatment.",
                            "Corrected unit count submitted without an explicit replacement claim indicator.",
                        ],
                        recommended_action="Compare clinical notes and verify whether the second claim replaces or supplements the first.",
                        provenance=provenance,
                    ))
                    if len(findings) >= cfg.max_findings:
                        break
            if len(findings) >= cfg.max_findings:
                break

        # 3. Potential Split Billing (distinct claims in split_window_days exceeding unit threshold)
        left = 0
        split_emitted = False
        for right in range(n_u):
            while dords[unexcused[right]] - dords[unexcused[left]] > cfg.split_window_days:
                left += 1
            win = unexcused[left:right + 1]
            distinct_c = sorted({cids[i] for i in win})
            if len(distinct_c) < cfg.split_min_claims:
                continue
            # Ignore pure exact-duplicate or near-duplicate pairs already reported
            if set(distinct_c).issubset(exact_flagged_claims | near_flagged_claims):
                continue
            total_u = sum(units[i] for i in win)
            distinct_dates = sorted({dstrs[i] for i in win})
            if total_u >= cfg.split_unit_threshold and len(distinct_dates) >= 2 and not split_emitted:
                split_emitted = True
                findings.append(_make_finding(
                    finding_id=f"PAT-SPLIT-{prov}-{bene}-{code}-{distinct_dates[0]}"[:96],
                    pattern_type="SPLIT_BILLING",
                    severity="Medium",
                    priority_score=72,
                    provider_id=prov,
                    beneficiary_id=bene,
                    code=code,
                    related_claim_ids=distinct_c,
                    service_dates=distinct_dates,
                    triggered_thresholds={
                        "window_days": cfg.split_window_days,
                        "distinct_claims": len(distinct_c),
                        "min_claims": cfg.split_min_claims,
                        "total_units": total_u,
                        "unit_threshold": cfg.split_unit_threshold,
                    },
                    supporting_evidence=(
                        f"{total_u} total units of {code} split across {len(distinct_c)} distinct claims "
                        f"over {len(distinct_dates)} dates ({distinct_dates[0]} to {distinct_dates[-1]})."
                    ),
                    risk_rationale="Splitting one episode or unit series across adjacent dates/claims can evade single-day unit edits.",
                    legitimate_explanations=[
                        "Staged clinical protocol or scheduled multi-visit treatment plan.",
                        "Ongoing physical therapy, infusion, or recurring diagnostic monitoring.",
                    ],
                    recommended_action="Review episode-of-care timeline to confirm separate visits were clinically distinct and scheduled.",
                    provenance=provenance,
                ))

        # 4. Rolling Frequency Spike (freq_window_days)
        left = 0
        freq_emitted = False
        for right in range(n_u):
            while dords[unexcused[right]] - dords[unexcused[left]] > cfg.freq_window_days:
                left += 1
            win = unexcused[left:right + 1]
            distinct_c = sorted({cids[i] for i in win})
            total_u = sum(units[i] for i in win)
            if (len(distinct_c) > cfg.freq_max_claims or total_u > cfg.freq_max_units) and not freq_emitted:
                freq_emitted = True
                distinct_dates = sorted({dstrs[i] for i in win})
                findings.append(_make_finding(
                    finding_id=f"PAT-FREQ-{prov}-{bene}-{code}-{distinct_dates[0]}"[:96],
                    pattern_type="ROLLING_FREQUENCY",
                    severity="Medium",
                    priority_score=68,
                    provider_id=prov,
                    beneficiary_id=bene,
                    code=code,
                    related_claim_ids=distinct_c,
                    service_dates=distinct_dates,
                    triggered_thresholds={
                        "window_days": cfg.freq_window_days,
                        "claims_in_window": len(distinct_c),
                        "max_claims": cfg.freq_max_claims,
                        "units_in_window": total_u,
                        "max_units": cfg.freq_max_units,
                    },
                    supporting_evidence=(
                        f"{len(distinct_c)} claims and {total_u} units for code {code} within "
                        f"{cfg.freq_window_days} days ({distinct_dates[0]} to {distinct_dates[-1]})."
                    ),
                    risk_rationale="Elevated rolling claim or unit frequency warrants checking medical-necessity and frequency caps.",
                    legitimate_explanations=[
                        "Chronic-care management or high-acuity recurring treatment schedule.",
                        "Bundled serial sessions authorized under payer prior approval.",
                    ],
                    recommended_action="Check applicable payer frequency limits and prior-authorization records.",
                    provenance=provenance,
                ))

    # 5. Provider-level utilization anomalies (MAD / Robust Z-score per procedure code)
    prov_code = (
        work.groupby(["code", "provider_id"], as_index=False)
        .agg(total_units=("units_int", "sum"), claim_count=("claim_id", "nunique"), bene_count=("beneficiary_id", "nunique"))
    )
    prov_code["units_per_claim"] = prov_code["total_units"] / prov_code["claim_count"].clip(lower=1)
    for code, grp in prov_code.groupby("code"):
        if len(grp) < cfg.provider_min_peers:
            continue
        vals = grp["units_per_claim"].to_numpy(dtype=float)
        med = float(np.median(vals))
        mad = float(np.median(np.abs(vals - med)))
        if mad > 1e-9:
            rz = 0.6745 * (vals - med) / mad
            flagged = [(idx, float(z)) for idx, z in enumerate(rz) if z > cfg.provider_z_threshold]
            metric_name = "robust_z"
        else:
            # Zero-MAD fallback (majority of peers identical): flag extreme ratio outliers
            flagged = [
                (idx, float(v / max(med, 1e-9)))
                for idx, v in enumerate(vals)
                if med > 0 and v >= max(med * 3.0, med + 2.0)
            ]
            metric_name = "ratio_to_median"
        for row_idx, score_val in flagged:
            r = grp.iloc[row_idx]
            findings.append(_make_finding(
                finding_id=f"PAT-PROV-{r['provider_id']}-{code}"[:96],
                pattern_type="PROVIDER_UTILIZATION_ANOMALY",
                severity="Medium",
                priority_score=74,
                provider_id=str(r["provider_id"]),
                beneficiary_id="COHORT",
                code=str(code),
                related_claim_ids=[],
                service_dates=[],
                triggered_thresholds={
                    metric_name: round(score_val, 2),
                    "z_threshold": cfg.provider_z_threshold,
                    "peer_count": len(grp),
                    "peer_median_units_per_claim": round(med, 2),
                },
                supporting_evidence=(
                    f"Provider {r['provider_id']} averages {r['units_per_claim']:.2f} units/claim for {code} "
                    f"vs. peer median {med:.2f} ({metric_name}={score_val:.2f}, n={len(grp)} peers)."
                ),
                risk_rationale="Substantial positive deviation from peer utilization norms may signal systematic over-unit coding.",
                legitimate_explanations=[
                    "Higher patient acuity, specialty referral mix, or tertiary care center case complexity.",
                    "Contracted billing conventions differing from peer offices.",
                ],
                recommended_action="Sample top-unit claims from this provider and compare documentation against peer guidelines.",
                provenance=provenance,
            ))

    findings.sort(key=lambda x: (-x["priority_score"], x["pattern_type"], x["finding_id"]))
    by_pattern: dict[str, int] = {}
    by_severity: dict[str, int] = {}
    for f in findings:
        by_pattern[f["pattern_type"]] = by_pattern.get(f["pattern_type"], 0) + 1
        by_severity[f["severity"]] = by_severity.get(f["severity"], 0) + 1

    return {
        "lines_analyzed": int(len(df)),
        "valid_lines": int(len(work)),
        "skipped_invalid_lines": invalid_rows,
        "total_findings": len(findings),
        "by_pattern": by_pattern,
        "by_severity": by_severity,
        "config": asdict(cfg),
        "findings": findings,
        "provenance": provenance,
        "disclaimer": "Automated review indicators only — never proof of fraud or grounds for automatic denial.",
    }


def export_patterns_csv(report: dict[str, Any]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    cols = [
        "finding_id", "pattern_type", "severity", "priority_score",
        "provider_id", "beneficiary_id", "code", "related_claim_ids",
        "service_dates", "supporting_evidence", "risk_rationale",
        "legitimate_explanations", "recommended_action", "provenance",
    ]
    w.writerow(cols)
    for f in report.get("findings", []):
        row = []
        for c in cols:
            v = f.get(c)
            if isinstance(v, list):
                v = "; ".join(str(x) for x in v)
            row.append(_safe_csv_cell(v))
        w.writerow(row)
    return buf.getvalue().encode("utf-8")
