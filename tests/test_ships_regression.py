import json
from pathlib import Path
from unittest.mock import patch

import pytest
import yaml

from neuralfs_playtest.protocol import save_json
from scripts import example_manifest, ships_regression
from scripts.ships_regression import summary, trace_checks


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


@pytest.mark.parametrize("status,mission,trace,expected,code", [
    ("runner error", None, False, "runner error", 2),
    ("mission assertion failed", "sic_1_1", False, "failed", 1),
    ("inconclusive", "sic_1_1", True, "insufficient evidence", 3),
    ("passed", "sic_2_3", False, "insufficient evidence", 3),
    ("passed", "sic_1_1", True, "no applicable checks", 4),
    ("passed", "sic_2_3", True, "passed", 0),
    ("passed", "sic_2_3", "outside", "failed", 1),
    ("passed", "sic_2_3", "incomplete", "insufficient evidence", 3),
])
def test_standalone_audit_verdict(tmp_path, capsys, status, mission, trace, expected, code):
    result = dict(status=status, reason="test failure")
    if mission:
        result.update(mission=mission + ".fsif", case="observe", run="recording", trace="trace.jsonl")
    save_json(tmp_path / "result.json", result)
    if trace:
        distance = 501 if trace == "outside" else 450
        rows = [dict(kind="cockpit", markers={"Rally": distance}, time=i/2) for i in range(21)]
        if trace != "incomplete":
            rows.append(dict(kind="event", name="Flight complete", status="true", time=10))
        rows.append(dict(kind="finished", time=11))
        (tmp_path / "trace.jsonl").write_text("".join(
            json.dumps(dict(row, run="recording", mission=mission)) + "\n" for row in rows), encoding="utf-8")
    output = tmp_path / "audit.json"
    assert ships_regression.main([str(tmp_path), "--audit", "--summary-file", str(output)]) == code
    printed = json.loads(capsys.readouterr().out)
    assert printed["status"] == status and printed["reason"] == result["reason"]
    assert printed["audit_status"] == json.loads(output.read_bytes())["audit_status"] == expected


def test_batch_never_reuses_existing_results(tmp_path):
    stale = tmp_path / "sic_1_1-on-station" / "result.json"
    save_json(stale, {"status": "passed", "speed": 1})
    with patch.object(ships_regression.subprocess, "run") as launch, pytest.raises(SystemExit) as exc:
        ships_regression.main([str(tmp_path), "--speed", "4"])
    assert exc.value.code == 2
    launch.assert_not_called()
    assert json.loads(stale.read_bytes()) == {"status": "passed", "speed": 1}
    assert not (tmp_path / "summary.json").exists()


def test_manifest_comparison_exit_is_opt_in(tmp_path, monkeypatch):
    baseline = tmp_path / "old.json"
    save_json(baseline, {"example": {"exit": 0}})
    current = {"example": {"exit": 0, "source": "changed"}}
    monkeypatch.setattr(example_manifest, "manifest", lambda _: current)
    args = [str(tmp_path / "new.json"), "--compare", str(baseline)]
    assert example_manifest.main(args) == 0
    assert example_manifest.main([*args, "--fail-on-change"]) == 1
    save_json(baseline, current)
    assert example_manifest.main([*args, "--fail-on-change"]) == 0
    current["example"]["exit"] = 1
    assert example_manifest.main(args) == 1
