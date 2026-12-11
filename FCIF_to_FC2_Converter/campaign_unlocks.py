"""Conservative loadout-grant analysis for normal FCIF mission advancement."""

from collections import defaultdict
from dataclasses import dataclass

from common.sexp import argument_values


GRANT_OPERATORS = {"allow-ship", "allow-weapon"}
SUCCESS_TESTS = {
    "is-event-true": "events",
    "is-event-true-delay": "events",
    "is-event-true-msecs-delay": "events",
    "is-goal-true-delay": "goals",
}
ACTION_GUARDS = {"when": 0, "every-time": 0, "when-argument": 1,
                 "every-time-argument": 1, "functional-when": 2}


@dataclass(frozen=True)
class Unlock:
    event: str
    operator: str
    item: str
    reachable: bool


def _truth(node, impossible):
    """Return a proven boolean value, or None for a runtime-dependent expression."""
    if not node.is_list:
        return None
    op, args = node.text.casefold(), node.children
    if op in ("true", "false") and not args:
        return op == "true"
    if op == "not" and len(args) == 1:
        value = _truth(args[0], impossible)
        return None if value is None else not value
    if op in ("and", "and-in-sequence", "or") and args:
        values = [_truth(arg, impossible) for arg in args]
        decisive = op == "or"
        if decisive in values:
            return decisive
        if None not in values:
            return not decisive
    if op in SUCCESS_TESTS and args and not args[0].is_list:
        if (SUCCESS_TESTS[op], args[0].text.casefold()) in impossible:
            return False
    return None


def _impossible_successes(guards, excluded):
    impossible = set(excluded)
    while True:
        newly_impossible = {key for key, guard in guards.items()
                            if key not in impossible and _truth(guard, impossible) is False}
        if not newly_impossible:
            return impossible
        impossible.update(newly_impossible)


def _sequence_grants(actions, impossible):
    grants = {}
    for action in actions:
        for item, guaranteed in _action_grants(action, impossible).items():
            grants[item] = grants.get(item, False) or guaranteed
    return grants


def _alternative_grants(branches):
    possible = set().union(*branches)
    return {item: all(branch.get(item, False) for branch in branches) for item in possible}


def _cond_grants(clauses, impossible):
    branches = []
    predicates = {}
    for clause in clauses:
        if clause.text != "<container>" or not clause.children:
            return dict.fromkeys(_sequence_grants(clauses, impossible), False)
        predicate, *actions = clause.children
        predicates.update(dict.fromkeys(_action_grants(predicate, impossible), False))
        value = _truth(predicate, impossible)
        if value is not False:
            branches.append(_sequence_grants(actions, impossible))
        if value is True:
            break
    else:
        branches.append({})
    return {**predicates, **_alternative_grants(branches)}


def _action_grants(node, impossible):
    """Map possible grants to whether they execute whenever this expression runs."""
    if not node.is_list:
        return {}
    op, args = node.text.casefold(), node.children
    if op == "on-mission-skip":
        return {}
    if op in GRANT_OPERATORS:
        return {(op, value): True for value in argument_values(args[0]) if value is not None}
    if op == "cond":
        return _cond_grants(args, impossible)
    if op == "if-then-else" and len(args) >= 3:
        predicate, on_true, *on_false = args
        value = _truth(predicate, impossible)
        branches = []
        if value is not False:
            branches.append(_action_grants(on_true, impossible))
        if value is not True:
            branches.append(_sequence_grants(on_false, impossible))
        return {**dict.fromkeys(_action_grants(predicate, impossible), False), **_alternative_grants(branches)}
    if op in ACTION_GUARDS and len(args) > ACTION_GUARDS[op]:
        guard_index = ACTION_GUARDS[op]
        value = _truth(args[guard_index], impossible)
        predicates = dict.fromkeys(_sequence_grants(args[:guard_index + 1], impossible), False)
        if value is False:
            return predicates
        grants = _sequence_grants(args[guard_index + 1:], impossible)
        if value is None or op.endswith("-argument"):
            grants = dict.fromkeys(grants, False)
        return {**predicates, **grants}
    return dict.fromkeys(_sequence_grants(args, impossible), False)


def analyze_unlocks(events, goals, advance, cache):
    parsed_events = []
    named_events = {}
    for index, event in enumerate(events):
        if event.formula is None:
            continue
        parsed = cache.parse(event.formula)
        if parsed.error:
            raise ValueError(f"mission_flow.events[{index}].formula: {parsed.error}")
        root, = parsed.roots
        grants = set()
        for node in root.walk():
            operator = node.text.casefold()
            if node.is_list and operator in GRANT_OPERATORS:
                if len(node.children) != 1 or node.children[0].is_list:
                    raise ValueError(f"mission_flow.events[{index}].formula: {operator} needs one item name")
                grants.update((operator, value) for value in argument_values(node.children[0]) if value is not None)
        key = ("events", event.name.casefold()) if event.name else None
        if key is not None:
            named_events.setdefault(key, root)
        parsed_events.append((key, event.name or f"(unnamed, index {index})", root, grants))

    if not any(grants for _, _, _, grants in parsed_events):
        return set(), []

    # A regular when reports success when its guard runs its actions. An
    # arbitrary event expression can have different success and action rules.
    guards = {key: root.children[0] for key, root in named_events.items()
              if root.text.casefold() == "when" and root.children}
    goal_roots = []
    for goal in goals:
        if goal.name and goal.formula is not None:
            parsed = cache.parse(goal.formula)
            if parsed.error:
                continue  # The FSIF converter diagnoses invalid goal formulas.
            root, = parsed.roots
            goal_roots.append(root)
            guards.setdefault(("goals", goal.name.casefold()), root)

    field, name, collection = advance
    gate = (collection, name.casefold()) if name else None
    excluded = set()
    if field in ("failure_event", "failure_goal") and gate in guards:
        reset = "reset-event" if collection == "events" else "reset-goal"
        formulas = [root for _, _, root, _ in parsed_events] + goal_roots
        if not any(node.is_list and node.text.casefold() == reset
                   for root in formulas for node in root.walk()):
            excluded.add(gate)
    impossible = _impossible_successes(guards, excluded)

    guaranteed, unlocks = set(), []
    grants_on_success = defaultdict(set)
    for key, label, root, authored in parsed_events:
        if not authored:
            continue
        regular_named_event = key in guards and named_events[key] is root
        if regular_named_event and key in impossible:
            effects = dict.fromkeys(_action_grants(root.children[0], impossible), False)
        else:
            effects = _action_grants(root, impossible)
            if regular_named_event:
                for item, certain in _sequence_grants(root.children[1:], impossible).items():
                    if certain:
                        grants_on_success[item].add(key)
        guaranteed.update(item for item, certain in effects.items() if certain)
        unlocks.extend(Unlock(label, operator, item, (operator, item) in effects)
                       for operator, item in sorted(authored))

    if field in ("success_event", "success_goal") and gate not in impossible:
        # If advancing would be impossible without these events, at least one
        # of them must have awarded the item. This also covers OR alternatives.
        for item, required_events in grants_on_success.items():
            if item not in guaranteed and gate in _impossible_successes(guards, impossible | required_events):
                guaranteed.add(item)
    return guaranteed, unlocks
