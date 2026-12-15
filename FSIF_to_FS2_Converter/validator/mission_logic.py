"""Conservative reachability checks over the mission's cached SEXP trees."""

from collections import defaultdict, deque
from typing import NamedTuple, Dict, Iterator, Optional, Set, Tuple

from common.sexp import SexpCache, SexpNode, boolean_literal, integer_literal
from FSIF_to_FS2_Converter.data_models import Mission


_SUCCESS_TESTS = {
    "is-event-true": "Event",
    "is-event-true-delay": "Event",
    "is-event-true-msecs-delay": "Event",
    "is-goal-true-delay": "Goal",
}
_FAILURE_TESTS = {
    "is-event-false": "Event",
    "is-event-false-delay": "Event",
    "is-event-false-msecs-delay": "Event",
    "is-goal-false-delay": "Goal",
}
_PERCENT_TESTS = {
    "percent-ships-destroyed", "percent-ships-departed", "percent-ships-arrived",
    "percent-ships-disabled", "percent-ships-disarmed", "percent-ships-scanned",
}

# Only compare repeatable reads made in the same evaluation. Random numbers,
# action operators, argument providers and stateful sequences are excluded.
_READS = set(_SUCCESS_TESTS) | set(_FAILURE_TESTS) | _PERCENT_TESTS | {
    "is-event-incomplete", "is-goal-incomplete",
    "has-arrived", "has-arrived-delay", "has-departed", "has-departed-delay",
    "has-time-elapsed", "has-time-elapsed-msecs", "destroyed-or-departed-delay",
    "is-destroyed", "is-destroyed-delay", "is-disabled", "is-disabled-delay",
    "is-disarmed", "is-disarmed-delay", "is-subsystem-destroyed", "is-subsystem-destroyed-delay",
    "is-iff", "is-cargo", "is-cargo-known", "is-cargo-known-delay", "is-ship-class",
    "and", "or", "not", "true", "false", "=", ">", "<", ">=", "<=",
    "distance", "mission-time", "hits-left", "shields-left",
}


def player_arrival_at_launch(node: SexpNode, wing: str, player: str) -> Optional[bool]:
    """Evaluate the player wing cue at load time. Unknown predicates may succeed."""
    op, args = node.text, node.children
    if not node.is_list or not args:
        return boolean_literal(node)
    if op == "not" and len(args) == 1:
        value = player_arrival_at_launch(args[0], wing, player)
        return None if value is None else not value
    if op in {"and", "or"} and len(args) >= 2:
        values = [player_arrival_at_launch(arg, wing, player) for arg in args]
        if op == "and" and False in values:
            return False
        if op == "or" and True in values:
            return True
        return None if None in values else op == "and"
    if op in {"has-time-elapsed", "has-time-elapsed-msecs"} and len(args) == 1:
        delay = integer_literal(args[0])
        return None if delay is None else delay <= 0
    # FSO creates the player before processing events or logging goal outcomes.
    # Event failure tests are different: they can read an initial zero result.
    if op in _SUCCESS_TESTS or op == "is-goal-false-delay":
        return False
    if op in {"has-arrived", "has-arrived-delay"}:
        targets = args[1:] if op == "has-arrived-delay" else args
        if any(not arg.is_list and arg.text in {wing, player} for arg in targets):
            return False
    return None


def _terms(node: SexpNode) -> Iterator[SexpNode]:
    """Flatten only nested uses of the same simultaneous connective."""
    for child in node.children:
        if child.is_list and child.text == node.text:
            yield from _terms(child)
        else:
            yield child


def _contradiction(node: SexpNode) -> Optional[str]:
    seen: Dict[str, bool] = {}
    outcomes: Dict[str, bool] = {}
    for term in _terms(node):
        negative = term.text == "not" and len(term.children) == 1
        test = term.children[0] if negative else term
        if not test.is_list or any(
            (part.is_list and part.text not in _READS) or
            (not part.is_list and part.text.startswith(("<argument>", "@", "&")))
            for part in test.walk()
        ):
            # An opaque operator may run actions between the two reads.
            seen.clear()
            outcomes.clear()
            continue
        # repr uses parsed tokens, so comments and indentation don't matter.
        key = repr(test)
        if key in seen and seen[key] != negative:
            return f"contradictory conditions require both {key} and its negation"
        seen[key] = negative
        # A pending event or goal can satisfy neither test, but never both.
        kind = _SUCCESS_TESTS.get(test.text) or _FAILURE_TESTS.get(test.text)
        if kind and not negative and node.text == "and" and test.children and not test.children[0].is_list:
            label = f"{kind} '{test.children[0].text}'"
            success = test.text in _SUCCESS_TESTS
            if label in outcomes and outcomes[label] != success:
                return f"contradictory conditions require {label} to both succeed and fail"
            outcomes[label] = success
    return None


class Arrival(NamedTuple):
    owner: str
    initial: bool


def _arrival_sources(mission: Mission, cache: SexpCache) -> Dict[str, Arrival]:
    """Members inherit the wing cue, even when their generated cue is false."""
    excluded = {entry.name for entry in mission.reinforcements}
    for ship in mission.ships:
        if ship.docked_with:
            excluded.update((ship.name, ship.docked_with))
        if ship.destroyed_before_mission_seconds or "reinforcement" in ship.flags:
            excluded.add(ship.name)
    for event in mission.events:
        for root in cache.parse(event.formula).roots:
            for node in root.walk():
                if node.is_list and node.text in {"ship-create", "ship-create-object", "ship-respawn", "wing-create"}:
                    if not node.children or node.children[0].is_list or node.children[0].text.startswith(("@", "&", "<")):
                        return {}
                    excluded.add(node.children[0].text)
    members = {member.name for wing in mission.wings for member in wing.ships}
    sources = {}
    for kind, entities in (("Ship", mission.ships), ("Wing", mission.wings)):
        for entity in entities:
            if kind == "Ship" and entity.name in members:
                continue
            names = {entity.name}
            if kind == "Wing":
                if entity.wave_count != 1:
                    continue
                names.update(member.name for member in entity.ships)
            if "reinforcement" in entity.flags or not names.isdisjoint(excluded):
                continue
            roots = cache.parse(entity.arrival_cue).roots
            initial = entity.arrival_delay == 0 and len(roots) == 1 and boolean_literal(roots[0]) is True
            source = Arrival(f"{kind} '{entity.name}' arrival_cue", initial)
            sources.update(dict.fromkeys(names, source))
    return sources


def _blockers(node: SexpNode, waiting: Set[str], arrivals: Dict[str, Arrival],
              inverted: bool = False) -> Tuple[str, ...]:
    """Return a sufficient reason for failure, or () if success remains possible."""
    value = boolean_literal(node)
    if value is not None:
        return ("condition is always false",) if value == inverted else ()
    if not node.is_list:
        return ()
    op, args = node.text, node.children
    if op == "not" and len(args) == 1:
        return _blockers(args[0], waiting, arrivals, not inverted)
    if op in _SUCCESS_TESTS and not inverted and args and not args[0].is_list:
        label = f"{_SUCCESS_TESTS[op]} '{args[0].text}'"
        return (label,) if label in waiting else ()
    if op in _PERCENT_TESTS and len(args) >= 2 and not inverted:
        threshold = integer_literal(args[0])
        if threshold is not None and threshold > 100:
            return (f"'{op}' requires {threshold}% of the listed ships, above 100%",)
    if op in {"has-arrived", "has-arrived-delay"} and not inverted:
        # All listed objects must have arrived. A delay is never an alternative trigger.
        targets = args[1:] if op == "has-arrived-delay" else args
        for arg in targets:
            arrival = None if arg.is_list else arrivals.get(arg.text)
            if arrival and arrival.initial:
                return (f"'{op}' waits for a logged arrival of '{arg.text}', but {arrival.owner} "
                        "starts it in the mission. Use is-in-mission for presence or has-time-elapsed for a timer",)
            if arrival and arrival.owner in waiting:
                return (arrival.owner,)
    if op not in {"and", "or", "and-in-sequence"} or len(args) < 2:
        return ()
    if op == "and-in-sequence" and inverted:
        return ()

    # Apply De Morgan's laws only to simultaneous AND/OR. A sequence can
    # require a predicate now and its negation later without contradicting itself.
    require_all = op == "or" if inverted else op != "or"
    if require_all and op != "and-in-sequence":
        conflict = _contradiction(node)
        if conflict:
            return (conflict,)
    reasons = []
    for child in args:
        blocked = _blockers(child, waiting, arrivals, inverted)
        if require_all and blocked:
            return blocked
        if not require_all and not blocked:
            return ()  # An independent alternative can start a dependency cycle.
        reasons.extend(blocked)
    return tuple(dict.fromkeys(reasons))


def _provider_failure(provider: SexpNode) -> Optional[str]:
    """Some argument providers cannot match, even if the condition is true."""
    args = provider.children
    if provider.text == "number-of" and len(args) >= 2:
        threshold = integer_literal(args[0])
        # A container can expand to multiple values at runtime.
        if (threshold is not None and threshold > len(args) - 1
                and all(not arg.is_list and not arg.text.startswith(("&", "@", "<argument>"))
                        for arg in args[1:])):
            return f"'number-of' requires {threshold} matches from only {len(args) - 1} candidates"
    if provider.text == "for-counter" and len(args) in (2, 3):
        start, stop = integer_literal(args[0]), integer_literal(args[1])
        step = integer_literal(args[2]) if len(args) == 3 else 1
        if step == 0:
            return "'for-counter' has a zero increment"
        if start is not None and stop is not None:
            if start == stop:
                return f"'for-counter' has identical start and stop values ({start})"
            if step is not None and (stop - start) * step < 0:
                return f"'for-counter' step {step} moves away from {stop} when starting at {start}"
    return None


def _explain(start: str, reasons: Dict[str, Tuple[str, ...]], reported: Set[str]) -> Optional[str]:
    """Follow a blocking path without recursively traversing the dependency graph."""
    path: Dict[str, None] = {}
    alternatives = []
    current = start
    while current in reasons and current not in path:
        path[current] = None
        current, *others = reasons[current]
        alternatives.extend(others)
    chain = " -> ".join([*path, current])
    if alternatives:
        chain += ". Other blocked alternatives include " + ", ".join(dict.fromkeys(alternatives))
    if current == start:
        if start in reported:
            return None
        reported.update(path)
        return f"Circular dependency leaves this chain unreachable. {chain}. Add an independent trigger."
    return f"{start} appears unreachable. {chain}. Check the required conditions."


def cross_event_advisories(mission, index):
    from .event_checks import competing, survivors, holds, radio, navigation
    yield from competing(index)
    yield from survivors(mission, index)
    yield from holds(index)
    yield from radio(index)
    yield from navigation(mission, index)


def mission_logic_warnings(mission: Mission, cache: SexpCache, index=None, *, include_advisories=True) -> Iterator[str]:
    """Find events, goals and cues with no apparent start path."""
    from .event_index import EventIndex
    index_data = index or EventIndex(mission, cache)
    if include_advisories:
        for advisory in cross_event_advisories(mission, index_data):
            yield advisory.message
    conditions: Dict[str, SexpNode] = {}
    # These states cannot report success. Only warn when something depends on them.
    unavailable: Dict[str, Tuple[str, ...]] = {}
    reasons: Dict[str, Tuple[str, ...]] = {}
    for index, event in enumerate(mission.events, 1):
        label = f"Event '{event.name}'" if event.name else f"Event #{index}"
        for root in cache.parse(event.formula).roots:
            if root.text not in {"when", "when-argument", "every-time", "every-time-argument"}:
                continue
            if root.text.startswith("every-time"):
                # FSO runs the actions but returns SEXP_NAN (false) to the event status.
                unavailable[label] = (f"'{root.text}' runs actions without reporting success",)
            offset = 1 if root.text.endswith("-argument") else 0
            if len(root.children) >= offset + 2:
                if offset:
                    provider = root.children[0]
                    failure = _provider_failure(provider)
                    if failure:
                        reasons[label] = (failure,)
                        continue
                    if provider.text == "number-of" and (
                        not provider.children or not integer_literal(provider.children[0])
                    ):
                        continue  # A zero or dynamic threshold may permit zero matches.
                conditions[label] = root.children[offset]
    for goal in mission.goals:
        for root in cache.parse(goal.formula).roots:
            conditions[f"Goal '{goal.name}'"] = root
    arrivals = index_data.arrivals
    for kind, entities in (("Ship", mission.ships), ("Wing", mission.wings)):
        for entity in entities:
            for cue in ("arrival_cue", "departure_cue"):
                formula = getattr(entity, cue)
                if formula is None:
                    continue
                label = f"{kind} '{entity.name}' {cue}"
                for root in cache.parse(formula).roots:
                    if boolean_literal(root) is False:
                        if entity.name in arrivals and arrivals[entity.name].owner == label:
                            unavailable[label] = ("arrival is disabled by (false)",)
                    else:
                        conditions[label] = root

    # Start with no known successes. Remove a dependency as soon as any of
    # its paths could succeed. Unknown runtime predicates can always open a path.
    waiting = set(conditions) | set(unavailable) | set(reasons)
    pending = deque(conditions)
    dependents = defaultdict(set)
    while pending:
        label = pending.popleft()
        if label not in waiting:
            continue
        blocked = _blockers(conditions[label], waiting, arrivals)
        if blocked:
            reasons[label] = blocked
            for dependency in blocked:
                if dependency in waiting:
                    dependents[dependency].add(label)
        else:
            reasons.pop(label, None)
            if label not in unavailable:
                waiting.remove(label)
                pending.extend(dependents.pop(label, ()))

    reported: Set[str] = set()
    paths = {**unavailable, **reasons}
    for label in reasons:
        message = _explain(label, paths, reported)
        if message and "waits for a logged arrival" in message and not label.startswith("Goal "):
            if all(reason in paths for reason in reasons[label]):
                continue  # Report the first blocked trigger and each affected goal.
        if message:
            yield message
