"""Evidence-based, post-flight diagnosis. No pilot interface imports this module."""
import hashlib
from pathlib import Path

from .protocol import cache


def source_reference(report, first, mission, run):
    field = first.get("source")
    file = next((f for k, f in report.get("files", {}).items()
                 if Path(k).stem.casefold() == (mission or "").casefold()), {})
    source = dict(field=field, sha256=file.get("sha256"), generated=file.get("generated"))
    expected = first.get("expect") or first.get("forbid") or {}
    event = expected.get("name") if expected.get("kind") in {"goal", "event"} else None
    if event:
        source["name"] = event
    if not first or not run or not file:
        return source
    # A proposed variant is staged under the original in-game name.
    filename = Path(file.get("path") or file["source"]).with_suffix(".fs2").name
    try:
        native = (cache(run).parent / "missions" / filename).read_bytes()
    except OSError:
        return source
    if hashlib.sha256(native).hexdigest() != source["generated"]:
        return source
    section = None
    for line, text in enumerate(native.decode("utf-8-sig", "replace").splitlines(), 1):
        if text.startswith("#"):
            section = text.split()[0].casefold()
        if event:
            if section != "#" + expected["kind"] + "s" or text.strip() not in {f"+Name: {event}", f"$Name: {event}"}:
                continue
        elif not ("debriefing" in (field or "") and text.startswith("#Debriefing_info")):
            continue
        source["generated_location"] = {"file": filename, "line": line}
        break
    return source


def diagnose(report, trace, run=None):
    first = report.get("first_unmet") or {}
    observed = first.get("observed") or first.get("precondition") or {}
    if not isinstance(observed, dict):
        observed = {}
    keys = ("run", "attempt", "mission")
    scope = {k: first.get(k, observed.get(k)) for k in keys}
    scope["run"] = scope["run"] or report.get("run")
    if not scope["mission"] and report.get("mode") != "playthrough" and report.get("mission"):
        scope["mission"] = Path(report["mission"]).stem.lower()
    rows = [(i, r) for i, r in enumerate(trace, 1)
            if all(value is None or r.get(key, value) == value for key, value in scope.items())]
    decisions = {d["id"]: d for d in report.get("decisions", []) if d.get("run") == scope["run"]}
    candidates = []
    stopped = None
    blocked = {}

    def add(category, confidence, reason, i=None, row=None):
        row = row or {}
        if i is None and row:
            i = next((n for n, r in rows if r == row), None)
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
        if first and all(value is None or evidence[key] == value for key, value in scope.items()):
            evidence["expected"] = first.get("expect") or first.get("forbid")
            evidence["prerequisite_line"] = next((n for n, r in rows if r == first.get("precondition")), None)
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
        add("infrastructure", "observed", report.get("reason", "Runner error"), *(stopped or ()))
    elif first.get("source") == "FreeSpace Open campaign sequence" and report["status"] == "mission assertion failed":
        add("mission_logic", "observed", first["name"], row=observed)
    elif stopped and stopped[1]["kind"] == "pilot_lost":
        add("pilot_execution", "observed", "Pilot lost before verification", *stopped)
    elif report["status"] != "passed":
        for action, (i, row) in sorted(blocked.items(), key=lambda pair: pair[1][0]):
            if action == "jump" and row.get("status") in ("unconfirmed", "interrupted"):
                add("engine_action", "observed", row.get("reason", "Unconfirmed warp"), i, row)
            elif action == "inspect" and (stopped or "inspection" in str(first).lower()):
                add("pilot_capability", "inferred", row.get("reason", "Inspection blocked"), i, row)
        if report.get("reason") and not candidates:
            add("pilot_execution", "observed", report["reason"])
        if stopped:
            add("pilot_execution", "observed", stopped[1].get("reason", stopped[1]["kind"]), *stopped)
        if first:
            add("assertion", "observed", first["name"], row=observed)
    if not candidates:
        add("unknown", "unknown", "No unmet expectation" if report["status"] == "passed" else "Insufficient evidence")
    source = source_reference(report, first, scope["mission"], run)
    # A later pilot loss can end a different sortie after an earlier failed check.
    if report["status"] != "passed":
        for i, row in enumerate(trace, 1):
            if row["kind"] in {"pilot_lost", "case_timeout", "error"} and (
                    any(v is not None and row.get(k, v) != v for k, v in scope.items())):
                add("infrastructure" if row["kind"] == "error" else "pilot_execution", "observed",
                    row.get("reason", row["kind"]), i, row)
    return {"version": 1, **candidates[0], "alternatives": candidates[1:],
            "effect": {"first": first.get("name"), "terminal": report["status"],
                       "subsequent": [c["name"] for c in report.get("checks", [])
                                      if c["status"] != "passed" and c != first]},
            "source": source}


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
