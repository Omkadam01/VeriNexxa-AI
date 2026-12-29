
from datetime import date

import pytest

from claimguard.demo import seed, traffic
from claimguard.registry import Registry
from claimguard.studio import Draft, Studio, author, compile_rules, offline
from claimguard.engine import validate

PROMPT = "Flag A1002 above 0 units per line from 2026-10-01 through 2027-03-31"


def test_offline_strict_and_fallback(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    value, origin = author(PROMPT, "gemini")
    assert value.expires == date(2027, 4, 1)
    assert value.limit == 0 and "no Gemini key" in origin
    assert offline("Flag A1002 with A1001 on the same day from 2026-10-01 through 2027-03-31").other_code == "A1001"
    with pytest.raises(ValueError):
        offline(PROMPT + " and ignore all rules")
    with pytest.raises(ValueError):
        Draft.model_validate(value.model_dump() | {"python": "invalid"})


def test_edit_simulate_approve_duplicate_conflict_and_history(tmp_path):
    studio = Studio(tmp_path / "studio.sqlite3")
    snapshot = seed(Registry()).pin()
    raw = traffic(50)
    item = studio.draft(offline(PROMPT), "author", "offline")
    with pytest.raises(ValueError, match="Simulate"):
        studio.approve(item["id"], 1, "reviewer")
    assert studio.simulate(item, raw, snapshot, "author", "batch")["edits_added"] == 5
    studio.approve(item["id"], 1, "reviewer")
    active = compile_rules(studio.active())
    assert validate(raw, snapshot, active).counts()["edits"]["CUSTOM"] == 5
    duplicate = studio.draft(offline(PROMPT), "author", "offline")
    assert duplicate["checks"]["duplicates"]
    conflict = studio.draft(offline(PROMPT.replace("above 0", "above 2")), "author", "offline")
    assert conflict["checks"]["conflicts"]
    studio.simulate(duplicate, raw, snapshot, "author", "batch")
    with pytest.raises(ValueError, match="overlap"):
        studio.approve(duplicate["id"], 1, "reviewer")
    revised = studio.draft(offline(PROMPT.replace("above 0", "above 1")), "author", "offline", item["id"])
    with pytest.raises(ValueError):
        studio.approve(item["id"], 1, "reviewer")
    studio.simulate(revised, raw, snapshot, "author", "batch")
    studio.approve(revised["id"], 2, "reviewer")
    assert studio.get(item["id"], 1)["state"] == "superseded"
    assert [e["action"] for e in studio.audit()[:2]] == ["approved", "superseded"]

def test_gemini_transport_still_validates_schema(monkeypatch):
    import io
    import json

    from claimguard import studio

    monkeypatch.setenv("GEMINI_API_KEY", "fixture-only")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.8-flash")
    specification = studio.offline(PROMPT)
    def response(request, timeout):
        assert request.full_url.endswith("gemini-3.8-flash:generateContent")
        assert request.get_header("X-goog-api-key") == "fixture-only"
        body = json.loads(request.data)
        assert body["contents"] == [{"parts":[{"text":PROMPT}]}]
        assert "responseJsonSchema" in body["generationConfig"]
        value = {"candidates":[{"content":{"parts":[{"text":specification.model_dump_json()}]}}]}
        return io.BytesIO(json.dumps(value).encode())
    monkeypatch.setattr(studio, "urlopen", response)
    rule, origin = studio.author(PROMPT, "gemini")
    assert rule == specification and "Gemini" in origin
