
from zipfile import ZipFile

from claimguard.mue_audit import run


def test_source_threshold_cases_and_mue_reload(tmp_path):
    raw = tmp_path / "raw"
    for q, release in (("2026Q4","10-01-2026"), ("2027Q1","01-01-2027_R1")):
        location = raw/q
        location.mkdir(parents=True)
        header = "HCPCS/CPT Code,Practitioner Services MUE Values,MUE Adjudication Indicator"
        records = [f"{mai}{index:04d},5,{mai} Example" for mai in (1,2,3) for index in (1,2)]
        with ZipFile(location/"mue.zip","w") as z:
            z.writestr(f"practitioner_{release}.csv","\n".join([header,*records])+"\n")
    report = run(raw,tmp_path/"audit")
    assert report["case_lines"] == 72
    assert all(result["precision"] == result["recall"] == 1 for result in report["by_mai"].values())
    assert report["new_batch_unavailable_quarter_lines"] == 0
    assert report["old_batch_unavailable_quarter_lines"] == 36000
    assert report["invalid_update_preserved_generation"] and report["rollback_and_pinned_replay_agree"]
    assert all(not any(counts.values()) for counts in report["identity_reconciliation"].values())
