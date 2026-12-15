"""Post-flight transport metrics. Mission time and monotonic wall time stay separate."""
from collections import defaultdict
import json
from math import ceil


def latency_report(run, trace, speed):
    by_id, speeds, changes = {}, {}, []
    active_speed = speed
    for row in trace:
        if row["kind"] == "sortie_started":
            active_speed = speed
        elif row["kind"] == "cockpit":
            active_speed = row.get("compression", active_speed)
        elif row["kind"] == "objective" and row.get("action") == "compression" and row.get("status") != "received":
            changes.append(row)
            if row.get("status") == "complete":
                active_speed = row.get("requested", active_speed)
        if "id" in row:
            by_id[row["id"]] = row
            speeds[row["id"]] = active_speed
    received = {r["decision"]: r for r in trace if r["kind"] == "objective" and r.get("status") == "received"}
    expired = {r.get("decision") for r in trace if r["kind"] == "objective" and
               (r.get("status") == "timeout" or r.get("reason", "").startswith("expired"))}
    samples = []
    groups = defaultdict(list)
    for path in sorted((run / "decisions").glob("*.json")):
        decision = json.loads(path.read_text(encoding="utf-8"))
        if decision["action"] == "launch":
            continue
        key = decision["id"]
        cue, receipt = by_id.get(key, {}), received.get(key, {})
        if any(receipt.get(k) != cue.get(k) for k in ("run", "attempt", "mission")):
            receipt = {}
        stamp = run / "metrics" / path.name
        timings = json.loads(stamp.read_text(encoding="utf-8")) if stamp.is_file() else {}
        item = dict(observation=key, action=decision["action"], receipt=receipt.get("id"),
                    mission=cue.get("mission"), attempt=cue.get("attempt"), speed=speeds.get(key),
                    simulation_seconds=receipt["time"] - cue["time"] if receipt and cue else None,
                    expired=key in expired, monotonic_ms=timings)
        samples.append(item)
        groups[item["mission"], item["speed"]].append(item)

    def stats(values):
        values = sorted(x for x in values if x is not None)
        if not values:
            return None
        return dict(p50=values[ceil(len(values)*.5)-1], p95=values[ceil(len(values)*.95)-1], maximum=values[-1])

    return {"samples": samples, "speed_changes": changes, "groups": [
        dict(mission=m, speed=s, expired=sum(r["expired"] for r in rows),
             missing_receipts=sum(r["receipt"] is None for r in rows),
             simulation_seconds=stats(r["simulation_seconds"] for r in rows),
             monotonic_ms={key: stats(r["monotonic_ms"].get(key) for r in rows)
                           for key in ("read", "match", "publish")})
        for (m, s), rows in groups.items()]}
