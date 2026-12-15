"""Post-flight transport metrics. Mission time and monotonic wall time stay separate."""
from collections import defaultdict
import json
from math import ceil


def latency_report(run, trace, speed):
    by_id = {r["id"]: r for r in trace if "id" in r}
    received = {r["decision"]: r for r in trace if r["kind"] == "objective" and r.get("status") == "received"}
    expired = {r.get("decision") for r in trace if r["kind"] == "objective" and r.get("status") == "timeout"}
    samples = []
    groups = defaultdict(list)
    for path in sorted((run / "decisions").glob("*.json")):
        decision = json.loads(path.read_text(encoding="utf-8"))
        if decision["action"] == "launch":
            continue
        key = decision["id"]
        cue, receipt = by_id.get(key, {}), received.get(key, {})
        if receipt.get("attempt") != cue.get("attempt"):
            receipt = {}
        stamp = run / "metrics" / path.name
        timings = json.loads(stamp.read_text(encoding="utf-8")) if stamp.is_file() else {}
        item = dict(observation=key, action=decision["action"], receipt=receipt.get("id"),
                    mission=cue.get("mission"), attempt=cue.get("attempt"), speed=cue.get("compression", speed),
                    simulation_seconds=receipt["time"] - cue["time"] if receipt and cue else None,
                    expired=key in expired, monotonic_ms=timings)
        samples.append(item)
        groups[item["mission"], item["speed"]].append(item)

    def stats(values):
        values = sorted(x for x in values if x is not None)
        if not values:
            return None
        return dict(p50=values[ceil(len(values)*.5)-1], p95=values[ceil(len(values)*.95)-1], maximum=values[-1])

    return {"samples": samples, "groups": [
        dict(mission=m, speed=s, expired=sum(r["expired"] for r in rows),
             simulation_seconds=stats(r["simulation_seconds"] for r in rows),
             monotonic_ms={key: stats(r["monotonic_ms"].get(key) for r in rows)
                           for key in ("read", "match", "publish")})
        for (m, s), rows in groups.items()]}
