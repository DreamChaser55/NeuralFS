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
