"""Parity and integrity tests for NeuralFS AI agent prompts across engines.

Ensures that:
- Zoo Code, OpenCode and the Codex skill expose the same four roles.
- Every ``{file:./...}`` reference in ``opencode.json`` and every ``@/...`` file
  mention in ``VS Code prompts/*.txt`` resolves to an existing file on disk.
- The authors share a review rubric. The pilot gets a spoiler-free cockpit reference.
- The Codex reader preserves each shared prompt and turns includes into reading instructions.
- Core self-criticism gates and behavioral rules stay synchronized between
  ``.roomodes`` and ``opencode.json``.
"""

import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
ROOMODES_PATH = REPO_ROOT / ".roomodes"
OPENCODE_PATH = REPO_ROOT / "opencode.json"
CODEX_SKILL = REPO_ROOT / ".agents" / "skills" / "neuralfs"
GUIDE_REL_PATH = "Documentation/agent-self-criticism-guide.md"
EXPECTED_AGENTS = {
    "freespace-creative-writing-agent",
    "fsif-fcif-writing-agent",
    "single-fsif-mission-editing-agent",
    "runtime-playtesting-agent",
}


class AgentPromptSyncTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(ROOMODES_PATH, encoding="utf-8") as f:
            cls.roomodes = yaml.safe_load(f)
        with open(OPENCODE_PATH, encoding="utf-8") as f:
            cls.opencode = json.load(f)

        cls.roomodes_by_slug = {
            m["slug"]: m["roleDefinition"] + "\n" + m.get("customInstructions", "")
            for m in cls.roomodes["customModes"]
        }
        cls.opencode_by_slug = {
            slug: cfg["prompt"] for slug, cfg in cls.opencode["agent"].items()
        }
        skill = (CODEX_SKILL / "SKILL.md").read_text(encoding="utf-8")
        role_slugs = re.findall(r"^\|[^|]+\| `([a-z0-9-]+)` \|$", skill, re.MULTILINE)
        cls.codex_by_slug = {}
        for slug in role_slugs:
            result = subprocess.run(
                [sys.executable, str(CODEX_SKILL / "scripts" / "read_role.py"), slug],
                cwd=CODEX_SKILL, stdin=subprocess.DEVNULL, capture_output=True,
                encoding="utf-8", check=True,
            )
            cls.codex_by_slug[slug] = result.stdout.rstrip("\n")

    def test_expected_agents_available_in_all_engines(self):
        self.assertEqual(set(self.roomodes_by_slug.keys()), EXPECTED_AGENTS)
        self.assertEqual(set(self.opencode_by_slug.keys()), EXPECTED_AGENTS)
        self.assertEqual(set(self.codex_by_slug), EXPECTED_AGENTS)

    def test_codex_reads_only_the_selected_role_and_its_references(self):
        instruction = re.compile(r"Read `([^`\n]+)` from the NeuralFS checkout\.")
        for slug, rendered in self.codex_by_slug.items():
            with self.subTest(agent=slug):
                original = self.opencode_by_slug[slug]
                references = instruction.findall(rendered)
                self.assertEqual(references, re.findall(r"\{file:\./([^}]+)\}", original))
                if slug == "runtime-playtesting-agent":
                    self.assertEqual(references, ["Documentation/playtest-cockpit.md"])
                for path in references:
                    self.assertTrue((REPO_ROOT / path).is_file(), path)

                # Restore the includes to compare all role instructions, including inline references.
                restored = instruction.sub(r"{file:./\1}", rendered)
                source_lines = (line for line in original.splitlines()
                                if not line.startswith("--- File: ") and line != "--- End of file ---")
                self.assertEqual(restored, "\n".join(source_lines))

    def test_self_criticism_guide_exists_and_indexed(self):
        guide_path = REPO_ROOT / GUIDE_REL_PATH
        self.assertTrue(guide_path.is_file(), f"Missing {guide_path}")

        index_text = (REPO_ROOT / "Documentation" / "index.md").read_text(encoding="utf-8")
        self.assertIn("agent-self-criticism-guide.md", index_text)

    def test_opencode_file_references_exist(self):
        pattern = re.compile(r"\{file:\./([^}]+)\}")
        for slug, prompt in self.opencode_by_slug.items():
            refs = pattern.findall(prompt)
            self.assertTrue(refs, f"{slug} in opencode.json has no {{file:...}} references")
            self.assertIn(
                "Documentation/playtest-cockpit.md" if slug == "runtime-playtesting-agent" else GUIDE_REL_PATH,
                refs,
                f"{slug} in opencode.json must embed {GUIDE_REL_PATH}",
            )
            for rel in refs:
                target = REPO_ROOT / rel
                self.assertTrue(
                    target.is_file(),
                    f"{slug} in opencode.json references missing file: {rel}",
                )

    def test_vscode_starter_prompts_reference_existing_files_and_guide(self):
        prompts_dir = REPO_ROOT / "VS Code prompts"
        prompt_files = sorted(prompts_dir.glob("*.txt"))
        self.assertEqual(len(prompt_files), len(EXPECTED_AGENTS))

        # Matches @/path where escaped spaces '\ ' are allowed inside the path token.
        mention_re = re.compile(r"@/((?:\\ |[^\s])+)")
        for pf in prompt_files:
            content = pf.read_text(encoding="utf-8")
            mentions = [m.replace("\\ ", " ").rstrip(".,;:") for m in mention_re.findall(content)]
            self.assertIn(
                "Documentation/playtest-cockpit.md" if pf.stem == "runtime playtesting agent" else GUIDE_REL_PATH,
                mentions,
                f"{pf.name} must mention @/{GUIDE_REL_PATH}",
            )
            for rel in mentions:
                target = REPO_ROOT / rel
                self.assertTrue(
                    target.is_file(),
                    f"{pf.name} references missing file: {rel}",
                )

    def test_self_criticism_markers_in_sync_for_all_agents(self):
        required_markers = {
            "runtime-playtesting-agent": [GUIDE_REL_PATH, "read_observation", "submit_objective", "read_source", "test_repair", "verify_adjacent_case", "apply_verified_repair"],
            "freespace-creative-writing-agent": [
                GUIDE_REL_PATH,
                "Self-criticism protocol",
                "BOTH Collaborative and Autonomous modes",
                "0 Critical",
                "0 Major",
                "Per-MDD Self-Critique Gate",
                "FSO/FSIF Implementability",
                "Stage 5 - Campaign-wide QA and polish (self-critique + approval gate)",
                "max 3 cycles",
            ],
            "fsif-fcif-writing-agent": [
                GUIDE_REL_PATH,
                "Self-criticism protocol",
                "Gate 1",
                "Gate 2",
                "Plan Critique Loop",
                "Gate 3",
                "--validate-only",
                "5-Path Mental Playtest",
                "Gate 4",
                "Cross-Mission Campaign Audit",
                "in player starting wings",
                "max 3 revision cycles",
            ],
            "single-fsif-mission-editing-agent": [
                GUIDE_REL_PATH,
                "Self-criticism protocol",
                "Scoped post-edit fix exception",
                "Pre-Proposal Impact Check",
                "Pre-Proposal Plan Critique Gate",
                "regression blast radius",
                "--validate-only",
                "Regression Audit",
                "Mental Playtest",
                "strictly for converter errors",
                "Campaign Cross-Check Audit",
            ],
        }

        for slug, markers in required_markers.items():
            for marker in markers:
                with self.subTest(agent=slug, config=".roomodes", marker=marker):
                    self.assertIn(marker, self.roomodes_by_slug[slug])
                with self.subTest(agent=slug, config="opencode.json", marker=marker):
                    self.assertIn(marker, self.opencode_by_slug[slug])


if __name__ == "__main__":
    unittest.main()
