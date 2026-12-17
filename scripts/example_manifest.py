"""Audit examples from any checkout without writing into its campaign directories."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from neuralfs_playtest.campaign import mission_content


def sha(data):
    return hashlib.sha256(data).hexdigest()


def manifest(root):
    modules = {".fsif": "FSIF_to_FS2_Converter.fsif_to_fs2", ".fcif": "FCIF_to_FC2_Converter.fcif_to_fc2",
               ".txt": "Fiction_Viewer_Validator.fiction_viewer_validator"}
    rows = {}
    for folder in ("missions", "campaigns", "Ships_in_Company", "Vega_Requiem"):
        for path in sorted((root / folder).rglob("*")):
            ext = path.suffix
            if ext not in (".fsif", ".fcif") and not path.name.endswith("_story.txt"):
                continue
            key = path.relative_to(root).as_posix()
            with tempfile.TemporaryDirectory() as work:
                output = Path(work) / path.with_suffix(ext.replace("if", "2")).name
                args = [sys.executable, "-m", modules[ext], key]
                result = subprocess.run(args + ([] if ext == ".txt" else ["-o", str(output)]), cwd=root,
                                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8",
                                        env={**os.environ, "PYTHONIOENCODING": "utf-8"}, timeout=60)
                rows[key] = {"source": sha(path.read_bytes()), "exit": result.returncode,
                             "diagnostics": [line.replace(str(root), ".").replace(work, "<output>")
                                             for line in result.stdout.splitlines()
                                             if line.startswith(("  - ", "[WARNING]", "[ERROR]"))]}
                if output.is_file():
                    data = output.read_bytes()
                    rows[key]["generated"] = sha(mission_content(data) if ext == ".fsif" else data)
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--compare", type=Path, action="append", default=[])
    parser.add_argument("--fail-on-change", action="store_true",
                        help="Also fail if any --compare baseline differs from this run")
    args = parser.parse_args(argv)
    if args.fail_on_change and not args.compare:
        parser.error("--fail-on-change requires --compare")
    if any(not ref.is_file() for ref in args.compare):
        parser.error("Choose an existing file for each comparison baseline")
    if any(args.output.resolve() == ref.resolve() or (args.output.exists() and args.output.samefile(ref))
           for ref in args.compare):
        parser.error("Choose an output path distinct from the comparison baselines")
    current = manifest(args.root.resolve())
    args.output.write_text(json.dumps(current, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    changed = False
    for reference in args.compare:
        baseline = json.loads(reference.read_text(encoding="utf-8"))
        changed |= current != baseline
        print(reference, {key: [k for k in sorted(set(current.get(key, {})) | set(baseline.get(key, {})))
                                if current.get(key, {}).get(k) != baseline.get(key, {}).get(k)]
                          for key in sorted(current.keys() | baseline.keys()) if current.get(key) != baseline.get(key)})
    return int(any(row["exit"] for row in current.values()) or (args.fail_on_change and changed))


if __name__ == "__main__":
    sys.exit(main())
