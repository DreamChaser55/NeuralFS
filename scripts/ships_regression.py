"""Run Ships in Company scenarios and audit completed Act II traces independently."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from neuralfs_playtest.protocol import records, save_json


def trace_checks(stem, case, rows):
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
        samples = [r for r in rows if r["kind"] == "cockpit" and finish and finish-10.6 <= r["time"] <= finish]
        within = [r for r in samples if r["time"] >= finish-10]
        complete = (samples and samples[0]["time"] <= finish-10 and within
                    and finish-within[-1]["time"] < 1 and all(b["time"]-a["time"] < 1 for a, b in zip(samples, samples[1:])))
        ranges = [r["markers"].get("Rally") for r in within]
        check("Ten continuous seconds at Rally", max(ranges) <= 500 if complete and None not in ranges else None,
              dict(finish=finish, observed_ranges=ranges))
    return results


def summary(run):
    result = json.loads((run / "result.json").read_text(encoding="utf-8"))
    rows = records(run / result["trace"])[0]
    checks = []
    for attempt in result.get("attempt_results", [result]):
        stem = Path(attempt["mission"]).stem
        trace = [r for r in rows if r["run"] == attempt["run"] and r["mission"] == stem
                 and ("attempt" not in attempt or r["attempt"] == attempt["attempt"])]
        if trace:
            checks.extend(trace_checks(stem, attempt["case"], trace))
    return {**{k: result.get(k) for k in ("run", "case", "status", "reason", "profile", "speed",
                                            "binary_sha256", "scenario_sha256", "files", "first_unmet",
                                            "diagnosis", "loadout", "latency")},
            "trace": str(run / result["trace"]), "trace_checks": checks,
            "checks": [{k: c.get(k) for k in ("name", "status", "attempt", "mission")} for c in result.get("checks", [])]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--audit", action="store_true", help="Audit an existing result only")
    parser.add_argument("--speed", type=int, choices=(1, 2, 4), default=4)
    args = parser.parse_args()
    if args.audit:
        print(json.dumps(summary(args.directory)["trace_checks"], indent=2))
        return
    args.directory.mkdir(exist_ok=True, parents=True)
    results = []
    for sidecar in sorted((ROOT / "Ships_in_Company/fsif").glob("*.playtest.yaml")):
        mission = sidecar.with_suffix("").with_suffix(".fsif")
        for case in yaml.safe_load(sidecar.read_text(encoding="utf-8"))["cases"]:
            run = args.directory / f"{mission.stem}-{case}"
            if not (run / "result.json").exists():
                subprocess.run([sys.executable, "-m", "neuralfs_playtest", "run", str(mission), "--case", case,
                                "--output", str(run), "--speed", str(args.speed), "--timeout", "1800"])
            results.append(summary(run))
            save_json(args.directory / "summary.json", results)
    return int(any(r["status"] != "passed" or any(c["status"] != "passed" for c in r["trace_checks"]) for r in results))


if __name__ == "__main__":
    sys.exit(main())
