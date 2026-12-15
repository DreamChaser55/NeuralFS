from pathlib import Path
import yaml

from scripts.ships_regression import trace_checks


def test_standalone_baseline_and_extra_evidence():
    path = Path(__file__).resolve().parents[1] / "Ships_in_Company/fsif"
    sizes = {p.name: [len(c["checks"]) for c in yaml.safe_load(p.read_text(encoding="utf-8"))["cases"].values()]
             for p in path.glob("*.playtest.yaml")}
    assert sum(map(len, sizes.values())) == 32
    assert sum(map(sum, sizes.values())) == 162
    assert sum(sum(v) for k, v in sizes.items() if "sic_2_" in k) == 78
    rows = [dict(kind="message_id", name=n, time=i) for i, n in enumerate(["High contact", "Drive charging", "Breakaway"])]
    rows.append(dict(kind="cockpit", markers={"Upper Light": 4000, "Lower Light": 2000}, id=1, time=2))
    assert [r["status"] for r in trace_checks("sic_2_2", "rear-guard", rows)] == [
        "mission assertion failed", "mission assertion failed", "passed", "mission assertion failed"]
    rows = [dict(kind="cockpit", markers={"Rally": 501 if i == 10 else 300}, time=i/2) for i in range(21)]
    rows.append(dict(kind="event", name="Flight complete", status="true", time=10))
    assert trace_checks("sic_2_3", "observe", rows)[0]["status"] == "mission assertion failed"


def test_audit_handles_setup_error_and_preserves_attempt_ids(tmp_path):
    import json
    from neuralfs_playtest.protocol import save_json
    from scripts.ships_regression import summary
    result = dict(status="runner error", reason="setup failed", run="id", case="flying", trace="trace.jsonl")
    save_json(tmp_path / "result.json", result)
    assert summary(tmp_path)["reason"] == "setup failed"
    assert summary(tmp_path)["trace"] is None
    result.update(mission="path/one.fsif", checks=[dict(name="Check", status="inconclusive")])
    save_json(tmp_path / "result.json", result)
    row = dict(kind="cockpit", run="id", attempt=2, mission="one", time=1)
    (tmp_path / "trace.jsonl").write_text(json.dumps(row)+"\n", encoding="utf-8")
    report = summary(tmp_path)
    assert report["checks"][0]["attempt"] == 2
    assert report["checks"][0]["mission"] == "one"
    assert report["attempts"][0]["run"] == "id"
