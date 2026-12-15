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


@pytest.mark.parametrize("times, expected", [
    ([], {"unconfirmed": 248.18}), ([("warp_started", 237.94), ("warp_departed", 242.65)],
                                  {"started": 237.94, "departed": 242.65}),
    ([("warp_departed", 242.65)], {"departed": 242.65}),
    ([("warp_started", 250)], {"started": 250, "unconfirmed": 248.18}),
    ([("debrief", 240)], {"closed": 240}),
])
def test_warp_evidence_is_separate_from_request(times, expected):
    from neuralfs_playtest.diagnosis import warp_history
    trace = [dict(kind=k, time=t, decision=1) for k, t in
             [("warp_request", 233.18), *times, ("cockpit", 248.18), ("cockpit", 735.01)]]
    result, = warp_history(sorted(trace, key=lambda row: row["time"]))
    for key in ("started", "departed", "unconfirmed", "closed"):
        assert result.get(key) == expected.get(key)


def test_configured_warp_deadlines_and_replacement_are_per_request():
    from neuralfs_playtest.diagnosis import warp_history
    first, second = warp_history([
        dict(kind="warp_request", decision=1, time=2, start_timeout=20),
        dict(kind="cockpit", time=17), dict(kind="cockpit", time=22),
        dict(kind="warp_request", decision=2, time=23, departure_timeout=6),
        dict(kind="warp_started", decision=2, time=24),
        dict(kind="cockpit", time=30), dict(kind="warp_departed", decision=2, time=31)])
    assert first["unconfirmed"] == 22 and first["replacement"] == 2 and "departed" not in first
    assert second["unconfirmed"] == 30 and second["departed"] == 31


def test_scoped_trace_and_generated_event_location_are_revision_checked(tmp_path):
    import hashlib
    from neuralfs_playtest.protocol import cache

    mission = cache(tmp_path).parent / "missions" / "one.fs2"
    mission.parent.mkdir(parents=True)
    mission.write_bytes(b"#Events\n+Name: Clearance\n#Messages\n$Name: Clearance\n")
    file = dict(path="one.fsif", source="candidate.fsif", sha256="input",
                generated=hashlib.sha256(mission.read_bytes()).hexdigest())
    scope = dict(run="r", attempt=1, mission="one")
    rows = [dict(scope, kind="radio", time=1, id=1),
            dict(scope, kind="objective", action="jump", status="received", decision=1, time=2),
            dict(scope, kind="objective", action="jump", status="unconfirmed", decision=1, time=17),
            dict(kind="pilot_lost", mission="two", run="r", attempt=2, time=5)]
    check = dict(scope, name="Clearance", source="mission_flow.events", precondition=rows[0],
                 expect=dict(kind="event", name="Clearance"))
    report = dict(run="r", first_unmet=check, status="mission assertion failed", files={"one.fsif": file},
                  decisions=[dict(scope, id=1, action="jump", when={"kind": "radio"})])
    diagnosis = diagnose(report, rows, tmp_path)
    assert diagnosis["source"]["generated_location"] == dict(file="one.fs2", line=2)
    assert [r["trace_line"] for r in diagnosis["evidence"]["chain"]] == [1, 2, 3]
    assert diagnosis["evidence"]["prerequisite_line"] == 1
    assert diagnosis["alternatives"][-1]["evidence"]["mission"] == "two"
    assert "expected" not in diagnosis["alternatives"][-1]["evidence"]
    mission.write_bytes(b"edited")
    assert "generated_location" not in diagnose(report, rows, tmp_path)["source"]


def test_inventory_value_and_wrong_transition_are_safe_diagnosis_inputs():
    report = dict(run="r", status="mission assertion failed",
                  first_unmet=dict(name="Launch with Apollo", observed="Apollo", mission="one"))
    assert diagnose(report, [])["category"] == "assertion"
    report["first_unmet"] = dict(name="Unexpected briefing", source="FreeSpace Open campaign sequence",
                                observed=dict(kind="briefing_ready", mission="three", attempt=2))
    result = diagnose(report, [report["first_unmet"]["observed"]])
    assert result["category"] == "mission_logic" and result["evidence"]["trace_line"] == 1
