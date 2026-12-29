"""VeriNexxa Audit — Unified Scalable Analyst Work Queue & Feedback Engine.

Connects Claims findings (across batches), Policy benchmarking variations, and Risk
anomaly leads into a single paginated, filterable, sortable review queue with:
  - Separate workflow status vs. human review disposition (false-positive feedback)
  - Analyst assignment and append-only audit history
  - Configurable, validated rule-based priority weights (never fraud probabilities)
  - Feedback analytics (confirmed vs. false-positive rates by module/category)
  - Formula-safe CSV exports & printable branded HTML reports
"""
from contextlib import closing
import csv
from datetime import UTC, datetime
import html
import io
import json
from pathlib import Path
import sqlite3

from .registry import write_json

VALID_STATUSES = ("Open", "Under Review", "Escalated", "Resolved", "Dismissed")
VALID_DISPOSITIONS = (
    "Unreviewed",
    "Confirmed Issue",
    "False Positive",
    "Insufficient Documentation",
    "Needs Policy Clarification",
)
DEFAULT_PRIORITY_WEIGHTS = {
    "claims_ptp_ind0": 85,
    "claims_mue": 75,
    "claims_pattern": 72,
    "claims_ptp_ind1": 65,
    "claims_other": 60,
    "policy_prior_auth": 70,
    "policy_other": 55,
    "risk_high": 90,
    "risk_statistical": 65,
    "risk_other": 50,
}
VALID_SORTS = ("priority_desc", "priority_asc", "updated_desc", "module_asc")
MAX_PAGE_SIZE = 500
DEFAULT_PAGE_SIZE = 120


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _safe_csv_cell(val) -> str:
    s = "" if val is None else str(val)
    if s.startswith(("\t", "\r", "\n")) or s.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + s
    return s


def _priority_label(score: int) -> str:
    if score >= 80:
        return "High"
    if score >= 60:
        return "Medium"
    return "Low"


class AuditStore:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.priority_config_path = self.path.parent / "priority_config.json"
        self._pattern_cache: dict[str, dict] = {}
        self._batch_findings_cache: dict[tuple[str, int], list[dict]] = {}
        self._base_items_cache: dict[tuple, list[dict]] = {}
        with closing(self._conn()) as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS reviews(
                    item_id TEXT PRIMARY KEY,
                    module TEXT NOT NULL,
                    status TEXT NOT NULL,
                    reviewer TEXT NOT NULL,
                    comment TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    disposition TEXT NOT NULL DEFAULT 'Unreviewed',
                    assignee TEXT NOT NULL DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS review_history(
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    item_id TEXT NOT NULL,
                    module TEXT NOT NULL,
                    status TEXT NOT NULL,
                    reviewer TEXT NOT NULL,
                    comment TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    disposition TEXT NOT NULL DEFAULT 'Unreviewed',
                    assignee TEXT NOT NULL DEFAULT ''
                );
            """)
            self._migrate_columns(db)

    @staticmethod
    def _migrate_columns(db: sqlite3.Connection) -> None:
        """Safely upgrade older SQLite databases without losing existing review records."""
        for table in ("reviews", "review_history"):
            existing = {r["name"] for r in db.execute(f"PRAGMA table_info({table})")}
            if "disposition" not in existing:
                db.execute(f"ALTER TABLE {table} ADD COLUMN disposition TEXT NOT NULL DEFAULT 'Unreviewed'")
            if "assignee" not in existing:
                db.execute(f"ALTER TABLE {table} ADD COLUMN assignee TEXT NOT NULL DEFAULT ''")
        db.commit()

    def _conn(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def priority_weights(self) -> dict[str, int]:
        weights = dict(DEFAULT_PRIORITY_WEIGHTS)
        if self.priority_config_path.is_file():
            try:
                raw = json.loads(self.priority_config_path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    for k in DEFAULT_PRIORITY_WEIGHTS:
                        if k in raw and isinstance(raw[k], int) and not isinstance(raw[k], bool):
                            if 0 <= raw[k] <= 100:
                                weights[k] = raw[k]
            except (OSError, json.JSONDecodeError):
                pass
        return weights

    def set_priority_weights(self, updates: dict, actor: str = "admin") -> dict:
        if not isinstance(updates, dict) or not updates:
            raise ValueError("Provide a non-empty priority weights object.")
        current = self.priority_weights()
        for k, v in updates.items():
            if k not in DEFAULT_PRIORITY_WEIGHTS:
                raise ValueError(f"Unknown priority weight key: {k}")
            if not isinstance(v, int) or isinstance(v, bool) or not (0 <= v <= 100):
                raise ValueError(f"Priority weight '{k}' must be an integer between 0 and 100.")
            current[k] = v
        payload = current | {"updated_at": _now(), "updated_by": str(actor or "admin").strip()[:80]}
        # Also clear cached base items when priority weights change
        self._base_items_cache.clear()
        write_json(self.priority_config_path, current)
        return payload

    def states(self) -> dict[str, dict]:
        with closing(self._conn()) as db:
            return {r["item_id"]: dict(r) for r in db.execute("SELECT * FROM reviews")}

    def history(self, limit: int = 50, item_id: str = "") -> list[dict]:
        lim = min(500, max(1, int(limit)))
        with closing(self._conn()) as db:
            if item_id:
                rows = db.execute(
                    "SELECT * FROM review_history WHERE item_id=? ORDER BY seq DESC LIMIT ?",
                    (item_id, lim),
                )
            else:
                rows = db.execute("SELECT * FROM review_history ORDER BY seq DESC LIMIT ?", (lim,))
            return [dict(r) for r in rows]

    def update(
        self,
        item_id: str,
        module: str,
        status: str,
        reviewer: str,
        comment: str,
        disposition: str | None = None,
        assignee: str | None = None,
    ) -> dict:
        if not item_id or len(item_id) > 100:
            raise ValueError("Invalid finding ID")
        if module not in {"claims", "policy", "risk"}:
            raise ValueError("Module must be claims, policy, or risk")
        if status not in VALID_STATUSES:
            raise ValueError(f"Status must be one of: {', '.join(VALID_STATUSES)}")
        if not isinstance(reviewer, str) or not isinstance(comment, str):
            raise ValueError("Reviewer and comment must be text")
        clean_reviewer = (reviewer or "Reviewer").strip()[:80]
        clean_comment = comment.strip()[:600]
        clean_disp = disposition if disposition is not None else "Unreviewed"
        if clean_disp not in VALID_DISPOSITIONS:
            raise ValueError(f"Disposition must be one of: {', '.join(VALID_DISPOSITIONS)}")
        clean_assignee = (assignee or "").strip()[:80] if assignee is not None else None
        ts = _now()
        with closing(self._conn()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT * FROM reviews WHERE item_id=?", (item_id,)).fetchone()
            if old and old["module"] != module:
                raise ValueError("Finding belongs to a different module")
            final_disp = clean_disp if disposition is not None else (old["disposition"] if old else "Unreviewed")
            final_assignee = clean_assignee if clean_assignee is not None else (old["assignee"] if old else "")
            if old and (
                old["status"], old["reviewer"], old["comment"], old["disposition"], old["assignee"]
            ) == (status, clean_reviewer, clean_comment, final_disp, final_assignee):
                return dict(old)
            db.execute(
                "INSERT INTO reviews(item_id,module,status,reviewer,comment,updated_at,disposition,assignee) "
                "VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(item_id) DO UPDATE SET "
                "status=excluded.status, reviewer=excluded.reviewer, comment=excluded.comment, "
                "updated_at=excluded.updated_at, disposition=excluded.disposition, assignee=excluded.assignee",
                (item_id, module, status, clean_reviewer, clean_comment, ts, final_disp, final_assignee),
            )
            db.execute(
                "INSERT INTO review_history(item_id,module,status,reviewer,comment,updated_at,disposition,assignee) "
                "VALUES(?,?,?,?,?,?,?,?)",
                (item_id, module, status, clean_reviewer, clean_comment, ts, final_disp, final_assignee),
            )
        return {
            "item_id": item_id, "module": module, "status": status,
            "reviewer": clean_reviewer, "comment": clean_comment,
            "updated_at": ts, "disposition": final_disp, "assignee": final_assignee,
        }

    def feedback_summary(self) -> dict:
        """Compute confirmed vs. false-positive analyst feedback rates from persisted reviews."""
        rows = list(self.states().values())
        by_module: dict[str, dict] = {}
        by_disp: dict[str, int] = {}
        for r in rows:
            mod = r["module"]
            disp = r.get("disposition") or "Unreviewed"
            by_disp[disp] = by_disp.get(disp, 0) + 1
            slot = by_module.setdefault(mod, {
                "total_reviewed": 0, "confirmed": 0, "false_positive": 0,
                "insufficient_doc": 0, "needs_policy": 0, "unreviewed": 0,
            })
            slot["total_reviewed"] += 1
            if disp == "Confirmed Issue":
                slot["confirmed"] += 1
            elif disp == "False Positive":
                slot["false_positive"] += 1
            elif disp == "Insufficient Documentation":
                slot["insufficient_doc"] += 1
            elif disp == "Needs Policy Clarification":
                slot["needs_policy"] += 1
            else:
                slot["unreviewed"] += 1
        for slot in by_module.values():
            decided = slot["confirmed"] + slot["false_positive"]
            slot["false_positive_rate"] = round(slot["false_positive"] / decided, 4) if decided else None
            slot["precision_from_feedback"] = round(slot["confirmed"] / decided, 4) if decided else None
        total_conf = by_disp.get("Confirmed Issue", 0)
        total_fp = by_disp.get("False Positive", 0)
        total_decided = total_conf + total_fp
        return {
            "total_records": len(rows),
            "decided_records": total_decided,
            "by_disposition": by_disp,
            "by_module": by_module,
            "overall_false_positive_rate": round(total_fp / total_decided, 4) if total_decided else None,
            "overall_precision": round(total_conf / total_decided, 4) if total_decided else None,
            "dispositions": list(VALID_DISPOSITIONS),
        }

    def _collect_items(
        self,
        workspace,
        policy_store,
        risk_store,
        batch_id: str = "",
        max_batches: int = 5,
        findings_per_batch: int = 500,
    ) -> list[dict]:
        weights = self.priority_weights()
        batches = workspace.batches()
        if batch_id:
            selected_batches = [b for b in batches if b["id"] == batch_id]
        else:
            selected_batches = batches[:max(1, min(50, max_batches))]
        per_batch_limit = max(1, min(10_000, findings_per_batch))

        # Cache key automatically invalidates on new/changed batches, policy count, risk rows, or weights
        cache_key = (
            tuple(b["id"] for b in selected_batches),
            per_batch_limit,
            policy_store.summary().get("total_policies", 0) if not batch_id else -1,
            risk_store.latest().get("rows_total", 0) if not batch_id else -1,
            tuple(sorted(weights.items())),
        )
        base_items = self._base_items_cache.get(cache_key)
        if base_items is None:
            base_items = []
            for b in selected_batches:
                ck = (b["id"], per_batch_limit)
                rows = self._batch_findings_cache.get(ck)
                if rows is None:
                    rows = workspace.first_findings(b["id"], per_batch_limit)
                    if len(self._batch_findings_cache) > 12:
                        self._batch_findings_cache.clear()
                    self._batch_findings_cache[ck] = rows
                for f in rows:
                    fid = f"CLM-{b['id']}-{f['row']}-{f['rule_id']}"
                    if f["category"] == "PTP" and f.get("indicator") == 0:
                        prio = weights["claims_ptp_ind0"]
                    elif f["category"] == "MUE":
                        prio = weights["claims_mue"]
                    elif f["category"] == "PTP":
                        prio = weights["claims_ptp_ind1"]
                    else:
                        prio = weights["claims_other"]
                    base_items.append({
                        "item_id": fid,
                        "module": "claims",
                        "batch_id": b["id"],
                        "category": f.get("category", "CLAIM"),
                        "rule_id": f.get("rule_id", ""),
                        "title": f"{f['category']} · {f['rule_id']} (Claim {f['claim_id']})",
                        "summary": f["reason"],
                        "source": f"{f.get('source') or ''} · {f.get('version') or ''} · {f.get('quarter') or ''}",
                        "priority_score": prio,
                        "priority_label": _priority_label(prio),
                        "provenance": b.get("provenance", "UNVERIFIED"),
                    })

            # Cross-claim pattern indicators (cached per batch)
            if selected_batches:
                try:
                    from .engine import read_claims
                    from .patterns import detect_patterns
                    pat_batch = selected_batches[0]
                    if pat_batch.get("lines", 0) <= 25_000:
                        folder, _ = workspace.get_batch(pat_batch["id"])
                        pat_id = pat_batch["id"]
                        pat_rep = self._pattern_cache.get(pat_id)
                        if pat_rep is None:
                            raw_path = folder / "raw.csv.gz"
                            if raw_path.is_file():
                                pat_rep = detect_patterns(
                                    read_claims(raw_path),
                                    provenance=pat_batch.get("provenance", "UNVERIFIED"),
                                )
                                if len(self._pattern_cache) > 16:
                                    self._pattern_cache.clear()
                                self._pattern_cache[pat_id] = pat_rep
                        if pat_rep:
                            pat_prio = weights["claims_pattern"]
                            for pf in pat_rep["findings"][:100]:
                                eff_prio = max(pat_prio, pf["priority_score"]) if pf["severity"] == "High" else pat_prio
                                base_items.append({
                                    "item_id": pf["finding_id"],
                                    "module": "claims",
                                    "batch_id": pat_batch["id"],
                                    "category": pf["pattern_type"],
                                    "rule_id": pf["code"],
                                    "title": f"{pf['pattern_type']} · {pf['code']} ({pf['provider_id']})",
                                    "summary": pf["supporting_evidence"],
                                    "source": f"Pattern detector · {', '.join(pf['related_claim_ids'][:4]) or 'cohort'}",
                                    "priority_score": eff_prio,
                                    "priority_label": _priority_label(eff_prio),
                                    "provenance": pf["provenance"],
                                })
                except Exception:
                    pass

            if not batch_id:
                for svc in policy_store.services():
                    comp = policy_store.compare(svc)
                    for p in comp["policies"]:
                        if p["variations"]:
                            fid = f"POL-{p['id']}"
                            prio = weights["policy_prior_auth"] if p["prior_auth_required"] else weights["policy_other"]
                            base_items.append({
                                "item_id": fid,
                                "module": "policy",
                                "batch_id": "",
                                "category": "POLICY_VARIATION",
                                "rule_id": p["id"],
                                "title": f"{p['payer']} vs. {comp['baseline_payer']} · {svc}",
                                "summary": "; ".join(p["variations"]),
                                "source": f"Policy v{p['version']} · {p['source_section']}",
                                "priority_score": prio,
                                "priority_label": _priority_label(prio),
                                "provenance": p["provenance"],
                            })
                for rf in risk_store.latest().get("findings", [])[:2000]:
                    if rf["priority"] == "High":
                        prio = weights["risk_high"]
                    elif rf["category"] == "STATISTICAL_ANOMALY":
                        prio = weights["risk_statistical"]
                    else:
                        prio = weights["risk_other"]
                    base_items.append({
                        "item_id": rf["id"],
                        "module": "risk",
                        "batch_id": "",
                        "category": rf.get("category", "RISK"),
                        "rule_id": rf.get("ms_drg", ""),
                        "title": f"{rf['hospital_name']} · MS-DRG {rf['ms_drg']} ({rf['category']})",
                        "summary": rf["reason"],
                        "source": ", ".join(rf.get("methods") or []),
                        "priority_score": prio,
                        "priority_label": _priority_label(prio),
                        "provenance": rf["provenance"],
                    })

            # Pre-sort default priority order once!
            base_items.sort(key=lambda x: (-x["priority_score"], x["module"], x["item_id"]))
            if len(self._base_items_cache) > 8:
                self._base_items_cache.clear()
            self._base_items_cache[cache_key] = base_items

        # Overlay LIVE SQLite review state every call (never stale dispositions/statuses!)
        overrides = self.states()
        if not overrides:
            return [dict(i, status="Open", disposition="Unreviewed", assignee="", reviewer=None, comment="", updated_at=None)
                    for i in base_items]
        items = []
        for i in base_items:
            ov = overrides.get(i["item_id"])
            if ov:
                items.append(dict(
                    i,
                    status=ov["status"],
                    disposition=ov["disposition"],
                    assignee=ov["assignee"],
                    reviewer=ov["reviewer"],
                    comment=ov["comment"],
                    updated_at=ov["updated_at"],
                ))
            else:
                items.append(dict(i, status="Open", disposition="Unreviewed", assignee="", reviewer=None, comment="", updated_at=None))
        return items

    def build_queue(
        self,
        workspace,
        policy_store,
        risk_store,
        module_filter: str = "",
        status_filter: str = "",
        limit: int = DEFAULT_PAGE_SIZE,
        disposition_filter: str = "",
        query: str = "",
        sort: str = "priority_desc",
        page: int = 0,
        page_size: int | None = None,
        batch_id: str = "",
        max_batches: int = 5,
        findings_per_batch: int = 500,
    ) -> dict:
        eff_size = min(MAX_PAGE_SIZE, max(1, int(page_size if page_size is not None else limit)))
        eff_page = max(0, int(page))
        eff_sort = sort if sort in VALID_SORTS else "priority_desc"

        items = self._collect_items(
            workspace, policy_store, risk_store,
            batch_id=batch_id, max_batches=max_batches, findings_per_batch=findings_per_batch,
        )

        # Compute global filter-free module/status counts on selected scope before slicing
        if module_filter:
            items = [i for i in items if i["module"] == module_filter]
        if status_filter:
            items = [i for i in items if i["status"] == status_filter]
        if disposition_filter:
            items = [i for i in items if i["disposition"] == disposition_filter]
        q_norm = (query or "").strip().casefold()
        if q_norm:
            items = [
                i for i in items
                if q_norm in i["item_id"].casefold()
                or q_norm in i["title"].casefold()
                or q_norm in i["summary"].casefold()
                or q_norm in (i.get("rule_id") or "").casefold()
                or q_norm in (i.get("assignee") or "").casefold()
            ]

        if eff_sort == "priority_asc":
            items.sort(key=lambda x: (x["priority_score"], x["module"], x["item_id"]))
        elif eff_sort == "updated_desc":
            items.sort(key=lambda x: (x["updated_at"] or "", x["priority_score"], x["item_id"]), reverse=True)
        elif eff_sort == "module_asc":
            items.sort(key=lambda x: (x["module"], -x["priority_score"], x["item_id"]))
        else:
            items.sort(key=lambda x: (-x["priority_score"], x["module"], x["item_id"]))

        counts_by_mod: dict[str, int] = {}
        counts_by_status: dict[str, int] = {}
        counts_by_disp: dict[str, int] = {}
        for i in items:
            counts_by_mod[i["module"]] = counts_by_mod.get(i["module"], 0) + 1
            counts_by_status[i["status"]] = counts_by_status.get(i["status"], 0) + 1
            counts_by_disp[i["disposition"]] = counts_by_disp.get(i["disposition"], 0) + 1

        total = len(items)
        start = eff_page * eff_size
        page_items = items[start:start + eff_size]
        total_pages = (total + eff_size - 1) // eff_size if total else 0

        return {
            "total": total,
            "page": eff_page,
            "page_size": eff_size,
            "total_pages": total_pages,
            "sort": eff_sort,
            "by_module": counts_by_mod,
            "by_status": counts_by_status,
            "by_disposition": counts_by_disp,
            "items": page_items,
            "recent_history": self.history(25),
            "statuses": list(VALID_STATUSES),
            "dispositions": list(VALID_DISPOSITIONS),
            "priority_weights": self.priority_weights(),
            "methodology": "Transparent configurable rule-based heuristic priority (0-100). Not a fraud probability.",
        }

    def export_csv(self, items: list[dict], include_feedback: bool = False) -> bytes:
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\r\n")
        cols = [
            "item_id", "module", "batch_id", "category", "rule_id",
            "priority_label", "priority_score", "status", "disposition",
            "assignee", "title", "summary", "source", "provenance",
            "reviewer", "comment", "updated_at",
        ] if include_feedback else [
            "item_id", "module", "priority_label", "priority_score", "status",
            "disposition", "title", "summary", "source", "provenance", "reviewer", "comment",
        ]
        w.writerow(cols)
        for item in items:
            w.writerow([_safe_csv_cell(item.get(c)) for c in cols])
        return buf.getvalue().encode("utf-8")

    def render_printable_report(self, queue: dict, platform_info: dict) -> bytes:
        """Render a clean branded printable HTML report (browser Save-as-PDF ready)."""
        esc = html.escape
        rows_html = "".join(
            f"<tr><td>{esc(i['module'].upper())}</td><td><strong>{esc(i['priority_label'])} ({i['priority_score']})</strong></td>"
            f"<td>{esc(i['status'])}<br><small>{esc(i.get('disposition', 'Unreviewed'))} · {esc(i['reviewer'] or '')} {esc(i['comment'])}</small></td>"
            f"<td>{esc(i['title'])}<br><small>{esc(i['summary'])}</small></td>"
            f"<td>{esc(i['source'])}</td><td>{esc(i['provenance'])}</td></tr>"
            for i in queue["items"][:120]
        )
        doc = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>VeriNexxa Unified Audit Report</title>
<style>
body{{font-family:'Segoe UI',Inter,system-ui,sans-serif;color:#17283b;margin:28px;line-height:1.45}}
header{{display:flex;justify-content:space-between;align-items:center;border-bottom:3px solid #08746d;padding-bottom:14px;margin-bottom:20px}}
h1{{margin:0;color:#0c1d31;font-size:24px}} small{{color:#546781}}
.meta{{background:#f3f6fa;padding:12px 16px;border-radius:8px;margin-bottom:18px;font-size:13px}}
table{{width:100%;border-collapse:collapse;font-size:12px}}
th{{background:#0c1d31;color:#fff;text-align:left;padding:8px}} td{{border-bottom:1px solid #dce5ed;padding:8px;vertical-align:top}}
footer{{margin-top:24px;font-size:11px;color:#546781;border-top:1px solid #dce5ed;padding-top:10px}}
@media print{{button{{display:none}}}}
</style></head><body>
<header><div><h1>VeriNexxa — Unified Audit &amp; Compliance Report</h1>
<small>Turning Complex Data into Trusted Decisions · Enterprise Payment Integrity Platform</small></div>
<button id="report-print" type="button" style="padding:8px 14px;background:#08746d;color:#fff;border:0;border-radius:6px;cursor:pointer">Print / Save PDF</button></header>
<script src="/report-print.js" defer></script>
<div class="meta"><strong>Generated:</strong> {esc(_now())} &nbsp;|&nbsp;
<strong>Total review leads:</strong> {queue['total']} &nbsp;|&nbsp;
<strong>Modules:</strong> {esc(json.dumps(queue['by_module']))} &nbsp;|&nbsp;
<strong>Dispositions:</strong> {esc(json.dumps(queue.get('by_disposition', {})))} &nbsp;|&nbsp;
<strong>Scope:</strong> {esc(platform_info.get('scope', 'Synthetic demo + verified official CMS MUE summary'))}</div>
<p><small><strong>Methodology &amp; Disclaimer:</strong> {esc(queue['methodology'])} Findings are leads for human review, never accusations or automatic denials.</small></p>
<table><thead><tr><th>Module</th><th>Priority</th><th>Status / Disposition</th><th>Finding &amp; Rationale</th><th>Source / Version</th><th>Provenance</th></tr></thead>
<tbody>{rows_html or '<tr><td colspan="6">No findings match the current filter.</td></tr>'}</tbody></table>
<footer>VeriNexxa Healthcare Intelligence &amp; Payment Integrity Platform · Generated locally · Public &amp; synthetic data only</footer>
</body></html>"""
        return doc.encode("utf-8")
