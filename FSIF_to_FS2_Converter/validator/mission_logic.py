"""Conservative reachability checks over the mission's cached SEXP trees."""

from collections import defaultdict, deque
from typing import Dict, Iterator, Optional, Set, Tuple

from common.sexp import SexpCache, SexpNode, boolean_literal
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

# Only compare repeatable reads made in the same evaluation. Random numbers,
# action operators, argument providers and stateful sequences are excluded.
_READS = set(_SUCCESS_TESTS) | set(_FAILURE_TESTS) | {
    "is-event-incomplete", "is-goal-incomplete",
    "has-arrived", "has-arrived-delay", "has-departed", "has-departed-delay",
    "has-time-elapsed", "has-time-elapsed-msecs", "destroyed-or-departed-delay",
    "is-destroyed", "is-destroyed-delay", "is-disabled", "is-disabled-delay",
    "is-disarmed", "is-disarmed-delay", "is-subsystem-destroyed", "is-subsystem-destroyed-delay",
    "is-iff", "is-cargo", "is-cargo-known", "is-cargo-known-delay", "is-ship-class",
    "percent-ships-destroyed", "percent-ships-departed", "percent-ships-arrived",
    "and", "or", "not", "true", "false", "=", ">", "<", ">=", "<=",
    "distance", "mission-time", "hits-left", "shields-left",
}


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


def _blockers(node: SexpNode, waiting: Set[str], inverted: bool = False) -> Tuple[str, ...]:
    """Return a sufficient reason for failure, or () if success remains possible."""
    value = boolean_literal(node)
    if value is not None:
        return ("condition is always false",) if value == inverted else ()
    if not node.is_list:
        return ()
    op, args = node.text, node.children
    if op == "not" and len(args) == 1:
        return _blockers(args[0], waiting, not inverted)
    if op in _SUCCESS_TESTS and not inverted and args and not args[0].is_list:
        label = f"{_SUCCESS_TESTS[op]} '{args[0].text}'"
        return (label,) if label in waiting else ()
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
        blocked = _blockers(child, waiting, inverted)
        if require_all and blocked:
            return blocked
        if not require_all and not blocked:
            return ()  # An independent alternative can start a dependency cycle.
        reasons.extend(blocked)
    return tuple(dict.fromkeys(reasons))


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


def mission_logic_warnings(mission: Mission, cache: SexpCache) -> Iterator[str]:
    """Find events and goals with no start path, then check cues against those results."""
    conditions: Dict[str, SexpNode] = {}
    recurring: Dict[str, Tuple[str, ...]] = {}
    for index, event in enumerate(mission.events, 1):
        label = f"Event '{event.name}'" if event.name else f"Event #{index}"
        for root in cache.parse(event.formula).roots:
            if root.text not in {"when", "when-argument", "every-time", "every-time-argument"}:
                continue
            if root.text.startswith("every-time"):
                # FSO runs the actions but returns SEXP_NAN (false) to the event status.
                recurring[label] = (f"'{root.text}' runs actions without reporting success",)
            offset = 1 if root.text.endswith("-argument") else 0
            if len(root.children) >= offset + 2:
                if offset and root.children[0].text in {"number-of", "first-of"}:
                    continue  # A runtime count can permit zero matches.
                conditions[label] = root.children[offset]
    for goal in mission.goals:
        for root in cache.parse(goal.formula).roots:
            conditions[f"Goal '{goal.name}'"] = root

    # Start with no known successes. Remove a dependency as soon as any of
    # its paths could succeed. Unknown runtime predicates can always open a path.
    waiting = set(conditions) | set(recurring)
    pending = deque(conditions)
    dependents = defaultdict(set)
    reasons = {}
    while pending:
        label = pending.popleft()
        if label not in waiting:
            continue
        blocked = _blockers(conditions[label], waiting)
        if blocked:
            reasons[label] = blocked
            for dependency in blocked:
                if dependency in waiting:
                    dependents[dependency].add(label)
        else:
            reasons.pop(label, None)
            if label not in recurring:
                waiting.remove(label)
                pending.extend(dependents.pop(label, ()))

    for kind, entities in (("Ship", mission.ships), ("Wing", mission.wings)):
        for entity in entities:
            for cue in ("arrival_cue", "departure_cue"):
                formula = getattr(entity, cue)
                if formula is None:
                    continue
                for root in cache.parse(formula).roots:
                    if boolean_literal(root) is False:
                        continue  # Disabled departures and loader-generated member cues are normal.
                    blocked = _blockers(root, waiting)
                    if blocked:
                        reasons[f"{kind} '{entity.name}' {cue}"] = blocked

    reported: Set[str] = set()
    paths = {**recurring, **reasons}
    for label in reasons:
        message = _explain(label, paths, reported)
        if message:
            yield message
