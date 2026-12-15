import hashlib
import json

import pytest

from neuralfs_playtest.campaign import CampaignMismatch, CampaignProgress, matching_revision, restore_checkpoint
from neuralfs_playtest.protocol import briefing_authorized, cache, matches, observe, submit
from neuralfs_playtest.tools import FlightTools


@pytest.fixture
def campaign_run(tmp_path):
    run = tmp_path / ".neuralfs-playtests" / "watch"
    players = run / "data" / "players"
    players.mkdir(parents=True)
    (players / "NfsPilot.json").write_text("{}", encoding="utf-8")
    (players / "NfsPilot.Line.csg").write_bytes(b"native pilot save")
    report = {"campaign": {"path": "Line.fcif", "sha256": "campaign-source", "generated": "campaign-native"},
              "files": {"one.fsif": {"sha256": "one-source", "generated": "one-native"},
                        "two.fsif": {"sha256": "two-source", "generated": "two-native"}}}
    return run, report


def briefing(mission, attempt):
    return {"kind": "briefing_ready", "id": attempt * 10, "run": "run", "time": 0.0, "mission": mission,
            "attempt": attempt, "campaign": True}


def debrief(mission, attempt, complete=True):
    state = "complete" if complete else "failed"
    return {"kind": "mission_debrief", "mission": mission, "attempt": attempt, "campaign": True,
            "must_replay": not complete, "primary": [{"name": "Primary", "status": state}]}


def test_campaign_retries_and_advances_through_native_ending(campaign_run):
    run, report = campaign_run
    progress = CampaignProgress(run, report, ["one", "two"])
    for row in (briefing("one", 1), debrief("one", 1, False), briefing("one", 2),
                debrief("one", 2), briefing("two", 3)):
        progress.feed(row)
    assert progress.completed == ["one"]
    assert [(h["from"], h["mission"]) for h in progress.handoffs] == [("one", "one"), ("one", "two")]
    assert [s["all_primary_complete"] for s in progress.sorties] == [False, True]
    assert briefing_authorized(run, {"phase": "briefing", "attempt": 3, "briefing_id": 30})
    progress.feed(debrief("two", 3))
    progress.feed({"kind": "campaign_terminal", "mission": "two", "state": "GS_STATE_MAIN_MENU"})
    assert progress.summary()["completed"] == ["one", "two"]
    with pytest.raises(CampaignMismatch, match="after its final mission"):
        progress.feed(briefing("two", 4))


def test_campaign_repeats_until_the_authored_condition_passes(campaign_run):
    run, report = campaign_run
    gate = '( is-previous-event-true "one.fs2" "Release" )'
    report["advance_conditions"] = {"one": gate, "two": None}
    progress = CampaignProgress(run, report, ["one", "two"])
    for attempt in (1, 2):
        advances = attempt == 2
        progress.feed(briefing("one", attempt))
        progress.feed({"kind": "campaign_advance", "mission": "one", "attempt": attempt,
                       "condition": gate, "satisfied": advances})
        progress.feed({**debrief("one", attempt, False), "must_replay": not advances})
    progress.feed(briefing("two", 3))
    progress.feed({**debrief("two", 3, False), "must_replay": False})
    progress.feed({"kind": "campaign_terminal", "mission": "two"})
    assert progress.completed == ["one", "two"]
    assert [row["advances"] for row in progress.sorties] == [False, True, True]
    assert not any(row["all_primary_complete"] for row in progress.sorties)


@pytest.mark.parametrize(("evidence", "reason"), [
    (None, "No native result"),
    (False, "disagrees"),
])
def test_campaign_refuses_to_advance_without_matching_native_evidence(campaign_run, evidence, reason):
    run, report = campaign_run
    gate = '( is-previous-goal-false "one.fs2" "Primary" )'
    report["advance_conditions"] = {"one": gate}
    progress = CampaignProgress(run, report, ["one"])
    progress.feed(briefing("one", 1))
    if evidence is not None:
        progress.feed({"kind": "campaign_advance", "mission": "one", "attempt": 1,
                       "condition": gate, "satisfied": evidence})
    with pytest.raises(CampaignMismatch, match=reason):
        progress.feed({**debrief("one", 1, False), "must_replay": False})


@pytest.mark.parametrize("complete,next_mission", [(True, "one"), (True, "three"), (False, "two")])
def test_wrong_campaign_handoff_never_permits_launch(campaign_run, complete, next_mission):
    run, report = campaign_run
    progress = CampaignProgress(run, report, ["one", "two"])
    progress.feed(briefing("one", 1))
    progress.feed(debrief("one", 1, complete))
    with pytest.raises(CampaignMismatch, match="Expected"):
        progress.feed(briefing(next_mission, 2))
    assert not briefing_authorized(run, {"phase": "briefing", "attempt": 2, "briefing_id": 20})
    assert progress.summary()["first_unmet"]["mission"] == next_mission


def test_verified_checkpoint_can_resume_and_checks_revision(campaign_run, tmp_path):
    run, report = campaign_run
    order = ["one", "two"]
    progress = CampaignProgress(run, report, order)
    for row in (briefing("one", 1), debrief("one", 1), briefing("two", 2)):
        progress.feed(row)
    new = tmp_path / "resume"
    checkpoint = restore_checkpoint(run, new, report, order)
    assert (new / "data" / "players" / "NfsPilot.Line.csg").read_bytes() == b"native pilot save"
    resumed = CampaignProgress(new, report, order, checkpoint)
    with pytest.raises(CampaignMismatch, match="Expected the two briefing"):
        resumed.feed(briefing("one", 1))
    report["files"]["two.fsif"]["sha256"] = "revised"
    with pytest.raises(ValueError, match="different campaign or mission revision"):
        restore_checkpoint(run, tmp_path / "rejected", report, order)


def public_feed(run, *rows):
    data = cache(run)
    data.mkdir(parents=True, exist_ok=True)
    (run / "decisions").mkdir(exist_ok=True)
    (run / "assignment.json").write_text(json.dumps({"run": "run", "policy": "live", "wire_version": 2}),
                                         encoding="utf-8")
    (data / "cockpit.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def test_attach_replays_public_cursor_and_rejects_stale_sortie(campaign_run):
    run, report = campaign_run
    progress = CampaignProgress(run, report, ["one", "two"])
    first, second = briefing("one", 1), briefing("two", 2)
    for row in (first, debrief("one", 1), second):
        progress.feed(row)
    old = {**first, "id": 11, "kind": "cockpit"}
    receipt = {**first, "id": 12, "kind": "objective", "decision": 11, "status": "received"}
    public_feed(run, first, old, receipt, second)
    response = FlightTools(run.parent.parent).call("attach_run", {"run": run.name})
    assert response["launch_ready"] and response["phase"] == "briefing" and response["cockpit"] == {}
    assert observe(run, 12)["events"] == [second]
    assert response["last_receipt"] == receipt
    with pytest.raises(ValueError, match="previous sortie"):
        submit(run, 11, "hold")
    with pytest.raises(ValueError, match="active cockpit"):
        submit(run, 20, "jump")
    assert submit(run, 20, "launch")["attempt"] == 2


def test_native_objective_acknowledgement_prevents_republication(campaign_run):
    run, _ = campaign_run
    cockpit = {**briefing("one", 1), "kind": "cockpit", "action": "idle"}
    public_feed(run, cockpit)
    sent = submit(run, 10, "order", recipient="Beta", menu="reinforcements")
    receipt = {**cockpit, "kind": "objective", "id": 11, "status": "received", "decision": 10}
    public_feed(run, cockpit, receipt)
    wire = cache(run) / "objective.txt"
    wire.write_text("", encoding="utf-8")
    assert submit(run, 10, "order", recipient="Beta", menu="reinforcements") == sent
    assert wire.read_text(encoding="utf-8") == ""


def test_mcp_starts_campaign_from_fcif_and_optional_resume(campaign_run, monkeypatch):
    run, _ = campaign_run
    workspace = run.parent.parent
    campaign = workspace / "Line.fcif"
    campaign.write_text("campaign: {}\n", encoding="utf-8")
    server = FlightTools(workspace)
    calls = []

    def launch(args, command):
        calls.append((args, command))
        return {"run": "new-run"}

    monkeypatch.setattr(server, "launch", launch)
    assert server.call("start_campaign", {"campaign": "Line.fcif", "resume_run": run.name}) == {"run": "new-run"}
    assert calls == [([campaign.resolve(), "--resume-run", run.resolve()], "playthrough")]


def test_dotted_cockpit_range_matches_only_observed_marker():
    observation = {"markers": {"Still Float": 477}}
    assert matches(observation, {"markers.Still Float__lte": 600})
    assert not matches(observation, {"markers.Lee Float__lte": 500})


def test_resume_allows_only_converter_timestamp_differences(tmp_path):
    original, regenerated = tmp_path / "original", tmp_path / "regenerated"
    native = b"#Mission Info\n$Created: Earlier\n$Modified: Earlier\n\n#Events\n$Formula: ( true )\n"
    prior = {"campaign": {}, "missions": {
        "one.fsif": {"sha256": "source", "generated": hashlib.sha256(native).hexdigest()}}}
    for path in (original, regenerated):
        (cache(path).parent / "missions").mkdir(parents=True)
    (cache(original).parent / "missions" / "one.fs2").write_bytes(native)
    staged = cache(regenerated).parent / "missions" / "one.fs2"
    changed = native.replace(b"Earlier", b"Later")
    staged.write_bytes(changed)
    revision = {"campaign": {}, "missions": {
        "one.fsif": {"sha256": "source", "generated": hashlib.sha256(changed).hexdigest()}}}
    assert matching_revision(prior, revision, original, regenerated)
    staged.write_bytes(changed.replace(b"( true )", b"( false )"))
    assert not matching_revision(prior, revision, original, regenerated)


def test_route_snapshots_all_selected_assertions(tmp_path):
    from pathlib import Path
    from types import SimpleNamespace
    from neuralfs_playtest.runner import Route, load_policy

    campaign = Path(__file__).resolve().parents[1] / "Ships_in_Company/Ships_in_Company.fcif"
    paths = sorted((campaign.parent / "fsif").glob("*.fsif"))
    opts = SimpleNamespace(scenario=None, case="complete-campaign")
    route = Route(opts, campaign, paths, tmp_path, {}, load_policy)
    assert sum(len(pair[0]["checks"]) for pair in route.policies.values()) == 103
    assert len(route.revision["sidecars"]) == 10
    opts.case = "replay-opening"
    route = Route(opts, campaign, paths, tmp_path, {}, load_policy)
    assert route.expect == {"sic_1_1"}
    assert [p["name"] for p in route.policies["sic_1_1"]] == ["early-jump", "on-station"]
    with pytest.raises(ValueError, match="exactly once"):
        Route(opts, campaign, paths + paths[:1], tmp_path, {}, load_policy)


def test_scripted_replay_partitions_results_and_resumes(campaign_run, tmp_path):
    from neuralfs_playtest.route import Route

    run, report = campaign_run
    report.update(run="run", route={"case": "fixture"}, status="passed")
    route = Route.__new__(Route)
    check = dict(name="released", source="fixture", after={"kind": "briefing_ready"},
                 expect={"kind": "debrief", "must_replay": False})
    policy = dict(name="pass", checks=[check])
    route.__dict__.update(limit=2, primary=True, completion=True, counts={}, results=[], active=None,
                          revision=report["route"], expect={"one"}, policies={"one": [policy, policy],
                                                                            "two": [policy, policy]})
    progress = CampaignProgress(run, report, ["one", "two"], route=route)
    for row in (briefing("one", 1), debrief("one", 1, False), briefing("one", 2),
                debrief("one", 2), briefing("two", 3)):
        progress.feed(dict(row, run="run", time=10))
    assert not route.results[0]["replay_covered"]
    assert route.results[1]["checks"][0]["status"] == "passed"
    new = tmp_path / "restore"
    checkpoint = restore_checkpoint(run, new, report, ["one", "two"])
    report["run"] = "resume"
    progress = CampaignProgress(new, report, ["one", "two"], checkpoint, route)
    for row in (briefing("two", 1), debrief("two", 1), {"kind": "campaign_terminal"}):
        progress.feed(dict(row, run="resume", time=10))
    route.reconcile(report, progress.terminal)
    assert report["native_completion"] and report["attempts"] == {"one": 2, "two": 1}
    assert report["first_unmet"]["attempt"] == 1 and report["first_unmet"]["mission"] == "one"
    assert report["status"] == "mission assertion failed"
    report["route"] = {"case": "other"}
    with pytest.raises(ValueError, match="scenario"):
        restore_checkpoint(run, new, report, ["one", "two"])


def test_scripted_replay_retains_frozen_checks_and_rejects_tampering(tmp_path):
    from pathlib import Path
    from types import SimpleNamespace
    from neuralfs_playtest.runner import Route, load_policy

    campaign = Path(__file__).resolve().parents[1] / "Ships_in_Company/Ships_in_Company.fcif"
    paths = sorted((campaign.parent / "fsif").glob("*.fsif"))
    original = SimpleNamespace(scenario=None, case="replay-opening")
    baseline = Route(original, campaign, paths, tmp_path, {}, load_policy)
    replay = tmp_path / "replay"
    replay.mkdir()
    info = {}
    opts = SimpleNamespace(replay=tmp_path)
    route = Route(opts, campaign, paths, replay, info, load_policy, baseline.revision)
    assert info["case"] == "replay-opening"
    assert route.policies == baseline.policies
    with (tmp_path / "sic_1_2.playtest.yaml").open("a", encoding="utf-8") as file:
        file.write("\n# altered case\n")
    with pytest.raises(ValueError, match="recorded campaign scenario"):
        Route(opts, campaign, paths, replay, info, load_policy, baseline.revision)


def test_launch_waits_for_both_streams_and_honours_recorded_attempt(campaign_run):
    from neuralfs_playtest.protocol import public_reader, replay_rules, save_json
    from neuralfs_playtest.runner import launch_scripted, ReplayDiverged

    run, report = campaign_run
    cache(run).mkdir(parents=True)
    (run / "decisions").mkdir()
    save_json(run / "assignment.json", dict(wire_version=2, policy="scripted"))
    gate = briefing("one", 1)
    assert not launch_scripted(run, gate)
    (cache(run) / "cockpit.jsonl").write_text(json.dumps(gate) + "\n", encoding="utf-8")
    public_reader(run).refresh()
    with pytest.raises(BlockingIOError):
        launch_scripted(run, gate)
    CampaignProgress(run, report, ["one"]).feed(gate)
    assert launch_scripted(run, gate)
    rules = replay_rules(run / "decisions", campaign=True)
    assert rules[0]["when"] == dict(kind="briefing_ready", mission="one", attempt=1)
    assert not matches(briefing("one", 2), rules[0]["when"])
    rules[0]["when"]["attempt"] = 2
    with pytest.raises(ReplayDiverged):
        launch_scripted(run, gate, rules)
    assert len(list((run / "decisions").glob("*.json"))) == 1
