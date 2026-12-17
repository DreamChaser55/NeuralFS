"""Explain catalog rejections without changing the authored class."""
from common import fs_data


def player_class_warning(name: str) -> str:
    """Return a warning for a known class lacking the profile's player_ship flag.

    An empty string leaves playable classes and unknown-token errors to the caller.
    """
    if name in fs_data.ALLOWED_SHIP_CLASSES and fs_data.SHIP_CLASS_METADATA[name]["playable"] is False:
        return (f"'{name}' is not marked playable in the bundled ship tables. "
                "Choose a player ship or verify the class in your mod's loadout screen.")
    return ""


def class_hint(name):
    if name not in fs_data.SHIP_CLASS_METADATA:
        return "Unknown spelling. Check the spacecraft class catalog."
    base, separator, _ = name.partition("#")
    hint = "Known engine class outside the authoring catalog."
    if separator and base in fs_data.ALLOWED_SHIP_CLASSES:
        return f"{hint} Consider the catalog base class '{base}'."
    return hint + " Choose a supported class."
