"""VeriNexxa Policy Intelligence — Temporal Reasoning, Grounded Retrieval & Claim Linkage.

Deterministic, zero-external-ML module designed for Render's 512 MiB free tier:
  - Strict temporal applicability (effective_date <= as_of < expiration_date)
  - Jurisdiction & provider applicability checks (when metadata present)
  - Policy conflict detection across overlapping active versions
  - Hybrid BM25 + exact-code retrieval with prompt-injection defense & abstention
  - Verbatim quotation & token-relevance citation verification
  - Claim-to-policy linkage (never presents future/expired policies as authoritative)
  - Policy version diff & claim-batch impact simulation (hypothetical, never auto-denials)
"""
from collections import Counter
from datetime import date
import math
import re
from typing import Any

import pandas as pd

from .policy import INJECTION_PATTERNS

TOKEN_RE = re.compile(r"[a-z0-9]{2,}")
CODE_QUERY_RE = re.compile(r"\b(?:[0-9]{5}|[A-Z][0-9]{4}|[0-9]{4}[A-Z])\b")
STOPWORDS = frozenset({
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "were",
    "have", "has", "had", "does", "did", "can", "will", "not", "but", "what",
    "when", "where", "which", "who", "how", "why", "into", "about", "after",
    "before", "over", "under", "per", "any", "all", "one", "two",
})


def _parse_iso(val: str | None) -> date | None:
    if not val:
        return None
    try:
        return date.fromisoformat(str(val).strip()[:10])
    except ValueError:
        return None


def _tokenize(text: str) -> list[str]:
    return [t for t in TOKEN_RE.findall((text or "").lower()) if t not in STOPWORDS]


def _norm_ws(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip()).lower()


def check_applicability(
    policy: dict[str, Any],
    as_of: str | date | None = None,
    jurisdiction: str | None = None,
    provider_type: str | None = None,
) -> dict[str, Any]:
    """Evaluate strict temporal, jurisdiction, and provider applicability."""
    as_of_d = as_of if isinstance(as_of, date) else _parse_iso(as_of)
    eff = _parse_iso(policy.get("effective_date"))
    exp = _parse_iso(policy.get("expiration_date"))

    reasons: list[str] = []
    status = "applicable"

    if as_of_d is not None:
        if eff is not None and as_of_d < eff:
            status = "future"
            reasons.append(f"Policy effective {eff.isoformat()} is after service date {as_of_d.isoformat()}.")
        elif exp is not None and as_of_d >= exp:
            status = "expired"
            reasons.append(f"Policy expired on {exp.isoformat()} (on/before service date {as_of_d.isoformat()}).")

    pol_jur = (policy.get("jurisdiction") or "").strip().lower()
    if jurisdiction and pol_jur and pol_jur not in {"all", "national", jurisdiction.strip().lower()}:
        if status == "applicable":
            status = "jurisdiction_mismatch"
        reasons.append(f"Policy jurisdiction '{policy.get('jurisdiction')}' does not match '{jurisdiction}'.")

    pol_pt = (policy.get("provider_type") or "").strip().lower()
    if provider_type and pol_pt and pol_pt not in {"all", "any", provider_type.strip().lower()}:
        if status == "applicable":
            status = "provider_mismatch"
        reasons.append(f"Policy provider type '{policy.get('provider_type')}' does not match '{provider_type}'.")

    return {
        "applicable": status == "applicable",
        "status": status,
        "as_of": as_of_d.isoformat() if as_of_d else None,
        "effective_date": eff.isoformat() if eff else None,
        "expiration_date": exp.isoformat() if exp else None,
        "reasons": reasons,
    }


def detect_conflicts(policies: list[dict[str, Any]], as_of: str | date | None = None) -> list[dict[str, Any]]:
    """Detect conflicting active policies for the same (payer, service) pair."""
    by_key: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for p in policies:
        app = check_applicability(p, as_of=as_of)
        if as_of is not None and not app["applicable"]:
            continue
        key = ((p.get("payer") or "").strip().lower(), (p.get("service") or "").strip().lower())
        by_key.setdefault(key, []).append(p)

    conflicts: list[dict[str, Any]] = []
    for (payer, service), grp in by_key.items():
        if len(grp) < 2:
            continue
        for i in range(len(grp)):
            for j in range(i + 1, len(grp)):
                a, b = grp[i], grp[j]
                # Check date overlap
                ea, xa = _parse_iso(a.get("effective_date")), _parse_iso(a.get("expiration_date"))
                eb, xb = _parse_iso(b.get("effective_date")), _parse_iso(b.get("expiration_date"))
                if ea and xb and ea >= xb:
                    continue
                if eb and xa and eb >= xa:
                    continue
                diffs: list[str] = []
                for field in ("coverage_decision", "prior_auth_required", "frequency_limit"):
                    if a.get(field) != b.get(field):
                        diffs.append(f"{field}: {a.get(field)!r} vs {b.get(field)!r}")
                if diffs:
                    conflicts.append({
                        "payer": a.get("payer"),
                        "service": a.get("service"),
                        "policy_a_id": a.get("id"),
                        "policy_a_version": a.get("version"),
                        "policy_b_id": b.get("id"),
                        "policy_b_version": b.get("version"),
                        "differences": diffs,
                        "resolution": "Manual policy-officer review required; do not auto-apply conflicting rules.",
                    })
    return conflicts


def verify_citation(quote: str, policy: dict[str, Any]) -> dict[str, Any]:
    """Verify that a cited quotation exists verbatim inside the policy source text/chunks."""
    chunks = policy.get("chunks") or []
    nq = _norm_ws(quote)
    if not nq:
        return {"verified": False, "ref": None, "match_type": "empty", "relevance": 0.0}
    for ch in chunks:
        ctext = _norm_ws(ch.get("text", ""))
        if nq in ctext:
            return {
                "verified": True,
                "ref": ch.get("ref") or policy.get("source_section") or "Source",
                "match_type": "exact_substring",
                "relevance": 1.0,
            }
    # Fallback: check combined summary/section text if chunks weren't stored
    fallback = _norm_ws(" ".join([
        str(policy.get("title", "")),
        str(policy.get("source_section", "")),
        " ".join(policy.get("eligibility_criteria") or []),
    ]))
    if fallback and nq in fallback:
        return {
            "verified": True,
            "ref": policy.get("source_section") or "Metadata",
            "match_type": "metadata_exact",
            "relevance": 0.85,
        }
    return {"verified": False, "ref": None, "match_type": "not_found", "relevance": 0.0}


def retrieve_policies(
    policies: list[dict[str, Any]],
    question: str,
    as_of: str | date | None = None,
    service: str = "",
    jurisdiction: str | None = None,
    provider_type: str | None = None,
    top_k: int = 5,
    min_score: float = 0.25,
) -> dict[str, Any]:
    """Hybrid BM25 + exact-code retrieval with temporal filtering, conflicts, and abstention."""
    if not isinstance(question, str) or not question.strip():
        return {"abstained": True, "reason": "Empty query.", "results": [], "conflicts": []}
    if INJECTION_PATTERNS.search(question):
        return {
            "abstained": True,
            "reason": "Blocked potential prompt-injection or instruction-override query.",
            "results": [],
            "conflicts": [],
            "blocked_injection": True,
        }

    q_tokens = _tokenize(question)
    q_codes = {c.upper() for c in CODE_QUERY_RE.findall(question)}
    if not q_tokens and not q_codes:
        return {
            "abstained": True,
            "reason": "Insufficient query terms to identify an applicable policy.",
            "results": [],
            "conflicts": [],
        }

    # Separate applicable vs excluded (expired/future/mismatch)
    candidates: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []
    for p in policies:
        if service and service.strip().lower() not in (p.get("service") or "").strip().lower():
            continue
        app = check_applicability(p, as_of=as_of, jurisdiction=jurisdiction, provider_type=provider_type)
        if not app["applicable"]:
            excluded.append({"policy_id": p.get("id"), "title": p.get("title"), "status": app["status"], "reasons": app["reasons"]})
            continue
        candidates.append((p, app))

    if not candidates:
        return {
            "abstained": True,
            "reason": "No applicable policy version matches the requested service date and scope.",
            "results": [],
            "excluded": excluded,
            "conflicts": [],
        }

    # Build BM25 stats across candidate documents
    doc_texts = []
    for p, _ in candidates:
        chunk_txt = " ".join(c.get("text", "") for c in (p.get("chunks") or []))
        full = " ".join([
            str(p.get("title", "")),
            str(p.get("payer", "")),
            str(p.get("service", "")),
            str(p.get("coverage_decision", "")),
            " ".join(p.get("procedure_codes") or []),
            " ".join(p.get("diagnosis_codes") or []),
            " ".join(p.get("eligibility_criteria") or []),
            chunk_txt,
        ])
        doc_texts.append(_tokenize(full))

    n_docs = len(doc_texts)
    avgdl = sum(len(d) for d in doc_texts) / max(1, n_docs)
    df_counts: Counter[str] = Counter()
    for d in doc_texts:
        for tok in set(d):
            df_counts[tok] += 1

    k1, b = 1.5, 0.75
    scored: list[tuple[float, dict[str, Any], dict[str, Any], dict[str, Any] | None]] = []
    for (p, app), dtoks in zip(candidates, doc_texts):
        tf = Counter(dtoks)
        dl = max(1, len(dtoks))
        score = 0.0
        for qt in q_tokens:
            if tf[qt] == 0:
                continue
            idf = math.log((n_docs - df_counts[qt] + 0.5) / (df_counts[qt] + 0.5) + 1.0)
            score += idf * (tf[qt] * (k1 + 1.0)) / (tf[qt] + k1 * (1.0 - b + b * dl / avgdl))
        # Exact CPT/HCPCS/ICD code boost
        p_codes = {str(c).upper() for c in (p.get("procedure_codes") or []) + (p.get("diagnosis_codes") or [])}
        if q_codes & p_codes:
            score += 3.0 * len(q_codes & p_codes)

        # Select best matching source excerpt & verify verbatim citation
        best_chunk = None
        best_overlap = -1
        for ch in (p.get("chunks") or []):
            ctoks = set(_tokenize(ch.get("text", "")))
            ov = len(ctoks & set(q_tokens))
            if q_codes and any(c in (ch.get("text", "").upper()) for c in q_codes):
                ov += 3
            if ov > best_overlap:
                best_overlap = ov
                best_chunk = ch
        citation = None
        if best_chunk and best_overlap > 0:
            excerpt = best_chunk.get("text", "")[:260].strip()
            ver = verify_citation(excerpt, p)
            citation = {
                "ref": best_chunk.get("ref") or p.get("source_section") or "Source",
                "excerpt": excerpt,
                "verified": ver["verified"],
                "match_type": ver["match_type"],
            }
        if score > 0:
            scored.append((score, p, app, citation))

    scored.sort(key=lambda x: (-x[0], str(x[1].get("id", ""))))
    if not scored or scored[0][0] < min_score:
        return {
            "abstained": True,
            "reason": "Insufficient evidence in applicable policy library to answer confidently.",
            "results": [],
            "excluded": excluded,
            "conflicts": [],
        }

    results = []
    for sc, p, app, cit in scored[:max(1, top_k)]:
        if sc < min_score:
            continue
        results.append({
            "policy_id": p.get("id"),
            "title": p.get("title"),
            "payer": p.get("payer"),
            "service": p.get("service"),
            "version": p.get("version"),
            "provenance": p.get("provenance", "SYNTHETIC_DEMO"),
            "effective_date": app["effective_date"],
            "expiration_date": app["expiration_date"],
            "applicability": app["status"],
            "coverage_decision": p.get("coverage_decision"),
            "prior_auth_required": p.get("prior_auth_required"),
            "frequency_limit": p.get("frequency_limit"),
            "score": round(sc, 4),
            "citation": cit,
        })

    conflicts = detect_conflicts([p for _, p, _, _ in scored[:top_k]], as_of=as_of)
    return {
        "abstained": False,
        "reason": None,
        "results": results,
        "excluded": excluded,
        "conflicts": conflicts,
        "fact_vs_interpretation_note": "Policy fields and excerpts are verified source facts; downstream summaries are interpretive review aids.",
    }


def link_findings_to_policies(findings: list[dict[str, Any]], policies: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Link claim/pattern findings to temporally applicable policies by code & service date."""
    linked = []
    for f in findings:
        f_code = str(f.get("code") or f.get("rule_id") or "").upper()
        f_date = (f.get("service_dates") or [f.get("service_date")])[0] if (f.get("service_dates") or f.get("service_date")) else None
        matched = None
        for p in policies:
            pcodes = {str(c).upper() for c in (p.get("procedure_codes") or [])}
            if f_code and f_code in pcodes:
                app = check_applicability(p, as_of=f_date)
                if app["applicable"]:
                    matched = (p, app)
                    break
        if matched:
            p, app = matched
            linked.append({
                "finding_id": f.get("finding_id") or f.get("item_id"),
                "code": f_code,
                "service_date": f_date,
                "linked": True,
                "policy_id": p.get("id"),
                "policy_title": p.get("title"),
                "policy_version": p.get("version"),
                "effective_date": app["effective_date"],
                "coverage_decision": p.get("coverage_decision"),
                "prior_auth_required": p.get("prior_auth_required"),
                "source_section": p.get("source_section"),
                "provenance": p.get("provenance", "SYNTHETIC_DEMO"),
                "applicability_note": f"Matches code {f_code} under active policy v{p.get('version')}.",
            })
        else:
            linked.append({
                "finding_id": f.get("finding_id") or f.get("item_id"),
                "code": f_code,
                "service_date": f_date,
                "linked": False,
                "policy_id": None,
                "applicability_note": "Unverified review indicator — no temporally applicable policy document in library.",
            })
    return linked


def simulate_policy_change(
    policy_old: dict[str, Any],
    policy_new: dict[str, Any],
    claims_df: pd.DataFrame | None = None,
) -> dict[str, Any]:
    """Compare two policy versions and estimate affected synthetic/authorized claim lines."""
    fields = ("coverage_decision", "prior_auth_required", "frequency_limit", "effective_date", "expiration_date")
    changes = []
    for fl in fields:
        if policy_old.get(fl) != policy_new.get(fl):
            changes.append({"field": fl, "old": policy_old.get(fl), "new": policy_new.get(fl)})

    old_codes = {str(c).upper() for c in (policy_old.get("procedure_codes") or [])}
    new_codes = {str(c).upper() for c in (policy_new.get("procedure_codes") or [])}
    added_codes = sorted(new_codes - old_codes)
    removed_codes = sorted(old_codes - new_codes)
    all_codes = old_codes | new_codes

    affected_lines = 0
    affected_claims: list[str] = []
    if claims_df is not None and not claims_df.empty and all_codes and "code" in claims_df.columns:
        mask = claims_df["code"].astype(str).str.strip().str.upper().isin(all_codes)
        sub = claims_df.loc[mask]
        affected_lines = int(len(sub))
        if "claim_id" in sub.columns:
            affected_claims = sorted({str(x) for x in sub["claim_id"].head(50).tolist()})

    return {
        "policy_old": {"id": policy_old.get("id"), "version": policy_old.get("version"), "title": policy_old.get("title")},
        "policy_new": {"id": policy_new.get("id"), "version": policy_new.get("version"), "title": policy_new.get("title")},
        "field_changes": changes,
        "added_codes": added_codes,
        "removed_codes": removed_codes,
        "affected_lines": affected_lines,
        "affected_claim_ids_sample": affected_claims,
        "disclaimer": "Hypothetical impact simulation only — not confirmed payment errors or projected financial recoveries.",
    }
