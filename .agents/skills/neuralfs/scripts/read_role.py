"""Print one NeuralFS role with reading instructions for Codex."""

import argparse
import json
import re
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[4]


def main():
    roles = json.loads((REPO_ROOT / "opencode.json").read_text(encoding="utf-8"))["agent"]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("agent_slug", choices=sorted(roles))
    args = parser.parse_args()

    prompt = roles[args.agent_slug]["prompt"]
    for path in re.findall(r"\{file:\./([^}\n]+)\}", prompt):
        if not (REPO_ROOT / path).is_file():
            parser.error(f"Missing reference in {args.agent_slug}: {path}")
        include = "{file:./" + path + "}"
        block = f"--- File: {path} ---\n{include}\n--- End of file ---"
        prompt = prompt.replace(block, include)
        prompt = prompt.replace(include, f"Read `{path}` from the NeuralFS checkout.")

    # The role text includes Unicode even when Codex captures stdout through a Windows pipe.
    sys.stdout.reconfigure(encoding="utf-8")
    print(prompt)


if __name__ == "__main__":
    main()
