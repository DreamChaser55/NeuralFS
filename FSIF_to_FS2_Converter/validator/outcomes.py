"""Bounded three-valued inspection of debrief display conditions."""
from collections import defaultdict
from itertools import product

from common.sexp import boolean_literal, integer_literal
from .event_index import literal, terms, edges


def evaluate(node, assignment):
    if node is None:
        return None
    op, args = node.text, node.children
    if op in {"and", "or"} and args:
        values = [evaluate(c, assignment) for c in args]
        decisive = op == "or"
        if decisive in values:
            return decisive
        return None if None in values else not decisive
    if op == "not" and len(args) == 1:
        value = evaluate(args[0], assignment)
        return None if value is None else not value
    if ((op == "is-event-true" and len(args) == 1) or
            (op in {"is-event-true-delay", "is-event-true-msecs-delay"} and len(args) == 2
             and integer_literal(args[1]) == 0)):
        return assignment.get(literal(args[0]))
    return boolean_literal(node)


def terminal_group(index, names):
    """Prove exclusion only from unconditional writes and the same closed latch."""
    writes = defaultdict(list)
    for event in index.events.values():
        for call in event.calls("set-cargo"):
            if len(call.children) != 2 or any(literal(x) is None for x in call.children):
                return ()
            value, target = map(literal, call.children)
            writes[target].append((event, call, value))
    for target, entries in writes.items():
        group = tuple(e.name for e, _, _ in entries)
        if len(set(group)) < 2 or not names.intersection(group):
            continue
        if any(n.text in {"transfer-cargo", "exchange-cargo", "jettison-cargo"}
               and any(literal(c) in (None, target) for c in n.children)
               for root in index.formulas for n in root.walk() if n.is_list):
            continue
        values = {v for _, _, v in entries}
        for event, call, value in entries:
            if not index.once(event) or call not in event.actions:
                break
            blocked = set()
            for condition in terms(event.guard):
                if condition.text != "not" or len(condition.children) != 1:
                    continue
                inner = condition.children[0]
                for test in (inner.children if inner.text == "or" else [inner]):
                    if (test.text == "is-cargo" and len(test.children) == 2
                            and literal(test.children[1]) == target):
                        blocked.add(literal(test.children[0]))
            if not values.issubset(blocked):
                break
        else:
            return tuple(dict.fromkeys(group))
    return ()


def coverage(index, budget=4096):
    refs = [list(edges(stage)) if stage else [] for stage in index.stages]
    names = {e.name for group in refs for e in group if e.name}
    unknown = names.difference(index.events) | (names & index.resets)
    if None in index.resets:
        unknown = names
    group = terminal_group(index, names)
    if not group and any(e.calls("set-cargo") for e in index.events.values() if e.name in names):
        unknown = names  # A mutable latch was found without proof of exclusion.
    flags = sorted(names.difference(group, unknown))
    result = dict(assignments=0, stages=len(index.stages), terminal=group, flags=flags,
                  partial=bool(unknown), findings=[], counts={})
    if not index.stages:
        return result
    supported = {"and", "or", "not", "true", "false", "is-event-true",
                 "is-event-true-delay", "is-event-true-msecs-delay"}
    if (any(stage is None or any(n.is_list and n.text not in supported for n in stage.walk())
            for stage in index.stages)
            or any(e.delay != 0 or e.name is None for stage in refs for e in stage)):
        result.update(partial=True, reason="Unsupported or unresolved display condition")
    if len(flags) > budget.bit_length() or (len(group)+1) * (1 << len(flags)) > budget:
        result.update(partial=True, reason=f"{budget} assignment budget exceeded")
        return result
    for outcome in (*group, None):
        for bits in product((False, True), repeat=len(flags)):
            env = dict(zip(flags, bits))
            env.update({k: k == outcome for k in group})
            values = [evaluate(stage, env) for stage in index.stages]
            active = [i for i, value in enumerate(values, 1) if value is True]
            result["partial"] |= None in values
            result["assignments"] += 1
            result["counts"].setdefault(outcome or "(none)", []).append(len(active))
            problem = None
            if not active and None not in values:
                problem = "gap"
            elif group and len(active) > 1:
                # A stage admitting several mutually exclusive results can overlap
                # another result's report. Shared success-only appendices are valid.
                positive = [{e.name for e in refs[i-1] if e.name in group and not e.negative} for i in active]
                # Merely sharing a result is insufficient evidence of competition.
                if outcome and {outcome} in positive and any(
                        len(s) > 1 and outcome in s for s in positive):
                    problem = "overlap"
            if problem and not any(f["problem"] == problem for f in result["findings"]):
                result["findings"].append(dict(problem=problem, witness=env, stages=active))
    return result
