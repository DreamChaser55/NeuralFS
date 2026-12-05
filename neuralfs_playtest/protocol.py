"""The cockpit interface and the independent post-flight assertion evaluator."""
from __future__ import annotations

import json
import math
import os
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

ACTIONS = {"approach", "escort", "engage", "order", "withdraw", "jump", "hold"}
EXIT_CODES = {"passed": 0, "mission assertion failed": 1, "runner error": 2, "inconclusive": 3}


def atomic_write(path, text):
    # On Windows FSO can briefly hold the destination open. Callers retry the
    # identical decision on the next poll if replacement is temporarily denied.
    with tempfile.NamedTemporaryFile("w", dir=path.parent, encoding="utf-8",
                                     newline="\n", delete=False) as out:
        temp = Path(out.name)
        try:
            out.write(text)
        except BaseException:
            out.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        for attempt in range(5):
            try:
                os.replace(temp, path)
                break
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(0.015)
    finally:
        temp.unlink(missing_ok=True)


def save_json(path, value):
    atomic_write(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def records(path, offset=0):
    """Only hand complete records to callers. Lua may be appending the last line."""
    if not path.exists():
        return [], offset
    result = []
    with path.open("rb") as stream:
        stream.seek(offset)
        for line in stream:
            if not line.endswith(b"\n"):
                break
            result.append(json.loads(line.decode("utf-8", errors="replace")))
            offset += len(line)
    return result, offset


def matches(record, condition):
    for key, wanted in condition.items():
        field, _, operator = key.partition("__")
        actual = record.get(field)
        if operator == "contains":
            if not isinstance(actual, str) or str(wanted).casefold() not in actual.casefold():
                return False
        elif operator in ("gte", "lte"):
            if not isinstance(actual, (float, int)):
                return False
            if (operator == "gte" and actual < wanted) or (operator == "lte" and actual > wanted):
                return False
        elif operator:
            raise ValueError(f"Unknown condition operator {operator}")
        elif actual != wanted:
            return False
    return True


def cache(run):
    return run / "nfsplaytest" / "data" / "cache"


@contextmanager
def publish_lock(directory):
    # OS locks are released if a submitting client dies.
    with (directory / "publishing.lock").open("a+b") as lock:
        if os.name == "nt":
            import msvcrt
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        yield


def observe(run, after=0):
    """Public data only. This interface never opens the verifier's trace."""
    public, _ = records(cache(run) / "cockpit.jsonl")
    setup = json.loads((run / "assignment.json").read_text(encoding="utf-8"))
    events = [entry for entry in public if entry["id"] > after]
    latest = next((p for p in reversed(public) if p["kind"] == "cockpit"), {})
    # Keep radio messages and objective responses even between many samples.
    return {"assignment": setup, "cockpit": latest,
            "events": [p for p in events if p["kind"] != "cockpit"],
            "cursor": public[-1]["id"] if public else 0}


def submit(run, observation, action, target="", recipient="", order="", duration=60,
           stop="objective reached", until_radio="", trigger=None):
    assignment = json.loads((run / "assignment.json").read_text(encoding="utf-8"))
    if trigger is None and assignment.get("policy", "live") != "live":
        raise ValueError("This flight is running a recorded or scripted policy")
    if (action not in ACTIONS or isinstance(duration, bool) or not isinstance(duration, (int, float))
        or not math.isfinite(duration) or not 1 <= duration <= 600):
        raise ValueError("Invalid objective or duration (1–600 mission seconds)")
    for value in (target, recipient, order, stop, until_radio):
        if not isinstance(value, str) or len(value) > 250 or any(ord(c) < 32 for c in value):
            raise ValueError("Objective arguments must be short, single-line text")
    if not stop.strip():
        raise ValueError("Specify a stop condition")
    if action == "order" and (not recipient or not order):
        raise ValueError("A wingman order requires a recipient and a comm-menu order")
    public, _ = records(cache(run) / "cockpit.jsonl")
    cue = next((row for row in reversed(public) if row["id"] == observation), None)
    if not cue or (run / "result.json").exists() or any(p["kind"] == "ended" for p in public):
        raise ValueError("The observation does not belong to an active flight")
    if public[-1]["time"] >= cue["time"] + duration:
        raise ValueError("This objective has already expired")
    if action in ("approach", "withdraw", "escort") and not target:
        raise ValueError("A navigation objective requires an observed destination")
    # Use one exclusive file per triggering observation. Lua supplies the final
    # freshness check when multiple replies arrive between gameplay frames.
    directory = run / "decisions"
    slot = directory / f"{observation:08d}.json"
    decision = {"run": cue["run"], "id": observation, "action": action, "target": target,
                "recipient": recipient, "order": order, "duration": duration,
                "stop": stop, "until_radio": until_radio, "expires": round(cue["time"] + duration, 3),
                "when": trigger or replay_cue(cue)}
    with publish_lock(directory):
        previous = max((int(p.stem) for p in directory.glob("*.json") if p.stem.isdigit()), default=0)
        if previous > observation:
            raise ValueError("A later observation already has a decision")
        if previous and previous < observation and not any(
                row["kind"] == "objective" and row.get("decision") == previous and row.get("status") == "received"
                for row in public):
            raise BlockingIOError("The previous objective is awaiting its receipt. Retry after the next cockpit update")
        if slot.exists():
            if json.loads(slot.read_text(encoding="utf-8")) != decision:
                raise ValueError("This observation already has a different decision")
        else:
            save_json(slot, decision)
        wire = [cue["run"], observation, action, target, recipient, order, decision["expires"], stop, until_radio]
        atomic_write(cache(run) / "objective.txt", "\n".join(map(str, wire)) + "\n")
    return decision


def replay_cue(cue):
    kind = cue["kind"]
    if kind == "radio":
        return {"kind": kind, "sender": cue["sender"], "text": cue["text"]}
    if kind == "objective":
        return {key: cue[key] for key in ("kind", "action", "status", "reason") if key in cue}
    if kind in ("fired", "menu_selection"):
        return {key: cue[key] for key in ("kind", "bank", "label") if key in cue}
    if kind in ("briefing", "briefed_goal"):
        return {"kind": kind, "text": cue["text"]}
    if kind == "cockpit":
        # Manual timed maneuvers are tied to the same visible cockpit state.
        return {"kind": kind, "time__gte": cue["time"], "action": cue["action"],
                "target": cue.get("target", "")}
    return {"kind": kind}


def replay_rules(directory):
    decisions = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(directory.glob("*.json"))]
    if not decisions:
        raise ValueError("The replay contains no decisions")
    return [{"when": d["when"], "do": {k: d[k] for k in
             ("action", "target", "recipient", "order", "duration", "stop", "until_radio") if k in d}} for d in decisions]


def evaluate(checks, trace):
    results = []
    terminal = any(r["kind"] == "debrief" for r in trace)
    for check in checks:
        start = next((i for i, r in enumerate(trace) if matches(r, check.get("after", {}))), None)
        if start is not None and check.get("unless_seen") and any(matches(r, check["unless_seen"]) for r in trace[:start]):
            start = None
        status, evidence, actual = "inconclusive", None, None
        if start is not None:
            pre = trace[start]
            window = check.get("within")
            end_time = pre["time"] + window if window is not None else float("inf")
            scope = [r for r in trace[start:] if pre["time"] <= r["time"] <= end_time]
            forbidden = "forbid" in check
            pattern = check["forbid"] if forbidden else check["expect"]
            evidence = next((row for row in scope if matches(row, pattern)), None)
            identity = {k: pattern[k] for k in ("kind", "name", "phase") if k in pattern}
            actual = next((row for row in reversed(scope) if matches(row, identity)), None)
            closed = terminal or any(r["time"] >= end_time for r in trace[start:])
            uninspected = pattern.get("kind") == "stage" and any(r["kind"] == "uninspected_stage" for r in scope)
            if evidence or (closed and not uninspected):
                success = (evidence is None) if forbidden else (evidence is not None)
                status = "passed" if success else check.get("on_miss", "mission assertion failed")
        results.append({"name": check["name"], "status": status, "source": check["source"],
                        "precondition": trace[start] if start is not None else None,
                        "forbid" if "forbid" in check else "expect": check.get("forbid", check.get("expect")),
                        "observed": evidence or actual})
    return results
