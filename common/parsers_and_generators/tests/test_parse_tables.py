from ast import literal_eval
from pathlib import Path

from common.fs_data import SHIP_SBANK_CAPACITIES
from common.parsers_and_generators.generate_fs_data import fmt_set
from common.parsers_and_generators.parse_tables import parse_ship_tables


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
