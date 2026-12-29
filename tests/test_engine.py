
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event

import pandas as pd
import pytest

from claimguard.accuracy import score
from claimguard.demo import demo_rules, seed, traffic
from claimguard.engine import normalize, read_claims, validate
from claimguard.registry import Registry, Rules, compare

HERE = Path(__file__).parent


def test_independent_expected_edits():
    actual = score(HERE / "expected_claims.csv", HERE / "expected_edits.csv", seed(Registry()))
    assert actual["true_positives"] > 10
    assert actual["precision"] == actual["recall"] == actual["f1"] == 1
    assert actual["status_mismatches"] == actual["all_finding_mismatches_including_diagnostics"] == 0


def test_all_line_ids_and_multiflag():
    raw = read_claims(HERE / "expected_claims.csv")
    result = validate(raw, seed(Registry()).pin())
    assert result.lines["row"].tolist() == list(range(len(raw)))
    hits = result.findings.loc[result.findings["claim_id"].eq("line-units")]
    assert set(hits["category"]) == {"PTP", "MUE"}
    assert hits.loc[hits["category"].eq("MUE"),"unit_limit"].tolist() == [2]


def test_beneficiary_and_cross_claim_ptp():
    raw = traffic(10).head(2).assign(claim_id=["c1","c2"], units=1, modifier_documented=False)
    snapshot = seed(Registry()).pin()
    assert validate(raw, snapshot).findings["rule_id"].tolist() == ["PTP:A1001:A1002"]
    separate = raw.assign(beneficiary_id=["a","b"])
    assert validate(separate, snapshot).findings.empty


def test_malformed_missing_and_empty():
    result = validate(pd.DataFrame({"code": ["0001U"], "claim_id": ["X"]}), seed(Registry()).pin())
    assert result.lines["status"].item() == "INVALID"
    assert "Missing provider_id" in result.findings["reason"].item()
    assert result.lines["code"].item() == "0001U"
    empty = validate(traffic(10).head(0), seed(Registry()).pin())
    assert empty.findings.empty
    assert empty.counts()["lines"] == 0


def test_invalid_tables_do_not_publish(tmp_path):
    registry = seed(Registry(tmp_path / "registry"))
    original = registry.pin()
    good = demo_rules("2027Q2")
    with pytest.raises(ValueError, match="Duplicate MUE"):
        Rules.create(good.metadata, good.ptp, pd.concat([good.mue, good.mue]))
    with pytest.raises(ValueError, match="Overlapping active PTP"):
        Rules.create(good.metadata, pd.concat([good.ptp, good.ptp]), good.mue)
    path = good.save(tmp_path / "staging")
    with (path / "mue.csv.gz").open("ab") as out:
        out.write(b"invalid")
    with pytest.raises(ValueError, match="Checksum mismatch"):
        registry.load(path)
    assert registry.pin() is original
    assert registry.events()[-1]["status"] == "rejected"
    assert Registry(registry.root).events()[-1]["status"] == "rejected"


def test_history_change_rollback_and_reload_during_validation(tmp_path):
    registry = seed(Registry(tmp_path / "state"))
    artifact = demo_rules("2027Q2").save(tmp_path / "incoming")
    pinned = Event()
    ready = Event()
    incoming = traffic(50, include_next=True)
    def already_running():
        snapshot = registry.pin()
        prepared = normalize(incoming)
        pinned.set()
        assert ready.wait(10)
        from claimguard.engine import evaluate
        return evaluate(prepared, snapshot)
    with ThreadPoolExecutor(max_workers=1) as workers:
        old = workers.submit(already_running)
        assert pinned.wait(10)
        new = registry.load(artifact)
        ready.set()
        first = old.result(10)
    second = validate(incoming, registry.pin())
    assert first.generation == 2 and new.generation == second.generation == 3
    assert "NO_VERSION" in first.lines["status"].tolist()
    assert "NO_VERSION" not in second.lines["status"].tolist()
    assert validate(incoming, registry.pin(2)).counts() == first.counts()
    assert registry.rollback().generation == 4
    restarted = Registry(registry.root)
    assert "2027Q2" in restarted.pin(3).quarters
    assert "2027Q2" not in restarted.pin().quarters
    assert compare(demo_rules("2026Q4"), demo_rules("2027Q1"))["MUE"]["changed"]["count"] == 1


def test_preexisting_quarter_cannot_be_replaced():
    registry = seed(Registry())
    original = registry.pin()
    changed = demo_rules("2027Q1")
    alternative = Rules.create(changed.metadata | {"version": "altered"}, changed.ptp, changed.mue)
    with pytest.raises(ValueError, match="already assigned"):
        registry.publish(alternative)
    assert registry.pin() is original

def test_dense_encounter_keeps_directed_ptp_output():
    minimal = traffic(10).head(2).assign(units=1, modifier_documented=False)
    other = pd.concat([minimal.iloc[[0]]] * 80, ignore_index=True)
    other["line_id"] = [f"other-{i}" for i in range(len(other))]
    other["code"] = [f"ZZ{i:03d}" for i in range(len(other))]
    result = validate(pd.concat([minimal, other], ignore_index=True), seed(Registry()).pin())
    assert result.findings["rule_id"].tolist() == ["PTP:A1001:A1002"]

def test_nullable_values_and_out_of_range_dates_are_diagnostics():
    raw = traffic(10).head(3).astype(object)
    raw.loc[0, "code"] = pd.NA
    raw.loc[1, "service_date"] = "9999-01-01"
    raw.loc[2, "provider_id"] = pd.NaT
    result = validate(raw, seed(Registry()).pin())
    assert result.lines["status"].tolist() == ["INVALID"] * 3
    assert result.findings["reason"].tolist() == [
        "Invalid code", "Missing or invalid service_date", "Missing provider_id",
    ]


def test_sparse_row_keys_are_not_treated_as_positions():
    from claimguard.engine import evaluate

    frame = normalize(traffic(10).head(3))
    frame["row"] = [0, 9, 2]
    result = evaluate(frame, seed(Registry()).pin())
    assert result.lines["row"].tolist() == [0, 9, 2]
    assert result.lines["status"].tolist() == ["NO_EDIT", "REVIEW", "REVIEW"]
