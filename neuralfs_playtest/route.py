"""Validate and freeze campaign scenarios. Only public rule cues drive the pilot."""
from __future__ import annotations

import hashlib
from pathlib import Path
import shutil

import yaml

from .protocol import evaluate


class AttemptLimit(Exception):
    """Stop at a verified briefing without asking the engine for another launch."""


class UniqueLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        result = super().construct_mapping(node, deep)
        if len(result) != len(node.value):
            raise ValueError(f"Duplicate YAML key near line {node.start_mark.line + 1}")
        return result


def snapshot(path, destination, workspace, frozen=None):
    path = path.resolve(strict=frozen is None)
    if not path.is_relative_to(workspace):
        raise ValueError("A scenario or mission sidecar leaves the workspace")
    source = path
    if frozen is not None:
        source = (frozen / destination.name).resolve(strict=True)
        if source.parent != frozen:
            raise ValueError("A recorded scenario leaves its run directory")
    shutil.copyfile(source, destination)
    data = destination.read_bytes()
    spec = yaml.load(data, Loader=UniqueLoader)
    if not isinstance(spec, dict):
        raise ValueError(f"Expected a scenario mapping in {path}")
    return spec, {"path": path.relative_to(workspace).as_posix(), "snapshot": destination.name,
                  "sha256": hashlib.sha256(data).hexdigest()}


class Route:
    def __init__(self, opts, campaign, paths, run, info, load_policy, revision=None):
        workspace = Path.cwd().resolve()
        if not campaign.is_relative_to(workspace):
            workspace = campaign.parent
        frozen = Path(opts.replay).resolve(strict=True) if revision else None
        name = revision["case"] if revision else opts.case
        source = ((workspace / revision["manifest"]["path"]).resolve() if revision else
                  Path(opts.scenario or campaign.with_suffix(".playtest.yaml")).resolve(strict=True))
        spec, manifest = snapshot(source, run / "scenario.yaml", workspace, frozen)
        if (type(spec.get("version")) is not int or spec["version"] != 1
                or not isinstance(spec.get("campaign"), str)
                or (source.parent / spec["campaign"]).resolve() != campaign
                or not isinstance(spec.get("cases"), dict)):
            raise ValueError("Expected a version 1 scenario for this campaign")
        case = spec["cases"].get(name)
        if not isinstance(case, dict) or not isinstance(case.get("missions"), dict):
            raise ValueError(f"Unknown or invalid campaign case {name!r}")
        self.limit = case.get("max_attempts_per_mission", 1)
        if type(self.limit) is not int or self.limit < 1:
            raise ValueError("max_attempts_per_mission must be a positive integer")
        if any(type(case.get(k, True)) is not bool for k in ("require_all_primary_goals", "require_campaign_completion")):
            raise ValueError("Campaign requirements must be Boolean")
        self.primary = case.get("require_all_primary_goals", True)
        self.completion = case.get("require_campaign_completion", True)
        slots = {p.stem.casefold(): p for p in paths}
        selected = {Path(k).stem.casefold(): v for k, v in case["missions"].items() if isinstance(k, str)}
        if len(slots) != len(paths) or len(selected) != len(case["missions"]) or slots.keys() != selected.keys():
            raise ValueError("Supply each campaign mission exactly once without ambiguous stems")
        self.policies, self.settings, self.expect = {}, {}, set()
        self.revision = {"case": name, "manifest": manifest, "sidecars": {}}
        for key, path in slots.items():
            if not path.resolve().is_relative_to(workspace):
                raise ValueError("Campaign mission leaves the workspace")
            choice = selected[key]
            if isinstance(choice, str):
                names = [choice, choice]
            elif (isinstance(choice, dict) and set(choice) == {"first_attempt", "subsequent", "expect_first_replay"}
                  and choice["expect_first_replay"] is True and self.limit >= 2):
                names = [choice["first_attempt"], choice["subsequent"]]
                self.expect.add(key)
            else:
                raise ValueError(f"Invalid case selection for {key}")
            sidecar = path.with_suffix(".playtest.yaml")
            scenario, stamp = snapshot(sidecar, run / sidecar.name, workspace, frozen)
            self.revision["sidecars"][key] = dict(stamp, selected=names)
            self.policies[key], self.settings[key] = [], []
            for name in names:
                if not isinstance(name, str) or not name.strip():
                    raise ValueError(f"Invalid case for {key}")
                policy, markers, sample, watch, rules, checks = load_policy(scenario, name, sidecar)
                if any(rule["do"]["action"] == "launch" for rule in rules):
                    raise ValueError("The campaign supervisor owns launch")
                self.policies[key].append(dict(name=name, checks=checks, rules=rules, markers=markers))
                self.settings[key].append(dict(limit=policy.get("mission_timeout", 420), sampleSeconds=sample,
                                               watch=watch, nextShip=policy.get("next_ship", ""),
                                               warpStart=policy.get("warp_start_timeout", 15),
                                               warpDeparture=policy.get("warp_departure_timeout", 30)))
        if revision is not None and revision != self.revision:
            raise ValueError("The recorded campaign scenario or mission cases changed")
        self.recorded = []
        info.update(case=self.revision["case"], route=self.revision, scenario=str(source), scenario_sha256=manifest["sha256"])
        self.counts, self.results, self.rows = {}, [], []
        self.active = None

    def restore(self, checkpoint):
        state = checkpoint["script"]
        self.counts = state["attempts"].copy()
        self.results = list(state["results"])
        if self.counts != {key: sum(r["mission"] == key for r in self.results) for key in self.counts}:
            raise ValueError("Inconsistent checkpoint attempt counts")

    def state(self):
        return {"revision": self.revision, "attempts": dict(self.counts), "results": list(self.results)}

    def begin(self, row):
        key = row["mission"]
        previous = self.counts.get(key, 0)
        if previous >= self.limit:
            raise AttemptLimit(f"Attempt limit reached for {key}")
        self.counts[key] = previous + 1
        self.active = self.policies[key][int(previous > 0)]
        self.rows = [row]

    def close(self, debrief, destination=None, inventory=()):
        start = self.rows[0]
        scope = {k: start[k] for k in ("run", "mission", "attempt")}
        key = start["mission"]
        advance = debrief and debrief["advances"]
        replay = bool(debrief and not advance and destination and destination["mission"] == key)
        expected = key in self.expect and self.counts[key] == 1
        window = [r for r in self.rows if all(r.get(k) == v for k, v in scope.items())]
        if debrief:
            window.append(dict(debrief, kind="debrief"))
            if destination:
                to = {k: destination[k] for k in scope}
                for item in [dict(destination, kind="handoff"), *inventory]:
                    if all(item.get(k) == v for k, v in to.items()):
                        window.append(dict(item, original_time=item["time"], time=debrief["time"],
                                           source_sortie=scope, destination_sortie=to))
        checks = [dict(check, **scope) for check in evaluate(self.active["checks"], window)]
        primary = "not required"
        if advance and self.primary:
            primary = ("inconclusive" if not debrief["primary"] else
                       "passed" if debrief["all_primary_complete"] else "mission assertion failed")
        if expected and advance:
            checks.append(dict(scope, name="Expected first replay", source="campaign scenario",
                               status="mission assertion failed"))
        passed = all(c["status"] == "passed" for c in checks)
        self.results.append(dict(scope, case=self.active["name"], checks=checks, primary=primary,
                                 replay=replay, retry=replay and not expected, expected_replay=expected,
                                 replay_covered=expected and replay and passed, advances=bool(advance)))
        self.active = None
        self.rows = []

    def reconcile(self, report, terminal):
        if self.active:
            self.close(None)
        checks = list(report.get("checks", []))
        primary_checks = []
        for result in self.results:
            checks.extend(result["checks"])
            if result["primary"] != "not required":
                primary_checks.append({k: result[k] for k in ("run", "mission", "attempt")} |
                              dict(name="All advancing primary goals complete", source="mission_flow.goals",
                                   status=result["primary"]))
        report.update(attempts=self.counts, attempt_results=self.results, checks=checks,
                      primary_checks=primary_checks, native_completion=bool(terminal))
        if report["status"] in ("runner error", "mission assertion failed"):
            return
        for verdict in ("mission assertion failed", "inconclusive"):
            first = next((c for c in checks + primary_checks if c["status"] == verdict), None)
            if first:
                report.update(status=verdict, first_unmet=first)
                return
        if not terminal and self.completion:
            report["status"] = "inconclusive"
