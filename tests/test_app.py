
from http.client import HTTPConnection
import json
from threading import Thread

from claimguard.app import Workspace, local_server


def test_local_api_review_workflow(tmp_path):
    app = Workspace(tmp_path/"runtime", "demo", tmp_path/"bundles")
    server = local_server(0, app)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    client = HTTPConnection("127.0.0.1", server.server_port, timeout=15)

    def request(route, body=None, code=200, headers=None):
        method = "GET" if body is None else "POST"
        if isinstance(body, dict):
            headers = {"Content-Type":"application/json", **(headers or {})}
            body = json.dumps(body)
        client.request(method, route, body, headers or {})
        reply = client.getresponse()
        data = reply.read()
        assert reply.status == code, data
        return json.loads(data) if reply.getheader("Content-Type").startswith("application/json") else data

    try:
        assert b"ClaimGuard" in request("/")
        assert request("/api/missing", code=404)["error"]
        state = request("/api/state")
        assert state["generation"] == 2 and state["profile"] == "demo"
        batch = state["batches"][0]["id"]
        lines = request(f"/api/claims?batch={batch}&q=A1002")
        assert lines["total"] > 0 and all(row["code"] == "A1002" for row in lines["lines"])
        assert request("/api/compare?first=2026Q4&second=2027Q1")["MUE"]["changed"]["count"] == 1
        assert b"rule_id" in request(f"/api/export?batch={batch}&kind=findings").splitlines()[0]
        historic = request("/api/replay", {"batch":batch,"generation":2})
        assert historic["replay_of"] == batch and historic["generation"] == 2
        assert request("/api/reload", {"bundle":"fixture-next"})["generation"] == 3
        assert request("/api/rollback", {})["generation"] == 4
        request("/api/fixture", {"lines":12}, code=403, headers={"Origin":"https://example.com"})
        spec = "Flag A1002 above 0 units per line from 2026-10-01 through 2027-03-31"
        rule = request("/api/draft", {"prompt":spec})
        action = {"id": rule["id"], "revision": rule["revision"], "batch":batch}
        request("/api/approve", action, code=400)
        simulation = request("/api/simulate", action)
        assert simulation["edits_added"] > 0
        result = request("/api/approve", action | {"confirmed":True})
        assert result["state"] == "active"
        assert request("/api/studio")["audit"][0]["action"] == "approved"
        fixture = request("/api/fixture", {"lines":50})
        assert fixture["edits"]["CUSTOM"] > 0
        uploaded = request("/api/upload",
            b"claim_id,line_id,provider_id,beneficiary_id,service_date,code,units\n=sample,L1,P,B,2026-11-14,0001U,3\n",
            headers={"Content-Type":"text/csv"})
        assert uploaded["edits"]["MUE"] == 1
        report = request(f"/api/export?batch={uploaded['id']}&kind=findings")
        assert b"'=sample" in report and b"0001U" in report
    finally:
        client.close()
        server.shutdown()
        server.server_close()
        thread.join(5)


def test_benchmark_reconciles_batches(tmp_path, monkeypatch):
    from claimguard.bench import run

    monkeypatch.setenv("CLAIMGUARD_SCRATCH", str(tmp_path))
    report = run(2_000, 1_000)
    assert report["lines"] == report["engine_only"]["lines"] == report["end_to_end"]["lines"] == 2_000
    reload = report["concurrent_reload"]
    assert reload["dropped_claims"] == reload["dropped_lines"] == 0
    assert reload["duplicate_claims_across_batches"] == reload["duplicate_lines"] == 0
    assert reload["lines_by_generation"] == {2:1000, 3:1000}
    assert reload["new_quarter_rule_flags_after_publication"] == 20
