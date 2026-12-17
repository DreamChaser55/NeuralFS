"""Link or copy the canonical NeuralFS Agent Skill for editors that don't scan .agents/skills/.

Creates a Windows directory junction (no admin or Developer Mode required) or a
POSIX relative symlink by default, with a --copy fallback and --remove cleanup.
"""
from __future__ import annotations

import argparse
import os
import shutil
import stat
import sys
from pathlib import Path

SKILL_REL_PATH = Path(".agents") / "skills" / "neuralfs"
TARGETS = {
    "claude": Path(".claude") / "skills" / "neuralfs",
    "windsurf": Path(".windsurf") / "skills" / "neuralfs",
}
IO_REPARSE_TAG_MOUNT_POINT = getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", 0xA0000003)


def is_junction(path: Path) -> bool:
    """Return True if path is a Windows directory junction."""
    if hasattr(os.path, "isjunction"):
        return os.path.isjunction(path)
    if os.name != "nt":
        return False
    try:
        st = os.lstat(path)
    except OSError:
        return False
    return (
        bool(getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
        and getattr(st, "st_reparse_tag", 0) == IO_REPARSE_TAG_MOUNT_POINT
    )


def is_link_or_junction(path: Path) -> bool:
    return path.is_symlink() or is_junction(path)


def path_exists_or_link(path: Path) -> bool:
    return path.exists() or is_link_or_junction(path)


def remove_entry(path: Path) -> None:
    """Remove a symlink, Windows junction, file, or directory without following links."""
    if is_junction(path):
        os.rmdir(path)
    elif path.is_symlink():
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)
    else:
        path.unlink()


def matches_copy(source: Path, dest: Path) -> bool:
    """Return whether dest has exactly the files and bytes under source.

    Compare real directories recursively. Reject nested links and special files
    so a copied skill can be checked without following paths outside either tree.
    """
    entries = {item.name: item for item in source.iterdir()}
    if entries.keys() != {item.name for item in dest.iterdir()}:
        return False
    for name, original in entries.items():
        copied = dest / name
        if is_link_or_junction(original) or is_link_or_junction(copied):
            return False
        if original.is_dir():
            if not copied.is_dir() or not matches_copy(original, copied):
                return False
        elif not original.is_file() or not copied.is_file():
            return False
        elif original.stat().st_size != copied.stat().st_size or original.read_bytes() != copied.read_bytes():
            return False
    return True


def validate_destination(source: Path, dest: Path) -> Path:
    source_entry = source.parent.resolve() / source.name
    source_resolved = source.resolve()
    # Resolve parent aliases without dereferencing a bridge that we may remove.
    dest_entry = dest.parent.resolve() / dest.name
    for protected in (source_entry, source_resolved):
        if dest_entry == protected or dest_entry in protected.parents or protected in dest_entry.parents:
            raise ValueError(f"Destination overlaps the canonical source: {dest}")
    return source_resolved


def points_to_source(dest: Path, source: Path) -> bool:
    try:
        return dest.resolve() == source
    except (OSError, RuntimeError):
        return False


def create_bridge(source: Path, dest: Path, *, copy: bool = False, force: bool = False) -> str:
    """Link (or copy) the canonical skill directory to dest. Returns a short status string."""
    source_resolved = validate_destination(source, dest)
    if not (source_resolved / "SKILL.md").is_file():
        raise FileNotFoundError(f"Canonical skill not found at {source_resolved}")

    if path_exists_or_link(dest):
        if not copy and is_link_or_junction(dest) and points_to_source(dest, source_resolved):
            return f"Already linked: {dest} -> {source_resolved}"
        if not force:
            raise FileExistsError(
                f"Destination already exists: {dest} (re-run with --force to replace)"
            )
        remove_entry(dest)

    dest.parent.mkdir(parents=True, exist_ok=True)

    if copy:
        shutil.copytree(source_resolved, dest)
        return f"Copied: {dest} <- {source_resolved}"

    if os.name == "nt":
        from _winapi import CreateJunction

        try:
            CreateJunction(str(source_resolved), str(dest.absolute()))
        except OSError as exc:
            raise OSError(
                f"Failed to create directory junction at {dest}: {exc} "
                "(try re-running with --copy)"
            ) from exc
        return f"Linked (junction): {dest} -> {source_resolved}"

    rel_target = os.path.relpath(source_resolved, dest.parent.resolve())
    os.symlink(rel_target, dest, target_is_directory=True)
    return f"Linked (symlink): {dest} -> {rel_target}"


def remove_bridge(source: Path, dest: Path, *, force: bool = False) -> str:
    """Remove a previously linked or copied NeuralFS skill bridge at dest."""
    source_resolved = validate_destination(source, dest)
    if not path_exists_or_link(dest):
        return f"Nothing to remove: {dest}"

    if not force:
        if is_link_or_junction(dest):
            safe = points_to_source(dest, source_resolved)
        else:
            safe = (dest.is_dir() and (source_resolved / "SKILL.md").is_file()
                    and matches_copy(source_resolved, dest))
        if not safe:
            raise ValueError(
                f"Refusing to remove {dest}: not a recognized NeuralFS skill bridge. "
                "Expected a link or an unchanged copy. Review the destination before using --force."
            )

    remove_entry(dest)
    return f"Removed: {dest}"


def resolve_destinations(
    root: Path, targets: list[str], dest: str | None
) -> list[Path]:
    paths: list[Path] = []
    for target in targets:
        if target == "all":
            for rel in TARGETS.values():
                paths.append(root / rel)
        else:
            paths.append(root / TARGETS[target])
    if dest:
        custom = Path(dest)
        paths.append(custom if custom.is_absolute() else root / custom)
    # Deduplicate while preserving order
    unique: list[Path] = []
    seen: set[Path] = set()
    for p in paths:
        norm = Path(os.path.normpath(str(p)))
        if norm not in seen:
            seen.add(norm)
            unique.append(norm)
    return unique


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Bridge .agents/skills/neuralfs/ for editors that look in editor-specific "
            "skill folders (such as Claude Code or Windsurf)."
        )
    )
    parser.add_argument(
        "targets",
        nargs="*",
        choices=[*TARGETS.keys(), "all"],
        help="Target editor(s): claude, windsurf, or all.",
    )
    parser.add_argument(
        "--dest",
        help="Custom destination skill directory (relative to repo root or absolute).",
    )
    parser.add_argument(
        "--copy",
        action="store_true",
        help="Copy files instead of creating a junction/symlink.",
    )
    parser.add_argument(
        "--remove",
        action="store_true",
        help="Remove a link to the canonical skill or an exact copy of its current contents.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite or remove an existing non-matching destination.",
    )
    parser.add_argument(
        "--root",
        default=str(Path(__file__).resolve().parent.parent),
        help="NeuralFS checkout root (defaults to this repository).",
    )
    args = parser.parse_args(argv)

    if not args.targets and not args.dest:
        parser.error("Specify at least one target (claude, windsurf, all) or --dest.")

    root = Path(args.root).resolve()
    source = root / SKILL_REL_PATH
    destinations = resolve_destinations(root, args.targets, args.dest)

    for dest_path in destinations:
        try:
            if args.remove:
                msg = remove_bridge(source, dest_path, force=args.force)
            else:
                msg = create_bridge(source, dest_path, copy=args.copy, force=args.force)
        except (OSError, ValueError, RuntimeError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        print(msg)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
