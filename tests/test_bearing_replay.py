"""Replay a fixed public stream separately from the verifier's identification record."""
import json
from pathlib import Path

import pytest
import yaml

from neuralfs_playtest.latency import latency_report
from neuralfs_playtest.protocol import cache, evaluate, matches, queue_rules, queued, save_json, submit


@pytest.mark.parametrize("speed", [1, 4])
@pytest.mark.parametrize("early", [False, True])
@pytest.mark.parametrize("poll_seconds", [0.06, 2.5])
def test_by_hand_bearing_and_scheduler_delay(tmp_path, speed, early, poll_seconds):
    sidecar = Path(__file__).resolve().parents[1] / "Ships_in_Company/fsif/sic_3_1.playtest.yaml"
    case = yaml.safe_load(sidecar.read_text(encoding="utf-8"))["cases"]["by-hand"]
    approach, inspect = case["rules"][1:3]
    if early:
        approach["when"]["text__contains"] = "Two minutes left"
    check = case["checks"][0]
    assert check["within"] == 240 and check["expect"]["name"] == "Positive ID"
    rules = [dict(r, expires=240, id=r["do"]["action"]) for r in (approach, inspect)]

    cache(tmp_path).mkdir(parents=True)
    (tmp_path / "decisions").mkdir()
    save_json(tmp_path / "assignment.json", dict(policy="live", wire_version=2, capabilities=["queue"]))
    stream = cache(tmp_path) / "cockpit.jsonl"
    trace = []

    def emit(time, kind, **fields):
        row = dict(id=len(trace)+1, time=time, run="test", mission="sic_3_1", attempt=1, kind=kind, **fields)
        with stream.open("a", encoding="utf-8") as file:
            file.write(json.dumps(row)+"\n")
        trace.append(row)
        return row

    emit(1, "cockpit", compression=speed)
    queue_rules(tmp_path, 1, rules)
    # Fixed radio times, with simulated pickup delays. No private events drive these decisions.
    for time, text in [(120, "Two minutes left."), (180, "One minute. I've marked Bank End."),
                       (211, "There's a transport there.")]:
        cue = emit(time, "radio", text=text)
        for rule in queued(tmp_path, cue):
            if matches(cue, rule["when"]):
                decision = submit(tmp_path, cue["id"], automatic=rule, trigger=rule["when"], **rule["do"])
                emit(time + speed * poll_seconds, "objective", action=decision["action"],
                     decision=cue["id"], status="received")
                break

    samples = latency_report(tmp_path, trace, speed)["samples"]
    assert [s["action"] for s in samples] == ["approach", "inspect"]
    assert [s["simulation_seconds"] for s in samples] == pytest.approx([speed*poll_seconds]*2)
    assert trace[samples[0]["observation"]-1]["time"] == (120 if early else 180)
    # A receipt is insufficient. Verify both the actual cargo scan and the authored event.
    scan = dict(kind="inspection", time=234.11, cargo_read=True)
    identified = dict(kind="event", time=234.94, name="Positive ID", status="true")
    end = dict(kind="debrief", time=300)
    assert evaluate([check], trace + [scan, end])[0]["status"] == "inconclusive"
    assert evaluate([check], trace + [scan, dict(identified, time=242), end])[0]["status"] == "inconclusive"
    assert evaluate([check], trace + [scan, identified, end])[0]["status"] == "passed"
