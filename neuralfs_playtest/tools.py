"""Local MCP stdio tools. The airborne pilot has access only to the cockpit interface."""
from __future__ import annotations

import json
import logging
import os
import signal
import subprocess
import sys
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace

import yaml

from .protocol import queue_rules
from .protocol import ACTIONS, MENUS, atomic_write, cache, observe, records, save_json, submit
from .runner import check_setup, digest, load_yaml

STRING = {"type": "string"}
ENGINE_OPTIONS = {
    "profile": {"type": "string", "description": "fsport25 or a profile YAML in this workspace"},
    "speed": {"type": "integer", "enum": [1, 2, 4], "description": "In-game time compression"},
}
logger = logging.getLogger(__name__)


def tool(name, description, properties=None, required=()):
    return {"name": name, "description": description,
            "inputSchema": {"type": "object", "properties": properties or {},
                            "required": list(required), "additionalProperties": False}}


START = tool("start_run", "Start a live FSO flight using the user's mission and case. Receive only the pilot assignment.",
             {"mission": STRING, "case": STRING, "campaign": STRING, **ENGINE_OPTIONS}, ["mission", "case"])
CAMPAIGN = tool("start_campaign", "Start a campaign at the first or a verified saved briefing. Supply case for a scripted flight.",
                {"campaign": STRING, "case": STRING, "scenario": STRING, "resume_run": STRING, **ENGINE_OPTIONS}, ["campaign"])
ATTACH = tool("attach_run", "Reconnect to a workspace playtest by its run directory name.", {"run": STRING}, ["run"])
CHECK = tool("check_setup", "Check the configured FSO binary, retail data and mods before flying.", ENGINE_OPTIONS)
OBS = tool("read_observation", "Read briefing, radio, cockpit information and objective receipts after a cursor.",
           {"after": {"type": "integer", "minimum": 0}, "wait": {"type": "integer", "minimum": 0, "maximum": 25},
            "events_only": {"type": "boolean", "description": "Wait for a cue or receipt between cockpit samples."}})
ACT = tool("submit_objective", "Issue a bounded objective from the active briefing or cockpit observation.",
           {"observation": {"type": "integer"}, "action": {"type": "string", "enum": sorted(ACTIONS | {"queue", "cancel"})},
            "target": STRING, "recipient": STRING, "order": STRING, "duration": {"type": "number"},
            "menu": {"type": "string", "enum": list(MENUS)},
            "selector": {"type": "string", "enum": ["named", "reticle", "bomb"]},
            "bank": {"type": "string", "enum": ["primary", "secondary"]}, "weapon": STRING,
            "fire": {"type": "string", "enum": ["primary", "secondary", "both"]},
            "rules": {"type": "array", "maxItems": 8, "items": {"type": "object"}},
            "cancel": STRING, "speed": {"type": "integer", "enum": [1, 2, 4]},
            "centerline": STRING, "speed_mps": {"type": "number", "minimum": 0, "maximum": 1000},
            "tolerance_deg": {"type": "number", "minimum": 0.1, "maximum": 90},
            "radius_m": {"type": "number", "minimum": 1, "maximum": 3000},
            "standoff_m": {"type": "number"}, "match_speed": {"type": "boolean"},
            "threat": {"type": "string", "enum": ["bomb", "asteroid"]},
            "stop": STRING, "until_radio": STRING}, ["observation", "action", "stop"])
REVIEW = tool("review_run", "Read post-flight assertions, engine evidence and the failed source condition.")
SOURCE = tool("read_source", "Read a section of the authored or generated file used in the completed flight.",
              {"source": {"type": "string", "enum": ["mission", "campaign", "generated_mission", "generated_campaign"]},
               "mission": STRING, "find": STRING, "line": {"type": "integer", "minimum": 1},
               "count": {"type": "integer", "minimum": 1, "maximum": 100}}, ["source"])
TRIAL = tool("test_repair", "Test an exact replacement in a disposable FSIF or FCIF copy and replay the failing case.",
             {"old": STRING, "new": STRING, "source": {"type": "string", "enum": ["mission", "campaign"]},
              "mission": STRING}, ["old", "new"])
ADJACENT = tool("verify_adjacent_case", "Fly a distinct named case against the same candidate and installation.",
                {"case": STRING}, ["case"])
APPLY = tool("apply_verified_repair", "Apply an explicitly authorized repair after the original and a distinct adjacent case pass.",
             {"authorized": {"type": "boolean"}}, ["authorized"])
BEFORE = [START, CAMPAIGN, ATTACH, CHECK]


def workspace_file(root, name, suffix):
    path = (root / name).resolve(strict=True)
    if not path.is_relative_to(root) or not path.is_file() or path.suffix.lower() != suffix:
        raise ValueError(f"Select a {suffix} source in this workspace")
    return path


def mission_file(result, mission=None):
    files = result["files"]
    sorties = result.get("sorties") or [{}]
    candidates = [mission] if mission else [(result.get("first_unmet") or {}).get("mission"), sorties[-1].get("mission")]
    for candidate in filter(None, candidates):
        stem = Path(candidate).stem.casefold()
        for name, file in files.items():
            if Path(name).stem.casefold() == stem:
                return name, file
    if mission:
        raise ValueError(f"{mission} was not staged for this flight")
    return next(iter(files.items()))


def evidence(run):
    result = json.loads((run / "result.json").read_text(encoding="utf-8"))
    rows, _ = records(cache(run) / "trace.jsonl")
    kinds = {"message_state", "order_issued", "assigned_order", "warp_request", "goal", "event", "departure_state",
             "stage", "debrief", "pilot_lost", "case_timeout", "handoff", "selectable_ship", "error", "radio", "objective",
             "mission_debrief", "campaign_terminal", "inspection", "warp_started", "warp_departed", "support_docked"}
    result["evidence"] = [r for r in rows if r["kind"] in kinds][-65:]
    control_kinds = ("target_readback", "primary_fire", "secondary_fire", "weapon_hit", "order_issued", "assigned_order")
    result["control_evidence"] = {kind: next(r for r in rows if r["kind"] == kind)
                                  for kind in control_kinds if any(r["kind"] == kind for r in rows)}
    result["report_path"] = str(run / "result.json")
    if result.get("diagnosis"):
        result["diagnosis_summary"] = result["diagnosis"]["reason"]
    first = result.get("first_unmet") or {}
    source = first.get("source", "")
    if result.get("files") and source:
        _, file = mission_file(result)
        authored = Path(file["source"])
        if authored.is_file() and digest(authored) == file["sha256"]:
            try:
                data = load_yaml(authored)
            except (OSError, ValueError, yaml.YAMLError) as exc:
                result["source_excerpt_error"] = str(exc)
                return result
            flow = data.get("mission_flow") if isinstance(data, dict) else None
            flow = flow if isinstance(flow, dict) else {}
            if "debriefing" in source:
                debriefing = flow.get("debriefing")
                result["source_excerpt"] = (debriefing.get("stages") or []) if isinstance(debriefing, dict) else []
            else:
                groups = (flow.get("events"), flow.get("goals"))
                result["source_excerpt"] = [
                    entry for entries in groups if isinstance(entries, list) for entry in entries
                    if isinstance(entry, dict) and isinstance(entry.get("name"), str) and entry["name"] in source
                ]
    return result


@dataclass
class RepairTrial:
    """Keep the original flight's input hashes fixed across candidate runs."""

    baseline: Path
    path: Path
    before: str
    variant: Path
    after: str
    mission: str | None
    original: dict
    runs: dict[str, Path] = field(default_factory=dict)

    @property
    def playthrough(self):
        return self.original.get("mode") == "playthrough"

    @property
    def supports_adjacent(self):
        return not self.playthrough or bool(self.original.get("route"))

    def verify_inputs(self):
        """Check candidate, staged sources, engine and expectations against the baseline.

        Return the scenario to launch, or None for a live campaign. Raise before
        launching or applying if any input has changed since the original run.
        """
        result = self.original
        if digest(self.variant) != self.after or digest(self.path) != self.before:
            raise ValueError("The baseline or candidate changed")
        for file in result["files"].values():
            if digest(Path(file["source"])) != file["sha256"]:
                raise ValueError("A mission in the baseline changed")
        campaign = result.get("campaign")
        if campaign and digest(Path(campaign.get("source", campaign["path"]))) != campaign["sha256"]:
            raise ValueError("The campaign changed since the baseline")
        if digest(Path(result["binary"])) != result["binary_sha256"]:
            raise ValueError("The FSO build changed since the baseline")
        if not self.supports_adjacent:
            return None

        scenario = self.baseline / "scenario.yaml"
        if self.playthrough or not scenario.is_file():
            scenario = Path(result["scenario"])
        if digest(scenario) != result["scenario_sha256"]:
            raise ValueError("The case expectations changed since the baseline")
        authored = Path(result.get("scenario", scenario))
        if authored != scenario and authored.exists() and digest(authored) != result["scenario_sha256"]:
            raise ValueError("The authored case expectations changed since the baseline")
        if self.playthrough:
            for name, file in result["files"].items():
                key = Path(name).stem.casefold()
                sidecar = Path(file["path"]).with_suffix(".playtest.yaml")
                if digest(sidecar) != result["route"]["sidecars"][key]["sha256"]:
                    raise ValueError(f"The case expectations changed for {name}")
        return scenario

    def verified(self):
        """Return whether the original case and distinct checks all passed on this edit."""
        if not self.supports_adjacent or self.original["case"] not in self.runs or len(self.runs) < 2:
            return False
        expected = {name: info["sha256"] for name, info in self.original["files"].items()}
        campaign_hash = self.original.get("campaign", {}).get("sha256")
        if self.mission is None:
            campaign_hash = self.after
        else:
            expected[self.mission] = self.after
        for case, run in self.runs.items():
            try:
                report = json.loads((run / "result.json").read_text(encoding="utf-8"))
                if report["status"] != "passed" or report["case"] != case:
                    return False
                if {name: info["sha256"] for name, info in report["files"].items()} != expected:
                    return False
                if report.get("campaign", {}).get("sha256") != campaign_hash:
                    return False
                if any(report.get(k) != self.original.get(k) for k in
                       ("binary_sha256", "scenario_sha256", "mods", "speed", "fs2_root")):
                    return False
                if self.playthrough:
                    # Adjacent routes can select different cases from the same sidecars.
                    for key, stamp in self.original["route"]["sidecars"].items():
                        if report["route"]["sidecars"][key]["sha256"] != stamp["sha256"]:
                            return False
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                return False
        return True


class FlightTools:
    def __init__(self, root, run=None):
        self.root, self.run = Path(root).resolve(), Path(run).resolve() if run else None
        self.process = None
        self.trial = None

    def completed_report(self):
        path = self.run / "result.json"
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            if self.process is None or self.process.poll() is None:
                return None
        # A report may have been published while the process was being reaped.
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            report = {"status": "runner error",
                      "reason": f"The playtest process exited before producing a report (code {self.process.returncode})",
                      "launcher_log": "launcher.log"}
            save_json(path, report)
            return report

    def available(self):
        if self.run is None:
            return BEFORE
        report = self.completed_report()
        if report is not None:
            tools = [*BEFORE, REVIEW, SOURCE]
            if report.get("files"):
                tools.append(TRIAL)
            if self.trial and self.trial.supports_adjacent:
                tools.append(ADJACENT)
                if self.trial.verified():
                    tools.append(APPLY)
            return tools
        if self.trial:
            return [OBS]
        assignment = self.run / "assignment.json"
        if assignment.is_file() and json.loads(assignment.read_text(encoding="utf-8")).get("policy", "live") != "live":
            return [OBS]
        return [OBS, ACT]

    def workspace_run(self, name):
        root = (self.root / ".neuralfs-playtests").resolve()
        run = (root / name).resolve(strict=True)
        if not root.is_relative_to(self.root) or Path(name).name != name or run.parent != root or not run.is_dir():
            raise ValueError("Select a run directory name from this workspace's .neuralfs-playtests")
        return run

    def engine_options(self, args):
        profile = args.get("profile", "fsport25")
        speed = args.get("speed", 1)
        if type(speed) is not int or speed not in (1, 2, 4):
            raise ValueError("speed must be 1, 2, or 4")
        if not isinstance(profile, str):
            raise ValueError("Select fsport25 or a workspace profile YAML")
        if profile != "fsport25":
            suffix = Path(profile).suffix.casefold()
            if suffix not in (".yaml", ".yml"):
                raise ValueError("Select fsport25 or a workspace profile YAML")
            profile = str(workspace_file(self.root, profile, suffix))
        return SimpleNamespace(profile=profile, speed=speed, binary=None, fs2_root=None)

    def engine_flags(self, args):
        options = self.engine_options(args)
        return [item for name in ENGINE_OPTIONS if name in args for item in (f"--{name}", getattr(options, name))]

    def launch(self, args, command="run"):
        self.close()
        directory = self.root / ".neuralfs-playtests" / uuid.uuid4().hex
        directory.mkdir(parents=True)
        cmd = [sys.executable, "-m", "neuralfs_playtest", command, *map(str, args),
               "--output", str(directory), "--launcher-output"]
        with (directory / "launcher.log").open("xb") as stderr:
            self.process = subprocess.Popen(
                cmd, cwd=self.root, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=stderr,
                creationflags=(getattr(subprocess, "CREATE_NO_WINDOW", 0)
                               | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)),
                start_new_session=os.name != "nt",
            )
        self.run = directory
        return {"run": self.run.name}

    def close(self):
        """Stop the runner process tree owned by this connection and reap the runner."""
        if self.run:
            (self.run / "queue.json").unlink(missing_ok=True)
        process, self.process = self.process, None
        if process is None:
            return
        if process.poll() is not None:
            process.wait()
            return
        if self.run is not None and (self.run / "result.json").is_file():
            try:
                process.wait(timeout=2)
                return
            except subprocess.TimeoutExpired:
                pass

        if os.name == "nt":
            try:
                subprocess.run(
                    ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            except (OSError, subprocess.SubprocessError) as exc:
                logger.warning("Could not stop the playtest process tree. %s", exc)
        else:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)

    def run_candidate(self, case):
        """Launch a named case on the verified inputs and remember its result directory."""
        trial = self.trial
        result = trial.original
        scenario = trial.verify_inputs()
        files = result["files"]
        first = next(iter(files.values()))
        starting_mission = Path(result.get("mission") or first.get("path") or first["source"])
        campaign = result.get("campaign")
        campaign_source = Path(campaign.get("source", campaign["path"])) if campaign else None
        if trial.playthrough:
            flags = [campaign["path"]]
            if result.get("route") and (case != result["case"] or result.get("resumed_from")):
                # A changed candidate cannot resume the baseline pilot. Re-run the
                # named route from its first briefing against the verified sidecars.
                flags.extend(["--case", case, "--scenario", scenario])
        else:
            flags = [starting_mission, "--case", case, "--scenario", scenario]
            if campaign:
                flags.extend(["--campaign", campaign["path"]])

        profile = result["profile"]
        if profile != "fsport25":
            profile = trial.variant.parent / "profile.yaml"
            save_json(profile, {"mods": result["mods"]})
        flags.extend(["--profile", profile, "--binary", result["binary"], "--fs2-root", result["fs2_root"],
                      "--speed", result["speed"]])
        if result.get("pilot_template"):
            saved_pilot = trial.baseline / "initial-pilot.json"
            flags.extend(["--pilot", saved_pilot if saved_pilot.is_file() else result["pilot_template"]])
        if result.get("resumed_from") and not trial.playthrough:
            flags.extend(["--resume-run", result["resumed_from"]])

        if trial.mission is None:
            flags.extend(["--campaign-variant", trial.variant])
        elif campaign and campaign_source != Path(campaign["path"]):
            flags.extend(["--campaign-variant", campaign_source])

        for name, file in files.items():
            original = starting_mission if name.casefold() == starting_mission.name.casefold() else Path(file["source"])
            original = Path(file["path"]) if "path" in file else original
            effective = trial.variant if name == trial.mission else Path(file["source"])
            if effective != original:
                flags.extend(["--mission-variant", name, effective])
        if case == result["case"] and not result.get("resumed_from"):
            flags.extend(["--replay", trial.baseline])
        response = self.launch(flags, "playthrough") if trial.playthrough else self.launch(flags)
        trial.runs[case] = self.run
        return response

    def call(self, name, args):
        if not isinstance(args, dict):
            raise ValueError("Tool arguments must be a JSON object")
        available = {t["name"]: t["inputSchema"] for t in self.available()}
        if name == "read_observation" and "review_run" in available:
            view = observe(self.run, args.get("after", 0)) if (self.run / "assignment.json").is_file() else {}
            return {**view, "state": "finished", "phase": "finished", "available": ["review_run"]}
        if name not in available:
            raise ValueError("This tool is unavailable in the current flight phase")
        schema = available[name]
        if set(args) - schema["properties"].keys() or set(schema["required"]) - args.keys():
            raise ValueError("Invalid tool arguments")
        if name == "start_run":
            mission = workspace_file(self.root, args["mission"], ".fsif")
            flags = [mission, "--case", args["case"], "--policy", "live"]
            if args.get("campaign"):
                flags.extend(["--campaign", workspace_file(self.root, args["campaign"], ".fcif")])
            flags.extend(self.engine_flags(args))
            response = self.launch(flags)
            self.trial = None
            return response
        if name == "start_campaign":
            campaign = workspace_file(self.root, args["campaign"], ".fcif")
            flags = [campaign]
            if "case" in args:
                flags.extend(["--case", args["case"]])
            if "scenario" in args:
                if "case" not in args:
                    raise ValueError("A scenario requires a case")
                flags.extend(["--scenario", workspace_file(self.root, args["scenario"], ".yaml")])
            if "resume_run" in args:
                flags.extend(["--resume-run", self.workspace_run(args["resume_run"])])
            flags.extend(self.engine_flags(args))
            response = self.launch(flags, "playthrough")
            self.trial = None
            return response
        if name == "attach_run":
            run = self.workspace_run(args["run"])
            self.close()
            self.run, self.trial = run, None
            view = self.call("read_observation", {})
            return {"run": self.run.name, **view}
        if name == "check_setup":
            options = self.engine_options(args)
            return {**check_setup(options), "speed": options.speed}
        if name == "read_observation":
            deadline = time.monotonic() + min(25, max(0, args.get("wait", 0)))
            after = args.get("after", 0)
            while True:
                ready = (self.run / "assignment.json").exists()
                payload = observe(self.run, after) if ready else {"state": "starting", "cursor": 0}
                if self.completed_report() is not None:
                    return {**payload, "state": "finished", "phase": "finished", "available": ["review_run"]}
                updated = payload.get("events") if args.get("events_only") else payload["cursor"] > after
                if updated or time.monotonic() >= deadline:
                    return payload
                time.sleep(0.15)
        if name == "submit_objective":
            if args["action"] in ("queue", "cancel"):
                return queue_rules(self.run, args["observation"], args.get("rules"), args.get("cancel"))
            return submit(self.run, **args)
        if name == "review_run":
            return evidence(self.run)
        if name == "read_source":
            if args["source"] not in SOURCE["inputSchema"]["properties"]["source"]["enum"]:
                raise ValueError("Select an authored or generated mission or campaign")
            result = json.loads((self.run / "result.json").read_text(encoding="utf-8"))
            generated = args["source"].startswith("generated_")
            campaign_file = args["source"] in ("campaign", "generated_campaign")
            if campaign_file:
                if not result.get("campaign"):
                    raise ValueError("This flight has no campaign file")
                file = result["campaign"]
                path = Path(file.get("source", file["path"]))
                staged = cache(self.run).parent / "missions" / Path(file["path"]).with_suffix(".fc2").name
            else:
                if not result.get("files"):
                    raise ValueError("This flight has no staged mission file")
                name, file = mission_file(result, args.get("mission"))
                path = Path(file["source"])
                staged = cache(self.run).parent / "missions" / Path(name).with_suffix(".fs2").name
            path = staged if generated else path
            if digest(path) != file["generated" if generated else "sha256"]:
                raise ValueError("The file changed since the flight")
            lines = path.read_text(encoding="utf-8-sig").splitlines()
            start = max(0, args.get("line", 1) - 1)
            if args.get("find"):
                start = next((i for i in range(start, len(lines)) if args["find"] in lines[i]), None)
                if start is None:
                    raise ValueError("Text was not found in the selected file")
            count = min(100, max(1, args.get("count", 25)))
            return {"path": str(path), "line": start + 1, "total": len(lines), "text": "\n".join(lines[start:start+count])}
        if name == "test_repair":
            baseline = self.trial.baseline if self.trial else self.run
            result = evidence(baseline)
            if not result.get("files"):
                raise ValueError("This run has no authored mission to repair")
            source = args.get("source", "mission")
            mission = None
            if source == "campaign":
                file = result.get("campaign")
                if not file:
                    raise ValueError("This run has no campaign source")
                if args.get("mission"):
                    raise ValueError("Select a mission only for an FSIF repair")
                path = workspace_file(self.root, file.get("source", file["path"]), ".fcif")
            elif source == "mission":
                mission, file = mission_file(result, args.get("mission"))
                path = workspace_file(self.root, file["source"], ".fsif")
            else:
                raise ValueError("Select an authored mission or campaign")
            original = path.read_bytes().decode("utf-8")
            eol = "\r\n" if "\r\n" in original else "\n"
            old, new = (args[key].replace("\r\n", "\n").replace("\n", eol) for key in ("old", "new"))
            expected = file["sha256"]
            if digest(path) != expected or not old or original.count(old) != 1:
                raise ValueError("Source changed or the requested replacement is not unique")
            variant_dir = baseline / "variants" / uuid.uuid4().hex
            variant_dir.mkdir(parents=True)
            variant = variant_dir / path.name
            atomic_write(variant, original.replace(old, new, 1))
            self.trial = RepairTrial(
                baseline, path, expected, variant, digest(variant), mission, result,
            )
            return self.run_candidate(result["case"])
        if name == "verify_adjacent_case":
            case = args["case"]
            if not isinstance(case, str) or not case.strip() or case == self.trial.original["case"]:
                raise ValueError("Select a distinct case for adjacent verification")
            return self.run_candidate(case)
        if name == "apply_verified_repair":
            trial = self.trial
            if args.get("authorized") is not True:
                raise ValueError("The author must have authorized this specific repair")
            trial.verify_inputs()
            atomic_write(trial.path, trial.variant.read_bytes().decode("utf-8"))
            self.trial = None
            return {"updated": str(trial.path), "sha256": digest(trial.path)}



_RPC_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
_TOOL_ERRORS = (KeyError, OSError, ValueError, RuntimeError, TypeError, yaml.YAMLError, subprocess.SubprocessError)


def _rpc_error(request_id, code, message):
    return {"id": request_id, "error": {"code": code, "message": message}}


def _rpc_reply(request, api, static_catalog):
    method, request_id = request["method"], request["id"]
    params = request.get("params", {})
    if not isinstance(params, dict):
        return _rpc_error(request_id, -32602, "params must be a JSON object")

    if method == "initialize":
        version = params.get("protocolVersion")
        result = {"protocolVersion": version if version in _RPC_VERSIONS else _RPC_VERSIONS[0],
                  "serverInfo": {"name": "neuralfs-playtest", "version": "1.0"},
                  "capabilities": {"tools": {"listChanged": not static_catalog}}}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        catalog = [*BEFORE, OBS, ACT, REVIEW, SOURCE, TRIAL, ADJACENT, APPLY] if static_catalog else api.available()
        result = {"tools": catalog}
    elif method == "tools/call":
        name, arguments = params.get("name"), params.get("arguments", {})
        if not isinstance(name, str) or not isinstance(arguments, dict):
            return _rpc_error(request_id, -32602, "Supply a tool name and an arguments object")
        try:
            value = api.call(name, arguments)
            result = {"content": [{"type": "text", "text": json.dumps(value, ensure_ascii=False)}]}
        except _TOOL_ERRORS as exc:
            result = {"isError": True, "content": [{"type": "text", "text": str(exc)}]}
    else:
        return _rpc_error(request_id, -32601, "Method not found")
    return {"id": request_id, "result": result}


def serve_stdio(run=None, instream=None, outstream=None, *, root=None, static_catalog=False):
    """Serve MCP over newline-delimited JSON-RPC."""
    if instream is None and hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8-sig")
    if outstream is None and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    stream = sys.stdin if instream is None else instream
    out = sys.stdout if outstream is None else outstream
    workspace = Path(root).resolve(strict=True) if root is not None else Path.cwd()
    if not workspace.is_dir():
        raise ValueError("Select a workspace directory for --root")
    target = run or os.environ.get("NEURALFS_PLAYTEST_RUN")
    api = FlightTools(workspace, workspace / target if target else None)

    def write(value):
        out.write(json.dumps({"jsonrpc": "2.0", **value}, ensure_ascii=True) + "\n")
        out.flush()

    prior = None
    try:
        for line in stream:
            if not line.strip():
                continue
            try:
                request = json.loads(line)
            except (ValueError, RecursionError):
                write(_rpc_error(None, -32700, "Invalid JSON"))
                continue

            request_id = request.get("id") if isinstance(request, dict) else None
            valid_id = request_id is None or type(request_id) in (str, int)
            if (not valid_id or not isinstance(request, dict) or request.get("jsonrpc") != "2.0"
                    or not isinstance(request.get("method"), str)):
                write(_rpc_error(request_id if valid_id else None, -32600, "Invalid JSON-RPC request"))
                continue
            if "id" not in request:
                continue
            try:
                reply = _rpc_reply(request, api, static_catalog)
            except Exception:
                logger.exception("Could not process the playtest request")
                reply = _rpc_error(request_id, -32603, "Playtest server error")
            write(reply)

            if not static_catalog:
                try:
                    current = tuple(t["name"] for t in api.available())
                except Exception:
                    logger.exception("Could not update the playtest tool catalog")
                    continue
                if prior is not None and current != prior:
                    write({"method": "notifications/tools/list_changed"})
                prior = current
    finally:
        api.close()
    return 0
