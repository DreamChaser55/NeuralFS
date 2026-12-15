import json

from neuralfs_playtest.protocol import PublicReader, records, flight_phase


def test_incremental_campaign_stream(tmp_path):
    path = tmp_path / "cockpit.jsonl"
    reader = PublicReader(path)
    for attempt in range(1, 12):
        with path.open("ab") as stream:
            for i in range(1, 1007):
                kind = {1: "briefing_ready", 2: "sortie_started", 1006: "mission_debrief",
                        10: "radio", 21: "objective"}.get(i, "cockpit")
                stream.write((json.dumps(dict(attempt=attempt, kind=kind, id=1006*(attempt-1)+i,
                                              run="a", time=i, label="č"))+"\n").encode())
                if i in (1, 2, 1006):
                    stream.flush()
                    reader.refresh()
                    reference = records(path)[0]
                    assert reader.phase == flight_phase(reference)
                    for cursor in (0, 7, reader.last_id-10):
                        assert reader.after(cursor) == [r for r in reference if r["id"] > cursor]
                    reader.refresh()
                    assert reader.parsed == reader.bytes_read == 0
    assert reader.last_id == 11066
    path.write_text('{"run":"b","kind":"radio","time":0,"id":1}\n', encoding="utf-8")
    assert reader.refresh().last_id == reader.fallbacks == 1
    assert not reader.latest


def test_utf8_split_and_malformed_public_rows(tmp_path):
    path = tmp_path / "cockpit.jsonl"
    data = ('{"id":1,"kind":"radio","time":0,"text":"Brána"}\nbroken\n'
            '{"id":2,"kind":"cockpit","time":1}\n').encode()
    for i in range(len(data)+1):
        path.write_bytes(data[:i])
        reader = PublicReader(path).refresh()
        assert reader.after(0) == records(path)[0]
        with path.open("ab") as stream:
            stream.write(data[i:])
        assert reader.refresh().after(0) == records(path)[0]


def test_live_queue_bounds_cancellation_preemption_and_speed(tmp_path):
    import pytest
    from neuralfs_playtest.protocol import queue_rules, queued, save_json, cache, submit

    folder = cache(tmp_path)
    folder.mkdir(parents=True)
    (tmp_path / "decisions").mkdir()
    save_json(tmp_path / "assignment.json", dict(policy="live", wire_version=2, capabilities=["compression", "queue"]))
    row = dict(kind="cockpit", action="idle", attempt=1, id=1, time=10, run="run")
    (folder / "cockpit.jsonl").write_text(json.dumps(row)+"\n", encoding="utf-8")
    rule = dict(id="bearing", expires=240, when={"kind": "radio"}, do=dict(action="hold"))
    with pytest.raises(ValueError):
        queue_rules(tmp_path, 1, [rule]*9)
    queue_rules(tmp_path, 1, [rule])
    assert not queued(tmp_path, dict(row, attempt=2))
    assert not queued(tmp_path, dict(row, time=241))
    assert queue_rules(tmp_path, 1, cancel="bearing") == {"queued": []}
    queue_rules(tmp_path, 1, [rule])
    with pytest.raises(ValueError):
        submit(tmp_path, 1, "compression", speed=3)
    submit(tmp_path, 1, "compression", speed=4)
    assert not queued(tmp_path, row)


def test_public_file_rewritten_past_old_offset(tmp_path):
    path = tmp_path / "cockpit.jsonl"
    row = dict(id=1, kind="radio", time=1, run="same", text="old")
    path.write_text(json.dumps(row)+"\n", encoding="utf-8")
    reader = PublicReader(path).refresh()
    fresh = [dict(row, text="new"), dict(row, id=2, text="next")]
    path.write_text("".join(json.dumps(r)+"\n" for r in fresh), encoding="utf-8")
    assert reader.refresh().after(0) == fresh
    assert reader.fallbacks == 1
    assert reader.refresh().parsed == reader.bytes_read == 0


def test_latency_uses_observed_speed_and_leaves_missing_receipts_unknown(tmp_path):
    from neuralfs_playtest.latency import latency_report
    from neuralfs_playtest.protocol import save_json

    (tmp_path / "decisions").mkdir()
    for i, action in enumerate(("launch", "compression", "hold", "jump"), 1):
        save_json(tmp_path / "decisions" / f"{i}.json", dict(action=action, id=i))
    trace = [dict(kind="cockpit", id=2, time=1),
             dict(kind="objective", id=10, decision=2, action="compression", time=1.5, status="received"),
             dict(kind="objective", id=11, decision=2, action="compression", time=5, requested=4,
                  status="complete", observed=3.98),
             dict(kind="radio", id=3, time=8),
             dict(kind="objective", id=12, decision=3, action="hold", time=9, status="received"),
             dict(kind="objective", id=13, decision=3, action="hold", time=10, status="timeout"),
             dict(kind="cockpit", id=4, time=22)]
    report = latency_report(tmp_path, trace, 1)
    assert [s["speed"] for s in report["samples"]] == [1, 4, 4]
    assert report["speed_changes"][0]["observed"] == 3.98
    assert report["samples"][-1]["simulation_seconds"] is None
    assert report["groups"][1]["expired"] == report["groups"][1]["missing_receipts"] == 1
    assert report["groups"][1]["simulation_seconds"] == dict(p50=1, p95=1, maximum=1)
    assert report["groups"][0]["monotonic_ms"]["read"] is None


def test_automatic_rule_rechecks_capability_and_expiry_at_publication(tmp_path):
    import pytest
    from neuralfs_playtest.protocol import queue_rules, queued, save_json, cache, submit

    folder = cache(tmp_path)
    folder.mkdir(parents=True)
    (tmp_path / "decisions").mkdir()
    assignment = dict(policy="live", wire_version=2)
    save_json(tmp_path / "assignment.json", assignment)
    log = folder / "cockpit.jsonl"
    row = dict(kind="cockpit", attempt=1, id=1, time=10, run="run")
    log.write_text(json.dumps(row)+"\n", encoding="utf-8")
    rule = dict(id="bearing", expires=20, when={"kind": "radio"}, do=dict(action="hold"))
    with pytest.raises(ValueError, match="unsupported"):
        queue_rules(tmp_path, 1, [rule])
    save_json(tmp_path / "assignment.json", dict(assignment, capabilities=["queue"]))
    with pytest.raises(ValueError, match="unsupported"):
        queue_rules(tmp_path, 1, [dict(rule, do=dict(action="compression", speed=4))])
    queue_rules(tmp_path, 1, [rule, dict(rule, id="other")])
    assert not queued(tmp_path, row)
    assert queue_rules(tmp_path, 1, cancel="other") == {"queued": ["bearing"]}
    cue = dict(row, id=2, kind="radio", time=11)
    assert queued(tmp_path, cue) == [rule]
    with log.open("a", encoding="utf-8") as file:
        file.write(json.dumps(cue)+"\n"+json.dumps(dict(row, id=3, time=21))+"\n")
    assert submit(tmp_path, 2, automatic=rule, trigger=rule["when"], **rule["do"]) is None
    assert not (folder / "objective.txt").exists()
