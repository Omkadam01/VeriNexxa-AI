"""Extended correctness, real CMS MUE reload, reference oracle, and Gemini hardening tests."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date
import io
import json
import os
from pathlib import Path
from threading import Event
from time import perf_counter
from urllib.error import HTTPError, URLError
import zipfile

import numpy as np
import pandas as pd
import pytest

from claimguard.accuracy import score
from claimguard.app import load_env
from claimguard.demo import demo_rules, seed, traffic
from claimguard.engine import evaluate, normalize, read_claims, validate
from claimguard.ingest import prepare_rules
from claimguard.model import CLAIM, MUE, PTP
from claimguard.registry import Registry, Rules
from claimguard import studio

HERE = Path(__file__).parent
ROOT = HERE.parent


def test_extended_expected_edits_suite():
    actual = score(HERE / "expected_claims_extended.csv", HERE / "expected_edits_extended.csv", seed(Registry()))
    assert actual["lines"] >= 200
    assert actual["true_positives"] >= 80
    assert actual["precision"] == 1.0, actual
    assert actual["recall"] == 1.0, actual
    assert actual["f1"] == 1.0, actual
    assert actual["false_positives"] == 0, actual
    assert actual["false_negatives"] == 0, actual
    assert actual["status_mismatches"] == 0, actual
    assert actual["all_finding_mismatches_including_diagnostics"] == 0, actual


def test_modifier_25_all_em_families_and_non_em():
    """Verify modifier 25 applies strictly to 992xx/993xx/994xx and never non-E/M codes."""
    base = date(2026, 10, 1)
    ptp = pd.DataFrame([
        ("36415", "99202", base, None, 1, "ref"),
        ("36415", "99285", base, None, 1, "ref"),
        ("36415", "99385", base, None, 1, "ref"),
        ("36415", "99401", base, None, 1, "ref"),
        ("36415", "99199", base, None, 1, "ref"),
        ("36415", "99500", base, None, 1, "ref"),
    ], columns=PTP)
    mue = pd.DataFrame([("36415", 5, 1, "ref")], columns=MUE)
    rules = Rules.create({"quarter": "2026Q4", "version": "test", "profile": "demo", "files": []}, ptp, mue)
    reg = Registry()
    reg.publish(rules)
    rows = []
    for i, (code, should_bypass) in enumerate([
        ("99202", True), ("99285", True), ("99385", True),
        ("99401", True), ("99199", False), ("99500", False),
    ]):
        rows.append((f"em-{i}", "1", "P1", f"B{i}", "2026-10-15", "36415", 1, "", False))
        rows.append((f"em-{i}", "2", "P1", f"B{i}", "2026-10-15", code, 1, "25", True))
    res = validate(pd.DataFrame(rows, columns=CLAIM), reg.pin())
    flagged_codes = set(res.findings.loc[res.findings["category"].eq("PTP"), "code"])
    assert flagged_codes == {"99199", "99500"}


def test_independent_python_reference_oracle():
    """Cross-check ClaimGuard engine against a naive pure-Python textbook adjudicator."""
    rng = np.random.default_rng(20261223)
    codes = ["A1001", "A1002", "A1003", "A1004", "A1005", "A1006", "A1007", "A1009", "99213", "0001U"]
    mods_pool = ["", "", "", "59", "XE", "XP", "XS", "XU", "25", "RT", "RT|59", "LT|25"]
    dates = ["2026-10-01", "2026-11-14", "2026-11-15", "2026-12-31", "2027-01-01", "2027-03-31"]
    rows = []
    for i in range(180):
        rows.append((
            f"C{i // 2}", f"L{i}",
            f"P{int(rng.integers(0, 3))}", f"B{int(rng.integers(0, 5))}",
            str(rng.choice(dates)), str(rng.choice(codes)),
            int(rng.integers(1, 5)), str(rng.choice(mods_pool)),
            bool(rng.integers(0, 2)),
        ))
    raw = pd.DataFrame(rows, columns=CLAIM)
    reg = seed(Registry())
    snap = reg.pin()
    actual = validate(raw, snap)

    # Naive pure-Python oracle derived directly from docs/ARCHITECTURE.md
    exc_mods = {"59", "XE", "XP", "XS", "XU"}
    expected_hits = set()
    by_enc = {}
    for idx, r in enumerate(rows):
        cid, lid, prov, bene, sdate, code, units, mods, doc = r
        parts = set(mods.split("|")) if mods else set()
        is_em = code.startswith(("992", "993", "994")) and len(code) == 5
        has_exc = bool(doc) and (bool(parts & exc_mods) or (is_em and "25" in parts))
        q = "2026Q4" if sdate < "2027-01-01" else "2027Q1"
        by_enc.setdefault((prov, bene, sdate, q), []).append((idx, code, units, has_exc))

    for (prov, bene, sdate, q), grp in by_enc.items():
        r_obj = snap.quarters[q]
        # PTP
        ptp_df = r_obj.ptp
        for pr in ptp_df.itertuples(index=False):
            if pr.indicator == 9:
                continue
            eff = pr.effective.strftime("%Y-%m-%d")
            dlt = None if pd.isna(pr.deleted) else pr.deleted.strftime("%Y-%m-%d")
            if not (sdate >= eff and (dlt is None or sdate < dlt)):
                continue
            c1_lines = [g for g in grp if g[1] == pr.code_one]
            c2_lines = [g for g in grp if g[1] == pr.code_two]
            if not c1_lines or not c2_lines:
                continue
            any_c1_unex = any(not g[3] for g in c1_lines)
            for idx2, _, _, exc2 in c2_lines:
                if pr.indicator == 0 or (any_c1_unex and not exc2):
                    expected_hits.add((idx2, f"PTP:{pr.code_one}:{pr.code_two}"))
        # MUE
        mue_map = {m.code: (int(m.limit), int(m.mai)) for m in r_obj.mue.itertuples(index=False)}
        daily_sums = {}
        for _, code, units, _ in grp:
            daily_sums[code] = daily_sums.get(code, 0) + units
        for idx, code, units, _ in grp:
            if code in mue_map:
                lim, mai = mue_map[code]
                obs = units if mai == 1 else daily_sums[code]
                if obs > lim:
                    expected_hits.add((idx, f"MUE:{code}"))

    actual_hits = set(zip(actual.findings["row"].tolist(), actual.findings["rule_id"].tolist()))
    assert actual_hits == expected_hits, (
        f"Oracle mismatch! extra={actual_hits - expected_hits} missing={expected_hits - actual_hits}"
    )


def test_real_cms_mue_hot_reload_if_present(tmp_path):
    """If official public CMS MUE ZIPs are in data/raw/, test real reload & adjudication."""
    raw = Path(os.getenv("CLAIMGUARD_TEST_CMS_RAW", str(ROOT / "data" / "raw")))
    q4_zip = raw / "2026Q4" / "mue.zip"
    q1_zip = raw / "2027Q1" / "mue.zip"
    if not (q4_zip.is_file() and q1_zip.is_file()):
        pytest.skip("Official MUE archives absent; set CLAIMGUARD_TEST_CMS_RAW to the local raw directory")
    b_dir = tmp_path / "bundles"
    t0 = perf_counter()
    p_q4 = prepare_rules("2026Q4", raw, b_dir, mue_only=True)
    p_q1 = prepare_rules("2027Q1", raw, b_dir, mue_only=True)
    prep_s = perf_counter() - t0

    reg = Registry(tmp_path / "reg", profile="cms-mue")
    t1 = perf_counter()
    s1 = reg.load(p_q4, actor="cms-verify")
    pub_q4_s = perf_counter() - t1
    assert s1.quarters["2026Q4"].info()["mue_rows"] == 15212

    # Pick a real code with a numeric limit from Q4 table to verify live adjudication
    q4_mue = s1.quarters["2026Q4"].mue
    sample_row = q4_mue.loc[q4_mue["limit"].between(1, 3)].iloc[0]
    code_s, lim_s, mai_s = str(sample_row["code"]), int(sample_row["limit"]), int(sample_row["mai"])
    # Test Q4 claim exceeding limit AND Q1 claim (NO_VERSION before Q1 reload)
    claims = pd.DataFrame([
        ("c-q4-ok", "1", "P1", "B1", "2026-10-15", code_s, lim_s, "", False),
        ("c-q4-ov", "1", "P1", "B2", "2026-10-15", code_s, lim_s + 1, "", False),
        ("c-q1", "1", "P1", "B3", "2027-01-15", code_s, lim_s + 1, "", False),
    ], columns=CLAIM)
    before = validate(claims, reg.pin())
    assert before.lines["status"].tolist() == ["NO_PUBLIC_MUE_FLAG", "REVIEW", "NO_VERSION"]

    t2 = perf_counter()
    s2 = reg.load(p_q1, actor="cms-verify")
    pub_q1_s = perf_counter() - t2
    assert s2.quarters["2027Q1"].info()["mue_rows"] == 15275
    assert "2026Q4" in s2.quarters and "2027Q1" in s2.quarters
    # Original snapshot s1 still lacks 2027Q1
    assert validate(claims, s1).lines["status"].tolist()[2] == "NO_VERSION"
    # New snapshot s2 evaluates 2027Q1 cleanly
    after = validate(claims, s2)
    assert after.lines["status"].tolist()[2] in {"REVIEW", "NO_PUBLIC_MUE_FLAG"}
    assert prep_s > 0 and pub_q4_s >= 0 and pub_q1_s >= 0


def test_full_scale_synthetic_ptp_reload_and_rollback(tmp_path):
    """Stress test 100k-row PTP rule bundle preparation, indexing, concurrent reload, and rollback."""
    n_rules = 100_000
    c1 = [f"A{i // 200:04d}" for i in range(n_rules)]
    c2 = [f"B{i % 200:03d}0" for i in range(n_rules)]
    # Make sure fixture traffic pair A1001->A1002 is included
    c1[0], c2[0] = "A1001", "A1002"
    ptp_df = pd.DataFrame({
        "code_one": c1, "code_two": c2,
        "effective": [date(2026, 10, 1)] * n_rules,
        "deleted": [None] * n_rules,
        "indicator": [0 if i % 2 == 0 else 1 for i in range(n_rules)],
        "source": ["Synthetic scale PTP"] * n_rules,
    }, columns=PTP)
    mue_df = pd.DataFrame([("A1002", 2, 1, "Synthetic scale MUE")], columns=MUE)

    t0 = perf_counter()
    r_q4 = Rules.create({"quarter": "2026Q4", "version": "Scale Q4", "profile": "cms", "files": []}, ptp_df, mue_df)
    r_q1 = Rules.create({"quarter": "2027Q1", "version": "Scale Q1", "profile": "cms", "files": []}, ptp_df, mue_df)
    build_s = perf_counter() - t0
    assert hasattr(r_q4, "_ptp_code_index")

    path_q4 = r_q4.save(tmp_path / "bundles")
    path_q1 = r_q1.save(tmp_path / "bundles")

    reg = Registry(tmp_path / "reg", profile="cms")
    reg.load(path_q4, actor="scale")

    # Concurrent adjudication during 100k-rule Q1 hot reload
    raw = traffic(1_000)
    pinned = Event()
    release = Event()

    def worker():
        snap = reg.pin()
        prep = normalize(raw)
        pinned.set()
        assert release.wait(15)
        return evaluate(prep, snap)

    with ThreadPoolExecutor(max_workers=1) as pool:
        fut = pool.submit(worker)
        assert pinned.wait(15)
        t_pub = perf_counter()
        snap2 = reg.load(path_q1, actor="scale")
        pub_s = perf_counter() - t_pub
        release.set()
        old_res = fut.result(15)

    assert old_res.generation == 1 and snap2.generation == 2
    assert "NO_VERSION" in old_res.lines["status"].tolist()
    new_res = validate(raw, reg.pin())
    assert "NO_VERSION" not in new_res.lines["status"].tolist()
    # Rollback drops Q1 cleanly
    snap3 = reg.rollback(actor="scale")
    assert snap3.generation == 3 and "2027Q1" not in snap3.quarters
    # Verify profile mismatch rejected
    demo_path = demo_rules("2027Q2").save(tmp_path / "demo")
    try:
        reg.load(demo_path, actor="scale")
        raise AssertionError("Expected profile mismatch error")
    except ValueError:
        pass
    assert reg.pin().generation == 3
    assert reg.events()[-1]["status"] == "rejected"
    assert build_s > 0 and pub_s >= 0


def test_gemini_error_handling_and_env_loading(tmp_path, monkeypatch):
    """Test HTTP errors, null ambiguous output, timeouts, invalid JSON, and .env quotes/comments."""
    prompt = "Flag A1002 above 0 units per line from 2026-10-01 through 2027-03-31"
    non_template = "Apply a stricter unit threshold of 2 to procedure A1002 during Q1 2027."
    monkeypatch.setenv("GEMINI_API_KEY", "unit-test-placeholder")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.8-flash")

    # 1. HTTP 429 falls back cleanly for template, raises clear error for non-template
    def http_429(request, timeout):
        raise HTTPError(request.full_url, 429, "Too Many Requests", {}, None)
    monkeypatch.setattr(studio, "urlopen", http_429)
    draft, origin = studio.author(prompt, "gemini")
    assert draft.limit == 0 and "HTTP 429" in origin
    try:
        studio.author(non_template, "gemini")
        raise AssertionError("Expected ValueError on HTTP 429 non-template")
    except ValueError as exc:
        assert "HTTP 429" in str(exc) and "unit-test-placeholder" not in str(exc)

    # 2. Ambiguous null response from Gemini
    def null_resp(request, timeout):
        return io.BytesIO(json.dumps({"candidates": [{"content": {"parts": [{"text": "null"}]}}]}).encode())
    monkeypatch.setattr(studio, "urlopen", null_resp)
    draft2, origin2 = studio.author(prompt, "gemini")
    assert draft2.code == "A1002" and "offline" in origin2

    # 3. Malformed / extra-field JSON rejected by Pydantic schema validation
    def bad_schema(request, timeout):
        bad = {"kind": "line_units", "code": "A1002", "limit": 1, "effective": "2026-10-01",
               "expires": "2027-04-01", "description": "Valid text", "eval": "os.system('bad')"}
        return io.BytesIO(json.dumps({"candidates": [{"content": {"parts": [{"text": json.dumps(bad)}]}}]}).encode())
    monkeypatch.setattr(studio, "urlopen", bad_schema)
    try:
        studio.author(non_template, "gemini")
        raise AssertionError("Expected invalid AI rule rejection")
    except ValueError:
        pass

    # 4. Timeout / network error
    def net_err(request, timeout):
        raise URLError("timeout")
    monkeypatch.setattr(studio, "urlopen", net_err)
    draft3, origin3 = studio.author(prompt, "gemini")
    assert draft3.code == "A1002" and "offline" in origin3

    # 5. load_env handles comments, whitespace, and quoted values
    env_file = tmp_path / ".env"
    env_file.write_text('# comment\nGEMINI_API_KEY="abc-123"\nGEMINI_MODEL=\'gemini-3.8-flash\'\nOTHER=ignored\n')
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    load_env()
    import os
    assert os.environ["GEMINI_API_KEY"] == "abc-123"
    assert os.environ["GEMINI_MODEL"] == "gemini-3.8-flash"
    assert "OTHER" not in os.environ
