from ast import literal_eval
from pathlib import Path

from common.fs_data import ALLOWED_SHIP_CLASSES, SHIP_CLASS_METADATA, SHIP_SBANK_CAPACITIES
from common.parsers_and_generators import generate_fs_data
from common.parsers_and_generators.generate_fs_data import fmt_set
from common.parsers_and_generators.parse_tables import parse_ship_tables, read_ship_specs


def test_fighter_with_no_secondary_banks_keeps_its_empty_capacity(tmp_path):
    ship_tables = Path(__file__).resolve().parents[3] / "FSIF_to_FS2_Converter" / "ship_tables.txt"
    capacities = tmp_path / "capacities.md"

    parse_ship_tables(ship_tables, capacities)

    assert "- GTDr Amazon: []" in capacities.read_text(encoding="utf-8").splitlines()
    assert SHIP_SBANK_CAPACITIES["GTDr Amazon"] == []


def test_python_set_generation_preserves_brackets_inside_values():
    values = {"Voice [Tag]", "c'", "[brackets]"}
    assert literal_eval(fmt_set(values)) == values
    assert literal_eval(fmt_set(set())) == set()


def test_ship_properties_exclude_engine_wash_and_turret_banks(tmp_path):
    source = tmp_path / "ships.tbl"
    source.write_text("""\
#Engine Wash Info
$Name: Default
#End
#Ship Classes
$Name: Test Bomber
$POF file: test.pof
$Flags: (
  "BOMBER" "player_ship"
)
+Missile Banks: 2
$Default SBanks: ("Test Missile")
$SBank Capacity: (40, 60)
$Subsystem: turret01, 2, 1
$Default PBanks: ("Turret Laser")
#End
""", encoding="utf-8")
    assert read_ship_specs(source) == {"Test Bomber": {
        "flags": {"bomber", "player_ship"}, "model": "test.pof",
        "hardpoints": {"primary": 0, "secondary": 2}, "secondary_capacities": [40, 60],
    }}


def test_checked_in_metadata_matches_the_engine_and_model_references(tmp_path, monkeypatch):
    generated = tmp_path / "fs_data.py"
    checked_in = generate_fs_data.OUTPUT_FILE
    monkeypatch.setattr(generate_fs_data, "OUTPUT_FILE", generated)
    generate_fs_data.generate_file()
    assert generated.read_text(encoding="utf-8") == checked_in.read_text(encoding="utf-8")
    assert SHIP_CLASS_METADATA["GTF Apollo"]["playable"]
    assert SHIP_CLASS_METADATA["GTDr Amazon"]["role"] == "training drone"
    assert SHIP_CLASS_METADATA["GTDr Amazon"]["fighter_bomber"]
    assert SHIP_CLASS_METADATA["GTI Polaris Pylon"]["role"] == "drydock"
    assert SHIP_CLASS_METADATA["Terran Probe"]["role"] == "probe"
    assert SHIP_CLASS_METADATA["PVSC Imhotep"]["role"] == "science vessel"


def test_mission_classes_include_scenery_and_functional_variants():
    assert ALLOWED_SHIP_CLASSES <= SHIP_CLASS_METADATA.keys()
    assert {"Asteroid", "Terran Asteroid Base", "Vasudan Asteroid Base",
            "Vasudan Probe", "SF Dragon#Terrans"} <= ALLOWED_SHIP_CLASSES
    assert SHIP_CLASS_METADATA["Asteroid"]["role"] == "navbuoy"
    assert SHIP_CLASS_METADATA["SF Dragon#Terrans"]["playable"]
    assert SHIP_CLASS_METADATA["SF Dragon#Terrans"]["dockpoints"] == SHIP_CLASS_METADATA["SF Dragon"]["dockpoints"]
    for buoy in ("Terran NavBuoy", "Vasudan NavBuoy"):
        assert {buoy, buoy + "#destroyable"} <= ALLOWED_SHIP_CLASSES
        assert SHIP_CLASS_METADATA[buoy]["role"] == "navbuoy"
        assert SHIP_CLASS_METADATA[buoy + "#destroyable"]["role"] == "cargo"
    assert ALLOWED_SHIP_CLASSES.isdisjoint({"GTD Orion#Galatea", "GTT Elysium#medical", "Volition Bravos"})
