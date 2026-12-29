"""VeriNexxa Risk — Healthcare Payment Anomaly Intelligence MVP.

Provides chunked CSV/JSON hospital MRF ingestion, MS-DRG normalization, peer-group
benchmarking, interpretable anomaly detection (IQR, Robust Z-score/MAD, optional
Isolation Forest), and a synthetic anomaly-injection dataset with measured P/R/F1.

All scores are statistical review leads — never proven probabilities of fraud.
"""
import csv
from datetime import UTC, datetime
import hashlib
import io
import json
from pathlib import Path
import re
from threading import Lock

import numpy as np
import pandas as pd

from .registry import write_json

MAX_MRF_BYTES = 15 * 1024 * 1024
DRG_RE = re.compile(r"^\d{3}$")

# Reference synthetic Medicare IPPS baseline rates (clearly labeled SYNTHETIC_DEMO)
SYNTHETIC_MEDICARE_DRG = {
    "470": ("Major Hip and Knee Joint Replacement w/o MCC", 13200.0, 2.3),
    "871": ("Septicemia or Severe Sepsis w/o MV >96h w MCC", 12850.0, 4.9),
    "291": ("Heart Failure and Shock w MCC", 9800.0, 4.4),
    "193": ("Simple Pneumonia and Pleurisy w MCC", 9100.0, 4.6),
    "603": ("Cellulitis w/o MCC", 6200.0, 3.3),
}


def generate_synthetic_mrf() -> tuple[pd.DataFrame, dict]:
    """Generate a reproducible synthetic hospital MRF dataset with KNOWN injected anomalies.

    Hospital names are anonymized ('Hospital A' .. 'Hospital L').
    """
    rng = np.random.default_rng(20261224)
    hospitals = [
        (f"HOSP-{i:02d}", f"Hospital {chr(65 + i)}", ("Northeast", "Midwest", "South", "West")[i % 4],
         ("Urban Teaching", "Community", "Rural")[i % 3])
        for i in range(12)
    ]
    rows = []
    # Explicit injected anomalies (ground truth for precision/recall evaluation!)
    injected_keys = {
        ("HOSP-02", "470"): "extreme_high",     # ~2.7x peer median
        ("HOSP-05", "871"): "extreme_high",     # ~2.9x peer median
        ("HOSP-08", "291"): "extreme_high",     # ~2.6x peer median
        ("HOSP-10", "193"): "extreme_low",      # ~0.35x peer median (potential placeholder/under-mapped rate)
        ("HOSP-04", "603"): "placeholder_rate", # $999,999 placeholder (data quality issue!)
    }
    for hid, hname, region, htype in hospitals:
        for drg, (desc, base_rate, alos) in SYNTHETIC_MEDICARE_DRG.items():
            # Legitimate moderate regional/teaching variance
            peer_mult = 1.0 + (0.08 if htype == "Urban Teaching" else -0.05 if htype == "Rural" else 0.0)
            rate = float(base_rate * peer_mult * rng.uniform(0.92, 1.12))
            kind = injected_keys.get((hid, drg))
            is_injected = kind in {"extreme_high", "extreme_low"}
            dq_flag = None
            if kind == "extreme_high":
                rate = round(base_rate * 2.75, 2)
            elif kind == "extreme_low":
                rate = round(base_rate * 0.34, 2)
            elif kind == "placeholder_rate":
                rate = 999999.0
                dq_flag = "Placeholder rate detected ($999,999)"
            rows.append({
                "hospital_id": hid,
                "hospital_name": hname,
                "region": region,
                "hospital_type": htype,
                "ms_drg": drg,
                "drg_description": desc,
                "payment_method": "DRG_CASE_RATE",
                "rate_usd": round(rate, 2),
                "medicare_benchmark_usd": base_rate,
                "alos_days": alos,
                "data_quality_issue": dq_flag or "",
                "provenance": "SYNTHETIC_DEMO",
                "_injected_anomaly": bool(is_injected),
            })
    df = pd.DataFrame(rows)
    return df, {
        "source": "Synthetic anonymized hospital MRF fixture (12 hospitals × 5 MS-DRGs)",
        "provenance": "SYNTHETIC_DEMO",
        "injected_statistical_anomalies": 4,
        "injected_data_quality_issues": 1,
    }


def parse_uploaded_mrf(filename: str, raw: bytes) -> pd.DataFrame:
    """Safely ingest CSV or JSON hospital pricing upload with validation and normalization."""
    if not raw or len(raw) > MAX_MRF_BYTES:
        raise ValueError("MRF upload must be between 1 byte and 15 MiB.")
    ext = Path(filename).suffix.lower()
    if ext == ".csv":
        df = pd.read_csv(io.BytesIO(raw), dtype=str, keep_default_na=False, encoding="utf-8-sig", nrows=25_001)
    elif ext == ".json":
        obj = json.loads(raw.decode("utf-8-sig"))
        if not isinstance(obj, list) or not all(isinstance(row, dict) for row in obj):
            raise ValueError("JSON MRF must be an array of row objects.")
        df = pd.DataFrame(obj)
    else:
        raise ValueError("Supported MRF formats: .csv, .json")
    required = {"hospital_name", "ms_drg", "rate_usd"}
    lower_map = {c.lower().strip(): c for c in df.columns}
    if not required.issubset(lower_map) or df.empty:
        raise ValueError("Provide nonempty normalized MRF rows with hospital_name, ms_drg, rate_usd.")
    if len(df) > 25_000:
        raise ValueError("MVP upload supports up to 25,000 rows per file.")
    norm = pd.DataFrame({
        "hospital_id": df[lower_map["hospital_id"]].astype(str).str.strip() if "hospital_id" in lower_map
        else df[lower_map["hospital_name"]].fillna("").astype(str).str.strip().str.casefold().map(
            lambda name: "UP-" + hashlib.sha256(name.encode()).hexdigest()[:12]),
        "hospital_name": df[lower_map["hospital_name"]].astype(str).str.strip(),
        "region": df[lower_map["region"]].astype(str).str.strip() if "region" in lower_map else "Unspecified",
        "hospital_type": df[lower_map["hospital_type"]].astype(str).str.strip() if "hospital_type" in lower_map else "Unspecified",
        "ms_drg": df[lower_map["ms_drg"]].astype(str).str.strip().str.zfill(3),
        "drg_description": [SYNTHETIC_MEDICARE_DRG.get(str(d).zfill(3), ("Uploaded DRG", None, None))[0]
                            for d in df[lower_map["ms_drg"]]],
        "payment_method": df[lower_map["payment_method"]].astype(str).str.strip().str.upper()
        if "payment_method" in lower_map else "DRG_CASE_RATE",
        "rate_usd": pd.to_numeric(df[lower_map["rate_usd"]], errors="coerce"),
        "medicare_benchmark_usd": np.nan,
        "alos_days": np.nan,
        "payer": df[lower_map["payer"]].fillna("").astype(str).str.strip().str.casefold()
        if "payer" in lower_map else "",
        "plan": df[lower_map["plan"]].fillna("").astype(str).str.strip().str.casefold()
        if "plan" in lower_map else "",
        "provenance": "USER_UPLOAD",
        "_injected_anomaly": False,
    })
    digest = hashlib.sha256(raw).hexdigest()[:16]
    norm["_source_id"] = [f"{digest}-{i + 1}" for i in range(len(norm))]
    norm["rate_usd"] = norm["rate_usd"].where(np.isfinite(norm["rate_usd"]))
    duplicates = norm.duplicated(["hospital_id", "ms_drg", "payment_method", "payer", "plan"], keep=False)
    dq = []
    for r, duplicate in zip(norm.itertuples(index=False), duplicates):
        issues = []
        if duplicate:
            issues.append("Multiple rates for this hospital and peer cohort")
        if not r.hospital_id or not r.hospital_name or r.hospital_name.lower() in {"none", "nan"}:
            issues.append("Missing hospital identity")
        if not DRG_RE.fullmatch(str(r.ms_drg)):
            issues.append("Invalid MS-DRG code")
        if pd.isna(r.rate_usd) or r.rate_usd <= 0:
            issues.append("Missing or non-positive rate")
        elif r.rate_usd >= 500_000:
            issues.append("Placeholder/extreme rate >= $500,000")
        if r.payment_method not in {"DRG_CASE_RATE", "PER_DIEM", "PERCENT_OF_CHARGE"}:
            issues.append(f"Unsupported payment method {r.payment_method}")
        dq.append("; ".join(issues))
    norm["data_quality_issue"] = dq
    return norm


def analyze_mrf(df: pd.DataFrame) -> dict:
    """Run IQR, Robust Z-score (MAD), and optional Isolation Forest on comparable case rates."""
    comparable = df.loc[(df["data_quality_issue"] == "") & (df["payment_method"] == "DRG_CASE_RATE") & df["rate_usd"].notna()].copy()
    dq_rows = df.loc[df["data_quality_issue"] != ""].copy()

    drg_stats = []
    findings = []
    tp = fp = fn = 0

    cohort_fields = ["ms_drg", "payer", "plan"] if "payer" in comparable else ["ms_drg"]
    below_minimum = 0
    for (drg, *cohort), grp in comparable.groupby(cohort_fields):
        if grp["hospital_id"].nunique() < 5:
            below_minimum += len(grp)
            continue
        vals = grp["rate_usd"].to_numpy(dtype=float)
        median = float(np.median(vals))
        q1, q3 = float(np.percentile(vals, 25)), float(np.percentile(vals, 75))
        iqr = q3 - q1
        mad = float(np.median(np.abs(vals - median)))
        lower_fence = q1 - 1.5 * iqr
        upper_fence = q3 + 1.5 * iqr
        bench = grp["medicare_benchmark_usd"].dropna()
        med_bench = float(bench.iloc[0]) if not bench.empty else None

        drg_stats.append({
            "ms_drg": drg,
            "cohort": " / ".join(c for c in cohort if c) or None,
            "description": str(grp["drg_description"].iloc[0]),
            "hospitals": int(len(grp)),
            "median_usd": round(median, 2),
            "q1_usd": round(q1, 2),
            "q3_usd": round(q3, 2),
            "min_usd": round(float(vals.min()), 2),
            "max_usd": round(float(vals.max()), 2),
            "medicare_benchmark_usd": med_bench,
            "median_to_medicare_ratio": round(median / med_bench, 2) if med_bench else None,
        })

        injected_arr = grp["_injected_anomaly"].to_numpy(dtype=bool) if "_injected_anomaly" in grp.columns else np.zeros(len(grp), dtype=bool)
        identifiers = grp["_source_id"] if "_source_id" in grp else grp["hospital_id"] + "-" + drg
        for row_i, (row, identifier) in enumerate(zip(grp.itertuples(index=False), identifiers)):
            robust_z = 0.6745 * (row.rate_usd - median) / mad if mad > 0 else 0.0
            iqr_flag = (row.rate_usd > upper_fence or row.rate_usd < lower_fence) and iqr > 0
            z_flag = abs(robust_z) > 3.5
            flagged = bool(iqr_flag or z_flag)
            injected = bool(injected_arr[row_i])
            if flagged and injected:
                tp += 1
            elif flagged and not injected:
                fp += 1
            elif not flagged and injected:
                fn += 1
            if flagged:
                direction = "above" if row.rate_usd > median else "below"
                ratio = round(row.rate_usd / median, 2) if median > 0 else None
                findings.append({
                    "id": f"RISK-{identifier}",
                    "category": "STATISTICAL_ANOMALY",
                    "hospital_id": row.hospital_id,
                    "hospital_name": row.hospital_name,
                    "region": row.region,
                    "hospital_type": row.hospital_type,
                    "ms_drg": drg,
                    "cohort": " / ".join(c for c in cohort if c) or None,
                    "drg_description": row.drg_description,
                    "rate_usd": round(float(row.rate_usd), 2),
                    "peer_median_usd": round(median, 2),
                    "ratio_to_median": ratio,
                    "robust_z": round(float(robust_z), 2),
                    "methods": [m for m, ok in (("IQR", iqr_flag), ("Robust-Z/MAD", z_flag)) if ok],
                    "priority": "High" if abs(robust_z) >= 6 else "Medium",
                    "reason": (
                        f"Case rate ${row.rate_usd:,.0f} is {ratio}x peer median (${median:,.0f}), "
                        f"{direction} fence (robust Z={robust_z:.2f}). Review lead only — not proof of overpayment."
                    ),
                    "provenance": row.provenance,
                })

    identifiers = dq_rows["_source_id"] if "_source_id" in dq_rows else dq_rows["hospital_id"] + "-" + dq_rows["ms_drg"]
    for row, identifier in zip(dq_rows.itertuples(index=False), identifiers):
        findings.append({
            "id": f"RISK-DQ-{identifier}",
            "category": "DATA_QUALITY",
            "hospital_id": row.hospital_id,
            "hospital_name": row.hospital_name,
            "region": row.region,
            "hospital_type": row.hospital_type,
            "ms_drg": str(row.ms_drg),
            "drg_description": str(row.drg_description),
            "rate_usd": None if pd.isna(row.rate_usd) else round(float(row.rate_usd), 2),
            "peer_median_usd": None,
            "ratio_to_median": None,
            "robust_z": None,
            "methods": ["Data quality rule"],
            "priority": "Medium",
            "reason": f"Excluded from peer comparison: {row.data_quality_issue}.",
            "provenance": row.provenance,
        })

    # Optional Isolation Forest cross-check (purely additive, labeled clearly)
    iforest_flagged = None
    if len(comparable) >= 20 and bool(comparable["provenance"].eq("SYNTHETIC_DEMO").all()):
        try:
            from sklearn.ensemble import IsolationForest
            feat = np.column_stack([
                comparable["rate_usd"].to_numpy(dtype=float),
                comparable["rate_usd"].to_numpy(dtype=float) / comparable["medicare_benchmark_usd"].fillna(comparable["rate_usd"].median()).to_numpy(dtype=float),
            ])
            iso = IsolationForest(n_estimators=80, contamination=0.08, random_state=2026)
            preds = iso.fit_predict(feat)
            iforest_flagged = int((preds == -1).sum())
        except ImportError:
            pass

    has_gt = "_injected_anomaly" in df.columns and bool(df["_injected_anomaly"].any())
    precision = tp / (tp + fp) if has_gt and (tp + fp) else None
    recall = tp / (tp + fn) if has_gt and (tp + fn) else None
    f1 = 2 * tp / (2 * tp + fp + fn) if has_gt and (2 * tp + fp + fn) else None

    return {
        "rows_total": int(len(df)),
        "comparable_rows": int(len(comparable)) - below_minimum,
        "below_minimum_peer_rows": below_minimum,
        "non_case_rate_rows": int(((df["data_quality_issue"] == "") & (df["payment_method"] != "DRG_CASE_RATE")).sum()),
        "data_quality_issues": int(len(dq_rows)),
        "hospitals": int(df["hospital_name"].nunique()),
        "drgs": sorted(drg_stats, key=lambda d: d["ms_drg"]),
        "findings": sorted(findings, key=lambda f: (f["category"] != "STATISTICAL_ANOMALY", -(abs(f["robust_z"] or 0)))),
        "isolation_forest_leads": iforest_flagged,
        "synthetic_validation": {
            "has_ground_truth": has_gt,
            "true_positives": tp if has_gt else None,
            "false_positives": fp if has_gt else None,
            "false_negatives": fn if has_gt else None,
            "precision": round(precision, 4) if precision is not None else None,
            "recall": round(recall, 4) if recall is not None else None,
            "f1": round(f1, 4) if f1 is not None else None,
            "scope": "Synthetic injected anomalies only — not real-world fraud detection accuracy.",
        },
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }


class RiskStore:
    def __init__(self, root: Path):
        self.root = Path(root) / "risk"
        self.root.mkdir(parents=True, exist_ok=True)
        self.report_path = self.root / "latest.json"
        self._lock = Lock()
        if self.report_path.is_file():
            self._latest = json.loads(self.report_path.read_text(encoding="utf-8"))
        else:
            df, meta = generate_synthetic_mrf()
            self._latest = analyze_mrf(df) | {"dataset": meta}
            self._save()

    def _save(self):
        write_json(self.report_path, self._latest)

    def _publish(self, report):
        with self._lock:
            write_json(self.report_path, report)
            self._latest = report
        return report

    def latest(self) -> dict:
        return self._latest

    def ingest_upload(self, filename: str, raw: bytes) -> dict:
        df = parse_uploaded_mrf(filename, raw)
        meta = {
            "source": f"Uploaded file: {Path(filename).name}",
            "sha256": hashlib.sha256(raw).hexdigest(),
            "bytes": len(raw),
            "provenance": "USER_UPLOAD",
        }
        return self._publish(analyze_mrf(df) | {"dataset": meta})

    def reset_demo(self) -> dict:
        df, meta = generate_synthetic_mrf()
        return self._publish(analyze_mrf(df) | {"dataset": meta})

    def export_csv(self) -> bytes:
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\r\n")
        cols = ["id", "category", "priority", "hospital_id", "hospital_name", "region",
                "ms_drg", "rate_usd", "peer_median_usd", "ratio_to_median", "robust_z", "reason", "provenance"]
        writer.writerow(cols)
        for f in self._latest["findings"]:
            row = []
            for c in cols:
                v = "" if f.get(c) is None else str(f.get(c))
                if v.startswith(("\t", "\r", "\n")) or v.lstrip().startswith(("=", "+", "-", "@")):
                    v = "'" + v
                row.append(v)
            writer.writerow(row)
        return buf.getvalue().encode("utf-8")
