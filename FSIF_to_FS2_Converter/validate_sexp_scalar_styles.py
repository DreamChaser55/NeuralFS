from pathlib import Path
from typing import List, Optional

import yaml

from common.yaml_loader import UniqueKeyLoader


ENTITY_FIELDS = ("arrival_cue", "departure_cue", "initial_orders")
SEXP_LISTS = {
    ("entities", "ships"): ENTITY_FIELDS,
    ("entities", "wings"): ENTITY_FIELDS,
    ("mission_flow", "events"): ("formula",),
    ("mission_flow", "goals"): ("formula",),
    ("mission_flow", "debriefing", "stages"): ("display_condition",),
}


def load_yaml_with_styles(stream):
    """Parse once with SafeLoader and retain scalar styles and source marks."""
    loader = UniqueKeyLoader(stream)
    try:
        root = loader.get_single_node()
        data = loader.construct_document(root) if root is not None else None
        return data, root
    finally:
        loader.dispose()


def _mapping_child(node, key):
    if isinstance(node, yaml.MappingNode):
        for key_node, value_node in reversed(node.value):
            if isinstance(key_node, yaml.ScalarNode) and key_node.value == key:
                return value_node
    return None


def _validate_sexp_styles_from_root(root_node: Optional[yaml.Node]) -> List[str]:
    errors = []
    definitions = _mapping_child(root_node, "conditions")
    if isinstance(definitions, yaml.MappingNode):
        for name, value in definitions.value:
            if not isinstance(value, yaml.ScalarNode) or value.style != "|":
                errors.append(f"conditions.{name.value} at line {value.start_mark.line+1} must use literal block scalar style ('|').")
    for path, fields in SEXP_LISTS.items():
        items = root_node
        for key in path:
            items = _mapping_child(items, key)
        if not isinstance(items, yaml.SequenceNode):
            continue
        for item in items.value:
            for key in fields:
                value = _mapping_child(item, key)
                if (isinstance(value, yaml.ScalarNode) and value.tag == "tag:yaml.org,2002:str"
                        and value.style != "|"):
                    line = value.start_mark.line + 1
                    errors.append(
                        f"SEXP field '{key}' at line {line} must use literal block scalar style ('|'). "
                        "Flow style or folded block style ('>') is not allowed."
                    )
    return errors


def validate_sexp_styles(fsif_path: Optional[Path] = None, root_node: Optional[yaml.Node] = None) -> List[str]:
    """Check that authored SEXP strings use literal YAML block scalars."""
    if root_node is None:
        if fsif_path is None:
            return ["Error parsing YAML for style validation: missing fsif_path and root_node"]
        try:
            with Path(fsif_path).open(encoding="utf-8") as file:
                _, root_node = load_yaml_with_styles(file)
        except (OSError, UnicodeError, yaml.YAMLError) as exc:
            return [f"Error parsing YAML for style validation: {exc}"]
    return _validate_sexp_styles_from_root(root_node)
