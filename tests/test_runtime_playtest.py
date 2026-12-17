"""Player-only flight tools, replay and assertion regressions."""
import io
import json
import os
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
import yaml

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.9 and 3.10
    import tomli as tomllib

from neuralfs_playtest.__main__ import main
from neuralfs_playtest import protocol, tools
from neuralfs_playtest.protocol import cache, evaluate, observe, records, replay_rules, save_json, submit
from neuralfs_playtest.runner import (
    PROFILE_MODS, RETAIL_FILES, briefing_markers, check_native_log, digest, lua_literal,
    load_policy, load_yaml, profile_paths, safe_stages, setup_run, stage_assets, supervise,
)
from neuralfs_playtest.tools import FlightTools, evidence, serve_stdio

ROOT = Path(__file__).resolve().parents[1]
MISSION = ROOT / "Vega_Requiem/fsif/Mission_1_1.fsif"
SHIPS_IN_COMPANY = ROOT / "Ships_in_Company"
REQUIRES_FSO = pytest.mark.skipif(os.environ.get("NEURALFS_RUN_FSO_TESTS") != "1",
                                  reason="requires the local FSO installation")


def test_stages_fiction_from_the_mission_design_act_folder(tmp_path):
    source = tmp_path / "campaign" / "fsif" / "opening.fsif"
    story = source.parents[1] / "Detailed_Mission_Design_Documents" / "Act_1" / "opening_story.txt"
    story.parent.mkdir(parents=True)
    story.write_text("Underway.\n", encoding="utf-8")
    data = tmp_path / "staging" / "data"
    data.mkdir(parents=True)

    stage_assets(source, data, {"mission_flow": {"fiction_viewer": story.name}})

    assert (data / "fiction" / story.name).read_bytes() == story.read_bytes()


def emit(path, row):
    with path.open("a", encoding="utf-8") as file:
        file.write(json.dumps(row) + "\n")


@pytest.fixture
def flight(tmp_path):
    cache(tmp_path).mkdir(parents=True)
    (tmp_path / "decisions").mkdir()
    save_json(tmp_path / "assignment.json", {"assignment": "Investigate the marked point."})
    emit(cache(tmp_path) / "cockpit.jsonl", {"run": "one", "time": 12, "id": 1,
                                             "kind": "radio", "sender": "Ops", "text": "Return to base."})
    return tmp_path


def test_hidden_arrival_does_not_change_pilot_inputs(flight):
    before = observe(flight)
    emit(cache(flight) / "trace.jsonl", {"kind": "arrival", "name": "Undiscovered wing", "time": 12})
    assert observe(flight) == before
    server = FlightTools(flight, flight)
    assert {t["name"] for t in server.available()} == {"read_observation", "submit_objective"}
    with pytest.raises(ValueError, match="unavailable"):
        server.call("review_run", {})
    assert "Undiscovered" not in json.dumps(server.call("read_observation", {}))


def test_partial_line_is_not_consumed(flight):
    path = cache(flight) / "cockpit.jsonl"
    original, pos = records(path)
    with path.open("ab") as out:
        out.write(b'{"kind":"ended"')
    assert records(path, pos) == ([], pos)
    with path.open("ab") as out:
        out.write(b',"time":14,"id":2}\n')
    assert len(records(path, pos)[0]) == 1
    assert len(original) == 1


def test_corrupt_jsonl_records_are_skipped_and_the_cursor_moves(flight):
    path = cache(flight) / "cockpit.jsonl"
    _, offset = records(path)
    with path.open("ab") as out:
        out.write(b'truncated JSON\n[]\n{"kind":"\xff"}\n{"kind":"cockpit","time":"bad","id":2}\n')
    emit(path, {"kind": "cockpit", "time": 14, "id": 3})
    rows, new_offset = records(path, offset)
    assert rows == [{"kind": "cockpit", "time": 14, "id": 3}]
    assert new_offset == path.stat().st_size
    assert records(path, new_offset) == ([], new_offset)


@pytest.mark.parametrize("observation", [True, False, 1.0, "1", 0])
def test_submit_requires_an_integer_observation_id(flight, observation):
    with pytest.raises(ValueError, match="positive integer"):
        submit(flight, observation, "hold")
    assert not list((flight / "decisions").glob("*.json"))


def test_new_objective_can_follow_an_unsuccessful_publication(flight, monkeypatch):
    original_write = protocol.atomic_write
    wire = cache(flight) / "objective.txt"
    wire.write_text("previous wire", encoding="utf-8")

    def fail_objective(path, text):
        if path == wire:
            raise PermissionError("locked objective")
        original_write(path, text)

    monkeypatch.setattr(protocol, "atomic_write", fail_objective)
    with pytest.raises(PermissionError, match="locked"):
        submit(flight, 1, "hold")
    assert wire.read_text(encoding="utf-8") == "previous wire"
    assert not (flight / "decisions" / "00000001.json").exists()
    monkeypatch.setattr(protocol, "atomic_write", original_write)
    emit(cache(flight) / "cockpit.jsonl", {"run": "one", "time": 13, "id": 2, "kind": "cockpit", "action": "idle"})
    assert submit(flight, 2, "jump")["id"] == 2


def test_submit_reads_cockpit_receipts_after_acquiring_the_publish_lock(flight, monkeypatch):
    submit(flight, 1, "hold")
    path = cache(flight) / "cockpit.jsonl"
    emit(path, {"run": "one", "time": 13, "id": 2, "kind": "cockpit", "action": "idle"})
    original_lock = protocol.publish_lock

    @contextmanager
    def publish_with_receipt(directory):
        with original_lock(directory):
            emit(path, {"run": "one", "time": 14, "id": 3, "kind": "objective", "decision": 1,
                        "status": "received", "action": "hold"})
            yield

    monkeypatch.setattr(protocol, "publish_lock", publish_with_receipt)
    assert submit(flight, 2, "jump")["id"] == 2


@pytest.mark.parametrize(("actual", "wanted"), [(True, 1), (1, True), (2, "1"), (float("inf"), 1), (1, None)])
def test_range_matching_requires_finite_numbers(actual, wanted):
    assert not protocol.matches({"distance": actual}, {"distance__gte": wanted})
    assert not protocol.matches({"distance": actual}, {"distance__lte": wanted})


def test_replay_and_idempotent_publication(flight):
    args = dict(observation=1, action="withdraw", target="Nav", stop="arrive",
                duration=40, until_radio="jump now")
    result = submit(flight, **args)
    assert submit(flight, **args) == result
    assert (cache(flight) / "objective.txt").read_text().splitlines()[-1] == "jump now"
    rule, = replay_rules(flight / "decisions")
    assert rule["when"] == {"kind": "radio", "sender": "Ops", "text": "Return to base."}
    assert rule["do"]["action"] == "withdraw"
    with pytest.raises(ValueError, match="different"):
        submit(flight, 1, "jump")
    with pytest.raises(ValueError, match="single-line"):
        submit(flight, 1, "hold", stop="newline\nin a field")


def test_reject_stale_unknown_or_closed_decision(flight):
    with pytest.raises(ValueError, match="active flight"):
        submit(flight, 2, "hold")
    emit(cache(flight) / "cockpit.jsonl", {"run": "one", "time": 80, "id": 2, "kind": "cockpit", "action": "idle"})
    with pytest.raises(ValueError, match="expired"):
        submit(flight, 1, "hold", duration=3)
    submit(flight, 2, "hold")
    with pytest.raises(ValueError, match="later"):
        submit(flight, 1, "hold", duration=100)
    save_json(flight / "result.json", {"status": "inconclusive"})
    with pytest.raises(ValueError, match="active flight"):
        submit(flight, 2, "jump")


def test_wait_for_lua_receipt_before_publishing_another_decision(flight):
    submit(flight, 1, "hold")
    emit(cache(flight) / "cockpit.jsonl", {"run": "one", "time": 13, "id": 2, "kind": "cockpit", "action": "idle"})
    with pytest.raises(BlockingIOError, match="receipt"):
        submit(flight, 2, "jump")
    assert not (flight / "decisions" / "00000002.json").exists()
    emit(cache(flight) / "cockpit.jsonl", {"run": "one", "time": 13, "id": 3, "kind": "objective",
                                         "action": "hold", "decision": 1, "status": "received"})
    assert submit(flight, 3, "jump")["id"] == 3


def test_recorded_policy_cannot_be_overwritten_by_the_live_pilot(flight):
    save_json(flight / "assignment.json", {"assignment": "Return to base.", "policy": "replay"})
    assert [t["name"] for t in FlightTools(flight, flight).available()] == ["read_observation"]
    with pytest.raises(ValueError, match="recorded"):
        submit(flight, 1, "jump")
    assert submit(flight, 1, "jump", trigger={"kind": "radio"})["action"] == "jump"


def test_assertions_distinguish_pilot_failure_deadline_and_debrief():
    rule = {"name": "return completed", "source": "goals.Return", "after": {"kind": "warp_request"},
            "expect": {"kind": "goal", "phase": "debrief", "status": "complete"}}
    loss = [{"kind": "pilot_lost", "time": 11}]
    assert evaluate([rule], loss)[0]["status"] == "inconclusive"
    arrival = {"kind": "warp_request", "time": 20}
    failure = {"kind": "goal", "phase": "debrief", "status": "failed", "time": 23}
    final = {"kind": "debrief", "time": 23}
    report, = evaluate([rule], [arrival, failure, final])
    assert report["status"] == "mission assertion failed"
    assert report["observed"] == failure and report["precondition"] == arrival
    short = dict(rule, within=2)
    assert evaluate([short], [arrival, dict(failure, status="complete"), final])[0]["status"] == "mission assertion failed"
    assert evaluate([rule], [arrival, dict(failure, status="complete"), final])[0]["status"] == "passed"


def test_zero_second_window_includes_trigger_and_requires_present_null():
    check = dict(name="nullable", source="trace", after={"kind": "goal"}, within=0,
                 expect={"status": None, "view.target": None})
    row = dict(kind="goal", time=1, status=None, view={"target": None})
    assert evaluate([check], [row])[0]["status"] == "passed"
    for missing in (dict(row, view={}), dict(row, view=None), dict(kind="goal", time=1, view=row["view"])):
        assert evaluate([check], [missing, dict(row, time=1.1)])[0]["status"] == "mission assertion failed"


def test_uninspected_stage_and_unreached_branch_are_inconclusive():
    check = {"name": "debrief", "source": "stage", "after": {"kind": "jump"},
             "forbid": {"kind": "stage", "text__contains": "shield"}, "unless_seen": {"kind": "encounter"}}
    trace = [{"kind": k, "time": i} for i, k in enumerate(("jump", "uninspected_stage", "debrief"))]
    assert evaluate([check], trace)[0]["status"] == "inconclusive"
    assert evaluate([check], [trace[0], trace[-1]])[0]["status"] == "passed"
    assert evaluate([check], [{"kind": "encounter", "time": 0}, *trace])[0]["status"] == "inconclusive"


def test_handoff_closes_assertions_started_before_the_checkpoint():
    check = {"name": "resume", "source": "loadout", "after": {"kind": "briefing_ready"},
             "forbid": {"kind": "sortie_started"}}
    briefing = {"kind": "briefing_ready", "time": 1}
    handoff = {"kind": "handoff", "time": 2}
    assert evaluate([check], [briefing, handoff])[0]["status"] == "passed"
    assert evaluate([check], [handoff, {**briefing, "time": 3}])[0]["status"] == "inconclusive"


def test_mcp_transport_and_editor_permissions(flight):
    messages = [{"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
                {"method": "notifications/initialized"}, {"id": 2, "method": "tools/list"},
                {"id": 3, "method": "tools/call", "params": {"name": "read_observation", "arguments": {}}},
                {"id": 4, "method": "tools/call", "params": {"name": "test_repair", "arguments": {}}}]
    inp = io.StringIO("\n".join(json.dumps(dict(jsonrpc="2.0", **m)) for m in messages) + "\n")
    output = io.StringIO()
    serve_stdio(flight, inp, output)
    replies = [json.loads(l)["result"] for l in output.getvalue().splitlines()]
    assert replies[0]["protocolVersion"] == "2025-06-18"
    assert {t["name"] for t in replies[1]["tools"]} == {"read_observation", "submit_objective"}
    assert json.loads(replies[2]["content"][0]["text"])["cursor"] == 1
    assert replies[3]["isError"]
    catalog = io.StringIO()
    inp.seek(0)
    serve_stdio(flight, inp, catalog, static_catalog=True)
    stable = [json.loads(line)["result"] for line in catalog.getvalue().splitlines()]
    assert not stable[0]["capabilities"]["tools"]["listChanged"]
    assert {"start_run", "submit_objective", "review_run"} <= {t["name"] for t in stable[1]["tools"]}
    assert stable[3]["isError"]
    zoo = json.loads((ROOT / ".roo/mcp.json").read_text(encoding="utf-8"))
    assert "--static-catalog" in zoo["mcpServers"]["neuralfs"]["args"]


def test_stdio_returns_one_error_per_malformed_request_then_accepts_ping(flight):
    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": None},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
         "params": {"name": "read_observation", "arguments": None}},
        {"jsonrpc": "2.0", "id": 3, "method": "ping"},
    ]
    stdin = io.StringIO("\n{ malformed json\n" + "\n".join(map(json.dumps, requests)) + "\n")
    output = io.StringIO()
    serve_stdio(flight, stdin, output)
    parse_error, bad_params, bad_args, ping = map(json.loads, output.getvalue().splitlines())
    assert (parse_error["id"], parse_error["error"]["code"]) == (None, -32700)
    assert (bad_params["id"], bad_params["error"]["code"]) == (1, -32602)
    assert (bad_args["id"], bad_args["error"]["code"]) == (2, -32602)
    assert ping["id"] == 3 and ping["result"] == {}


def test_catalog_failure_cannot_send_a_second_response(monkeypatch):
    api = Mock()
    api.available.side_effect = ValueError("unreadable report")
    monkeypatch.setattr(tools, "FlightTools", Mock(return_value=api))
    stdin = io.StringIO('{"jsonrpc":"2.0","id":9,"method":"ping"}\n')
    output = io.StringIO()
    serve_stdio(instream=stdin, outstream=output)
    assert list(map(json.loads, output.getvalue().splitlines())) == [{"jsonrpc": "2.0", "id": 9, "result": {}}]
    api.close.assert_called_once()


def test_stdio_eof_terminates_and_reaps_the_owned_process(monkeypatch, tmp_path):
    api = FlightTools(tmp_path)
    process = Mock(pid=321)
    process.poll.return_value = None
    api.process = process
    monkeypatch.setattr(tools, "FlightTools", Mock(return_value=api))
    if os.name == "nt":
        with patch.object(tools.subprocess, "run") as terminate:
            serve_stdio(instream=io.StringIO(), outstream=io.StringIO())
        assert terminate.call_args.args[0] == ["taskkill", "/PID", "321", "/T", "/F"]
    else:
        with patch.object(tools.os, "killpg") as terminate:
            serve_stdio(instream=io.StringIO(), outstream=io.StringIO())
        terminate.assert_called_once_with(321, tools.signal.SIGKILL)
    process.wait.assert_called_once_with(timeout=5)


def test_read_observation_keeps_report_published_as_the_launcher_exits(flight):
    api = FlightTools(flight, flight)
    process = Mock(returncode=0)

    def finish():
        save_json(flight / "result.json", {"status": "passed", "proof": "verified"})
        return 0

    process.poll.side_effect = finish
    api.process = process
    assert api.call("read_observation", {})["phase"] == "finished"
    assert json.loads((flight / "result.json").read_text(encoding="utf-8"))["proof"] == "verified"


def test_stdin_mcp_uses_explicit_workspace_instead_of_editor_cwd(tmp_path, monkeypatch):
    workspace = tmp_path / "mission workspace"
    workspace.mkdir()
    mission = workspace / "mission.fsif"
    mission.touch()
    monkeypatch.chdir(tmp_path)
    launched = []

    def launch(api, flags):
        launched.append((api.root, flags[0]))
        return {"run": "test-run"}

    monkeypatch.setattr(FlightTools, "launch", launch)
    request = {"jsonrpc": "2.0", "id": 6, "method": "tools/call",
               "params": {"name": "start_run", "arguments": {"mission": mission.name, "case": "test"}}}
    monkeypatch.setattr(tools.sys, "stdin", io.StringIO(json.dumps(request) + "\n"))
    output = io.StringIO()
    monkeypatch.setattr(tools.sys, "stdout", output)
    assert main(["tools", "--root", str(workspace), "--static-catalog"]) == 0
    assert json.loads(output.getvalue())["id"] == 6
    assert launched == [(workspace, mission)]


def test_mcp_uses_requested_profile_and_speed_for_both_run_types(tmp_path, monkeypatch):
    api = FlightTools(tmp_path)
    profile = tmp_path / "local.yaml"
    profile.touch()
    mission, campaign = tmp_path / "mission.fsif", tmp_path / "pair.fcif"
    mission.touch()
    campaign.touch()
    seen = Mock(return_value={"ready": True})
    monkeypatch.setattr(tools, "check_setup", seen)
    launch = Mock(return_value={"run": "test-run"})
    monkeypatch.setattr(api, "launch", launch)
    options = {"profile": profile.name, "speed": 4}
    assert api.call("check_setup", options) == {"ready": True, "speed": 4}
    selected, = seen.call_args.args
    assert (selected.profile, selected.speed) == (str(profile), 4)
    api.call("start_run", {"mission": mission.name, "case": "test", **options})
    api.call("start_campaign", {"campaign": campaign.name, **options})
    assert [call.args[0][-4:] for call in launch.call_args_list] == [["--profile", str(profile), "--speed", 4]] * 2
    with pytest.raises(ValueError, match="speed must be"):
        api.call("check_setup", {"speed": True})
    config = json.loads((ROOT / "opencode.json").read_text(encoding="utf-8"))
    role = config["agent"]["runtime-playtesting-agent"]
    assert role["permission"]["*"] == "deny"
    assert role["mode"] == "all"
    assert "{file:./Documentation/agent-self-criticism-guide.md}" not in role["prompt"]


def test_codex_playtest_server_configuration():
    with (ROOT / ".codex/config.toml").open("rb") as config:
        server = tomllib.load(config)["mcp_servers"]["neuralfs"]
    assert server["command"] == "python"
    assert server["args"] == ["-m", "neuralfs_playtest", "tools", "--static-catalog"]
    assert set(server["env_vars"]) == {"NEURALFS_KNOSSOS", "NEURALFS_FSO_BINARY", "NEURALFS_FS2_ROOT"}
    assert server["tools"]["apply_verified_repair"]["approval_mode"] == "prompt"


@pytest.mark.parametrize(
    ("rel_path", "root_key", "expected_type"),
    [
        (".mcp.json", "mcpServers", "stdio"),
        (".vscode/mcp.json", "servers", "stdio"),
        (".cursor/mcp.json", "mcpServers", None),
        (".gemini/settings.json", "mcpServers", None),
        (".roo/mcp.json", "mcpServers", None),
    ],
)
def test_cross_editor_playtest_mcp_configurations(rel_path, root_key, expected_type):
    data = json.loads((ROOT / rel_path).read_text(encoding="utf-8"))
    server = data[root_key]["neuralfs"]
    assert server["command"] == "python"
    assert server["args"] == ["-m", "neuralfs_playtest", "tools", "--static-catalog"]
    if expected_type is not None:
        assert server["type"] == expected_type


def test_missing_installation_reports_runner_error(tmp_path):
    out = tmp_path / "run"
    code = main(["run", str(MISSION), "--case", "early-jump", "--binary", str(tmp_path / "missing"),
                 "--output", str(out)])
    assert code == 2
    assert "FSO binary" in json.loads((out / "result.json").read_text())["reason"]


@pytest.mark.parametrize(("host", "settings_folder", "relative_binary"), [
    ("win32", "Roaming", "windows/x64_avx/fs2_open_x64_AVX-FASTDBG.exe"),
    ("linux", "custom-config", "linux/fs2_open_x86_64-FASTDBG.AppImage"),
    ("linux", ".config", "linux/fs2_open_x86_64-FASTDBG"),
    ("darwin", "Library/Application Support", "macosx/fs2_open-FASTDBG.app/Contents/MacOS/fs2_open-FASTDBG"),
])
def test_discovers_knossos_library_and_platform_build(tmp_path, monkeypatch, host, settings_folder, relative_binary):
    monkeypatch.setattr("neuralfs_playtest.runner.sys.platform", host)
    monkeypatch.setattr("neuralfs_playtest.runner.platform.machine", lambda: "x86_64")
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setenv("APPDATA", str(tmp_path / "Roaming"))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    if settings_folder == "custom-config":
        monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / settings_folder))
    for key in ("NEURALFS_KNOSSOS", "NEURALFS_FS2_ROOT", "NEURALFS_FSO_BINARY"):
        monkeypatch.delenv(key, raising=False)

    library = tmp_path / "library"
    settings = tmp_path / settings_folder / "KnossosNET" / "settings.json"
    settings.parent.mkdir(parents=True)
    settings.write_text(json.dumps({"libraryPaths": [str(tmp_path / "unavailable"), str(library)]}), encoding="utf-8")
    fs2 = library / "FS2"
    fs2.mkdir(parents=True)
    for name in RETAIL_FILES:
        (fs2 / name).touch()
    for mod in PROFILE_MODS:
        (fs2 / mod).mkdir()
    binary, newer, newest = [library / "bin" / version / relative_binary
                             for version in ("FSO-25.0.0", "FSO-26.9.0", "FSO-26.10.0")]
    for program in (binary, newer, newest):
        program.parent.mkdir(parents=True)
        program.touch()
        program.chmod(0o755)
    opts = SimpleNamespace(profile="fsport25", fs2_root=None, binary=None)
    assert profile_paths(opts) == (binary, fs2, PROFILE_MODS)
    binary.unlink()
    assert profile_paths(opts)[0] == newest
    opts.binary = newer
    assert profile_paths(opts)[0] == newer


@pytest.mark.parametrize("window", ["-1", ".nan", ".inf", '"5"', "true"])
def test_invalid_assertion_window_is_rejected_before_launch(tmp_path, monkeypatch, window):
    scenario = tmp_path / "window.playtest.yaml"
    scenario.write_text(f"""\
cases:
  window:
    assignment: Hold position.
    checks:
      - name: No premature warp
        source: trace
        after: {{kind: objective}}
        forbid: {{kind: warp}}
        within: {window}
""", encoding="utf-8")
    monkeypatch.setattr("neuralfs_playtest.runner.profile_paths", lambda _opts: (None, tmp_path, []))
    out = tmp_path / "run"
    assert main(["run", str(MISSION), "--case", "window", "--scenario", str(scenario), "--output", str(out)]) == 2
    result = json.loads((out / "result.json").read_text(encoding="utf-8"))
    assert "Assertion 'No premature warp' needs a finite, non-negative number" in result["reason"]
    assert not (out / "process.log").exists()


@pytest.mark.parametrize(("path", "value", "error"), [
    (("sample_seconds",), True, "sample_seconds"),
    (("sample_seconds",), float("nan"), "sample_seconds"),
    (("case", "mission_timeout"), 0, "mission_timeout"),
    (("case", "mission_timeout"), float("inf"), "mission_timeout"),
    (("markers",), "Nav One", "markers"),
    (("markers",), ["\n"], "markers"),
    (("case", "rules"), {}, "rules must be a list"),
    (("check", "after"), {}, "nonempty"),
    (("check", "expect"), {}, "nonempty"),
    (("check", "unless_seen"), "yes-please", "unless_seen"),
    (("check", "unless_seen"), None, "unless_seen"),
    (("check", "unless_seen"), {}, "nonempty"),
    (("check", "unless_seen"), {"time__gte": "soon"}, "requires a finite number"),
    (("rule", "when"), {"time__gte": "soon"}, "requires a finite number"),
    (("rule", "do"), {"action": "invent"}, "Invalid objective"),
    (("rule", "do"), {"action": "hold", "duration": True}, "Invalid objective or duration"),
    (("rule", "do"), {"action": "hold", "stop": ""}, "Specify a stop condition"),
    (("rule", "do"), {"action": "hold", "observation": 5}, "supported objective fields"),
    (("rule", "do"), {"action": "order", "menu": "wings", "order": "Cover me"}, "Supply the recipient"),
])
def test_scenario_rejects_invalid_policy_before_launch(tmp_path, monkeypatch, path, value, error):
    rule = {"when": {"kind": "cockpit"}, "do": {"action": "hold"}}
    case = {"assignment": "Hold position.", "rules": [rule],
            "checks": [{"name": "Reach debriefing", "source": "trace",
                        "after": {"kind": "debrief"}, "expect": {"kind": "finished"}}]}
    spec = {"cases": {"preflight": case}}
    containers = {"case": case, "rule": rule, "check": case["checks"][0]}
    container = spec if len(path) == 1 else containers[path[0]]
    container[path[-1]] = value
    scenario = tmp_path / "preflight.playtest.yaml"
    scenario.write_text(yaml.safe_dump(spec), encoding="utf-8")
    monkeypatch.setattr("neuralfs_playtest.runner.profile_paths", lambda _: (None, tmp_path, []))
    launch = Mock()
    monkeypatch.setattr("neuralfs_playtest.runner.supervise", launch)
    out = tmp_path / "run"
    assert main(["run", str(MISSION), "--case", "preflight", "--scenario", str(scenario), "--output", str(out)]) == 2
    assert error in json.loads((out / "result.json").read_text(encoding="utf-8"))["reason"]
    launch.assert_not_called()


@pytest.mark.parametrize("pattern", [{}, {"kind": "goal", "staus": "complete"}])
def test_invalid_forbid_fails_even_for_inactive_campaign_checks(pattern):
    check = dict(name="goal", source="trace", after={"kind": "goal"})
    case = dict(assignment="Wait.", checks=[dict(check, expect={"kind": "goal"})],
                campaign_checks=[dict(check, forbid=pattern)], rules=[{"when": {}, "do": {"action": "hold"}}])
    with pytest.raises(ValueError, match="forbid"):
        load_policy({"cases": {"hold": case}}, "hold", "scenario", campaign=False)
    case["campaign_checks"][0]["forbid"] = {"kind": "goal", "status": "failed"}
    assert load_policy({"cases": {"hold": case}}, "hold", "scenario", campaign=False)[-1] == case["checks"]


def test_lua_literal_uses_lua_null_and_sequence_syntax():
    assert lua_literal((True, None, [2, False])) == "{true,nil,{2,false}}"


def test_safe_stages_ignore_operators_in_strings_and_reject_effectful_calls():
    stages = [{"display_condition": condition} for condition in [
        None, '( and ( >= ( mission-time ) 5 ) ( string-equals "Contact (south)" "Contact (south)" ) )',
        '( perform-actions ( true ) ( modify-variable "Result" 1 ) )',
        '( or ( true ) ( send-message "#Command" "High" "Stand by" ) )',
        '( true ) ( true )',
    ]]
    assert safe_stages({"mission_flow": {"debriefing": {"stages": stages}}}) == [True, True, False, False, False]


def test_runner_treats_null_mission_flow_as_empty_for_evidence(tmp_path):
    mission = {"mission_flow": None}
    assert briefing_markers(mission, None) == {}
    assert safe_stages(mission) == []
    stage_assets(tmp_path / "nullable.fsif", tmp_path / "data", mission)


def test_native_fatal_output_is_read_through_the_last_byte(tmp_path, monkeypatch):
    log = tmp_path / "data" / "fs2_open.log"
    log.parent.mkdir()
    log.write_bytes(b"Starting FSO\r\nLUA ERROR: shutdown failure")
    assert check_native_log(log, 0) == len(b"Starting FSO\r\n")
    engine = Mock(returncode=0)
    engine.poll.return_value = 0
    monkeypatch.setattr("neuralfs_playtest.runner.subprocess.Popen", Mock(return_value=engine))
    with pytest.raises(RuntimeError, match="LUA ERROR: shutdown failure"):
        supervise(SimpleNamespace(), tmp_path, ["fso"], tmp_path, [])


def test_engine_cleanup_retries_locks_and_preserves_the_run_result(tmp_path, monkeypatch):
    out = tmp_path / "run"
    attempts = {"fso.exe": 0, "locked.dll": 0}
    original_unlink = Path.unlink

    def stage_engine(_opts, run, _report):
        copies = run / "engine"
        copies.mkdir()
        for name in attempts:
            (copies / name).touch()
        raise ValueError("Scenario could not finish staging")

    def unlink_copy(path, *args, **kwargs):
        if path.parent == out / "engine":
            attempts[path.name] += 1
            if path.name == "locked.dll" or attempts[path.name] == 1:
                raise PermissionError("locked by another process")
        return original_unlink(path, *args, **kwargs)

    monkeypatch.setattr("neuralfs_playtest.runner.setup_run", stage_engine)
    monkeypatch.setattr("neuralfs_playtest.runner.time.sleep", Mock())
    monkeypatch.setattr(Path, "unlink", unlink_copy)
    assert main(["run", str(MISSION), "--case", "early-jump", "--output", str(out)]) == 2
    result = json.loads((out / "result.json").read_text(encoding="utf-8"))
    assert result["reason"] == "Scenario could not finish staging"
    assert result["cleanup_warnings"] == ["Could not remove locked.dll: locked by another process"]
    assert not (out / "engine" / "fso.exe").exists()
    assert attempts == {"fso.exe": 2, "locked.dll": 5}


def test_only_navigation_icons_on_delivered_stages_qualify_as_markers():
    stage = {"text": "Follow Blue to Nav\nBravo.", "icons": [
        {"icon_type": "Waypoint", "label": "Nav Bravo"},
        {"icon_type": "Fighter", "label": "Blue"}, {"icon_type": "Waypoint", "label": "Undisclosed"},
        {"icon_type": "Waypoint"}, {"icon_type": "Jump Node", "label": ""}]}
    mission = {"mission_flow": {"briefing": {"stages": [stage]}}}
    expected = {"Follow Blue to Nav Bravo.": ["Nav Bravo"]}
    assert briefing_markers(mission, ["Blue", "Nav Bravo", "Undisclosed"]) == expected
    assert briefing_markers(mission, None) == expected


def test_briefing_markers_match_engine_text_after_punctuation_replacement():
    stage = {"text": "Fly to\r\n$quoteNav $backslash 1$quote.", "icons": [
        {"icon_type": "Waypoint", "label": "Nav $backslash 1"}]}
    mission = {"mission_flow": {"briefing": {"stages": [stage]}}}
    assert briefing_markers(mission, None) == {'Fly to "Nav \\ 1".': ["Nav \\ 1"]}


@pytest.mark.parametrize("briefing", [
    "  briefing: null\n",
    "  briefing:\n    stages: null\n",
    "  briefing:\n    stages:\n      - text: Navigation\n        icons: null\n",
])
def test_playtest_stages_null_mission_collections(tmp_path, monkeypatch, briefing):
    source = tmp_path / "nullable.fsif"
    demo = ROOT / "tests/fixtures/native_cockpit.fsif"
    setup, _, _ = demo.read_text(encoding="utf-8").partition("mission_flow:\n")
    source.write_text(setup + "mission_flow:\n" + briefing + "  debriefing: null\n", encoding="utf-8")
    scenario = source.with_suffix(".playtest.yaml")
    scenario.write_text("""\
cases:
  nullable:
    assignment: Complete the mission.
    checks:
      - name: Reach debriefing
        source: mission_flow.debriefing
        after: {kind: debrief}
        expect: {kind: debrief}
""", encoding="utf-8")
    binary = tmp_path / "fso.exe"
    binary.touch()
    monkeypatch.setattr("neuralfs_playtest.runner.profile_paths", lambda _opts: (binary, tmp_path, []))

    def finish_flight(_opts, run, _command, _root, _rules, _campaign):
        trace = cache(run) / "trace.jsonl"
        emit(trace, {"kind": "debrief", "time": 1})
        emit(trace, {"kind": "finished", "time": 1})
        return []

    monkeypatch.setattr("neuralfs_playtest.runner.supervise", finish_flight)
    out = tmp_path / "run"
    assert main(["run", str(source), "--case", "nullable", "--output", str(out)]) == 0
    assert (cache(out).parent / "missions" / "nullable.fs2").is_file()


@pytest.mark.parametrize("failed_source", ["mission_flow.debriefing", "mission_flow.events"])
@pytest.mark.parametrize("data", ["mission_flow: null", "mission_flow: {debriefing: null, events: null, goals: null}"])
def test_review_handles_null_mission_sections(flight, failed_source, data):
    source = flight / "mission.fsif"
    source.write_text(data + "\n", encoding="utf-8")
    save_json(flight / "result.json", {"first_unmet": {"source": failed_source},
                                      "files": {source.name: {"source": str(source), "sha256": digest(source)}}})
    assert evidence(flight)["source_excerpt"] == []


def test_review_preserves_report_and_cockpit_evidence_if_source_yaml_is_invalid(flight):
    source = flight / "mission.fsif"
    source.write_text("mission_flow: [unclosed\n", encoding="utf-8")
    save_json(flight / "result.json", {"status": "mission assertion failed", "first_unmet": {"source": "events.Gate"},
                                      "files": {source.name: {"source": str(source), "sha256": digest(source)}}})
    for kind in ("radio", "objective"):
        emit(cache(flight) / "trace.jsonl", {"kind": kind, "time": 12})
    review = evidence(flight)
    assert review["status"] == "mission assertion failed"
    assert review["source_excerpt_error"]
    assert [row["kind"] for row in review["evidence"]] == ["radio", "objective"]


def test_repair_replays_then_checks_adjacent_case_before_applying(tmp_path, monkeypatch):
    source = tmp_path / "mission.fsif"
    original = b"\xef\xbb\xbfmission_flow:\r\n  events: []\r\n  goals: []\r\n"
    source.write_bytes(original)
    binary = tmp_path / "fso"
    binary.touch()
    base = tmp_path / "baseline"
    base.mkdir()
    snapshot = base / "scenario.yaml"
    snapshot.write_text("cases: {}")
    sibling = tmp_path / "next.fsif"
    sibling.write_bytes(b"mission_flow: {}")
    campaign = tmp_path / "campaign.fcif"
    campaign.write_bytes(b"campaign: {}")
    report = {"case": "early", "profile": "fsport25", "scenario": str(tmp_path / "moved.yaml"),
              "scenario_sha256": digest(snapshot), "binary": str(binary), "binary_sha256": digest(binary),
              "fs2_root": str(tmp_path), "speed": 1, "status": "mission assertion failed",
              "campaign": {"path": str(campaign), "sha256": digest(campaign)},
              "files": {p.name: {"source": str(p), "sha256": digest(p)} for p in (source, sibling)}}
    save_json(base / "result.json", report)
    calls = []
    def fake_launch(cmd, **kwargs):
        calls.append(cmd)
        kwargs["stderr"].write(b"launcher output")
    monkeypatch.setattr("neuralfs_playtest.tools.subprocess.Popen", fake_launch)
    api = FlightTools(tmp_path, base)
    read = api.call("read_source", {"source": "mission", "find": "events", "count": 2})
    assert read["line"] == 2 and read["text"] == "  events: []\n  goals: []"
    assert api.call("read_observation", {})["state"] == "finished"
    api.call("test_repair", {"old": read["text"], "new": "  events: []\n  goals: [Return]"})
    assert (api.run / "launcher.log").read_bytes() == b"launcher output"
    assert calls[-1][calls[-1].index("--replay") + 1] == str(base)
    assert calls[-1][calls[-1].index("--scenario") + 1] == str(snapshot)
    assert source.read_bytes() == original
    with pytest.raises(ValueError, match="unavailable"):
        api.call("apply_verified_repair", {"authorized": True})
    candidate = api.trial.variant
    files = {**report["files"], source.name: {"source": str(candidate), "sha256": digest(candidate)}}
    passed = {**report, "status": "passed", "files": files}
    baseline_run = api.run
    save_json(baseline_run / "result.json", passed)
    assert "apply_verified_repair" not in {tool["name"] for tool in api.available()}
    with pytest.raises(ValueError, match="unavailable"):
        api.call("apply_verified_repair", {"authorized": True})
    for invalid in ("early", "", "  ", None):
        with pytest.raises(ValueError, match="distinct"):
            api.call("verify_adjacent_case", {"case": invalid})
    assert api.run == baseline_run and source.read_bytes() == original
    api.call("verify_adjacent_case", {"case": "late"})
    assert "--replay" not in calls[-1] and calls[-1][calls[-1].index("--case") + 1] == "late"
    adjacent = {**passed, "case": "late"}
    for change in ({"status": "inconclusive"}, {"status": "mission assertion failed"},
                   {"case": "early"}, {"files": report["files"]}, {"scenario_sha256": "stale"}):
        save_json(api.run / "result.json", {**adjacent, **change})
        with pytest.raises(ValueError, match="unavailable"):
            api.call("apply_verified_repair", {"authorized": True})
        assert source.read_bytes() == original
    save_json(api.run / "result.json", adjacent)
    assert "apply_verified_repair" in {tool["name"] for tool in api.available()}
    with pytest.raises(ValueError, match="authorized"):
        api.call("apply_verified_repair", {"authorized": False})
    for path in (sibling, campaign, binary, snapshot, candidate):
        saved = path.read_bytes()
        path.write_bytes(saved + b"changed")
        with pytest.raises(ValueError, match="changed"):
            api.call("apply_verified_repair", {"authorized": True})
        assert source.read_bytes() == original
        path.write_bytes(saved)
    source.write_bytes(original + b"# concurrent edit\r\n")
    with pytest.raises(ValueError, match="changed"):
        api.call("apply_verified_repair", {"authorized": True})
    source.write_bytes(original)
    api.call("apply_verified_repair", {"authorized": True})
    assert source.read_bytes() == original.replace(b"goals: []", b"goals: [Return]")


def test_campaign_repair_selects_the_second_mission_in_a_playthrough(tmp_path, monkeypatch):
    baseline = tmp_path / "baseline"
    baseline.mkdir()
    campaign = tmp_path / "campaign.fcif"
    campaign.write_text("missions: []\n", encoding="utf-8")
    first, second = tmp_path / "first.fsif", tmp_path / "second.fsif"
    first.write_text("name: First\n", encoding="utf-8")
    second.write_text("name: Second\n", encoding="utf-8")
    binary = tmp_path / "engine"
    binary.touch()
    save_json(baseline / "result.json", {
        "mode": "playthrough", "case": "campaign-playthrough", "profile": "fsport25", "mission": str(first),
        "binary": str(binary), "binary_sha256": digest(binary), "fs2_root": str(tmp_path), "speed": 1,
        "campaign": {"path": str(campaign), "source": str(campaign), "sha256": digest(campaign)},
        "files": {p.name: {"path": str(p), "source": str(p), "sha256": digest(p)} for p in (first, second)},
    })
    api = FlightTools(tmp_path, baseline)
    launched = Mock(return_value={"run": "candidate"})
    monkeypatch.setattr(api, "launch", launched)
    api.call("test_repair", {"mission": "second.fs2", "old": "name: Second", "new": "name: Repaired"})
    flags, command = launched.call_args.args
    assert command == "playthrough"
    assert str(flags[0]) == str(campaign)
    index = flags.index("--mission-variant")
    assert flags[index + 1] == "second.fsif"
    assert flags[index + 2].read_text(encoding="utf-8") == "name: Repaired\n"
    assert second.read_text(encoding="utf-8") == "name: Second\n"
    assert not {"verify_adjacent_case", "apply_verified_repair"} & {t["name"] for t in api.available()}
    with pytest.raises(ValueError, match="unavailable"):
        api.call("apply_verified_repair", {"authorized": True})


def test_repair_uses_the_effective_fcif_variant_and_keeps_the_native_campaign_name(tmp_path, monkeypatch):
    baseline = tmp_path / "baseline"
    baseline.mkdir()
    original = tmp_path / "campaign.fcif"
    original.write_text("description: Original\n", encoding="utf-8")
    variant = tmp_path / "candidate.fcif"
    variant.write_text("description: Candidate\n", encoding="utf-8")
    source = tmp_path / "first.fsif"
    source.touch()
    binary = tmp_path / "engine"
    binary.touch()
    scenario = baseline / "scenario.yaml"
    scenario.touch()
    save_json(baseline / "result.json", {
        "case": "first", "profile": "fsport25", "mission": str(source), "scenario_sha256": digest(scenario),
        "binary": str(binary), "binary_sha256": digest(binary), "fs2_root": str(tmp_path), "speed": 1,
        "campaign": {"path": str(original), "source": str(variant), "sha256": digest(variant)},
        "files": {source.name: {"source": str(source), "sha256": digest(source)}},
    })
    api = FlightTools(tmp_path, baseline)
    launched = Mock(return_value={"run": "candidate"})
    monkeypatch.setattr(api, "launch", launched)
    api.call("test_repair", {"source": "campaign", "old": "Candidate", "new": "Verified"})
    flags, = launched.call_args.args
    assert flags[flags.index("--campaign") + 1] == str(original)
    replacement = flags[flags.index("--campaign-variant") + 1]
    assert replacement.read_text(encoding="utf-8") == "description: Verified\n"
    assert api.trial.path == variant
    assert original.read_text(encoding="utf-8") == "description: Original\n"


def test_runner_stages_later_mission_variant_under_its_original_filename(tmp_path, monkeypatch):
    fsif = tmp_path / "fsif"
    fsif.mkdir()
    campaign = tmp_path / "pair.fcif"
    campaign.write_text("missions: [{filename: first.fs2}, {filename: second.fs2}]\n", encoding="utf-8")
    body = "player_setup: {start_ship: Alpha 1}\nmission_flow: {}\n"
    for name in ("first", "second", "alternate"):
        (fsif / f"{name}.fsif").write_text(body + f"mission_info: {{name: {name}}}\n", encoding="utf-8")
    binary = tmp_path / "engine.exe"
    binary.touch()
    monkeypatch.setattr("neuralfs_playtest.runner.profile_paths", lambda _: (binary, tmp_path, []))
    monkeypatch.setattr("neuralfs_playtest.runner.convert", lambda source, output, *_: output.write_bytes(source.read_bytes()))
    opts = SimpleNamespace(
        command="playthrough", campaign=campaign, campaign_variant=None, variant=None, replay=None,
        mission_variant=[("second.fs2", fsif / "alternate.fsif")], policy="live", speed=1,
        resume_run=None, pilot=None, profile="fsport25",
    )
    run = tmp_path / "run"
    info = {"run": "trial"}
    setup_run(opts, run, info)
    assert info["expected_missions"] == ["first", "second"]
    assert info["files"]["second.fsif"]["source"] == str(fsif / "alternate.fsif")
    assert "name: alternate" in (cache(run).parent / "missions" / "second.fs2").read_text(encoding="utf-8")
    assert "name: alternate" in (run / "source" / "fsif" / "second.fsif").read_text(encoding="utf-8")


def assert_native_case(source, case, out, *, campaign=None):
    args = ["run", str(source), "--case", case, "--output", str(out), "--speed", "2"]
    if campaign is not None:
        args.extend(("--campaign", str(campaign)))
    exit_code = main(args)
    report = json.loads((out / "result.json").read_text(encoding="utf-8"))
    assert exit_code == 0, report.get("reason") or report.get("first_unmet") or report
    assert report["status"] == "passed"
    public, _ = records(cache(out) / "cockpit.jsonl")
    assert public
    private = {"event", "message_id", "message_state", "stage", "position", "inventory",
               "selectable_ship", "selectable_weapon", "navigation", "diagnosis"}
    assert all(r["kind"] not in private and "position" not in r and "checks" not in r for r in public)


NATIVE_SHIPS_CASES = [
    (1, "early-jump"), (1, "on-station"), (2, "early-jump"),
    (3, "early-jump"), (3, "on-station"),
]


@pytest.mark.parametrize("mission,case", NATIVE_SHIPS_CASES)
def test_native_ships_scenario_resolves_offline(mission, case):
    scenario = SHIPS_IN_COMPANY / "fsif" / f"sic_1_{mission}.playtest.yaml"
    load_policy(load_yaml(scenario), case, scenario, campaign=mission == 1)


@REQUIRES_FSO
@pytest.mark.parametrize("mission,case", NATIVE_SHIPS_CASES)
def test_ships_in_company_cases(tmp_path, mission, case):
    source = SHIPS_IN_COMPANY / "fsif" / f"sic_1_{mission}.fsif"
    campaign = SHIPS_IN_COMPANY / "Ships_in_Company.fcif" if mission == 1 else None
    assert_native_case(source, case, tmp_path / "flight", campaign=campaign)


@REQUIRES_FSO
def test_native_cockpit_controls(tmp_path):
    assert_native_case(ROOT / "tests/fixtures/native_cockpit.fsif", "controls", tmp_path / "flight")


@REQUIRES_FSO
def test_native_precision_controls_and_wave_off(tmp_path):
    out = tmp_path / "flight"
    assert_native_case(ROOT / "tests/fixtures/navigation_range.fsif", "precision", out)
    trace, _ = records(cache(out) / "trace.jsonl")
    assert any(r["kind"] == "position" and len(r["position"]) == 3 for r in trace)
    approach = [r for r in trace if r["kind"] == "navigation" and r["action"] == "approach"]
    assert any(r["braking_distance"] > 0 for r in approach)
    assert abs(approach[-1]["range"] - 300) < 10 and approach[-1]["speed"] < 4
    assert any(r["kind"] == "navigation" and r.get("lateral", 100) <= 60 for r in trace)


@REQUIRES_FSO
def test_native_order_preemption_and_escort_tracking(tmp_path, monkeypatch):
    source = tmp_path / "wing_controls.fsif"
    template = (ROOT / "tests/fixtures/native_cockpit.fsif").read_text(encoding="utf-8")
    template = template.replace("      count: 1", "      count: 3")
    template = template.replace("( set-subspace-drive ( false )", "( set-subspace-drive ( true )")
    source.write_text(template.replace("  ships:\n", """\
  ships:
    - name: First Escort
      class: GTSC Faustus
      team: Friendly
      position: [-900, 200, 400]
      flags: [escort, invulnerable]
      escort_list_priority: 100
"""), encoding="utf-8")

    assets = tmp_path / "assets"
    assets.mkdir()
    script = (ROOT / "neuralfs_playtest/pilot.lua").read_text(encoding="utf-8")
    perturbation = """
local clearedTarget, clearedEscort = false, false
engine.addHook("On Frame", function()
    if not action then return end
    if action.verb == "order" and action.order == "Cover me" and not clearedTarget then
        clearedTarget = true
        mn.runSEXP('( ship-vanish "Range Tender" )')
    elseif action.verb == "escort" and not clearedEscort then
        clearedEscort = true
        mn.runSEXP('( ship-vanish "First Escort" )')
        record("escort_list_changed")
    end
end)
"""
    (assets / "pilot.lua").write_text(script + "\n" + perturbation, encoding="utf-8")
    monkeypatch.setattr("neuralfs_playtest.runner.ASSETS", assets)

    scenario = source.with_suffix(".playtest.yaml")
    scenario.write_text("""\
cases:
  wing-controls:
    assignment: Check the target, assign Alpha to cover, and follow Range Courier.
    mission_timeout: 45
    rules:
      - when: {kind: cockpit}
        do: {action: acquire, target: Range Tender, duration: 10, stop: tender targeted}
      - when: {kind: target_selected, name: Range Tender}
        do: {action: select_subsystem, target: absent subsystem, duration: 10, stop: selection sweep ends}
      - when: {kind: objective, action: select_subsystem, status: blocked}
        do: {action: order, menu: wings, recipient: Alpha, order: Destroy my target, duration: 10}
      - when: {kind: menu_selection, menu: wings, label__contains: wing}
        do: {action: order, menu: wings, recipient: Alpha, order: Cover me, duration: 10}
      - when: {kind: objective, action: order, status: complete}
        do: {action: escort, target: Escort 2, duration: 28, stop: clear to jump}
      - when: {kind: cockpit, action: escort, time__gte: 18}
        do: {action: jump, duration: 16}
    checks:
      - name: Subsystem control stops a full sweep.
        source: Native subsystem controls
        after: {kind: objective, action: select_subsystem, status: received}
        expect: {kind: objective, action: select_subsystem, status: blocked, reason: subsystem unavailable on target}
      - name: The new wing order supersedes the pending order.
        source: Native comm controls
        after: {kind: objective, action: order, status: interrupted}
        expect: {kind: order_issued, recipient: Alpha, order: SQUAD_MESSAGE_COVER_ME}
      - name: Alpha 2 received the wing order.
        source: Native AI orders
        after: {kind: order_issued, recipient: Alpha}
        expect: {kind: recipient_order, recipient: Alpha, member: Alpha 2, order: ORDER_GUARD, target: Alpha 1}
      - name: Alpha 3 received the wing order.
        source: Native AI orders
        after: {kind: order_issued, recipient: Alpha}
        expect: {kind: recipient_order, recipient: Alpha, member: Alpha 3, order: ORDER_GUARD, target: Alpha 1}
      - name: Escorting continues after the first slot disappears.
        source: Native escort HUD
        after: {kind: escort_list_changed}
        forbid: {kind: objective, action: escort, status: blocked}
      - name: Finish the flight.
        source: Native warp
        after: {kind: warp_request}
        expect: {kind: warp_debrief}
""", encoding="utf-8")
    out = tmp_path / "flight"
    code = main(["run", str(source), "--case", "wing-controls", "--output", str(out), "--timeout", "65"])
    result = json.loads((out / "result.json").read_text(encoding="utf-8"))
    assert code == 0, result.get("reason") or result.get("first_unmet")


@REQUIRES_FSO
def test_native_recorder_retries_locked_files_and_keeps_valid_json(tmp_path, monkeypatch):
    assets = tmp_path / "assets"
    assets.mkdir()
    script = (ROOT / "neuralfs_playtest/pilot.lua").read_text(encoding="utf-8")
    simulate_lock = """
local openFile = cf.openFile
local locked = {["trace.jsonl"]=2, ["cockpit.jsonl"]=2}
local cf = {}
function cf.openFile(file, mode, path)
    if locked[file] and locked[file] > 0 then
        locked[file] = locked[file] - 1
        return {isValid=function() return false end}
    end
    return openFile(file, mode, path)
end
"""
    probe = 'record("recorder_probe", {nan=0/0, huge=math.huge, negative=-math.huge, view=emptyObject}, true)'
    (assets / "pilot.lua").write_text(simulate_lock + script + "\n" + probe + "\n", encoding="utf-8")
    monkeypatch.setattr("neuralfs_playtest.runner.ASSETS", assets)
    out = tmp_path / "flight"
    assert_native_case(SHIPS_IN_COMPANY / "fsif/sic_1_1.fsif", "early-jump", out)
    private, _ = records(cache(out) / "trace.jsonl")
    public, _ = records(cache(out) / "cockpit.jsonl")
    assert [row["id"] for row in public] == list(range(1, len(public) + 1))
    for rows in (private, public):
        stored, = [row for row in rows if row["kind"] == "recorder_probe"]
        assert [stored[key] for key in ("nan", "huge", "negative", "view")] == [None, None, None, {}]
    assert private[-1]["kind"] == "finished"


@REQUIRES_FSO
def test_real_campaign_advances_on_each_authored_condition(tmp_path):
    template = ROOT / "campaigns/Demo_campaigns/fsif/demo_m01.fsif"
    initial = template.read_text(encoding="utf-8").replace("        ( true )", "        ( false )").rstrip()
    gates = [
        {"failure_goal": "Complete Training"},
        {"success_event": "Signal received!"},
        {"failure_event": "Signal received!"},
        {"success_goal": "Secondary proof"},
        {},
    ]
    sources = tmp_path / "fsif"
    sources.mkdir()
    decisions = tmp_path / "policy" / "decisions"
    decisions.mkdir(parents=True)
    missions = []
    for index, gate in enumerate(gates, start=1):
        name = f"advance_{index}"
        event_condition = "( has-time-elapsed 90 )" if "failure_event" in gate else "( true )"
        (sources / f"{name}.fsif").write_text(f"""{initial}
    - name: Secondary proof
      type: Secondary
      objective_text: Verify the secondary objective.
      formula: |
        ( true )
  events:
    - name: Signal received!
      formula: |
        ( when {event_condition} ( do-nothing ) )
""", encoding="utf-8")
        missions.append({"filename": f"{name}.fs2", **gate})
        for offset, cue, action in (
            (0, {"kind": "briefing_ready", "mission": name}, "launch"),
            (1, {"kind": "cockpit", "mission": name, "time__gte": 5}, "jump"),
        ):
            save_json(decisions / f"{2 * index + offset:08}.json", {"when": cue, "action": action})

    campaign = tmp_path / "advance.fcif"
    campaign.write_text(yaml.safe_dump({
        "fcif_version": "1.0", "campaign": {"name": "Advancement Check", "description": "Check authored campaign gates."},
        "starting_loadout": {"ships": ["GTF Apollo"], "weapons": ["ML-16 Laser", "Avenger", "MX-50"]},
        "missions": missions,
    }), encoding="utf-8")
    out = tmp_path / "flight"
    args = ["playthrough", str(campaign), "--replay", str(decisions.parent), "--output", str(out), "--speed", "4",
            "--timeout", "180"]
    code = main(args)
    result = json.loads((out / "result.json").read_text(encoding="utf-8"))
    assert code == 0, result.get("reason") or result.get("first_unmet")
    assert result["completed"] == [f"advance_{index}" for index in range(1, len(gates) + 1)]
    assert all(sortie["advances"] and not sortie["all_primary_complete"] for sortie in result["sorties"])
    public, _ = records(cache(out) / "cockpit.jsonl")
    assert all(row["kind"] != "campaign_advance" for row in public)


@REQUIRES_FSO
def test_strange_fires_in_real_game(tmp_path):
    out = tmp_path / "early"
    assert main(["run", str(MISSION), "--case", "early-jump", "--output", str(out)]) == 0
    result = json.loads((out / "result.json").read_text(encoding="utf-8"))
    assert result["status"] == "passed"
    diagnostic, _ = records(cache(out) / "trace.jsonl")
    stage, = [row for row in diagnostic if row["kind"] == "stage"]
    assert "no confirmed pod departures" in stage["text"]
    assert any(r["kind"] == "event" and r["name"] == "Alpha1Safe" for r in diagnostic)
    public, _ = records(cache(out) / "cockpit.jsonl")
    assert all(r["kind"] != "event" for r in public)


@REQUIRES_FSO
@pytest.mark.parametrize(("jump_time", "available", "use_cond"), [
    (5, False, False), (30, True, False), (30, True, True),
], ids=["early", "late", "cond"])
def test_conditional_campaign_grant_in_real_game(tmp_path, jump_time, available, use_cond):
    fixture = ROOT / "campaigns/Demo_campaigns/fsif/demo_m01.fsif"
    text = fixture.read_text(encoding="utf-8")
    sources = tmp_path / "fsif"
    sources.mkdir()
    first = sources / "unlock_first.fsif"
    grant = '( allow-ship "GTF Valkyrie" )'
    if use_cond:
        grant = f"( cond ( ( true ) {grant} ) )"
    first.write_text(text.replace("mission_flow:\n", f"""\
mission_flow:
  events:
    - name: Late grant
      formula: |
        ( when ( has-time-elapsed 25 ) {grant} )
"""), encoding="utf-8")
    (sources / "unlock_next.fsif").write_text(text.replace("entities:\n", """\
  additional_ship_choices:
    - {class: GTF Valkyrie, count: 1}
entities:
"""), encoding="utf-8")
    campaign = tmp_path / "unlock_check.fcif"
    campaign.write_text("""\
fcif_version: "1.0"
campaign: {name: Unlock Check, description: Verify a conditional grant.}
starting_loadout:
  ships: [GTF Apollo]
  weapons: [ML-16 Laser, Avenger, MX-50]
missions:
  - {filename: unlock_first.fs2, success_goal: Complete Training}
  - {filename: unlock_next.fs2, success_goal: Complete Training}
""", encoding="utf-8")
    case = {
        "assignment": "Jump at the scheduled time.", "mission_timeout": 65, "next_ship": "GTF Valkyrie",
        "rules": [{"when": {"kind": "cockpit", "time__gte": jump_time},
                   "do": {"action": "jump", "stop": "warp initiated"}}],
        "checks": [{"name": "Reach debriefing", "source": "mission_flow.goals",
                    "after": {"kind": "warp_request"}, "expect": {"kind": "debrief"}}],
        "campaign_checks": [{"name": "The next briefing has the expected unlock", "source": "Late grant",
                             "after": {"kind": "handoff", "mission": "unlock_next"},
                             "expect": {"kind": "selectable_ship", "name": "GTF Valkyrie",
                                        "unlocked": available, "available": available}}],
    }
    first.with_suffix(".playtest.yaml").write_text(yaml.safe_dump({"cases": {"unlock": case}}), encoding="utf-8")
    out = tmp_path / "flight"
    code = main(["run", str(first), "--case", "unlock", "--campaign", str(campaign),
                 "--speed", "4", "--output", str(out)])
    result = json.loads((out / "result.json").read_text(encoding="utf-8"))
    assert code == 0, result.get("reason") or result.get("first_unmet")
    assert "has only conditional grants" in (out / "converter.log").read_text(encoding="utf-8")


@REQUIRES_FSO
def test_live_queue_and_recorded_replay_in_real_game(tmp_path, monkeypatch):
    import time
    import shutil

    monkeypatch.setenv("PYTHONPATH", str(ROOT))
    source = SHIPS_IN_COMPANY / "fsif/sic_1_1.fsif"
    for path in (source, source.with_suffix(".playtest.yaml")):
        shutil.copyfile(path, tmp_path / path.name)
    tools = FlightTools(tmp_path)
    try:
        tools.call("start_run", {"mission": source.name, "case": "early-jump", "speed": 1})
        original = tools.run
        cursor, queued = 0, False
        deadline = time.monotonic() + 240
        while time.monotonic() < deadline:
            view = tools.call("read_observation", {"after": cursor, "wait": 5})
            cursor = view["cursor"]
            if view.get("state") == "finished":
                break
            if view.get("cockpit") and not queued:
                assert {t["name"] for t in tools.available()} == {"read_observation", "submit_objective"}
                response = tools.call("submit_objective", {
                    "observation": view["cockpit"]["id"], "action": "queue", "stop": "depart on cue",
                    "rules": [dict(id="depart", expires=30, when=dict(kind="cockpit", time__gte=10),
                                   do=dict(action="jump", stop="warp initiated"))]})
                assert response == {"queued": ["depart"]}
                queued = True
        assert queued
        result = tools.call("review_run", {})
        assert result["status"] == "passed", result.get("first_unmet")
        assert len(result["decisions"]) == 1
        assert result["decisions"][0]["when"]["time__gte"] == 10
    finally:
        tools.close()
    out = tmp_path / "replay"
    assert main(["run", str(source), "--case", "early-jump", "--replay", str(original),
                 "--output", str(out), "--speed", "2"]) == 0
    assert evidence(out)["replay"]["matched"] == 1


def test_repair_after_scripted_resume_restarts_route_with_verified_case(tmp_path, monkeypatch):
    baseline = tmp_path / "baseline"
    baseline.mkdir()
    mission = tmp_path / "one.fsif"
    mission.write_text("name: Original\n", encoding="utf-8")
    campaign = tmp_path / "story.fcif"
    campaign.write_text("missions: []\n", encoding="utf-8")
    scenario = campaign.with_suffix(".playtest.yaml")
    sidecar = mission.with_suffix(".playtest.yaml")
    for path in (scenario, sidecar):
        path.write_text("cases: {}\n", encoding="utf-8")
    binary = tmp_path / "engine"
    binary.touch()
    save_json(baseline / "result.json", {
        "mode": "playthrough", "case": "complete", "profile": "fsport25", "mission": str(mission),
        "route": {"sidecars": {"one": {"sha256": digest(sidecar)}}}, "resumed_from": "prior",
        "scenario": str(scenario), "scenario_sha256": digest(scenario),
        "binary": str(binary), "binary_sha256": digest(binary), "fs2_root": str(tmp_path), "speed": 1,
        "campaign": {"path": str(campaign), "source": str(campaign), "sha256": digest(campaign)},
        "files": {mission.name: {"path": str(mission), "source": str(mission), "sha256": digest(mission)}},
    })
    api = FlightTools(tmp_path, baseline)
    launched = Mock(return_value={"run": "candidate"})
    monkeypatch.setattr(api, "launch", launched)
    api.call("test_repair", {"old": "Original", "new": "Updated"})
    flags, command = launched.call_args.args
    assert command == "playthrough" and "--replay" not in flags and "--resume-run" not in flags
    assert flags[flags.index("--case")+1] == "complete"
    api.call("verify_adjacent_case", {"case": "force-replay"})
    flags = launched.call_args.args[0]
    assert flags[flags.index("--case")+1] == "force-replay"
    trial = api.trial
    files = {mission.name: {"source": str(trial.variant), "sha256": trial.after}}
    for case in ("complete", "force-replay"):
        directory = tmp_path / case
        directory.mkdir()
        trial.runs[case] = directory
        save_json(directory / "result.json", {**trial.original, "files": files, "case": case, "status": "passed"})
    api.run = directory
    assert "apply_verified_repair" in {tool["name"] for tool in api.available()}
    sidecar.write_text("cases: {other: {}}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="expectations changed"):
        api.call("verify_adjacent_case", {"case": "other"})
    with pytest.raises(ValueError, match="expectations changed"):
        api.call("apply_verified_repair", {"authorized": True})
    assert mission.read_text(encoding="utf-8") == "name: Original\n"
