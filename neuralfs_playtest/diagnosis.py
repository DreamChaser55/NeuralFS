"""Evidence-based, post-flight diagnosis. No pilot interface imports this module."""
from pathlib import Path


def diagnose(report, trace):
    first = report.get("first_unmet") or {}
    observed = first.get("observed") or first.get("precondition") or {}
    keys = ("run", "attempt", "mission")
    scope = {k: first.get(k, observed.get(k)) for k in keys}
    scope["run"] = scope["run"] or report.get("run")
    rows = [(i, r) for i, r in enumerate(trace, 1)
            if all(value is None or r.get(key, value) == value for key, value in scope.items())]
    decisions = {d["id"]: d for d in report.get("decisions", [])}
    candidates = []
    stopped = None
    blocked = {}

    def add(category, confidence, reason, i=None, row=None):
        row = row or {}
        decision = row.get("decision")
        evidence = {k: row.get(k, scope[k]) for k in keys}
        evidence.update(simulation_seconds=row.get("time"), observation=row.get("id"), decision=decision,
                        event=row.get("name"), trace_line=i)
        if decision in decisions:
            evidence["cue"] = decisions[decision].get("when")
            evidence["action"] = decisions[decision].get("action")
            evidence["chain"] = [{"trace_line": n, "kind": r["kind"], "simulation_seconds": r.get("time"),
                                  "observation": r.get("id"), "status": r.get("status")} for n, r in rows
                                 if r.get("id") == decision or r.get("decision") == decision]
        candidates.append(dict(category=category, confidence=confidence, reason=reason, evidence=evidence))

    for i, row in rows:
        kind = row["kind"]
        if kind in {"pilot_lost", "case_timeout", "error"}:
            stopped = (i, row)
            break
        if kind == "objective":
            action = row.get("action")
            if row.get("status") in {"blocked", "timeout", "unconfirmed", "interrupted"}:
                if row.get("reason") != "new objective":
                    blocked[action] = (i, row)
            elif row.get("status") == "complete":
                blocked.pop(action, None)
        if kind in {"warp_started", "warp_departed", "warp_debrief"}:
            blocked.pop("jump", None)
        if kind == "inspection" and row.get("cargo_read"):
            blocked.pop("inspect", None)
    if report["status"] == "runner error":
        add("infrastructure", "observed", report.get("reason", "Runner error"))
    elif first.get("source") == "FreeSpace Open campaign sequence" and report["status"] == "mission assertion failed":
        add("mission_logic", "observed", first["name"], row=observed)
    elif stopped and stopped[1]["kind"] == "pilot_lost":
        add("pilot_execution", "observed", "Pilot lost before verification", *stopped)
    elif report["status"] != "passed":
        for action, (i, row) in blocked.items():
            if action == "jump" and row.get("status") in ("unconfirmed", "interrupted"):
                add("engine_action", "observed", row["reason"], i, row)
            elif action == "inspect" and (stopped or "inspection" in str(first).lower()):
                add("pilot_capability", "inferred", row.get("reason", "Inspection blocked"), i, row)
        if stopped:
            add("pilot_execution", "observed", stopped[1].get("reason", stopped[1]["kind"]), *stopped)
        if first:
            add("assertion", "observed", first["name"], row=observed)
    if not candidates:
        add("unknown", "unknown", "No unmet expectation" if report["status"] == "passed" else "Insufficient evidence")
    source = next((f for k, f in report.get("files", {}).items()
                   if Path(k).stem.casefold() == (scope["mission"] or "").casefold()), {})
    return {"version": 1, **candidates[0], "alternatives": candidates[1:],
            "effect": {"first": first.get("name"), "terminal": report["status"],
                       "subsequent": [c["name"] for c in report.get("checks", [])
                                      if c["status"] != "passed" and c != first]},
            "source": {"field": first.get("source"), "sha256": source.get("sha256"),
                       "generated": source.get("generated")}}


def warp_history(trace, threshold=15):
    """Reconstruct warp phases even in older traces that lacked progress receipts."""
    requests = {}
    for row in trace:
        key = (row.get("run"), row.get("attempt"), row.get("mission"))
        kind = row["kind"]
        if kind == "warp_request":
            requests[key, row["decision"]] = dict(zip(("run", "attempt", "mission"), key),
                                                  decision=row["decision"], requested=row["time"],
                                                  start_timeout=row.get("start_timeout", threshold),
                                                  departure_timeout=row.get("departure_timeout", 30))
        for (sortie, decision), history in requests.items():
            if key != sortie or "closed" in history:
                continue
            if row.get("decision") == decision and kind in ("warp_started", "warp_departed"):
                history[kind[5:]] = row["time"]
            if row.get("decision") == decision and kind == "objective" and row.get("status") == "unconfirmed":
                history.setdefault("unconfirmed", row["time"])
            if kind == "warp_request" and row.get("decision") != decision:
                history.update(closed=row["time"], replacement=row["decision"])
            elif kind in {"mission_debrief", "debrief", "pilot_lost", "warp_debrief"}:
                history["closed"] = row["time"]
            elif kind == "cockpit" and "departed" not in history:
                limit = (history["started"] + history["departure_timeout"] if "started" in history else
                         history["requested"] + history["start_timeout"])
                if row["time"] >= limit:
                    history.setdefault("unconfirmed", row["time"])
    return list(requests.values())
