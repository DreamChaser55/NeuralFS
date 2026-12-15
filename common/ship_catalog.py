"""Explain catalog rejections without changing the authored class."""
from common import fs_data


def class_hint(name):
    if name not in fs_data.SHIP_CLASS_METADATA:
        return "Unknown spelling. Check the spacecraft class catalog."
    base, separator, _ = name.partition("#")
    hint = "Known engine class outside the authoring catalog."
    if separator and base in fs_data.ALLOWED_SHIP_CLASSES:
        return f"{hint} Consider the catalog base class '{base}'."
    return hint + " Choose a supported class."
