"""Safe YAML parsing for mission, campaign and scenario sources."""
import yaml


class UniqueKeyLoader(getattr(yaml, "CSafeLoader", yaml.SafeLoader)):
    """Reject repeated explicit keys while allowing overrides of YAML defaults."""

    def __init__(self, stream):
        super().__init__(stream)
        self._checked = set()

    def flatten_mapping(self, node):
        """Check each original mapping once before PyYAML expands its merges.

        The loader mutates the mapping node in place and returns None. Anchors
        can revisit a node whose inherited keys have already been prepended.
        """
        if node in self._checked:
            return
        self._checked.add(node)
        lines = {}
        for key_node, _ in node.value:
            if not isinstance(key_node, yaml.ScalarNode):
                continue  # The safe constructor diagnoses unhashable keys.
            if key_node.tag == "tag:yaml.org,2002:merge":
                key = ("<<",)  # Distinct from a quoted literal "<<"
            elif key_node.tag == "tag:yaml.org,2002:value":
                key = "="
            else:
                key = self.construct_object(key_node)
            line = key_node.start_mark.line + 1
            if key in lines:
                raise yaml.constructor.ConstructorError(
                    None, None,
                    f"duplicate YAML key {key_node.value!r} on lines {lines[key]} and {line}",
                    key_node.start_mark,
                )
            lines[key] = line
        super().flatten_mapping(node)
