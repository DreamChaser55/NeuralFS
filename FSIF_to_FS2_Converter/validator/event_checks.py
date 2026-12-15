"""Cross-event advisories over immutable SEXP trees."""
from itertools import combinations

from common.sexp import integer_literal
from .diagnostics import Diagnostic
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
        message = (f"{a.path} and {b.path} can send competing reports as {overlap[0]} crosses {overlap[1]}. "
                   f"Possible order: {', '.join(missing)}. Guard each report against the other firing.")
        yield Diagnostic("COMPETING_REPORTS", "warning", b.path,
                         (a.name, b.name), message,
                         dict(other=a.path, value=overlap[0], threshold=overlap[1], orders=missing),
                         "Guard each report against the other firing.")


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
                message = (f"{e.path} '{e.name}' may use a stale count of one survivor in wing '{name}'. "
                           "Recount and check positive hull at the action after casualties or departure.")
                yield Diagnostic("STALE_SURVIVOR_COUNT", "warning", e.path,
                                 (e.name, name), message,
                                 dict(wing=name, prerequisites=sorted(x.name for x in dependencies(e))),
                                 "Recount at the action and check positive hull.")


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
            message = (f"{finish.path} '{finish.name}' can reuse '{start.name}' after leaving {min(shared)}. "
                       f"Reset the start on exit to require {edge.seconds:g} continuous seconds.")
            yield Diagnostic("INTERRUPTED_HOLD", "warning", finish.path,
                             (start.name, finish.name), message,
                             dict(start=start.path, condition=min(shared), seconds=edge.seconds),
                             "Reset the start event on exit.")


def radio(index):
    for second in index.events.values():
        if not index.once(second) or not second.calls("send-message"):
            continue
        for edge in dependencies(second):
            first = index.events.get(edge.name)
            if (not first or not index.once(first) or edge.seconds != 0 or not first.calls("send-message")
                    or any(e.name == first.name and e.seconds for e in dependencies(second))):
                continue
            # New independent conditions often describe a later rendezvous.
            # A repeated non-time boundary can already be satisfied in the same frame.
            previous = {repr(c) for c in terms(first.guard)}
            other = [c for c in terms(second.guard) if c.text != "true" and not (
                c.text.startswith("is-event-true") and c.children and literal(c.children[0]) == first.name)]
            shared_boundary = any(c.text in {"<", ">", "<=", ">="} and c.children and c.children[0].text in
                                  {"get-object-x", "get-object-y", "get-object-z"}
                                  and repr(c) in previous for c in other)
            if any(repr(c) not in previous for c in other) and not shared_boundary:
                continue
            one, two = first.calls("send-message")[0], second.calls("send-message")[0]
            if len(one.children) >= 3 and len(two.children) >= 3:
                message = (f"{second.path} '{second.name}' can send '{two.children[2].text}' immediately after "
                           f"'{one.children[2].text}' in '{first.name}' (0 {edge.unit}). "
                           "Allow a gap for delivery and check the radio queue in flight.")
                yield Diagnostic("IMMEDIATE_RADIO_FOLLOWUP", "warning", second.path,
                                 (first.name, second.name), message,
                                 dict(first=first.path, delay=edge.delay, unit=edge.unit),
                                 "Allow a gap for delivery and check the radio queue in flight.")


def circles(event, player, inside):
    for node in terms(event.guard):
        if node.text not in (("<", "<=") if inside else (">", ">=")) or len(node.children) != 2:
            continue
        value, limit = node.children
        if value.text == "distance-to-center" and len(value.children) == 2 and integer_literal(limit):
            a, b = map(literal, value.children)
            if player in (a, b):
                yield (b if a == player else a), integer_literal(limit)


def navigation(mission, index):
    from math import dist
    from common.fs_data import SHIP_CLASS_METADATA

    ships = {s.name: s for s in mission.ships}
    player = ships.get(mission.player_setup.start_ship)
    if not player:
        return
    speed = SHIP_CLASS_METADATA.get(player.ship_class, {}).get("forward_speed")
    moves = {literal(n.children[0]) for e in index.events.values() for n in e.calls("set-object-position") if n.children}
    fixed = {name: s.position for name, s in ships.items() if "immobile" in s.flags and name not in moves}
    for reminder in index.events.values():
        if not speed or not reminder.calls("send-message") or not reminder.calls("add-nav-ship"):
            continue
        for edge in dependencies(reminder):
            start = index.events.get(edge.name)
            if not start or not edge.seconds:
                continue
            for source, r1 in circles(start, player.name, True):
                for dest, r2 in circles(reminder, player.name, False):
                    if source not in fixed or dest not in fixed:
                        continue
                    distance = dist(fixed[source], fixed[dest])-r1-r2
                    if distance > edge.seconds*speed:
                        message = (f"{reminder.path} '{reminder.name}' starts at '{start.name}' with {edge.seconds:g} s. "
                                   f"From '{source}' to '{dest}' even {distance:g} m takes {distance/speed:.1f} s "
                                   f"at {speed:g} m/s cruise. Check boosts and alternative loadouts or start later.")
                        yield Diagnostic("SHORT_TRANSIT_WINDOW", "warning", reminder.path,
                                         (reminder.name, source, dest), message,
                                         dict(distance_m=distance, speed_mps=speed, seconds=edge.seconds),
                                         "Check boosts and alternative loadouts or start later.")
    nebula = mission.environment.nebula
    if not nebula or not nebula.enabled:
        return
    for name, position in fixed.items():
        ship = ships[name]
        arrival = index.arrivals.get(name)
        if (not arrival or not arrival.initial or "navbuoy" not in ship.ship_class.lower()
                or "no-targeting-limits" in ship.flags or "hidden-from-sensors" in ship.flags):
            continue
        distance = dist(player.position, position)
        if distance <= nebula.sensor_range:
            continue
        reveals = [e.name for e in index.events.values() for op in ("ship-visible", "add-remove-hotkey", "add-nav-ship")
                   for n in e.calls(op) if any(literal(x) == name for x in n.children)]
        removed = any(literal(x) == name for e in index.events.values()
                      for call in e.calls("ship-vanish") for x in call.children)
        charted = any(icon.label == name for stage in mission.briefing.stages for icon in stage.icons)
        if reveals or (charted and not removed):
            message = (f"entities.ships '{name}' arrival_cue risks early visibility through shared sensors at {distance:.0f} m "
                       f"with a {nebula.sensor_range:g} m nebula range. Check early reveal and guard arrival by range.")
            yield Diagnostic("EARLY_SENSOR_REVEAL", "warning", "entities.ships",
                             (name,), message,
                             dict(distance_m=distance, sensor_range_m=nebula.sensor_range),
                             "Check early reveal and guard arrival by range.")


def termination_guards(actions, guards):
    """Only descend into actions whose execution semantics are known."""
    from common.sexp import boolean_literal
    if any(boolean_literal(c) is False for guard in guards for c in terms(guard)):
        return
    for action in actions:
        if action.text == "end-mission":
            yield guards
        elif action.text == "when" and len(action.children) >= 2:
            yield from termination_guards(action.children[1:], [*guards, action.children[0]])
        elif action.text in {"perform-actions", "do-actions"}:
            yield from termination_guards(action.children, guards)


def pending_at_end(event_name, root, goal_name, goal, events=None):
    """Prove the ending event is still needed through positive one-shot prerequisites."""
    if root.text != "when" or not root.children:
        return
    events = events or {event_name: root}
    direct = {"is-event-true-delay", "is-event-true-msecs-delay", "is-event-true"}
    resets = set()
    for expression in events.values():
        for call in expression.walk():
            if call.text == "reset-event":
                resets.update(literal(c) for c in call.children)
            elif call.text == "reset-goal" and any(literal(c) in (None, goal_name) for c in call.children):
                return
    if None in resets or event_name in resets:
        return

    def referenced(test):
        if test.text in direct and test.children and (
                len(test.children) == 1 or integer_literal(test.children[1]) == 0):
            return literal(test.children[0])
        return None

    for site, guards in enumerate(termination_guards(root.children[1:], [root.children[0]]), 1):
        conditions = [c for guard in guards for c in terms(guard)]
        settled, visited = False, set()
        # A required earlier one-shot event can itself have verified goal credit.
        for test in conditions:
            if test.text in {"is-goal-true", "is-goal-true-delay", "is-goal-true-msecs-delay"} and (
                    test.children and literal(test.children[0]) == goal_name):
                settled = True
                break
            name = referenced(test)
            if name in events and name not in resets and name not in visited:
                visited.add(name)
                earlier = events[name]
                if earlier.text == "when" and earlier.children:
                    conditions.extend(terms(earlier.children[0]))
        if settled or event_name in visited:
            continue
        known = {repr(c) for c in conditions}
        required = False
        tests = list(terms(goal))
        seen = set()
        for test in tests:
            if test.text == "true" or repr(test) in known:
                continue
            name = referenced(test)
            if name == event_name:
                required = True
                continue
            if name not in events or name in resets or name in seen:
                break
            step = events[name]
            if step.text != "when" or not step.children:
                break
            seen.add(name)
            tests.extend(terms(step.children[0]))
        else:
            if required:
                yield site


def pending_goals(index):
    roots = {item.name: item.root for item in index.events.values()}
    for event in index.events.values():
        if not index.once(event) or not event.calls("end-mission"):
            continue
        for goal in index.goals.values():
            if goal.primary:
                for site in pending_at_end(event.name, event.root, goal.name, goal.root, roots):
                    yield event, goal, site
