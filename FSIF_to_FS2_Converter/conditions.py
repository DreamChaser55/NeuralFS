"""FSIF 1.1 authoring constructs. Preserve all source outside reference spans."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass

import yaml

from common.sexp import SexpCache
from .Advanced_SEXP_Validator.advanced_sexp_validator import OPERATORS, OPF_BOOL, SexpReturnType, get_argument_type
from .validate_sexp_scalar_styles import SEXP_LISTS, _mapping_child, load_yaml_with_styles, validate_sexp_styles

MAX_DEPTH = 32
MAX_FIELD = 10_000
MAX_MISSION = 100_000
MAX_BYTES = 16_000_000


@dataclass
class Expansion:
    source: str
    replacements: list
    size: int
    length: int
    depth: int

    def render(self, expanded):
        parts, cursor = [], 0
        for start, end, name in self.replacements:
            parts.extend((self.source[cursor:start], expanded[name]))
            cursor = end
        parts.append(self.source[cursor:])
        return "".join(parts)


def normalize(data, root, *, sources=None):
    if data.get("fsif_version") != "1.1":
        if "conditions" in data or "validation" in data:
            raise ValueError("conditions and validation require FSIF 1.1")
        return data
    from .data_models import FSIFDocument11
    FSIFDocument11.model_validate(data)
    for section in ("conditions", "validation"):
        occurrences = [k.start_mark.line+1 for k, _ in root.value if k.value == section]
        if len(occurrences) > 1:
            raise ValueError(f"duplicate {section} sections on lines {occurrences}")
    errors = validate_sexp_styles(root_node=root)
    if errors:
        raise ValueError("\n".join(errors))
    data = deepcopy(data)
    definitions = data.get("conditions") or {}
    node = _mapping_child(root, "conditions")
    locations, folded = {}, set()
    if isinstance(node, yaml.MappingNode):
        for key, value in node.value:
            name = key.value
            location = f"conditions.{name} line {value.start_mark.line+1}"
            if not name.strip() or name != name.strip() or name.casefold() in folded or '"' in name:
                raise ValueError(f"{location} invalid or duplicate condition name")
            locations[name] = location
            folded.add(name.casefold())
    cache, stack, ordered = SexpCache(), [], {}
    total = length = 0

    def resolve(name, use):
        if sources is not None and name in locations:
            origin = sources.get(stack[-1], use) if stack else use
            sources.setdefault(name, f"{origin} uses {locations[name]}" if use != locations[name] else use)
        if name not in definitions:
            raise ValueError(f"{use} references undefined condition '{name}'")
        if name in stack:
            raise ValueError(f"{use} recursive condition " + " -> ".join(stack + [name]))
        if len(stack) >= MAX_DEPTH:
            raise ValueError(f"{use} exceeds 32 nested conditions at {locations[name]}")
        if name not in ordered:
            stack.append(name)
            try:
                ordered[name] = inspect(definitions[name].strip(), locations[name], definition=True)
            except ValueError as exc:
                raise ValueError(f"{use} uses {exc}") from exc
            finally:
                stack.pop()
        return ordered[name]

    def inspect(text, where, *, definition=False, multiple=False, boolean=True):
        nonlocal total, length
        parsed = cache.parse(text, multiple=multiple)
        if parsed.error:
            raise ValueError(f"{where} {parsed.error}")
        if definition:
            # Drop comments *outside* the expression, especially trailing comments
            # that would swallow a closing parenthesis in a caller's expression.
            expression = parsed.roots[0]
            text = text[expression.start:expression.end]
            parsed = cache.parse(text)
        if sum(1 for expression in parsed.roots for part in expression.walk()) > MAX_FIELD:
            raise ValueError(f"{where} exceeds 10000 source nodes")
        size, depth, byte_count, edits = 0, 0, len(text.encode("utf-8")), []
        for expression in parsed.roots:
            for part in expression.walk():
                size += 1
                if not part.is_list:
                    continue
                op = part.text.casefold()
                if op == "fsif-condition":
                    if len(part.children) != 1 or not part.children[0].is_quoted:
                        raise ValueError(f"{where} fsif-condition requires one quoted name")
                    name = part.children[0].text
                    parent = part.parent
                    if parent is None:
                        valid = boolean
                    else:
                        operator = OPERATORS.get(parent.text.casefold())
                        valid = operator and get_argument_type(operator.id, parent.children.index(part)) == OPF_BOOL
                    if not valid:
                        raise ValueError(f"{where} uses {locations.get(name, name)} outside a Boolean position")
                    child = resolve(name, where)
                    depth = max(depth, child.depth+1)
                    size += child.size-2  # Replace the operator and its single quoted atom.
                    byte_count += child.length-len(text[part.start:part.end].encode("utf-8"))
                    edits.append((part.start, part.end, name))
                elif definition:
                    operator = OPERATORS.get(op)
                    if (not operator or operator.return_type in {SexpReturnType.NULL, SexpReturnType.AI_GOAL}
                            or op.startswith(("perform-actions", "when", "every-time", "modify-", "reset-"))
                            or (part is expression and operator.return_type != SexpReturnType.BOOL)):
                        raise ValueError(f"{where} requires a side-effect-free Boolean expression, found '{op}'")
                    if not operator.min_args <= len(part.children) <= operator.max_args:
                        raise ValueError(f"{where} wrong argument count for '{op}'")
        if depth > MAX_DEPTH:
            raise ValueError(f"{where} exceeds 32 nested conditions")
        if size > MAX_FIELD:
            raise ValueError(f"{where} exceeds 10000 expanded nodes")
        total += size
        length += byte_count
        if total > MAX_MISSION or length > MAX_BYTES:
            raise ValueError(f"{where} exceeds the mission expansion budget")
        return Expansion(text, edits, size, byte_count, depth)

    fields = []
    for path, keys in SEXP_LISTS.items():
        items, origin = data, root
        for key in path:
            items = (items or {}).get(key)
            origin = _mapping_child(origin, key)
        for i, item in enumerate(items or []):
            for key in keys:
                if not item.get(key):
                    continue
                source = _mapping_child(origin.value[i], key)
                where = f"{'.'.join(path)}[{i}].{key} line {source.start_mark.line+1}"
                use = inspect(item[key], where, multiple=key == "initial_orders",
                              boolean=key != "initial_orders" and path[-1] != "events")
                if use.replacements:
                    fields.append((item, key, use))
    for name in definitions:
        resolve(name, locations[name])
    # Compute all sizes before allocating any expanded field.
    expanded = {}
    for name, plan in ordered.items():
        expanded[name] = plan.render(expanded)
    for item, key, plan in fields:
        rendered = plan.render(expanded)
        parsed = cache.parse(rendered, multiple=key == "initial_orders")
        if parsed.error or any(n.is_list and n.text.casefold() == "fsif-condition"
                               for root in parsed.roots for n in root.walk()):
            raise ValueError(f"{key} did not expand to ordinary FSO operators")
        item[key] = rendered
    data["conditions"] = expanded
    return data


def validate_definitions(mission, definitions, sources):
    """Check even unused Boolean definitions against the hydrated mission."""
    from .Advanced_SEXP_Validator.advanced_sexp_validator import MissionContext, SexpValidator
    validator = SexpValidator(MissionContext.from_mission(mission))
    cache = SexpCache()
    for name, text in definitions.items():
        parsed = cache.parse(text)
        if parsed.error:
            raise ValueError(f"{sources[name]} {parsed.error}")
        # A definition can be used in a debrief. Each actual call site applies
        # its own more restrictive in-mission rules in the normal validator.
        errors = validator.validate(parsed.roots[0], SexpReturnType.BOOL, context=sources[name], post_mission=True)
        if errors:
            raise ValueError(f"{sources[name]} " + "\n".join(errors))


def read_normalized(path):
    with path.open(encoding="utf-8-sig") as stream:
        raw, root = load_yaml_with_styles(stream)
    return normalize(raw, root) if isinstance(raw, dict) else raw
