import pytest

from neuralfs_playtest.diagnosis import diagnose


@pytest.mark.parametrize("trace, category", [
    ([dict(kind="objective", action="inspect", status="blocked"), dict(kind="case_timeout")], "pilot_capability"),
    ([dict(kind="pilot_lost")], "pilot_execution"),
    ([dict(kind="objective", action="jump", status="unconfirmed", reason="No start")], "engine_action"),
    ([dict(kind="objective", action="inspect", status="blocked"), dict(kind="inspection", cargo_read=True),
      dict(kind="case_timeout")], "pilot_execution"),
    ([dict(kind="stage")], "assertion"),
])
def test_failure_chain_retains_verdict(trace, category):
    check = dict(name="Missing stage", mission="one", attempt=1)
    report = dict(run="r", first_unmet=check, status="mission assertion failed")
    result = diagnose(report, trace + [dict(kind="pilot_lost", attempt=2)])
    assert result["category"] == category
    assert result["effect"]["first"] == check["name"]
    assert report["first_unmet"] == check
    assert result["evidence"]["mission"] == "one"
