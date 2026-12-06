import json
import os
from pathlib import Path

import pytest

from neuralfs_playtest.__main__ import main
from neuralfs_playtest.protocol import cache, records

pytestmark = pytest.mark.skipif(os.environ.get("NEURALFS_RUN_FSO_TESTS") != "1",
                                reason="requires the local FSO installation")
SOUNDING = Path(__file__).resolve().parents[1] / "The_Sounding_Line"
COCKPIT_FIXTURE = Path(__file__).with_name("fixtures") / "native_cockpit.fsif"


@pytest.mark.parametrize("mission,case", [
    (1, "early-jump"), (1, "primary-success"),
    (2, "early-jump"), (2, "observe-transit"),
    (3, "early-jump"), (3, "clear-and-rally"),
    (4, "early-jump"), (4, "first-bearing"),
    (5, "early-jump"), (5, "high-route"),
    (6, "early-jump"), (6, "primary-success"),
])
def test_sounding_line_cases(tmp_path, mission, case):
    source = SOUNDING / "fsif" / f"sounding_{mission:02}.fsif"
    extra = ["--campaign", str(SOUNDING / "The_Sounding_Line.fcif")] if mission == 1 else []
    assert_native_case(source, case, tmp_path / "flight", extra)


def test_native_cockpit_controls(tmp_path):
    assert_native_case(COCKPIT_FIXTURE, "controls", tmp_path / "flight", [])


def assert_native_case(source, case, out, extra):
    args = ["run", str(source), "--case", case, "--output", str(out), "--speed", "2"]
    exit_code = main(args + extra)
    report = json.loads((out / "result.json").read_text(encoding="utf-8"))
    assert exit_code == 0, report.get("reason") or report["first_unmet"]
    assert report["status"] == "passed"
    public, _ = records(cache(out) / "cockpit.jsonl")
    assert all(r["kind"] not in {"event", "message_id", "message_state", "stage"} for r in public)
