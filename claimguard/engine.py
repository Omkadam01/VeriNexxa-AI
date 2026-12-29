"""Deterministic batch review of public practitioner coding edits."""
from dataclasses import dataclass
import re

import numpy as np
import pandas as pd

from .model import CLAIM, CODE, DAILY, FINDINGS, MODIFIERS
from .registry import Snapshot

MAX_UNITS = 1_000_000
PRIMARY = ["claim_id", "line_id"]
EXCEPTION = r"(?:^|\|)(?:59|XE|XP|XS|XU)(?:\||$)"
MOD_25 = r"(?:^|\|)25(?:\||$)"
EM = r"^99[234]\d{2}$"

_CODE_RE = re.compile(CODE)
_MODIFIERS_RE = re.compile(MODIFIERS)
_UNITS_RE = re.compile(r"[0-9]{1,7}")
_DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_EXCEPTION_RE = re.compile(EXCEPTION)
_MOD_25_RE = re.compile(MOD_25)
_EM_RE = re.compile(EM)
_NAT_NS = np.iinfo(np.int64).min
_INF_NS = np.iinfo(np.int64).max

_PTP_REASON_0 = "A same-day column-one code is present. This pair disallows modifier exceptions."
_PTP_REASON_1 = "A same-day column-one code is present with no supported documented exception."
_PTP_ACTION = "Review code pairing, encounter context and supporting documentation."
_MUE_ACTIONS = {
    1: "Review reported units and line coding.",
    2: "Review coding against the date-of-service policy limit.",
    3: "Review coding and medical-necessity documentation for potential reconsideration.",
}


def read_claims(source, **options) -> pd.DataFrame:
    return pd.read_csv(source, dtype=object, keep_default_na=False, encoding="utf-8-sig", **options)


def _extract_strings(raw: pd.DataFrame, name: str, n: int) -> list[str]:
    if name not in raw:
        return [""] * n
    s = raw[name]
    if s.dtype == object or pd.api.types.is_string_dtype(s.dtype):
        vals = s.tolist()
        # Fast path when already pure Python strings (standard CSV path)
        if all(type(v) is str for v in vals[:64]):
            try:
                return [v.strip() for v in vals]
            except AttributeError:
                pass
    else:
        vals = s.tolist()
    out = [""] * n
    for i, v in enumerate(vals):
        t = type(v)
        if t is str:
            out[i] = v.strip()
        elif v is None or v is pd.NA or v is pd.NaT or (isinstance(v, (float, np.floating)) and np.isnan(v)):
            continue
        elif t is bool or t is np.bool_:
            out[i] = "True" if v else "False"
        else:
            out[i] = str(v).strip()
    return out


def _duplicate_mask(claims: list[str], lines: list[str], n: int) -> np.ndarray:
    mask = np.zeros(n, dtype=bool)
    first_seen: dict[tuple[str, str], int] = {}
    has_dup = False
    for i, pair in enumerate(zip(claims, lines)):
        if not pair[0] or not pair[1]:
            continue
        prev = first_seen.get(pair)
        if prev is None:
            first_seen[pair] = i
        else:
            mask[prev] = True
            mask[i] = True
            has_dup = True
    return mask if has_dup else np.zeros(n, dtype=bool)


def normalize(raw: pd.DataFrame) -> pd.DataFrame:
    n = len(raw)
    if n == 0:
        return pd.DataFrame({
            "row": np.empty(0, dtype=np.int64),
            **{name: pd.Series(dtype="string") for name in (
                "claim_id", "line_id", "provider_id", "beneficiary_id", "code", "modifiers", "quarter"
            )},
            "service_date": pd.Series(dtype="datetime64[ns]"),
            "units": pd.Series(dtype="Int64"),
            "modifier_documented": np.empty(0, dtype=bool),
            "issue": np.empty(0, dtype=object),
        })

    cols = {name: _extract_strings(raw, name, n) for name in CLAIM}

    # Normalize modifier_documented via unique map
    doc_raw = cols["modifier_documented"]
    doc_uniq = set(doc_raw)
    doc_bool_map = {v: (v.lower() == "true") for v in doc_uniq}
    doc_ok_set = {v for v in doc_uniq if v.lower() in ("true", "false", "")}
    doc_bool = np.asarray([doc_bool_map[v] for v in doc_raw], dtype=bool)
    doc_invalid = (len(doc_ok_set) != len(doc_uniq)) and np.asarray(
        [v not in doc_ok_set for v in doc_raw], dtype=bool
    )

    # Normalize units via unique map -> Int64 nullable array
    units_raw = cols["units"]
    units_uniq = set(units_raw)
    units_map = {v: int(v) for v in units_uniq if _UNITS_RE.fullmatch(v)}
    all_units_parsed = len(units_map) == len(units_uniq)
    if all_units_parsed:
        units_i64 = np.asarray([units_map[v] for v in units_raw], dtype=np.int64)
        units_na = np.zeros(n, dtype=bool)
        units_invalid = (units_i64 < 1) | (units_i64 > MAX_UNITS)
    else:
        units_i64 = np.empty(n, dtype=np.int64)
        units_na = np.zeros(n, dtype=bool)
        units_invalid = np.zeros(n, dtype=bool)
        for i, v in enumerate(units_raw):
            val = units_map.get(v)
            if val is None:
                units_i64[i] = 0
                units_na[i] = True
                units_invalid[i] = True
            else:
                units_i64[i] = val
                if val < 1 or val > MAX_UNITS:
                    units_invalid[i] = True
    units_arr = pd.arrays.IntegerArray(units_i64, mask=units_na)

    # Normalize service_date and quarter via unique map -> datetime64[ns]
    date_raw = cols["service_date"]
    d_uniq = list(set(date_raw))
    d_cand = [v for v in d_uniq if _DATE_RE.fullmatch(v)]
    d_parsed = pd.to_datetime(d_cand, format="%Y-%m-%d", errors="coerce") if d_cand else []
    date_ns_map: dict[str, int] = {}
    quarter_map: dict[str, str | None] = {}
    for v, ts in zip(d_cand, d_parsed):
        if pd.isna(ts):
            continue
        try:
            date_ns_map[v] = int(ts.value)
        except OverflowError:
            continue
        quarter_map[v] = f"{ts.year:04d}Q{(ts.month - 1) // 3 + 1}"
    if len(date_ns_map) == len(d_uniq):
        date_ns = np.asarray([date_ns_map[v] for v in date_raw], dtype=np.int64)
        date_invalid = None
    else:
        date_ns = np.asarray([date_ns_map.get(v, _NAT_NS) for v in date_raw], dtype=np.int64)
        date_invalid = date_ns == _NAT_NS
    quarter_list = [quarter_map.get(v) for v in date_raw]

    # Uppercase code & modifiers via unique maps
    code_raw = cols["code"]
    code_uniq = set(code_raw)
    code_up_map = {v: v.upper() for v in code_uniq}
    code_valid_set = {up for up in code_up_map.values() if _CODE_RE.fullmatch(up)}
    if all(k == v for k, v in code_up_map.items()):
        code_list = code_raw
    else:
        code_list = [code_up_map[v] for v in code_raw]
    code_invalid = (len(code_valid_set) != len(set(code_up_map.values()))) and np.asarray(
        [v not in code_valid_set for v in code_list], dtype=bool
    )

    mod_raw = cols["modifiers"]
    mod_uniq = set(mod_raw)
    mod_up_map = {v: v.upper() for v in mod_uniq}
    mod_valid_set = {up for up in mod_up_map.values() if up == "" or _MODIFIERS_RE.fullmatch(up)}
    if all(k == v for k, v in mod_up_map.items()):
        mod_list = mod_raw
    else:
        mod_list = [mod_up_map[v] for v in mod_raw]
    mod_invalid = (len(mod_valid_set) != len(set(mod_up_map.values()))) and np.asarray(
        [v not in mod_valid_set for v in mod_list], dtype=bool
    )

    # Empty identifier checks
    defects: list[tuple[np.ndarray, str]] = []
    for key in ("claim_id", "line_id", "provider_id", "beneficiary_id"):
        col_vals = cols[key]
        if "" in col_vals:
            m = np.asarray([not v for v in col_vals], dtype=bool)
            defects.append((m, f"Missing {key}"))
    if date_invalid is not None and date_invalid.any():
        defects.append((date_invalid, "Missing or invalid service_date"))
    if code_invalid is not False and code_invalid.any():
        defects.append((code_invalid, "Invalid code"))
    if units_invalid.any():
        defects.append((units_invalid, "Invalid units"))
    if mod_invalid is not False and mod_invalid.any():
        defects.append((mod_invalid, "Invalid modifiers"))
    if doc_invalid is not False and doc_invalid.any():
        defects.append((doc_invalid, "Invalid modifier_documented"))
    dup_mask = _duplicate_mask(cols["claim_id"], cols["line_id"], n)
    if dup_mask.any():
        defects.append((dup_mask, "Duplicate claim-line ID"))

    issues = np.full(n, "", dtype=object)
    if defects:
        has_issue = np.zeros(n, dtype=bool)
        for mask, message in defects:
            idx = np.flatnonzero(mask)
            for i in idx:
                if has_issue[i]:
                    issues[i] = issues[i] + "; " + message
                else:
                    issues[i] = message
                    has_issue[i] = True

    return pd.DataFrame({
        "row": np.arange(n, dtype=np.int64),
        "claim_id": cols["claim_id"],
        "line_id": cols["line_id"],
        "provider_id": cols["provider_id"],
        "beneficiary_id": cols["beneficiary_id"],
        "service_date": date_ns.view("datetime64[ns]"),
        "code": code_list,
        "units": units_arr,
        "modifiers": mod_list,
        "modifier_documented": doc_bool,
        "issue": issues,
        "quarter": quarter_list,
    })


def finding(frame, **values):
    if frame.empty:
        return pd.DataFrame(columns=FINDINGS)
    result = frame.reindex(columns=FINDINGS)
    for key, value in values.items():
        result[key] = value
    return result


def _build_findings_frame(lines: pd.DataFrame, pos: np.ndarray, **overrides) -> pd.DataFrame:
    if len(pos) == 0:
        return pd.DataFrame(columns=FINDINGS)
    data = {}
    for col in FINDINGS:
        if col in overrides:
            data[col] = overrides[col]
        elif col in lines.columns:
            val = lines[col].to_numpy()
            data[col] = val[pos]
        else:
            data[col] = np.full(len(pos), None, dtype=object)
    return pd.DataFrame(data, columns=FINDINGS)


def _partition_index(lines: pd.DataFrame):
    """Build reusable integer encounter/code keys and CSR line groups for one quarter partition."""
    m = len(lines)
    prov = lines["provider_id"].to_numpy()
    bene = lines["beneficiary_id"].to_numpy()
    date_ns = lines["service_date"].to_numpy(dtype="datetime64[ns]").view(np.int64)
    codes = lines["code"].to_numpy()

    code_to_id: dict[str, int] = {}
    code_names: list[str] = []
    code_id = np.empty(m, dtype=np.int64)
    for i, c in enumerate(codes):
        cid = code_to_id.get(c)
        if cid is None:
            cid = len(code_names)
            code_to_id[c] = cid
            code_names.append(c)
        code_id[i] = cid
    n_codes = max(1, len(code_names))

    enc_map: dict[tuple, int] = {}
    enc_dates_list: list[int] = []
    enc_id = np.empty(m, dtype=np.int64)
    for i, k in enumerate(zip(prov, bene, date_ns)):
        eid = enc_map.get(k)
        if eid is None:
            eid = len(enc_dates_list)
            enc_map[k] = eid
            enc_dates_list.append(int(k[2]))
        enc_id[i] = eid
    enc_dates = np.asarray(enc_dates_list, dtype=np.int64)

    pair_keys = enc_id * n_codes + code_id
    order = np.argsort(pair_keys, kind="mergesort")
    sorted_keys = pair_keys[order]
    uniq_keys, starts, counts = np.unique(sorted_keys, return_index=True, return_counts=True)
    # Inverse index mapping each row in lines -> index in uniq_keys
    inv = np.empty(m, dtype=np.int64)
    inv[order] = np.repeat(np.arange(len(uniq_keys), dtype=np.int64), counts)

    return {
        "n": m,
        "code_to_id": code_to_id,
        "code_names": code_names,
        "code_id": code_id,
        "n_codes": n_codes,
        "enc_id": enc_id,
        "enc_dates": enc_dates,
        "order": order,
        "uniq_keys": uniq_keys,
        "starts": starts,
        "counts": counts,
        "inv": inv,
    }


def _documented_mask(lines: pd.DataFrame) -> np.ndarray:
    m = len(lines)
    doc = lines["modifier_documented"].to_numpy(dtype=bool)
    if not doc.any():
        return np.zeros(m, dtype=bool)
    mods = lines["modifiers"].to_numpy()
    codes = lines["code"].to_numpy()
    mod_uniq = set(mods)
    distinct = {v for v in mod_uniq if v and _EXCEPTION_RE.search(v)}
    mod25 = {v for v in mod_uniq if v and _MOD_25_RE.search(v)}
    if not distinct and not mod25:
        return np.zeros(m, dtype=bool)
    result = np.zeros(m, dtype=bool)
    if distinct:
        for i in np.flatnonzero(doc):
            if mods[i] in distinct:
                result[i] = True
    if mod25:
        em = {v for v in set(codes) if v and _EM_RE.fullmatch(v)}
        if em:
            for i in np.flatnonzero(doc):
                if not result[i] and mods[i] in mod25 and codes[i] in em:
                    result[i] = True
    return result


def _ptp_fast(lines: pd.DataFrame, rules_or_table, version: str, ctx: dict) -> pd.DataFrame:
    # Support passing either a Rules object (with optional code_one index) or a raw DataFrame
    if hasattr(rules_or_table, "_timeline"):
        table = rules_or_table._timeline
        index_cache = getattr(rules_or_table, "_ptp_code_index", None)
    else:
        table = rules_or_table
        index_cache = None

    if table.empty or ctx["n"] == 0:
        return pd.DataFrame(columns=FINDINGS)

    code_to_id = ctx["code_to_id"]
    # Fast filter using code_one index for large CMS tables
    if index_cache is not None:
        idx_arrays = [index_cache[c] for c in code_to_id if c in index_cache]
        if not idx_arrays:
            return pd.DataFrame(columns=FINDINGS)
        row_ids = np.concatenate(idx_arrays)
        c2_col = table["code_two"].to_numpy()
        matched_rows = [int(r) for r in row_ids if c2_col[r] in code_to_id]
        if not matched_rows:
            return pd.DataFrame(columns=FINDINGS)
        sub = table.iloc[matched_rows]
    else:
        c1_all = table["code_one"].to_numpy()
        c2_all = table["code_two"].to_numpy()
        matched_rows = [i for i in range(len(table)) if c1_all[i] in code_to_id and c2_all[i] in code_to_id]
        if not matched_rows:
            return pd.DataFrame(columns=FINDINGS)
        sub = table.iloc[matched_rows]

    n_codes = ctx["n_codes"]
    uniq_keys = ctx["uniq_keys"]
    n_uniq = len(uniq_keys)
    starts = ctx["starts"]
    counts = ctx["counts"]
    order = ctx["order"]
    enc_dates = ctx["enc_dates"]

    documented = _documented_mask(lines)
    unexcepted_sorted = ~documented[order]
    key_unex = np.logical_or.reduceat(unexcepted_sorted, starts)

    # Group uniq_keys by code_id for O(1) lookup of all encounters containing each code_one
    uniq_codes = uniq_keys % n_codes
    uniq_encs = uniq_keys // n_codes
    c_order = np.argsort(uniq_codes, kind="mergesort")
    sc = uniq_codes[c_order]
    u_c, c_starts, c_counts = np.unique(sc, return_index=True, return_counts=True)
    enc_by_code = {int(u_c[j]): uniq_encs[c_order[c_starts[j]:c_starts[j] + c_counts[j]]] for j in range(len(u_c))}
    unex_by_code = {int(u_c[j]): key_unex[c_order[c_starts[j]:c_starts[j] + c_counts[j]]] for j in range(len(u_c))}

    c1_arr = sub["code_one"].to_numpy()
    c2_arr = sub["code_two"].to_numpy()
    eff_arr = sub["effective"].to_numpy(dtype="datetime64[ns]").view(np.int64)
    del_arr = sub["deleted"].to_numpy(dtype="datetime64[ns]").view(np.int64)
    ind_arr = sub["indicator"].to_numpy(dtype=np.int64)
    src_arr = sub["source"].to_numpy()

    out_pos = []
    out_c1 = []
    out_c2 = []
    out_rid = []
    out_ind = []
    out_src = []
    out_reason = []

    for r in range(len(sub)):
        c1_str = c1_arr[r]
        c1_id = code_to_id[c1_str]
        e1 = enc_by_code.get(c1_id)
        if e1 is None:
            continue
        eff_ns = int(eff_arr[r])
        del_ns = int(del_arr[r])
        if del_ns == _NAT_NS:
            del_ns = _INF_NS
        d1 = enc_dates[e1]
        ok_date = (d1 >= eff_ns) & (d1 < del_ns)
        if not ok_date.any():
            continue
        e1 = e1[ok_date]
        u1 = unex_by_code[c1_id][ok_date]
        c2_str = c2_arr[r]
        c2_id = code_to_id[c2_str]
        target = e1 * n_codes + c2_id
        idx = np.searchsorted(uniq_keys, target)
        in_bounds = idx < n_uniq
        if not in_bounds.any():
            continue
        idx_safe = np.where(in_bounds, idx, 0)
        hit = in_bounds & (uniq_keys[idx_safe] == target)
        if not hit.any():
            continue
        g_idx = idx_safe[hit]
        u_hit = u1[hit]
        ind_val = int(ind_arr[r])
        src_val = src_arr[r]

        # Expand matched (enc, c2) groups to individual line positions
        # Fast path when all counts == 1 (very common!)
        g_counts = counts[g_idx]
        if (g_counts == 1).all():
            cand_pos = order[starts[g_idx]]
            if ind_val != 0:
                keep = u_hit & ~documented[cand_pos]
                if not keep.any():
                    continue
                cand_pos = cand_pos[keep]
        else:
            g_starts = starts[g_idx]
            # Expand each group cleanly
            expanded_pos = np.concatenate([order[s:s + c] for s, c in zip(g_starts, g_counts)])
            if ind_val != 0:
                expanded_u = np.repeat(u_hit, g_counts)
                keep = expanded_u & ~documented[expanded_pos]
                if not keep.any():
                    continue
                cand_pos = expanded_pos[keep]
            else:
                cand_pos = expanded_pos

        k = len(cand_pos)
        out_pos.append(cand_pos)
        out_c1.append(np.full(k, c1_str, dtype=object))
        out_c2.append(np.full(k, c2_str, dtype=object))
        out_rid.append(np.full(k, f"PTP:{c1_str}:{c2_str}", dtype=object))
        out_ind.append(np.full(k, ind_val, dtype=np.int64))
        out_src.append(np.full(k, src_val, dtype=object))
        out_reason.append(np.full(k, _PTP_REASON_0 if ind_val == 0 else _PTP_REASON_1, dtype=object))

    if not out_pos:
        return pd.DataFrame(columns=FINDINGS)

    pos = np.concatenate(out_pos)
    total = len(pos)
    return _build_findings_frame(
        lines,
        pos,
        category=np.full(total, "PTP", dtype=object),
        source=np.concatenate(out_src),
        version=np.full(total, version, dtype=object),
        rule_id=np.concatenate(out_rid),
        related_code=np.concatenate(out_c1),
        indicator=pd.array(np.concatenate(out_ind), dtype="Int64"),
        observed_units=pd.array(np.full(total, pd.NA, dtype=object), dtype="Int64"),
        unit_limit=pd.array(np.full(total, pd.NA, dtype=object), dtype="Int64"),
        reason=np.concatenate(out_reason),
        review_action=np.full(total, _PTP_ACTION, dtype=object),
    )


def _mue_fast(lines: pd.DataFrame, table: pd.DataFrame, version: str, ctx: dict) -> pd.DataFrame:
    if table.empty or ctx["n"] == 0:
        return pd.DataFrame(columns=FINDINGS)

    code_to_id = ctx["code_to_id"]
    n_codes = ctx["n_codes"]
    t_code = table["code"].to_numpy()
    t_lim = table["limit"].to_numpy(dtype=np.int64)
    t_mai = table["mai"].to_numpy(dtype=np.int64)
    t_src = table["source"].to_numpy()

    lim_by_id = np.full(n_codes, -1, dtype=np.int64)
    mai_by_id = np.zeros(n_codes, dtype=np.int64)
    src_by_id = np.full(n_codes, "", dtype=object)
    any_match = False
    for i in range(len(table)):
        cid = code_to_id.get(t_code[i])
        if cid is not None:
            lim_by_id[cid] = t_lim[i]
            mai_by_id[cid] = t_mai[i]
            src_by_id[cid] = t_src[i]
            any_match = True
    if not any_match:
        return pd.DataFrame(columns=FINDINGS)

    code_id = ctx["code_id"]
    row_lim = lim_by_id[code_id]
    has_rule = row_lim >= 0
    if not has_rule.any():
        return pd.DataFrame(columns=FINDINGS)

    row_mai = mai_by_id[code_id]
    units_i64 = lines["units"].to_numpy(dtype=np.int64, na_value=0)
    obs = units_i64.copy()

    # For MAI 2 and 3, aggregate units across complete provider/beneficiary/date/code cohort
    daily_mask = has_rule & (row_mai != 1)
    if daily_mask.any():
        order = ctx["order"]
        starts = ctx["starts"]
        key_sum = np.add.reduceat(units_i64[order], starts)
        daily_idx = np.flatnonzero(daily_mask)
        obs[daily_idx] = key_sum[ctx["inv"][daily_idx]]

    over_mask = has_rule & (obs > row_lim)
    if not over_mask.any():
        return pd.DataFrame(columns=FINDINGS)

    pos = np.flatnonzero(over_mask)
    total = len(pos)
    o_obs = obs[pos]
    o_lim = row_lim[pos]
    o_mai = row_mai[pos]
    o_src = src_by_id[code_id[pos]]
    code_names = ctx["code_names"]
    rule_id_by_cid = [f"MUE:{c}" for c in code_names]
    o_rid = np.asarray([rule_id_by_cid[c] for c in code_id[pos]], dtype=object)

    reason_cache: dict[tuple[int, int, int], str] = {}
    reasons = np.empty(total, dtype=object)
    actions = np.empty(total, dtype=object)
    for j in range(total):
        oi = int(o_obs[j])
        li = int(o_lim[j])
        mi = int(o_mai[j])
        key = (oi, mi == 1, li)
        text = reason_cache.get(key)
        if text is None:
            scope = "claim-line" if mi == 1 else "provider/beneficiary same-day"
            text = f"{oi} units exceed the {scope} limit of {li}."
            reason_cache[key] = text
        reasons[j] = text
        actions[j] = _MUE_ACTIONS[mi]

    return _build_findings_frame(
        lines,
        pos,
        category=np.full(total, "MUE", dtype=object),
        source=o_src,
        version=np.full(total, version, dtype=object),
        rule_id=o_rid,
        related_code=np.full(total, None, dtype=object),
        indicator=pd.array(o_mai, dtype="Int64"),
        observed_units=pd.array(o_obs, dtype="Int64"),
        unit_limit=pd.array(o_lim, dtype="Int64"),
        reason=reasons,
        review_action=actions,
    )


def ptp_review(lines, table, version):
    if table.empty or lines.empty:
        return pd.DataFrame(columns=FINDINGS)
    return _ptp_fast(lines, table, version, _partition_index(lines))


def mue_review(lines, table, version):
    if table.empty or lines.empty:
        return pd.DataFrame(columns=FINDINGS)
    return _mue_fast(lines, table, version, _partition_index(lines))


def custom_findings(lines, rules):
    result = []
    for rule in rules:
        matches = lines.loc[
            lines["code"].eq(rule["code"])
            & lines["service_date"].ge(pd.Timestamp(rule["effective"]))
            & lines["service_date"].lt(pd.Timestamp(rule["expires"]))
        ]
        if rule["kind"] == "same_day_pair":
            paired = lines.loc[lines["code"].eq(rule["other_code"]), DAILY].drop_duplicates()
            matches = matches.merge(paired, on=DAILY)
        else:
            matches = matches[matches["units"].gt(rule["limit"])]
        if not matches.empty:
            result.append(finding(
                matches,
                category="CUSTOM",
                source="Local rule studio",
                version=str(rule["revision"]),
                rule_id=f"CUSTOM:{rule['id']}",
                related_code=rule.get("other_code"),
                observed_units=matches["units"] if rule["kind"] == "line_units" else None,
                unit_limit=rule.get("limit"),
                reason=rule["description"],
                review_action="Review under the approved local rule policy.",
            ))
    return result


@dataclass
class Result:
    generation: int
    lines: pd.DataFrame
    findings: pd.DataFrame

    def counts(self):
        claims_col = self.lines["claim_id"]
        non_empty = claims_col.to_numpy() != ""
        unique_claims = len(set(claims_col.to_numpy()[non_empty])) if non_empty.any() else 0
        return {
            "lines": len(self.lines),
            "claims": int(unique_claims),
            "findings": len(self.findings),
            "status": {str(k): int(v) for k, v in self.lines["status"].value_counts().items()},
            "edits": {str(k): int(v) for k, v in self.findings["category"].value_counts().items()},
        }


def validate(raw: pd.DataFrame, snapshot: Snapshot, custom=()) -> Result:
    return evaluate(normalize(raw), snapshot, custom)


def evaluate(lines: pd.DataFrame, snapshot: Snapshot, custom=()) -> Result:
    n = len(lines)
    if n == 0:
        empty_lines = lines.assign(coverage=pd.Series(dtype="string"), status=pd.Series(dtype="string"))
        return Result(snapshot.generation, empty_lines, pd.DataFrame(columns=FINDINGS))

    invalid = lines["issue"].to_numpy() != ""
    q_arr = lines["quarter"].to_numpy()
    known_quarters = snapshot.quarters
    missing = np.fromiter((q not in known_quarters for q in q_arr), dtype=bool, count=n)
    missing_clean = missing & ~invalid

    hits = []
    if invalid.any():
        pos = np.flatnonzero(invalid)
        total = len(pos)
        hits.append(_build_findings_frame(
            lines, pos,
            category=np.full(total, "DATA_QUALITY", dtype=object),
            source=np.full(total, "Input validation", dtype=object),
            version=np.full(total, None, dtype=object),
            rule_id=np.full(total, "DQ", dtype=object),
            related_code=np.full(total, None, dtype=object),
            indicator=pd.array(np.full(total, pd.NA, dtype=object), dtype="Int64"),
            observed_units=pd.array(np.full(total, pd.NA, dtype=object), dtype="Int64"),
            unit_limit=pd.array(np.full(total, pd.NA, dtype=object), dtype="Int64"),
            reason=lines["issue"].to_numpy()[pos],
            review_action=np.full(total, "Correct or deduplicate the synthetic claim line and resubmit the encounter.", dtype=object),
        ))
    if missing_clean.any():
        pos = np.flatnonzero(missing_clean)
        total = len(pos)
        hits.append(_build_findings_frame(
            lines, pos,
            category=np.full(total, "NO_VERSION", dtype=object),
            source=np.full(total, "Quarter registry", dtype=object),
            version=np.full(total, None, dtype=object),
            rule_id=np.full(total, "REGISTRY", dtype=object),
            related_code=np.full(total, None, dtype=object),
            indicator=pd.array(np.full(total, pd.NA, dtype=object), dtype="Int64"),
            observed_units=pd.array(np.full(total, pd.NA, dtype=object), dtype="Int64"),
            unit_limit=pd.array(np.full(total, pd.NA, dtype=object), dtype="Int64"),
            reason=np.full(total, "No rule snapshot is loaded for this service quarter.", dtype=object),
            review_action=np.full(total, "Load the applicable quarter and replay this encounter.", dtype=object),
        ))

    avail_mask = ~(invalid | missing)
    if avail_mask.any():
        avail_pos = np.flatnonzero(avail_mask)
        avail_q = q_arr[avail_pos]
        seen_q = list(dict.fromkeys(avail_q))
        for q in seen_q:
            rules = known_quarters[q]
            part_pos = avail_pos if len(seen_q) == 1 else avail_pos[avail_q == q]
            part = lines.iloc[part_pos]
            ctx = _partition_index(part)
            ptp_hit = _ptp_fast(part, rules, rules.version, ctx)
            if not ptp_hit.empty:
                hits.append(ptp_hit)
            mue_hit = _mue_fast(part, rules._mue, rules.version, ctx)
            if not mue_hit.empty:
                hits.append(mue_hit)
        if custom:
            available = lines.iloc[avail_pos]
            hits.extend(custom_findings(available, custom))

    # Avoid pandas FutureWarning when concatenating frames with all-NA columns
    if not hits:
        findings = pd.DataFrame(columns=FINDINGS)
    elif len(hits) == 1:
        findings = hits[0].reset_index(drop=True)
    else:
        non_empty = [h for h in hits if not h.empty]
        combined = {
            col: pd.concat([h[col].astype(object) if h[col].isna().all() else h[col] for h in non_empty],
                           ignore_index=True)
            for col in FINDINGS
        }
        findings = pd.DataFrame(combined, columns=FINDINGS)

    flagged_mask = np.zeros(n, dtype=bool)
    if not findings.empty:
        f_cat = findings["category"].to_numpy()
        f_row = findings["row"].to_numpy(dtype=np.int64)
        adj_mask = (f_cat == "PTP") | (f_cat == "MUE") | (f_cat == "CUSTOM")
        if adj_mask.any():
            # Map row values back cleanly even if caller passed non-contiguous rows
            row_vals = lines["row"].to_numpy(dtype=np.int64)
            if np.array_equal(row_vals, np.arange(n, dtype=np.int64)):
                flagged_mask[f_row[adj_mask]] = True
            else:
                flagged_set = set(f_row[adj_mask].tolist())
                flagged_mask = np.fromiter((r in flagged_set for r in row_vals), dtype=bool, count=n)

    profile_map = {k: r.profile for k, r in known_quarters.items()}
    coverage = np.asarray([profile_map.get(q) for q in q_arr], dtype=object)
    status = np.full(n, "NO_EDIT", dtype=object)
    mue_only_mask = np.fromiter((c == "cms-mue" for c in coverage), dtype=bool, count=n)
    status[mue_only_mask] = "NO_PUBLIC_MUE_FLAG"
    status[flagged_mask] = "REVIEW"
    status[missing] = "NO_VERSION"
    status[invalid] = "INVALID"

    out_lines = lines.copy(deep=False)
    out_lines["coverage"] = coverage
    out_lines["status"] = status
    return Result(snapshot.generation, out_lines, findings)
