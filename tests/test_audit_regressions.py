
import csv
import io
import json

import pandas as pd
import pytest

from claimguard import gemini_check, studio
from claimguard.demo import seed, traffic
from claimguard.engine import validate
from claimguard.export import write_frame
from claimguard.ingest import whole_number
from claimguard.registry import Registry


@pytest.mark.parametrize("invalid", [1.8, True])
def test_rule_integer_validation_does_not_truncate(invalid):
    with pytest.raises(ValueError, match="Expected an integer"):
        whole_number(invalid)


def test_arrow_and_buffered_exports_have_same_records(tmp_path):
    pytest.importorskip("pyarrow")
    result = validate(traffic(100), seed(Registry()).pin())
    for frame in (result.lines, result.findings):
        parsed = []
        for writer in ("pyarrow","buffered"):
            path = tmp_path/f"{writer}.csv"
            write_frame(frame,path,writer)
            with path.open(encoding="utf-8",newline="") as stream:
                header, *rows = csv.reader(stream)
            col = header.index("modifier_documented")
            for row in rows:
                row[col] = row[col].lower()
            parsed.append([header,*rows])
        assert parsed[0] == parsed[1]
    path = tmp_path/"out.parquet"
    write_frame(result.lines,path,"parquet")
    pd.testing.assert_frame_equal(pd.read_parquet(path),result.lines)


def test_gemini_model_metadata_and_fallback_are_distinguished(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY","test-only")
    monkeypatch.setenv("GEMINI_MODEL","gemini-audit")
    def response(request, timeout):
        assert request.full_url.endswith("/models/gemini-audit")
        assert request.get_header("X-goog-api-key") == "test-only"
        return io.BytesIO(json.dumps({"name":"models/gemini-audit",
                                      "supportedGenerationMethods":["generateContent"]}).encode())
    monkeypatch.setattr(gemini_check,"urlopen",response)
    draft = studio.offline(gemini_check.PROMPT)
    monkeypatch.setattr(gemini_check,"author",lambda *args:(draft,"Gemini gemini-audit"))
    assert gemini_check.verify()["live_schema_and_semantics_verified"]
    monkeypatch.setattr(gemini_check,"author",lambda *args:(draft,"offline (Gemini unavailable)"))
    with pytest.raises(ValueError,match="Live generation did not succeed"):
        gemini_check.verify()


def test_nonobject_gemini_response_falls_back(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY","test-only")
    monkeypatch.setattr(studio,"urlopen",lambda *args,**kwargs:io.BytesIO(b"[]"))
    specification, origin = studio.author(gemini_check.PROMPT,"gemini")
    assert specification == studio.offline(gemini_check.PROMPT)
    assert origin.startswith("offline")
