
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from claimguard.cms_pilot import run
from claimguard.ingest import CARRIER, prepare_claims, prepare_rules, sha


def test_mue_release_ingestion_and_prefix_pilot(tmp_path):
    raw, out = tmp_path/"raw", tmp_path/"rules"
    for q, tag in (("2026Q4","10-01-2026"), ("2027Q1","01-01-2027_R1")):
        directory = raw/q
        directory.mkdir(parents=True)
        with ZipFile(directory/"mue.zip", "w", compression=ZIP_DEFLATED) as archive:
            archive.writestr(f"Practitioner_{tag}.csv",
                "HCPCS/CPT Code,Practitioner Services MUE Values,MUE Adjudication Indicator\n"
                "00001,0,2 Date of Service Edit: Policy\n")
        prepare_rules(q,raw,out,mue_only=True)
    source = raw/"carrier.zip"
    body = ["DESYNPUF_ID,CLM_ID,CLM_FROM_DT,HCPCS_CD_1,PRF_PHYSN_NPI_1"]
    body.extend(f"B{i},C{i},20080401,00001,P" for i in range(1,800))
    with ZipFile(source,"w",compression=ZIP_DEFLATED) as archive:
        archive.writestr(Path(CARRIER).name.replace(".zip",".csv"),"\n".join(body)+"\n")
    claims = tmp_path/"pilot.csv"
    provenance = prepare_claims(source,claims,["2026Q4","2027Q1"],10,1000)
    assert provenance["bytes"] == 1000
    assert provenance["sha256"] == sha(source,1000)
    assert provenance["archive_status"].startswith("Contiguous")
    result = run(claims,out,"cms-mue")
    assert result["lines"] == 10
    assert result["edits"] == {"MUE":10}
    assert result["mue_findings_by_mai"] == {2:10}
    assert list(result["by_quarter"]) == ["2027Q1"]
    assert [table["mue_rows"] for table in result["rules"]] == [1,1]
