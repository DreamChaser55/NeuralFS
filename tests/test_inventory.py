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
