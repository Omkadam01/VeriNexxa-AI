
from datetime import date
import io
import json
from pathlib import Path
from zipfile import ZipFile

from openpyxl import Workbook
import pytest

from claimguard.ingest import collect_table, day, prepare_claims, ptp_licenses, sha
from claimguard.engine import read_claims


def zipped(path: Path, member: str, text: str):
    with ZipFile(path, "w") as z:
        z.writestr(member, text)
    return path


def test_ptp_zip_streaming(tmp_path):
    archive = zipped(tmp_path / "ptp.zip", "NCCI.txt",
        "Disclaimer\nColumn 1\tColumn 2\tEffective Date\tDeletion Date\tModifier Indicator\n"
        "00001\t00002\t20261001\t*\t1\n00002\t00003\t2026-10-02\t2026-10-11\t0\n")
    table = collect_table([archive], "PTP")
    assert table["code_one"].tolist() == ["00001", "00002"]
    assert table["deleted"].tolist() == [None, date(2026, 10, 11)]
    assert sha(archive) == sha(archive)
    assert "license/ama" in ptp_licenses("2027Q1")[0][1]


def test_mue_csv_indicator_and_invalid_schema(tmp_path):
    archive = zipped(tmp_path / "mue.zip", "test.csv",
        '"HCPCS/\nCPT Code",Practitioner Services MUE Values,MUE Adjudication Indicator,MUE Rationale\n'
        "0001U,1,2 Date of Service Edit: Policy,Example\n")
    table = collect_table([archive], "MUE")
    assert tuple(table[["code", "limit", "mai"]].iloc[0]) == ("0001U", 1, 2)
    bad = zipped(tmp_path / "bad.zip", "foo.csv", "x,y\n1,2\n")
    with pytest.raises(ValueError, match="columns missing"):
        collect_table([bad], "PTP")
    with pytest.raises(ValueError, match="Invalid edit date"):
        day("2026/10/01")


def test_carrier_mapping(tmp_path):
    source = zipped(tmp_path / "carrier.zip", "input.csv",
        "DESYNPUF_ID,CLM_ID,CLM_FROM_DT,HCPCS_CD_1,HCPCS_CD_2,PRF_PHYSN_NPI_1,PRF_PHYSN_NPI_2\n"
        "B1,C1,20080229,00001,AAAA2,00012,\nB1,C2,20080401,00002,,00012,\n")
    dest = tmp_path / "carrier.csv"
    summary = prepare_claims(source, dest, ["2026Q4", "2027Q1"], None)
    claims = read_claims(dest)
    assert claims["code"].tolist() == ["00001", "AAAA2", "00002"]
    assert claims["provider_id"].tolist() == ["00012", "proxy-1", "00012"]
    assert claims["service_date"].tolist() == ["2026-11-29", "2026-11-29", "2027-01-01"]
    assert claims["original_date"].tolist()[:2] == ["2008-02-29"] * 2
    assert summary["mapped_quarters"] == {"2026Q4": 2, "2027Q1": 1}
    assert json.loads(dest.with_suffix(".manifest.json").read_text())["output"]["sha256"] == sha(dest)

def test_ptp_workbook_preserves_numeric_display_codes(tmp_path):
    book = Workbook()
    sheet = book.active
    sheet.append(["Column 1", "Column 2", "Effective Date", "Deletion Date", "Modifier Indicator"])
    sheet.append([1, "00002", "20261001", None, 1])
    buffer = io.BytesIO()
    book.save(buffer)
    archive = tmp_path/"workbook.zip"
    with ZipFile(archive, "w") as member:
        member.writestr("EditTable.xlsx", buffer.getvalue())
    result = collect_table([archive], "PTP")
    assert tuple(result[["code_one", "code_two"]].iloc[0]) == ("00001","00002")
