"""Extended Rule Studio Grammar: rolling_frequency and modifier_required rules.

Complements claimguard/studio.py without breaking existing Draft contracts:
  - Strict Pydantic validation with extra="forbid"
  - Explicit temporal effective/expiration windows (effective < expires)
  - Overlap conflict detection across active/draft rule versions
  - Deterministic dry-run simulation (never auto-activates; human approval required)
"""
from collections import defaultdict
from datetime import date
from typing import Any, Literal

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .engine import normalize
from .model import CODE


class ExtendedDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["rolling_frequency", "modifier_required"]
    code: str = Field(pattern=CODE)
    effective: date
    expires: date
    description: str = Field(min_length=8, max_length=400)
    # rolling_frequency parameters
    window_days: int | None = Field(default=None, strict=True, ge=1, le=365)
    max_claims: int | None = Field(default=None, strict=True, ge=1, le=500)
    max_units: int | None = Field(default=None, strict=True, ge=1, le=100_000)
    # modifier_required parameters
    required_modifiers: list[str] | None = Field(default=None, max_length=12)
    require_documentation: bool = True

    @model_validator(mode="after")
    def validate_kind(self):
        if self.effective >= self.expires:
            raise ValueError("Expiration must be after the effective date.")
        if self.kind == "rolling_frequency":
            if self.window_days is None:
                raise ValueError("rolling_frequency rules require window_days (1-365).")
            if self.max_claims is None and self.max_units is None:
                raise ValueError("rolling_frequency rules require max_claims and/or max_units.")
            if self.required_modifiers:
                raise ValueError("rolling_frequency rules must not set required_modifiers.")
        elif self.kind == "modifier_required":
            mods = [m.strip().upper() for m in (self.required_modifiers or []) if m.strip()]
            if not mods:
                raise ValueError("modifier_required rules require at least one modifier code.")
            if any(len(m) > 4 or not m.isalnum() for m in mods):
                raise ValueError("Modifier codes must be 1-4 alphanumeric characters.")
            self.required_modifiers = sorted(set(mods))
            if self.window_days is not None or self.max_claims is not None or self.max_units is not None:
                raise ValueError("modifier_required rules must not set rolling-window parameters.")
        return self


def detect_extended_conflicts(candidate: ExtendedDraft, existing: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Detect overlapping temporal conflicts with existing rule drafts or active versions."""
    conflicts: list[dict[str, Any]] = []
    for ex in existing:
        if ex.get("kind") != candidate.kind or str(ex.get("code", "")).upper() != candidate.code.upper():
            continue
        try:
            ex_eff = ex["effective"] if isinstance(ex["effective"], date) else date.fromisoformat(str(ex["effective"]))
            ex_exp = ex["expires"] if isinstance(ex["expires"], date) else date.fromisoformat(str(ex["expires"]))
        except (KeyError, ValueError):
            continue
        if candidate.effective >= ex_exp or ex_eff >= candidate.expires:
            continue
        conflicts.append({
            "existing_id": ex.get("id", "unknown"),
            "existing_revision": ex.get("revision"),
            "kind": ex.get("kind"),
            "code": ex.get("code"),
            "overlap_start": max(candidate.effective, ex_eff).isoformat(),
            "overlap_end": min(candidate.expires, ex_exp).isoformat(),
            "reason": "Overlapping active window for same rule kind and procedure code.",
        })
    return conflicts


def simulate_extended_rule(rule: ExtendedDraft, raw_df: pd.DataFrame) -> dict[str, Any]:
    """Deterministic dry-run evaluator (never modifies live rules or auto-denies claims)."""
    if raw_df is None or raw_df.empty:
        return {"kind": rule.kind, "code": rule.code, "lines_scanned": 0, "flagged_count": 0, "findings": [], "auto_activated": False}

    needed = {"claim_id", "provider_id", "beneficiary_id", "code", "service_date", "units", "modifiers", "modifier_documented"}
    if needed.issubset(raw_df.columns) and pd.api.types.is_datetime64_any_dtype(raw_df["service_date"]):
        df = raw_df.copy()
    else:
        df = normalize(raw_df)

    eff_ts = pd.Timestamp(rule.effective)
    exp_ts = pd.Timestamp(rule.expires)
    mask = (
        df["code"].astype(str).str.upper().eq(rule.code.upper())
        & df["service_date"].notna()
        & (df["service_date"] >= eff_ts)
        & (df["service_date"] < exp_ts)
    )
    sub = df.loc[mask].copy()
    findings: list[dict[str, Any]] = []

    if rule.kind == "modifier_required":
        req_set = set(rule.required_modifiers or [])
        for _, r in sub.iterrows():
            mods = {m.strip().upper() for m in str(r.get("modifiers") or "").split("|") if m.strip()}
            doc = bool(r.get("modifier_documented"))
            has_mod = bool(mods & req_set)
            if not has_mod or (rule.require_documentation and not doc):
                reason = (
                    f"Code {rule.code} billed without required modifier ({', '.join(sorted(req_set))})."
                    if not has_mod
                    else f"Required modifier present on {rule.code} but supporting documentation flag is missing."
                )
                findings.append({
                    "claim_id": str(r["claim_id"]),
                    "line_id": str(r.get("line_id", "")),
                    "service_date": r["service_date"].strftime("%Y-%m-%d"),
                    "reason": reason,
                })
    else:
        # rolling_frequency
        sub = sub.dropna(subset=["units"]).copy()
        sub["date_ord"] = sub["service_date"].dt.floor("D").astype("int64") // 86_400_000_000_000
        sub = sub.sort_values(["provider_id", "beneficiary_id", "date_ord", "claim_id"])
        groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
        for _, r in sub.iterrows():
            groups[(str(r["provider_id"]), str(r["beneficiary_id"]))].append({
                "claim_id": str(r["claim_id"]),
                "dord": int(r["date_ord"]),
                "dstr": r["service_date"].strftime("%Y-%m-%d"),
                "units": int(r["units"]),
            })
        win_days = rule.window_days or 30
        for (prov, bene), items in groups.items():
            left = 0
            emitted = False
            for right in range(len(items)):
                while items[right]["dord"] - items[left]["dord"] > win_days:
                    left += 1
                win = items[left:right + 1]
                n_claims = len({x["claim_id"] for x in win})
                n_units = sum(x["units"] for x in win)
                over_claims = rule.max_claims is not None and n_claims > rule.max_claims
                over_units = rule.max_units is not None and n_units > rule.max_units
                if (over_claims or over_units) and not emitted:
                    emitted = True
                    findings.append({
                        "provider_id": prov,
                        "beneficiary_id": bene,
                        "window_start": win[0]["dstr"],
                        "window_end": win[-1]["dstr"],
                        "claims_in_window": n_claims,
                        "units_in_window": n_units,
                        "claim_ids": sorted({x["claim_id"] for x in win})[:20],
                        "reason": (
                            f"Exceeded rolling {win_days}-day threshold for {rule.code}: "
                            f"{n_claims} claims, {n_units} units."
                        ),
                    })

    return {
        "kind": rule.kind,
        "code": rule.code,
        "effective": rule.effective.isoformat(),
        "expires": rule.expires.isoformat(),
        "lines_scanned": int(len(df)),
        "in_window_lines": int(len(sub)),
        "flagged_count": len(findings),
        "findings": findings[:200],
        "auto_activated": False,
        "approval_required": True,
        "disclaimer": "Dry-run simulation only — human approval is mandatory before any rule becomes active.",
    }
