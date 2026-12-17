"""Run Ships in Company scenarios and audit completed Act II traces independently."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from neuralfs_playtest.protocol import records, save_json
from neuralfs_playtest.runner import load_yaml


AUDIT_EXIT = {"passed": 0, "failed": 1, "runner error": 2, "insufficient evidence": 3,
              "no applicable checks": 4}


def trace_checks(stem, case, rows):
    """Run the supplemental Act II checks on one attempt. Other cases return no checks."""
    results = []

    def check(name, passed, evidence):
        status = "inconclusive" if passed is None else "passed" if passed else "mission assertion failed"
        results.append(dict(name=name, status=status, evidence=evidence))

    if (stem, case) == ("sic_2_2", "rear-guard"):
        reports = [r for r in rows if r["kind"] == "message_id" and
                   r["name"] in ("High contact", "Drive charging", "Drive available")]
        check("Exactly one contact report", len(reports) == 1, reports)
        alive, calls = set(), []
        for r in rows:
            name = r.get("name", "")
            if name.startswith("Vishnu "):
                if r["kind"] == "arrival":
                    alive.add(name)
                if r["kind"] in {"death", "departure"}:
                    alive.discard(name)
            if r["kind"] == "message_id" and name == "Breakaway":
                calls.append(dict(time=r["time"], surviving=sorted(alive)))
        check("No late survivor report", all(len(c["surviving"]) == 1 for c in calls), calls)
        for marker in ("Lower Light", "Upper Light"):
            sample = next((r for r in rows if r["kind"] == "cockpit" and marker in r.get("markers", {})), None)
            check(f"First visible range of {marker}", sample and sample["markers"][marker] <= 2000,
                  sample and dict(time=sample["time"], metres=sample["markers"][marker], id=sample["id"]))
    if stem == "sic_2_3" and case in {"observe", "evade"}:
        finish = next((r["time"] for r in rows if r["kind"] == "event" and r["name"] == "Flight complete"
                       and r.get("status") == "true"), None)
        samples = [r for r in rows if r["kind"] == "cockpit" and finish is not None
                   and finish-10.6 <= r["time"] <= finish]
        within = [r for r in samples if r["time"] >= finish-10]
        complete = (samples and samples[0]["time"] <= finish-10 and within
                    and finish-within[-1]["time"] < 1 and all(b["time"]-a["time"] < 1 for a, b in zip(samples, samples[1:])))
        ranges = [r.get("markers", {}).get("Rally") for r in within]
        check("Ten continuous seconds at Rally", max(ranges) <= 500 if complete and None not in ranges else None,
              dict(finish=finish, observed_ranges=ranges))
    return results


def audit_status(status, checks, missing):
    """Keep the original verdict authoritative even when no extra checks apply."""
    if status == "runner error":
        return "runner error"
    if status == "mission assertion failed" or any(c["status"] == "mission assertion failed" for c in checks):
        return "failed"
    if status != "passed" or missing or any(c["status"] != "passed" for c in checks):
        return "insufficient evidence"
    return "passed" if checks else "no applicable checks"


def summary(run):
    """Summarize only closed runs. A setup failure may have no mission or trace."""
    result = json.loads((run / "result.json").read_text(encoding="utf-8"))
    if not isinstance(result, dict):
        raise ValueError("Expected a run result object in result.json")
    path = run / result["trace"] if result.get("trace") else None
    rows = records(path)[0] if path else []
    checks = []
    attempts = result.get("attempt_results", [result])
    scopes = []
    missing = not attempts
    for attempt in attempts:
        if not isinstance(attempt, dict):
            raise ValueError("Expected a run attempt object")
        if not attempt.get("mission"):
            missing = True
            continue
        stem = Path(attempt["mission"]).stem.lower()
        trace = [r for r in rows if r.get("run") == attempt.get("run") and r.get("mission") == stem
                 and ("attempt" not in attempt or r.get("attempt") == attempt["attempt"])]
        scope = dict(run=attempt.get("run"), mission=stem, case=attempt.get("case"),
                     attempt=attempt.get("attempt", trace[0].get("attempt") if trace else None))
        scopes.append(dict(scope, **{k: attempt.get(k) for k in ("advances", "retry", "replay_covered", "primary")}))
        if trace:
            checks.extend(dict(check, **scope) for check in trace_checks(stem, scope["case"], trace))
        else:
            missing = True
    # Standalone checks predate the attempt fields in route results.
    scope = scopes[0] if len(scopes) == 1 else {}
    return {**{k: result.get(k) for k in ("run", "case", "status", "reason", "profile", "speed",
                                            "binary_sha256", "scenario_sha256", "files", "first_unmet",
                                            "diagnosis", "loadout", "latency", "campaign", "route",
                                            "completed", "native_completion", "resumed_from", "warps",
                                            "public_reader_fallbacks", "inventory_restore")},
            "audit_status": audit_status(result.get("status"), checks, missing),
            "trace": str(path.resolve()) if path and path.is_file() else None,
            "result": str((run / "result.json").resolve()), "trace_checks": checks, "attempts": scopes,
            "primary_goals_credited": sum(len(s["primary"]) for s in result.get("sorties", [])
                                          if s.get("advances") and s.get("all_primary_complete")),
            "transitions": sum(h["from"] != h["mission"] for h in result.get("handoffs", [])),
            "checks": [{k: c.get(k, scope.get(k)) for k in ("name", "status", "run", "attempt", "mission")}
                       for c in result.get("checks", [])]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Existing run for --audit, otherwise a new or empty batch folder")
    parser.add_argument("--audit", action="store_true", help="Audit an existing result only")
    parser.add_argument("--summary-file", type=Path, help="Save a completed run's audit as local JSON")
    parser.add_argument("--speed", type=int, choices=(1, 2, 4), default=4)
    args = parser.parse_args(argv)
    if args.audit:
        try:
            report = summary(args.directory)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            parser.error(f"Cannot audit run: {exc}")
        if args.summary_file:
            if args.summary_file.suffix != ".json" or args.summary_file.exists():
                parser.error("Choose a new JSON filename for the audit")
            save_json(args.summary_file, report)
        print(json.dumps({key: report[key] for key in
                          ("run", "case", "status", "reason", "first_unmet", "audit_status", "trace_checks")}, indent=2))
        return AUDIT_EXIT[report["audit_status"]]
    if args.summary_file:
        parser.error("--summary-file requires --audit")
    if args.directory.exists() and (not args.directory.is_dir() or any(args.directory.iterdir())):
        parser.error("Choose a new or empty batch folder. Use --audit for an existing run.")
    args.directory.mkdir(exist_ok=True, parents=True)
    results = []
    for sidecar in sorted((ROOT / "Ships_in_Company/fsif").glob("*.playtest.yaml")):
        mission = sidecar.with_suffix("").with_suffix(".fsif")
        for case in load_yaml(sidecar)["cases"]:
            run = args.directory / f"{mission.stem}-{case}"
            subprocess.run([sys.executable, "-m", "neuralfs_playtest", "run", str(mission), "--case", case,
                            "--output", str(run), "--speed", str(args.speed), "--timeout", "1800"])
            if (run / "result.json").is_file():
                results.append(summary(run))
            else:
                results.append(dict(status="runner error", audit_status="runner error",
                                    case=case, mission=mission.stem, checks=[],
                                    reason="The playtest exited without a result", trace_checks=[]))
            save_json(args.directory / "summary.json", results)
    if not results:
        parser.error("No mission cases found")
    return int(any(r["audit_status"] not in {"passed", "no applicable checks"} for r in results))


if __name__ == "__main__":
    sys.exit(main())
