"""The cockpit interface and the independent post-flight assertion evaluator."""
from __future__ import annotations

from collections import deque
from functools import lru_cache
import json
import os
import time
from contextlib import contextmanager
from sys import float_info

from common.utils import atomic_write

LEGACY_ACTIONS = {"approach", "escort", "engage", "order", "withdraw", "jump", "hold"}
NAVIGATION = {"land", "face", "set_speed", "match_speed", "fly_through"}
ACTIONS = LEGACY_ACTIONS | NAVIGATION | {"compression", "launch", "acquire", "inspect", "select_subsystem", "select_bank", "intercept"}
MENUS = ("ships", "wings", "reinforcements", "support")
OPTION_FIELDS = ("centerline", "speed_mps", "tolerance_deg", "radius_m", "speed", "menu", "selector", "bank", "weapon", "fire", "standoff_m", "match_speed", "threat")
DECISION_FIELDS = ("action", "target", "recipient", "order", "duration", "stop", "until_radio", *OPTION_FIELDS)
PHASES = {"briefing_ready": "briefing", "sortie_started": "flight", "mission_debrief": "debrief", "ended": "finished"}
EXIT_CODES = {"passed": 0, "mission assertion failed": 1, "runner error": 2, "inconclusive": 3}


def save_json(path, value):
    atomic_write(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def records(path, offset=0, *, _cursor=None):
    """Only hand complete records to callers. Lua may be appending the last line."""
    for attempt in range(5):
        try:
            stream = path.open("rb")
            break
        except FileNotFoundError:
            return [], offset
        except PermissionError:
            if attempt == 4:
                raise
            time.sleep(0.015)
    result = []
    cockpit = path.name == "cockpit.jsonl"
    with stream:
        if _cursor is not None and _cursor.tail:
            # A truncate-and-rewrite can grow beyond the old offset on the same inode.
            stream.seek(offset - len(_cursor.tail))
            if stream.read(len(_cursor.tail)) != _cursor.tail:
                _cursor.reset()
                _cursor.fallbacks += 1
                offset = 0
        stream.seek(offset)
        for line in stream:
            if not line.endswith(b"\n"):
                break
            offset += len(line)
            try:
                row = json.loads(line)
            except (ValueError, RecursionError):
                continue
            if not isinstance(row, dict) or not isinstance(row.get("kind"), str) or not finite_number(row.get("time")):
                continue
            if cockpit and (type(row.get("id")) is not int or row["id"] <= 0):
                continue
            result.append(row)
        if _cursor is not None:
            size = min(offset, 128)
            stream.seek(offset - size)
            _cursor.tail = stream.read(size)
    return result, offset


def finite_number(value):
    return type(value) in (int, float) and -float_info.max <= value <= float_info.max


# Absence checks can pass without ever seeing the requested row. Check their
# field names against pilot.lua and the extra fields added by Route.close.
FORBID_FIELDS = frozenset("""
    kind time run mission attempt id name status phase text reason index decision
    action stop button speed target target_kind target_range selected_target escort_status
    primary markers escorts hostiles partial_returns hull banks directive_lines secondary_ammo
    compression warp_retry_ready ship secondary difficulty campaign start_timeout departure_timeout
    choices label menu range heading_error_deg relative_speed lateral closing braking_distance
    reference step cargo_read target_speed bank weapon threat sender recipient shooter order
    member command late observed requested wall_seconds position ships weapons slots spares
    equipped unlocked available pool type view condition satisfied must_replay state
    original_time source_sortie destination_sortie all_primary_complete advances
""".split())


def validate_condition(condition, *, assertion=False, forbidden=False):
    if not isinstance(condition, dict):
        raise ValueError("A condition must be a mapping of evidence fields")
    if assertion and not condition:
        raise ValueError("An assertion condition must be nonempty")
    for key, wanted in condition.items():
        if not isinstance(key, str):
            raise ValueError("Condition field names must be text")
        field, sep, operator = key.partition("__")
        if not all(part.strip() for part in field.split(".")) or (sep and operator not in ("contains", "gte", "lte")):
            raise ValueError(f"Invalid condition field {key!r}")
        if forbidden and field.split(".", 1)[0] not in FORBID_FIELDS:
            raise ValueError(f"Unknown evidence field {key!r} in forbid")
        if operator == "contains" and not isinstance(wanted, str):
            raise ValueError(f"Condition {key!r} requires text")
        if operator in ("gte", "lte") and not finite_number(wanted):
            raise ValueError(f"Condition {key!r} requires a finite number")


def matches(record, condition):
    for key, wanted in condition.items():
        field, _, operator = key.partition("__")
        if field in record:
            actual = record[field]
        else:
            actual = record
            for part in field.split("."):
                if not isinstance(actual, dict) or part not in actual:
                    return False
                actual = actual[part]
        if operator == "contains":
            if not isinstance(actual, str) or not isinstance(wanted, str) or wanted.casefold() not in actual.casefold():
                return False
        elif operator in ("gte", "lte"):
            if not finite_number(actual) or not finite_number(wanted):
                return False
            if (operator == "gte" and actual < wanted) or (operator == "lte" and actual > wanted):
                return False
        elif operator:
            raise ValueError(f"Unknown condition operator {operator}")
        elif isinstance(actual, bool) != isinstance(wanted, bool) or actual != wanted:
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


class PublicReader:
    """An append cursor for one public log. Historical reads always retain every event."""

    def __init__(self, path):
        self.path = path
        self.fallbacks = 0
        self.reset()

    def reset(self):
        self.identity = self.stamp = self.run = None
        self.tail = b""
        self.offset = self.last_id = self.bytes_read = self.parsed = 0
        self.recent = deque(maxlen=512)
        self.received = set()
        self.latest = {}
        self.last_receipt = None
        self.phase = {"phase": "starting"}

    def refresh(self):
        try:
            stat = self.path.stat()
        except FileNotFoundError:
            if self.identity is not None:
                self.fallbacks += 1
            self.reset()
            return self
        identity = stat.st_dev, stat.st_ino
        stamp = stat.st_size, stat.st_mtime_ns
        if self.identity == identity and self.stamp == stamp:
            self.bytes_read = self.parsed = 0
            return self
        if self.identity is not None and (identity != self.identity or stat.st_size <= self.offset):
            self.reset()
            self.fallbacks += 1
        rows, offset = records(self.path, self.offset, _cursor=self)
        if rows and self.last_id and (rows[0]["id"] <= self.last_id or rows[0].get("run") != self.run):
            self.reset()
            self.fallbacks += 1
            rows, offset = records(self.path, _cursor=self)
        self.bytes_read, self.parsed = offset - self.offset, len(rows)
        for row in rows:
            if self.last_id and (row["id"] <= self.last_id or row.get("run") != self.run):
                self.reset()
                self.fallbacks += 1
            self.run, self.last_id = row.get("run"), row["id"]
            self.recent.append(row)
            kind = row["kind"]
            if kind in PHASES or kind == "cockpit":
                phase = flight_phase([row])
                if phase.get("attempt") != self.phase.get("attempt") or phase["phase"] != "flight":
                    self.latest = {}
                self.phase = phase
            if kind == "cockpit":
                self.latest = row
            elif kind == "objective":
                self.last_receipt = row
                if row.get("status") == "received":
                    self.received.add((row.get("attempt"), row.get("decision")))
        self.identity, self.stamp, self.offset = identity, stamp, offset
        return self

    def after(self, cursor):
        rows = self.recent
        if len(rows) == rows.maxlen and cursor < rows[0]["id"] - 1:
            rows, _ = records(self.path)
            # A re-created stream may reuse small observation IDs.
            start = next((i for i in range(len(rows)-1, 0, -1) if rows[i]["id"] <= rows[i-1]["id"]
                          or rows[i].get("run") != rows[i-1].get("run")), 0)
            rows = rows[start:]
        return [r for r in rows if r["id"] > cursor]


@lru_cache(maxsize=8)
def public_reader(run):
    return PublicReader(cache(run) / "cockpit.jsonl")


def observe(run, after=0):
    """Public data only. This interface never opens the verifier's trace."""
    reader = public_reader(run).refresh()
    setup = json.loads((run / "assignment.json").read_text(encoding="utf-8"))
    return {"assignment": setup, "cockpit": reader.latest,
            "events": [p for p in reader.after(after) if p["kind"] != "cockpit"],
            "cursor": reader.last_id, "last_receipt": reader.last_receipt,
            **reader.phase, "launch_ready": briefing_authorized(run, reader.phase)}


def flight_phase(public):
    for row in reversed(public):
        kind = row["kind"]
        if kind in PHASES or kind == "cockpit":
            phase = {"phase": PHASES.get(kind, "flight"), "mission": row.get("mission"),
                     "attempt": row.get("attempt")}
            if kind == "briefing_ready":
                phase["briefing_id"] = row["id"]
            return phase
    return {"phase": "starting"}


def briefing_authorized(run, phase):
    if phase["phase"] != "briefing":
        return False
    path = run / "briefing.json"
    try:
        gate = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, PermissionError):
        return False
    return gate.get("attempt") == phase.get("attempt") and gate.get("observation") == phase["briefing_id"]


def validate_options(action, target, recipient, order, options):
    choices = {"menu": MENUS, "selector": ("named", "reticle", "bomb"), "bank": ("primary", "secondary"),
               "fire": ("primary", "secondary", "both"), "threat": ("bomb", "asteroid")}
    if action == "compression" and (type(options.get("speed")) is not int or options["speed"] not in (1, 2, 4)):
        raise ValueError("Choose speed 1, 2 or 4")
    for key, low, high in (("tolerance_deg", 0.1, 90), ("radius_m", 1, 3000), ("speed_mps", 0, 1000)):
        if key in options and (not finite_number(options[key]) or not low <= options[key] <= high):
            raise ValueError(f"{key} must be between {low} and {high}")
    if action == "land":
        line = options.get("centerline", "")
        if not target.strip() or not line.strip() or line.casefold() == target.casefold():
            raise ValueError("A landing requires distinct approach and centerline references")
        if not 1 <= options.get("speed_mps", 35) <= 40:
            raise ValueError("Landing speed must be from 1 to 40 m/s")
    if action == "set_speed" and ("speed_mps" not in options or target):
        raise ValueError("set_speed needs speed_mps and no target")
    if action == "compression" and (target or recipient or order):
        raise ValueError("Compression accepts only a speed request")
    if action in NAVIGATION and (recipient or order):
        raise ValueError("Navigation actions do not use comm fields")
    fields = {"land": {"centerline", "speed_mps"}, "face": {"tolerance_deg"}, "set_speed": {"speed_mps"}, "fly_through": {"radius_m"},
              "match_speed": {"standoff_m"}, "approach": {"standoff_m"}, "compression": {"speed"}, "order": {"menu"}, "acquire": {"selector"}, "select_bank": {"bank", "weapon"},
              "engage": {"fire"}, "escort": {"standoff_m", "match_speed"}, "intercept": {"threat", "fire"}}
    for key, value in options.items():
        if key not in fields.get(action, ()) or (key in choices and value not in choices[key]):
            raise ValueError(f"Invalid {key} for {action}")
    if "match_speed" in options and not isinstance(options["match_speed"], bool):
        raise ValueError("match_speed must be a boolean")
    if "standoff_m" in options:
        distance = options["standoff_m"]
        if type(distance) not in (int, float) or not 50 <= distance <= 3000:
            raise ValueError("standoff_m must be between 50 and 3000 meters")
    if action == "order":
        menu = options.get("menu", "ships")
        if ((menu in ("ships", "wings") and not (recipient and order))
                or (menu == "reinforcements" and not recipient)
                or (menu == "support" and not order)):
            raise ValueError("Supply the recipient or command shown in the selected comm menu")
    if (action in ("face", "match_speed", "fly_through", "approach", "withdraw", "escort", "inspect", "select_subsystem")
            or action == "acquire" and options.get("selector", "named") == "named") and not target.strip():
        raise ValueError("Supply an observed destination, contact, or subsystem")
    if action == "select_bank" and not (options.get("bank") and options.get("weapon")):
        raise ValueError("Select a primary or secondary bank and a displayed weapon")
    if action == "intercept" and not options.get("threat"):
        raise ValueError("Select a bomb or asteroid threat")


def validate_objective(action, target="", recipient="", order="", duration=60,
                       stop="objective reached", until_radio="", **options):
    if not isinstance(action, str) or action not in ACTIONS or not finite_number(duration) or not 1 <= duration <= 600:
        raise ValueError("Invalid objective or duration (1–600 mission seconds)")
    for value in (target, recipient, order, stop, until_radio, options.get("centerline", ""), options.get("weapon", "")):
        if not isinstance(value, str) or len(value) > 250 or any(ord(c) < 32 for c in value):
            raise ValueError("Objective arguments must be short, single-line text")
    if not stop.strip():
        raise ValueError("Specify a stop condition")
    validate_options(action, target, recipient, order, options)


def validate_support(assignment, action, options):
    modern = assignment.get("wire_version") == 2
    if (action in NAVIGATION or action == "approach" and options) and "navigation" not in assignment.get("capabilities", []):
        raise ValueError("Precision navigation unsupported on this run")
    if action == "compression" and "compression" not in assignment.get("capabilities", []):
        raise ValueError("Time compression unsupported on this run")
    if not modern and (action not in LEGACY_ACTIONS or options):
        raise ValueError("This run predates the new cockpit controls")
    return modern


def queue_rules(run, observation, rules=None, cancel=None):
    """Replace the live queue atomically or cancel a rule by ID."""
    if type(observation) is not int or observation <= 0:
        raise ValueError("observation must be a positive integer")
    if cancel is not None and (rules is not None or not isinstance(cancel, str) or not cancel.strip()):
        raise ValueError("Supply a rule ID to cancel or a replacement queue")
    with publish_lock(run / "decisions"):
        view = observe(run, observation)
        if (view["assignment"].get("policy") != "live" or view["phase"] != "flight"
                or (run / "result.json").exists()):
            raise ValueError("Queueing requires an active live sortie")
        assignment = view["assignment"]
        if "queue" not in assignment.get("capabilities", []):
            raise ValueError("Queueing unsupported on this run")
        rows = public_reader(run).after(observation - 1)
        if not rows or rows[0]["id"] != observation or rows[0].get("attempt") != view["attempt"]:
            raise ValueError("Choose an observation in the current sortie")
        path = run / "queue.json"
        if cancel is not None:
            rules = [r for r in queued(run, dict(rows[-1], id=view["cursor"] + 1)) if r["id"] != cancel]
        if not isinstance(rules, list) or len(rules) > 8:
            raise ValueError("Supply at most eight live rules")
        ids = set()
        for rule in rules:
            if (not isinstance(rule, dict) or set(rule) != {"id", "expires", "when", "do"}
                    or not isinstance(rule["id"], str) or not rule["id"].strip() or rule["id"] in ids
                    or not finite_number(rule["expires"]) or rule["expires"] <= rows[-1]["time"]
                    or not isinstance(rule["do"], dict) or rule["do"].get("action") in (None, "launch")
                    or set(rule["do"]) - set(DECISION_FIELDS)):
                raise ValueError("Each rule needs a unique ID, future mission expiry, condition and flight objective")
            ids.add(rule["id"])
            validate_condition(rule["when"])
            validate_objective(**rule["do"])
            validate_support(assignment, rule["do"]["action"], {k: v for k, v in rule["do"].items()
                                                               if k in OPTION_FIELDS})
        save_json(path, dict(attempt=view["attempt"], after=view["cursor"] + 1, rules=rules))
        return {"queued": [r["id"] for r in rules]}


def queued(run, row):
    path = run / "queue.json"
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    if state["attempt"] != row.get("attempt"):
        return []
    return [r for r in state["rules"] if r["expires"] > row["time"] and row["id"] >= state["after"]]


def submit(run, observation, action, target="", recipient="", order="", duration=60,
           stop="objective reached", until_radio="", trigger=None, match_ms=None, automatic=None, **options):
    if type(observation) is not int or observation <= 0:
        raise ValueError("observation must be a positive integer")
    assignment = json.loads((run / "assignment.json").read_text(encoding="utf-8"))
    if trigger is None and assignment.get("policy", "live") != "live":
        raise ValueError("This flight is running a recorded or scripted policy")
    validate_objective(action, target, recipient, order, duration, stop, until_radio, **options)
    modern = validate_support(assignment, action, options)
    # Use one exclusive file per triggering observation. Lua supplies the final
    # freshness check when multiple replies arrive between gameplay frames.
    directory = run / "decisions"
    slot = directory / f"{observation:08d}.json"
    with publish_lock(directory):
        then = time.monotonic()
        reader = public_reader(run).refresh()
        public = reader.after(min(observation - 1, reader.last_id - 1))
        read_ms = (time.monotonic() - then) * 1000
        cue = next((row for row in reversed(public) if row["id"] == observation), None)
        if automatic is not None and (
                not cue or reader.phase["phase"] != "flight" or cue.get("attempt") != reader.phase.get("attempt")
                or public[-1]["time"] >= min(automatic["expires"], cue["time"] + duration)
                or automatic not in queued(run, cue)):
            return None
        if not cue or (run / "result.json").exists() or any(p["kind"] == "ended" for p in public):
            raise ValueError("The observation does not belong to an active flight")
        phase = reader.phase
        if cue.get("attempt") != phase.get("attempt"):
            raise ValueError("The observation is from a previous sortie")
        decision = {"run": cue["run"], "id": observation, "action": action, "target": target,
                    "recipient": recipient, "order": order, "duration": duration,
                    "stop": stop, "until_radio": until_radio, "expires": round(cue["time"] + duration, 3),
                    "when": trigger or replay_cue(cue), **options}
        if modern:
            decision["attempt"] = cue.get("attempt", 0)

        created_slot = not slot.exists()
        if not created_slot:
            saved = json.loads(slot.read_text(encoding="utf-8"))
            if saved != decision:
                raise ValueError("This observation already has a different decision")
            if any(row["kind"] == "objective" and row.get("decision") == observation for row in public):
                return saved
        if action == "launch":
            if phase.get("briefing_id") != observation or not briefing_authorized(run, phase):
                raise BlockingIOError("Wait for the current briefing checkpoint before launching")
        elif modern and phase["phase"] != "flight":
            raise ValueError("This objective requires an active cockpit")
        if public[-1]["time"] >= cue["time"] + duration:
            raise ValueError("This objective has already expired")
        previous = max((int(p.stem) for p in directory.glob("*.json") if p.stem.isdigit()), default=0)
        if previous > observation:
            raise ValueError("A later observation already has a decision")
        if action != "launch" and previous and previous < observation and (
                phase.get("attempt"), previous) not in reader.received:
            raise BlockingIOError("The previous objective is awaiting its receipt. Retry after the next cockpit update")
        wire = [cue["run"], observation, action, target, recipient, order, decision["expires"], stop, until_radio]
        if modern:
            wire.extend([2, decision["attempt"]])
            wire.extend(f"{key}={str(options[key]).lower() if isinstance(options[key], bool) else options[key]}"
                        for key in OPTION_FIELDS if key in options)
        started = time.monotonic()
        if created_slot:
            save_json(slot, decision)
        try:
            atomic_write(cache(run) / "objective.txt", "\n".join(map(str, wire)) + "\n")
        except BaseException:
            if created_slot:
                slot.unlink(missing_ok=True)
            raise
        if automatic is not None:
            rules = queued(run, cue)
            save_json(run / "queue.json", dict(attempt=cue["attempt"], after=observation + 1,
                                               rules=rules[rules.index(automatic)+1:]))
        elif trigger is None:
            (run / "queue.json").unlink(missing_ok=True)
        metrics = run / "metrics"
        metrics.mkdir(exist_ok=True)
        save_json(metrics / slot.name, dict(read=read_ms, match=match_ms, publish=(time.monotonic()-started)*1000))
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


def replay_rules(directory, *, campaign=False):
    decisions = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(directory.glob("*.json"))]
    if not decisions:
        raise ValueError("The replay contains no decisions")
    # Legacy hand-authored recordings have no observation IDs. Keep their explicit cues.
    cues = {}
    if campaign and any("id" in d for d in decisions):
        cues = {r["id"]: r for r in records(cache(directory.parent) / "cockpit.jsonl")[0]}
    rules = []
    for decision in decisions:
        when = dict(decision["when"])
        if campaign:
            cue = cues.get(decision.get("id"), {})
            for field in ("attempt", "mission"):
                value = decision.get(field, cue.get(field))
                if value is not None:
                    if value != cue.get(field, value) or value != when.get(field, value):
                        raise ValueError(f"Recorded {field} disagrees with the original cockpit cue")
                    when[field] = value
        rules.append({"when": when, "do": {k: decision[k] for k in DECISION_FIELDS if k in decision}})
    return rules


def assertion_window(check):
    window = check.get("within")
    if window is not None and (not finite_number(window) or window < 0):
        raise ValueError(f"Assertion {check['name']!r} needs a finite, non-negative number of seconds for 'within'")
    return window


def evaluate(checks, trace):
    """Search each assertion's inclusive window from its first after row.

    An earlier unless_seen match, missing trigger, open window or uninspected
    stage leaves an unproven result inconclusive. Return results in check order.
    """
    results = []
    for check in checks:
        window = assertion_window(check)
        start = next((i for i, r in enumerate(trace) if matches(r, check.get("after", {}))), None)
        if start is not None and check.get("unless_seen") and any(matches(r, check["unless_seen"]) for r in trace[:start]):
            start = None
        status, evidence, actual = "inconclusive", None, None
        if start is not None:
            pre = trace[start]
            end_time = pre["time"] + window if window is not None else float("inf")
            scope = [r for r in trace[start:] if pre["time"] <= r["time"] <= end_time]
            forbidden = "forbid" in check
            pattern = check["forbid"] if forbidden else check["expect"]
            evidence = next((row for row in scope if matches(row, pattern)), None)
            identity = {k: pattern[k] for k in ("kind", "name", "phase") if k in pattern}
            actual = next((row for row in reversed(scope) if matches(row, identity)), None)
            closed = any(r["kind"] in {"debrief", "handoff"} or r["time"] >= end_time for r in trace[start:])
            uninspected = pattern.get("kind") == "stage" and any(r["kind"] == "uninspected_stage" for r in scope)
            if evidence or (closed and not uninspected):
                success = (evidence is None) if forbidden else (evidence is not None)
                status = "passed" if success else check.get("on_miss", "mission assertion failed")
        results.append({"name": check["name"], "status": status, "source": check["source"],
                        "after": check.get("after", {}),
                        "precondition": trace[start] if start is not None else None,
                        "forbid" if "forbid" in check else "expect": check.get("forbid", check.get("expect")),
                        "observed": evidence or actual})
    return results
