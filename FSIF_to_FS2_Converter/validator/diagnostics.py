"""Stable, source-located validation results alongside the original console messages."""
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import re
from typing import Optional

import yaml
from common.utils import atomic_write


@dataclass
class Diagnostic:
    code: str
    severity: str
    field: str
    subjects: tuple
    message: str
    evidence: Optional[dict] = None
    correction: Optional[str] = None
    line: Optional[int] = None
    column: Optional[int] = None
    acknowledged: bool = False
    rationale: Optional[str] = None


def locate(root, field, subjects=()):
    node = root
    for part in re.findall(r"[^.\[\]]+", field):
        if isinstance(node, yaml.MappingNode):
            node = next((v for k, v in reversed(node.value) if k.value == part), None)
        elif isinstance(node, yaml.SequenceNode) and part.isdigit() and int(part) < len(node.value):
            node = node.value[int(part)]
        else:
            return {}
    if isinstance(node, yaml.SequenceNode) and subjects:
        node = next((v for v in node.value if isinstance(v, yaml.MappingNode)
                     and any(k.value == "name" and x.value == subjects[0] for k, x in v.value)), node)
    return dict(line=node.start_mark.line+1, column=node.start_mark.column+1) if node else {}


def report(diagnostics, coverage=None):
    rows = sorted(diagnostics, key=lambda d: (d.line or 0, d.column or 0, d.field, d.code, d.subjects, d.message))
    return dict(version=1, diagnostics=[asdict(d) for d in rows], debrief_coverage=coverage,
                totals=dict(errors=sum(d.severity == "error" for d in rows),
                            warnings=sum(d.severity == "warning" and not d.acknowledged for d in rows),
                            acknowledged=sum(d.acknowledged for d in rows)))


def write_report(destination, result):
    path = Path(destination)
    if path.suffix.casefold() != ".json":
        raise ValueError("A diagnostic report requires a .json filename")
    atomic_write(path, json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False) + "\n")
