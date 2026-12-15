"""Source-aware views over the same cached expressions used by type checking."""
from dataclasses import dataclass
from typing import Optional

from common.sexp import SexpNode, integer_literal
from FSIF_to_FS2_Converter.Advanced_SEXP_Validator.advanced_sexp_validator import iter_mission_sexps


def literal(node):
    if not node.is_list and not node.text.startswith(("@", "&", "<argument>")):
        return node.text
    return None


def terms(node):
    if node.text == "and":
        for child in node.children:
            yield from terms(child)
    else:
        yield node


@dataclass(frozen=True)
class Edge:
    name: Optional[str]
    operator: str
    negative: bool
    alternative: bool
    delay: Optional[int]
    unit: str

    @property
    def seconds(self):
        return None if self.delay is None else self.delay / (1000 if self.unit == "ms" else 1)


def edges(node, negative=False, alternative=False):
    if not node.is_list:
        return
    op, args = node.text, node.children
    if op.startswith(("is-event-", "is-goal-")) and args:
        delay = integer_literal(args[1]) if len(args) > 1 else 0
        yield Edge(literal(args[0]), op, negative, alternative, delay, "ms" if "msecs" in op else "s")
    for child in args:
        yield from edges(child, negative ^ (op == "not"), alternative or op in {"or", "cond", "if-then-else"})


@dataclass
class Entry:
    name: str
    path: str
    root: SexpNode
    guard: SexpNode
    actions: list
    edges: list
    primary: bool = False

    def calls(self, operator):
        return [n for action in self.actions for n in action.walk() if n.is_list and n.text == operator]

    def requires(self, name):
        return any(e.name == name and not e.negative and not e.alternative and
                   e.operator.startswith("is-event-true") for e in self.edges)


class EventIndex:
    def __init__(self, mission, cache):
        self.events, self.goals, self.stages = {}, {}, []
        self.resets = set()
        self.formulas = []
        from .mission_logic import _arrival_sources
        self.arrivals = _arrival_sources(mission, cache)
        for i, field in enumerate(iter_mission_sexps(mission)):
            parsed = field.parse(cache)
            self.formulas.extend(parsed.roots)
            if field.post_mission:
                self.stages.append(parsed.roots[0] if parsed.roots else None)
            if len(parsed.roots) != 1:
                continue
            root, = parsed.roots
            if i < len(mission.events):
                name = mission.events[i].name or f"#{i+1}"
                offset = 1 if root.text.endswith("-argument") else 0
                guard = root.children[offset] if len(root.children) > offset else root
                item = Entry(name, f"mission_flow.events[{i}].formula", root, guard,
                             root.children[offset+1:], list(edges(guard)))
                self.events[name] = item
                self.resets.update(literal(c) for node in item.calls("reset-event") for c in node.children)
            elif i < len(mission.events)+len(mission.goals):
                j = i-len(mission.events)
                goal = mission.goals[j]
                self.goals[goal.name] = Entry(goal.name, f"mission_flow.goals[{j}].formula", root,
                                              root, [], list(edges(root)), goal.type == "Primary")

    def once(self, item):
        return item.root.text == "when" and item.name not in self.resets and None not in self.resets
