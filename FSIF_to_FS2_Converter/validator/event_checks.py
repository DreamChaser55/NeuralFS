"""Cross-event advisories over immutable SEXP trees."""
from itertools import combinations

from common.sexp import integer_literal
from .event_index import literal, terms
from .outcomes import terminal_group


def dependencies(item):
    return [edge for edge in item.edges if edge.name and not edge.negative and not edge.alternative
            and edge.operator.startswith("is-event-true")]


def comparisons(guard):
    for node in guard.walk():
        if node.text in ("<", ">", "<=", ">=") and len(node.children) == 2:
            value, limit = node.children
            if value.text in ("distance", "distance-to-center", "current-speed", "hits-left") and value.is_list:
                yield node.text, repr(value), integer_literal(limit)


def competing(index):
    opposites = {">": "<=", "<=": ">", ">=": "<", "<": ">="}
    events = [e for e in index.events.values() if index.once(e) and e.calls("send-message")]
    tests = {e.name: list(comparisons(e.guard)) for e in events}
    prerequisites = {e.name: {(r.name, r.seconds) for r in dependencies(e)} for e in events}
    for a, b in combinations(events, 2):
        if not prerequisites[a.name] or prerequisites[a.name] != prerequisites[b.name]:
            continue
        overlap = next(((value, limit) for op, value, limit in tests[a.name] if limit is not None
                        and (opposites[op], value, limit) in tests[b.name]), None)
        if not overlap:
            continue
        missing = [f"{first.name} then {second.name}" for first, second in ((a, b), (b, a)) if not any(
            edge.negative and not edge.alternative and edge.name == first.name and edge.delay == 0
            and edge.operator.startswith("is-event-true") for edge in second.edges)]
        if not missing or b.name in terminal_group(index, {a.name}):
            continue
        yield (f"{a.path} and {b.path} can send competing reports as {overlap[0]} crosses {overlap[1]}. "
               f"Possible order: {', '.join(missing)}. Guard each report against the other firing.")


def exact_counts(event):
    for test in terms(event.guard):
        if test.text != "=" or len(test.children) != 2:
            continue
        for value, count in (test.children, reversed(test.children)):
            if value.text == "num-ships-in-wing" and len(value.children) == 1 and integer_literal(count) == 1:
                yield literal(value.children[0])


def survivors(mission, index):
    wings = {w.name: w for w in mission.wings}
    counts = {e.name: set(exact_counts(e)) for e in index.events.values()}
    for e in index.events.values():
        if not any(e.calls(op) for op in ("send-message", "add-ship-goal", "add-goal", "add-wing-goal")):
            continue
        previous = {name for edge in dependencies(e) if edge.name in index.events
                    and index.events[edge.name].calls("do-nothing") for name in counts[edge.name]}
        for name in sorted(filter(None, previous | counts[e.name])):
            wing = wings.get(name)
            if not wing or wing.wave_count != 1:
                continue
            members = {s.name for s in wing.ships}
            live = False
            for term in terms(e.guard):
                checks = term.children if term.text == "or" else [term]
                if checks and all(c.text == ">" and len(c.children) == 2 and integer_literal(c.children[1]) == 0
                                  and c.children[0].text == "hits-left" and len(c.children[0].children) == 1
                                  and literal(c.children[0].children[0]) in members for c in checks):
                    live = True
            if name not in counts[e.name] or not live:
                yield (f"{e.path} '{e.name}' may use a stale count of one survivor in wing '{name}'. "
                       "Recount and check positive hull at the action after casualties or departure.")


def holds(index):
    for finish in index.events.values():
        for edge in dependencies(finish):
            start = index.events.get(edge.name)
            if not start or not edge.delay or not start.calls("do-nothing"):
                continue
            shared = {repr(c) for c in terms(start.guard) if c.text in {"<", "<="} and c.children
                      and c.children[0].text in {"distance", "distance-to-center"}}
            shared.intersection_update(repr(c) for c in terms(finish.guard))
            if not shared:
                continue
            resets = [e for e in index.events.values() if any(
                any(literal(x) == start.name for x in call.children) for call in e.calls("reset-event"))]
            if any(any(n.text == "not" and any(repr(c) in shared for c in n.walk()) for n in r.guard.walk())
                   or any(op in {">", ">="} and any(f"{value} {limit}" in s for s in shared)
                          for op, value, limit in comparisons(r.guard)) for r in resets):
                continue
            yield (f"{finish.path} '{finish.name}' can reuse '{start.name}' after leaving {min(shared)}. "
                   f"Reset the start on exit to require {edge.seconds:g} continuous seconds.")
