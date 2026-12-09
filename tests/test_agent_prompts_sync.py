"""Integrity tests for the Codex skill and parity tests for Zoo Code and OpenCode.

Ensures that:
- Codex routes target their workflows and reference links resolve within the checkout.
- Zoo Code and OpenCode expose the expected four roles.
- Every ``{file:./...}`` reference in ``opencode.json`` and every ``@/...`` file
  mention in ``VS Code prompts/*.txt`` resolves to an existing file on disk.
- The authors share a review rubric. The pilot gets a spoiler-free cockpit reference.
- Core self-criticism gates and behavioral rules stay synchronized between
  ``.roomodes`` and ``opencode.json``.
"""

import json
import re
import unittest
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
ROOMODES_PATH = REPO_ROOT / ".roomodes"
OPENCODE_PATH = REPO_ROOT / "opencode.json"
CODEX_SKILL_PATH = REPO_ROOT / ".agents" / "skills" / "neuralfs" / "SKILL.md"
GUIDE_REL_PATH = "Documentation/agent-self-criticism-guide.md"
COCKPIT_REL_PATH = "Documentation/playtest-cockpit.md"
OPENCODE_INCLUDE = re.compile(r"\{file:\./([^}\n]+)\}")
MARKDOWN_LINK = re.compile(r"\[([^\]\n]+)\]\((?:<([^>\n]+)>|([^)\s]+))\)")
EXPECTED_AGENTS = {
    "freespace-creative-writing-agent",
    "fsif-fcif-writing-agent",
    "single-fsif-mission-editing-agent",
    "runtime-playtesting-agent",
}
EXPECTED_CODEX_ROUTES = {
    "FreeSpace Creative Writing Agent": "references/design.md",
    "FSIF/FCIF Writing Agent": "references/campaign-writing.md",
    "Single FSIF Mission Editing Agent": "references/standalone-editing.md",
    "Runtime Playtesting Agent": "references/runtime-playtesting.md",
}


def markdown_links(markdown):
    return [(label, delimited or bare) for label, delimited, bare in MARKDOWN_LINK.findall(markdown)]


class CodexSkillTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.skill = CODEX_SKILL_PATH.read_text(encoding="utf-8")

    def test_codex_routes_link_to_each_workflow_once(self):
        introduction = self.skill.split("\n## ", maxsplit=1)[0]
        table_rows = [line for line in introduction.splitlines() if line.startswith("|")][2:]
        role_cells = [row.split("|")[-2] for row in table_rows]
        self.assertEqual(len(role_cells), len(EXPECTED_CODEX_ROUTES))
        self.assertCountEqual(markdown_links("\n".join(role_cells)), EXPECTED_CODEX_ROUTES.items())

    def test_codex_skill_links_resolve(self):
        references = CODEX_SKILL_PATH.parent / "references"
        for source in [CODEX_SKILL_PATH, *sorted(references.glob("*.md"))]:
            content = source.read_text(encoding="utf-8")
            for _, link in markdown_links(content):
                with self.subTest(source=source.name, link=link):
                    path, _, fragment = link.partition("#")
                    target = (source.parent / path).resolve() if path else source
                    self.assertTrue(target.is_relative_to(REPO_ROOT), f"Link leaves checkout: {link}")
                    self.assertTrue(target.is_file(), f"Missing file: {target}")
                    if fragment:
                        headings = re.findall(
                            r"^#{1,6} (.+)$", target.read_text(encoding="utf-8"), flags=re.MULTILINE
                        )
                        anchors = [
                            re.sub(r"[^\w -]", "", title).lower().replace(" ", "-")
                            for title in headings
                        ]
                        self.assertIn(fragment, anchors)

    def test_cockpit_guide_is_the_only_reading_before_flight_review(self):
        pilot_path = CODEX_SKILL_PATH.parent / EXPECTED_CODEX_ROUTES["Runtime Playtesting Agent"]
        pilot = pilot_path.read_text(encoding="utf-8")
        before_review, heading, _ = pilot.partition("\n## After flight\n")
        self.assertTrue(heading, "Pilot instructions must distinguish flight from post-flight review")
        targets = [(pilot_path.parent / link).resolve() for _, link in markdown_links(before_review)]
        self.assertEqual(targets, [REPO_ROOT / COCKPIT_REL_PATH])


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

    def test_expected_agents_available_in_zoo_code_and_opencode(self):
        self.assertEqual(set(self.roomodes_by_slug), EXPECTED_AGENTS)
        self.assertEqual(set(self.opencode_by_slug), EXPECTED_AGENTS)

    def test_self_criticism_guide_exists_and_indexed(self):
        guide_path = REPO_ROOT / GUIDE_REL_PATH
        self.assertTrue(guide_path.is_file(), f"Missing {guide_path}")

        index_text = (REPO_ROOT / "Documentation" / "index.md").read_text(encoding="utf-8")
        self.assertIn("agent-self-criticism-guide.md", index_text)

    def test_opencode_file_references_exist(self):
        for slug, prompt in self.opencode_by_slug.items():
            refs = OPENCODE_INCLUDE.findall(prompt)
            self.assertTrue(refs, f"{slug} in opencode.json has no {{file:...}} references")
            self.assertIn(
                COCKPIT_REL_PATH if slug == "runtime-playtesting-agent" else GUIDE_REL_PATH,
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
                COCKPIT_REL_PATH if pf.stem == "runtime playtesting agent" else GUIDE_REL_PATH,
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

    def test_campaign_writing_style_in_sync_across_engines_and_guide(self):
        design_text = (CODEX_SKILL_PATH.parent / "references" / "design.md").read_text(encoding="utf-8")
        style_markers = [
            "Campaign writing style",
            "Paving the Way",
            "The Aftermath",
            "same ship, wing, and waypoint names",
            "on first hearing",
        ]
        for marker in style_markers:
            with self.subTest(source="design.md", marker=marker):
                self.assertIn(marker, design_text)
            with self.subTest(source=".roomodes", marker=marker):
                self.assertIn(marker, self.roomodes_by_slug["freespace-creative-writing-agent"])
            with self.subTest(source="opencode.json", marker=marker):
                self.assertIn(marker, self.opencode_by_slug["freespace-creative-writing-agent"])

        guide_text = (REPO_ROOT / GUIDE_REL_PATH).read_text(encoding="utf-8")
        for marker in [
            "Clear plot causality",
            "Officer-perspective briefings & clear orders",
            "First-hearing clarity & HUD consistency",
        ]:
            with self.subTest(source=GUIDE_REL_PATH, marker=marker):
                self.assertIn(marker, guide_text)


if __name__ == "__main__":
    unittest.main()
