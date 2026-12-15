from pathlib import Path
import yaml

from neuralfs_playtest.inventory import requirements, compare_snapshot, audit_inventory


def test_grants_and_exhausted_equipment_are_distinct():
    directory = Path(__file__).resolve().parents[1] / "Ships_in_Company"
    data = yaml.safe_load((directory/"Ships_in_Company.fcif").read_text(encoding="utf-8"))
    equipment, requested = requirements(data, {p: p for p in sorted((directory/"fsif").glob("*.fsif"))})
    assert equipment["sic_1_1"]["required"] == {"ships": ["GTF Apollo"],
                                                  "weapons": ["Avenger", "Fury", "Interceptor"]}
    assert "Tsunami" in equipment["sic_1_2"]["required"]["weapons"]
    assert "GTB Medusa" in equipment["sic_1_2"]["required"]["ships"]
    snapshot = {k: {name: dict(unlocked=True, spares=0, available=False) for name in names}
                for k, names in requested.items()}
    snapshot.update(kind="inventory", mission="sic_1_2", run="test", attempt=2)
    result = dict(status="passed", equipment=equipment)
    audit_inventory(result, [snapshot])
    assert result["status"] == "passed"
    altered = dict(snapshot, ships={"GTB Medusa": {"unlocked": False}}, weapons={})
    assert compare_snapshot(snapshot, altered)["ships"]["changed"] == ["GTB Medusa"]
    audit_inventory(result, [dict(snapshot, weapons={})])
    assert result["status"] == "inconclusive"
    audit_inventory(result, [altered])
    assert result["status"] == "mission assertion failed"


def test_optional_permissions_and_missing_readings_are_not_guaranteed_unlocks():
    spec = dict(required=dict(ships=["Apollo"], weapons=[]), optional=dict(ships=["Medusa"], weapons=[]),
                allowed=dict(ships=["Apollo"], weapons=[]), carryover=False)
    slot = dict(run="run", mission="one", attempt=1)
    report = dict(equipment={"one": spec}, expected_missions=["one"], status="passed")
    briefing = dict(slot, kind="briefing_ready")
    snapshot = dict(slot, kind="inventory", ships={"Apollo": dict(unlocked=True), "Medusa": dict(unlocked=True)})
    audit_inventory(report, [snapshot, briefing])
    assert report["status"] == "passed"
    audit_inventory(report, [briefing, dict(slot, kind="sortie_started")])
    assert [r["status"] for r in report["inventory_checks"]] == ["inconclusive", "inconclusive"]
    spec["optional"]["ships"] = []
    audit_inventory(report, [snapshot, briefing])
    assert report["status"] == "mission assertion failed"
    restored = dict(report, status="passed", resumed_from="prior")
    audit_inventory(restored, [snapshot, briefing])
    assert restored["status"] == "passed"
