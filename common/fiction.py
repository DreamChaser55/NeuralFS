"""FSO fiction filenames and story lookup in a NeuralFS checkout."""
from glob import escape
from pathlib import Path

from .validation_utils import MAX_FSO_FILENAME_LENGTH, validate_fso_identifier


def validate_fiction_filename(name: str) -> None:
    """Validate the bare filename emitted in $File on all host platforms."""
    if (not isinstance(name, str) or name != name.strip() or not name.isascii()
            or any(c in name for c in '/\\:*?<>|') or Path(name).suffix.lower() != ".txt"):
        raise ValueError(f"Expected a bare ASCII .txt fiction filename, got {name!r}.")
    validate_fso_identifier(name)
    if len(name) > MAX_FSO_FILENAME_LENGTH:
        raise ValueError(f"Fiction filename '{name}' exceeds {MAX_FSO_FILENAME_LENGTH} characters "
                         "(including the .txt extension).")


def find_story(source: Path, name: str):
    """Return a unique story and no warning, or no file and a packaging warning."""
    validate_fiction_filename(name)
    folder = Path(source).parent
    campaign = folder.parent if folder.name.lower() == "fsif" else folder
    candidates = [folder / name, campaign / "fiction" / name, campaign / "data" / "fiction" / name]
    designs = campaign / "Detailed_Mission_Design_Documents"
    if designs.is_dir():
        candidates.extend(sorted(designs.rglob(escape(name))))
    matches = []
    for path in candidates:
        if path.is_file() and not any(path.samefile(other) for other in matches):
            matches.append(path)
    if not matches:
        return None, f"Missing fiction file '{name}'. Include it in data/fiction when packaging the mission."
    if len(matches) > 1:
        return None, f"Ambiguous fiction file '{name}'. Found multiple copies at " + ", ".join(map(str, matches))
    return matches[0], None
