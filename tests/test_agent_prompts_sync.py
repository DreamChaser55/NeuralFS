"""Integrity tests for the universal Agent Skill and parity tests for Zoo Code and OpenCode.

Ensures that:
- The repository Agent Skill conforms to the open Agent Skills standard, stays editor-agnostic,
  routes to each workflow, and resolves all reference links within the checkout.
- The cross-editor skill bridge helper and CLAUDE.md fallback behave safely.
- Zoo Code and OpenCode expose the expected four roles.
- Every ``{file:./...}`` reference in ``opencode.json`` and every ``@/...`` file
  mention in ``VS Code prompts/*.txt`` resolves to an existing file on disk.
- The authors share a review rubric. The pilot gets a spoiler-free cockpit reference.
- Core self-criticism gates and behavioral rules stay synchronized between
  ``.roomodes`` and ``opencode.json``.
- Local documentation links resolve and example sources pass their validators.
"""

import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.parse import unquote, urlsplit

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
ROOMODES_PATH = REPO_ROOT / ".roomodes"
OPENCODE_PATH = REPO_ROOT / "opencode.json"
AGENT_SKILL_PATH = REPO_ROOT / ".agents" / "skills" / "neuralfs" / "SKILL.md"
CLAUDE_MD_PATH = REPO_ROOT / "CLAUDE.md"
LINK_SKILL_SCRIPT = REPO_ROOT / "scripts" / "link_skill.py"
GUIDE_REL_PATH = "Documentation/agent-self-criticism-guide.md"
COCKPIT_REL_PATH = "Documentation/playtest-cockpit.md"
OPENCODE_INCLUDE = re.compile(r"\{file:\./([^}\n]+)\}")
MARKDOWN_LINK = re.compile(
    r"""(?<!\\)\[([^\]\n]*)\]\(\s*(?:<([^>\n]*)>|((?:[^()\s]|\([^()\n]*\))*))"""
    r"""\s*(?:(?:"[^"\n]*"|'[^'\n]*'|\([^)\n]*\))\s*)?\)"""
)
MARKDOWN_DEFINITION = re.compile(r"^ {0,3}\[(?!\^)[^\]\n]+\]:[ \t]*(?:<([^>\n]+)>|(\S+))", re.M)
HTML_LINK = re.compile(r"""<(?:a|img)\b[^>]*?\b(?:href|src)=["']([^"'\n]+)["']""", re.I)
CODE_FENCE = re.compile(r"^ {0,3}(\x60{3,}|~{3,})[^\n]*\n.*?^ {0,3}\1[ \t]*$", re.M | re.S)
HEADINGS = re.compile(r"^ {0,3}#{1,6}[ \t]+(.+)$|^ {0,3}(\S[^\n]*)\n {0,3}(?:=+|-+)[ \t]*$", re.M)
ALLOWED_FRONTMATTER_KEYS = {"name", "description", "license", "compatibility", "metadata"}
SKILL_NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
EDITOR_SPECIFIC_RE = re.compile(
    r"\b(?:codex|claude code|antigravity|opencode|zoo code|roo code|windsurf|copilot|gemini cli)\b"
    r"|\$neuralfs",
    re.IGNORECASE,
)
CASE_SENSITIVE_EDITOR_RE = re.compile(r"\bCursor\b")
EXPECTED_AGENTS = {
    "freespace-creative-writing-agent",
    "fsif-fcif-writing-agent",
    "single-fsif-mission-editing-agent",
    "runtime-playtesting-agent",
}
EXPECTED_SKILL_ROUTES = {
    "FreeSpace Creative Writing Agent": "references/design.md",
    "FSIF/FCIF Writing Agent": "references/campaign-writing.md",
    "Single FSIF Mission Editing Agent": "references/standalone-editing.md",
    "Runtime Playtesting Agent": "references/runtime-playtesting.md",
}


def markdown_links(markdown):
    return [(label, delimited or bare) for label, delimited, bare in MARKDOWN_LINK.findall(markdown)]


def heading_anchors(markdown):
    markdown = CODE_FENCE.sub("", markdown)
    anchors = set()
    for atx, setext in HEADINGS.findall(markdown):
        title = MARKDOWN_LINK.sub(r"\1", (atx or setext).strip())
        slug = re.sub(r"[^\w -]", "", title.lower()).replace(" ", "-")
        base, index = slug, 1
        while slug in anchors:
            slug = f"{base}-{index}"
            index += 1
        anchors.add(slug)
    anchors.update(re.findall(r"""<a\b[^>]*(?:id|name)=["']([^"']+)""", markdown, re.I))
    return anchors


def parse_frontmatter(markdown):
    match = re.match(r"^---\r?\n(.*?)\r?\n---\r?\n", markdown, flags=re.DOTALL)
    if not match:
        raise AssertionError("SKILL.md must begin with YAML frontmatter delimited by ---")
    return yaml.safe_load(match.group(1))


def load_link_skill_module():
    spec = importlib.util.spec_from_file_location("neuralfs_link_skill", LINK_SKILL_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class AgentSkillTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.skill = AGENT_SKILL_PATH.read_text(encoding="utf-8")

    def test_skill_frontmatter_conforms_to_agent_skills_standard(self):
        fm = parse_frontmatter(self.skill)
        self.assertIsInstance(fm, dict)
        self.assertLessEqual(set(fm), ALLOWED_FRONTMATTER_KEYS)
        self.assertEqual(fm.get("name"), AGENT_SKILL_PATH.parent.name)
        self.assertRegex(fm["name"], SKILL_NAME_RE)
        self.assertLessEqual(len(fm["name"]), 64)
        self.assertIsInstance(fm.get("description"), str)
        self.assertTrue(fm["description"].strip())
        self.assertLessEqual(len(fm["description"]), 1024)
        if "compatibility" in fm:
            self.assertIsInstance(fm["compatibility"], str)
            self.assertTrue(fm["compatibility"].strip())
            self.assertLessEqual(len(fm["compatibility"]), 500)

    def test_skill_files_are_editor_agnostic(self):
        references = AGENT_SKILL_PATH.parent / "references"
        for source in [AGENT_SKILL_PATH, *sorted(references.glob("*.md"))]:
            content = source.read_text(encoding="utf-8")
            with self.subTest(source=source.name):
                self.assertIsNone(
                    EDITOR_SPECIFIC_RE.search(content),
                    f"Editor-specific wording found in {source.name}",
                )
                self.assertIsNone(
                    CASE_SENSITIVE_EDITOR_RE.search(content),
                    f"Editor-specific wording ('Cursor') found in {source.name}",
                )

    def test_skill_routes_link_to_each_workflow_once(self):
        introduction = self.skill.split("\n## ", maxsplit=1)[0]
        table_rows = [line for line in introduction.splitlines() if line.startswith("|")][2:]
        role_cells = [row.split("|")[-2] for row in table_rows]
        self.assertEqual(len(role_cells), len(EXPECTED_SKILL_ROUTES))
        self.assertCountEqual(markdown_links("\n".join(role_cells)), EXPECTED_SKILL_ROUTES.items())

    def test_skill_links_resolve(self):
        references = AGENT_SKILL_PATH.parent / "references"
        for source in [AGENT_SKILL_PATH, *sorted(references.glob("*.md"))]:
            content = source.read_text(encoding="utf-8")
            for _, link in markdown_links(content):
                with self.subTest(source=source.name, link=link):
                    path, _, fragment = link.partition("#")
                    target = (source.parent / path).resolve() if path else source
                    self.assertTrue(target.is_relative_to(REPO_ROOT), f"Link leaves checkout: {link}")
                    self.assertTrue(target.is_file(), f"Missing file: {target}")
                    if fragment:
                        self.assertIn(fragment, heading_anchors(target.read_text(encoding="utf-8")))

    def test_cockpit_guide_is_the_only_reading_before_flight_review(self):
        pilot_path = AGENT_SKILL_PATH.parent / EXPECTED_SKILL_ROUTES["Runtime Playtesting Agent"]
        pilot = pilot_path.read_text(encoding="utf-8")
        before_review, heading, _ = pilot.partition("\n## After flight\n")
        self.assertTrue(heading, "Pilot instructions must distinguish flight from post-flight review")
        targets = [(pilot_path.parent / link).resolve() for _, link in markdown_links(before_review)]
        self.assertEqual(targets, [REPO_ROOT / COCKPIT_REL_PATH])

    def test_claude_md_fallback_points_to_skill_without_spoilers(self):
        text = CLAUDE_MD_PATH.read_text(encoding="utf-8")
        self.assertIn(".agents/skills/neuralfs/SKILL.md", text)
        self.assertIn(COCKPIT_REL_PATH, text)
        self.assertNotIn(GUIDE_REL_PATH, text)

    def test_link_skill_helper_bridges_and_cleans_up(self):
        link_skill = load_link_skill_module()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "skill&review%case"
            canonical = root / ".agents" / "skills" / "neuralfs"
            (canonical / "references").mkdir(parents=True)
            (canonical / "SKILL.md").write_text("---\nname: neuralfs\ndescription: test\n---\n", encoding="utf-8")
            (canonical / "references" / "design.md").write_text("# Design\n", encoding="utf-8")
            doc = root / "Documentation" / "agent-self-criticism-guide.md"
            doc.parent.mkdir(parents=True)
            doc.write_text("# Guide\n", encoding="utf-8")

            # Link (Windows junction / POSIX symlink), verify relative doc resolution and idempotency.
            self.assertEqual(link_skill.main(["claude", "--root", str(root)]), 0)
            claude_dest = root / ".claude" / "skills" / "neuralfs"
            self.assertTrue((claude_dest / "SKILL.md").is_file())
            self.assertTrue(link_skill.is_link_or_junction(claude_dest))
            self.assertEqual((claude_dest / "../../../Documentation/agent-self-criticism-guide.md").resolve(), doc.resolve())
            self.assertEqual(link_skill.main(["claude", "--root", str(root)]), 0)

            # Removing bridge leaves canonical skill intact.
            self.assertEqual(link_skill.main(["claude", "--remove", "--root", str(root)]), 0)
            self.assertFalse(link_skill.path_exists_or_link(claude_dest))
            self.assertTrue((canonical / "SKILL.md").is_file())

            # Copy mode and cleanup.
            self.assertEqual(link_skill.main(["windsurf", "--copy", "--root", str(root)]), 0)
            windsurf_dest = root / ".windsurf" / "skills" / "neuralfs"
            self.assertTrue((windsurf_dest / "SKILL.md").is_file())
            self.assertFalse(link_skill.is_link_or_junction(windsurf_dest))
            self.assertEqual(link_skill.main(["windsurf", "--remove", "--root", str(root)]), 0)
            self.assertFalse(windsurf_dest.exists())

            # Safety: refuse to overwrite or remove unrelated directory without --force.
            unrelated = root / ".claude" / "skills" / "neuralfs"
            unrelated.mkdir(parents=True)
            (unrelated / "notes.txt").write_text("keep", encoding="utf-8")
            self.assertEqual(link_skill.main(["claude", "--root", str(root)]), 1)
            self.assertEqual(link_skill.main(["claude", "--remove", "--root", str(root)]), 1)
            self.assertTrue((unrelated / "notes.txt").is_file())
            self.assertEqual(link_skill.main(["claude", "--remove", "--force", "--root", str(root)]), 0)
            self.assertFalse(unrelated.exists())

    def test_link_skill_preserves_modified_and_unrecognized_copies(self):
        helper = load_link_skill_module()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / helper.SKILL_REL_PATH
            (source / "references").mkdir(parents=True)
            (source / "SKILL.md").write_text("---\nname: neuralfs\n---\n", encoding="utf-8")
            (source / "references/guide.md").write_bytes(b"original")
            for name, contents in [("notes.txt", b"mine"), ("references/guide.md", b"modified"),
                                   ("SKILL.md", b"name: neuralfs-other")]:
                with self.subTest(name=name):
                    dest = root / Path(name).stem
                    helper.create_bridge(source, dest, copy=True)
                    (dest / name).write_bytes(contents)
                    with self.assertRaisesRegex(ValueError, "unchanged copy"):
                        helper.remove_bridge(source, dest)
                    self.assertEqual((dest / name).read_bytes(), contents)

            dest = root / "exact"
            helper.create_bridge(source, dest, copy=True)
            helper.remove_bridge(source, dest)
            self.assertFalse(dest.exists())

    def test_link_skill_protects_the_canonical_tree(self):
        link_skill = load_link_skill_module()
        with tempfile.TemporaryDirectory() as tmp:
            canonical = Path(tmp) / ".agents" / "skills" / "neuralfs"
            canonical.mkdir(parents=True)
            skill_file = canonical / "SKILL.md"
            skill_file.write_text("---\nname: neuralfs\n---\n", encoding="utf-8")
            for dest in (canonical, canonical.parent, canonical / "nested"):
                with self.subTest(dest=dest):
                    with self.assertRaisesRegex(ValueError, "overlaps the canonical source"):
                        link_skill.create_bridge(canonical, dest, copy=True, force=True)
                    for force in (False, True):
                        with self.assertRaisesRegex(ValueError, "overlaps the canonical source"):
                            link_skill.remove_bridge(canonical, dest, force=force)
                    self.assertTrue(skill_file.is_file())

    def test_link_skill_checks_broken_bridge_targets(self):
        link_skill = load_link_skill_module()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            canonical = root / "canonical"
            unrelated = root / "unrelated"
            for target in (canonical, unrelated):
                target.mkdir()
                (target / "SKILL.md").write_text("---\nname: neuralfs\n---\n", encoding="utf-8")
            bridge = root / "bridge"
            other_link = root / "other-link"
            link_skill.create_bridge(canonical, bridge)
            link_skill.create_bridge(unrelated, other_link)
            canonical.rename(root / "old-canonical")
            unrelated.rename(root / "old-unrelated")

            with self.assertRaisesRegex(ValueError, "not a recognized NeuralFS skill bridge"):
                link_skill.remove_bridge(canonical, other_link)
            self.assertTrue(link_skill.is_link_or_junction(other_link))
            link_skill.remove_bridge(canonical, other_link, force=True)
            link_skill.remove_bridge(canonical, bridge)
            self.assertFalse(link_skill.path_exists_or_link(bridge))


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

    def workflow_versions(self, slug, *references):
        skill_references = AGENT_SKILL_PATH.parent / "references"
        skill = "\n".join((skill_references / name).read_text(encoding="utf-8") for name in references)
        return (skill, self.roomodes_by_slug[slug], self.opencode_by_slug[slug])

    def test_collaborative_editing_approves_the_chat_draft_before_writing_files(self):
        slug = "single-fsif-mission-editing-agent"
        for prompt in self.workflow_versions(slug, "standalone-editing.md"):
            self.assertIn("draft the plan in chat", prompt.casefold())
            self.assertIn("After the user approves, save the approved plan before editing the source.", prompt)
            self.assertNotIn("may be implemented directly", prompt)

    def test_authors_share_scenario_and_mission_verification_instructions(self):
        for slug, role in (("fsif-fcif-writing-agent", "campaign-writing.md"),
                           ("single-fsif-mission-editing-agent", "standalone-editing.md")):
            for prompt in self.workflow_versions(slug, role, "fsif-fcif.md"):
                with self.subTest(role=role):
                    self.assertIn(".playtest.yaml", prompt)
                    self.assertIn("Documentation/runtime-playtesting.md#author-a-scenario", prompt)
                    self.assertIn("visually check every briefing stage in fso", prompt.casefold())
                    self.assertIn("Reserve generated-file inspection for focused post-flight diagnosis.", prompt)

    def test_runtime_prompts_use_the_same_preflight_inflight_and_repair_workflow(self):
        slug = "runtime-playtesting-agent"
        short_prompt = (REPO_ROOT / "VS Code prompts/runtime playtesting agent.txt").read_text(encoding="utf-8")
        prompts = self.workflow_versions(slug, "runtime-playtesting.md")
        for prompt in (*prompts, short_prompt):
            self.assertIn("pass the requested case and optional scenario to start_campaign", prompt.replace("`", ""))
            self.assertIn("Observe only. The runner launches each sortie", prompt)
        for prompt in prompts:
            for marker in ("fresh pilot chat", "sole preflight reading", "launch_ready", "briefing_id",
                           "stop field", "Mission time advances while the agent thinks or waits for approval",
                           "verify_adjacent_case", "apply_verified_repair"):
                with self.subTest(marker=marker):
                    self.assertIn(marker, prompt.replace("`", ""))
        included_guide = "{file:./Documentation/playtest-cockpit.md}"
        self.assertEqual(self.roomodes_by_slug[slug].strip(),
                         self.opencode_by_slug[slug].removesuffix(included_guide).strip())

    def test_editor_prompts_use_checkout_relative_paths(self):
        for prompt in (*self.roomodes_by_slug.values(), *self.opencode_by_slug.values()):
            self.assertNotIn("intented", prompt)
            self.assertNotRegex(prompt, r"""['"`]/(?:Documentation|FSIF_to_FS2_Converter|FCIF_to_FC2_Converter|<campaign_folder>)/""")

    def test_creative_agent_uses_the_canonical_mission_design_path(self):
        slug = "freespace-creative-writing-agent"
        design = AGENT_SKILL_PATH.parent / "references" / "design.md"
        for prompt in (design.read_text(encoding="utf-8"), self.roomodes_by_slug[slug],
                       self.opencode_by_slug[slug]):
            self.assertIn("Detailed_Mission_Design_Documents/Act_<n>/", prompt)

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
        design_text = (AGENT_SKILL_PATH.parent / "references" / "design.md").read_text(encoding="utf-8")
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


class DocumentationAndExampleTests(unittest.TestCase):
    def test_advanced_validator_example_runs_from_checkout_root(self):
        readme = REPO_ROOT / "FSIF_to_FS2_Converter/Advanced_SEXP_Validator/README and Documentation.md"
        example = re.search(r"```python\n(.*?)\n```", readme.read_text(encoding="utf-8"), re.S)
        self.assertIsNotNone(example)
        result = subprocess.run([sys.executable, "-c", example.group(1)], cwd=REPO_ROOT,
                                stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "SEXP is valid!")

    def test_documentation_links_resolve_inside_checkout(self):
        docs = [REPO_ROOT / "README.md", REPO_ROOT / "developer_setup.md",
                *sorted((REPO_ROOT / "Documentation").rglob("*.md"))]
        for doc in docs:
            markdown = CODE_FENCE.sub("", doc.read_text(encoding="utf-8"))
            targets = [target for _, target in markdown_links(markdown)]
            targets.extend(delimited or bare for delimited, bare in MARKDOWN_DEFINITION.findall(markdown))
            targets.extend(HTML_LINK.findall(markdown))
            for target in targets:
                url = urlsplit(target)
                with self.subTest(doc=doc.relative_to(REPO_ROOT), target=target):
                    self.assertNotEqual(url.scheme, "file", "Use a repository-relative path")
                    if url.scheme in ("http", "https"):
                        self.assertTrue(url.netloc, "A web link requires a host")
                    if url.scheme or url.netloc:
                        continue
                    relative = unquote(url.path)
                    base = REPO_ROOT if relative.startswith("/") else doc.parent
                    path = (base / relative.lstrip("/")).resolve() if relative else doc
                    self.assertTrue(path.is_relative_to(REPO_ROOT), "Link leaves the checkout")
                    self.assertTrue(path.exists(), f"Missing target {path}")
                    if url.fragment and path.suffix.casefold() == ".md":
                        frag = unquote(url.fragment)
                        self.assertIn(frag, heading_anchors(path.read_text(encoding="utf-8")))

    def test_example_missions_campaigns_and_stories_validate(self):
        validators = {
            ".fsif": ("FSIF_to_FS2_Converter.fsif_to_fs2", "--validate-only"),
            ".fcif": ("FCIF_to_FC2_Converter.fcif_to_fc2", "--validate-only"),
            ".txt": ("Fiction_Viewer_Validator.fiction_viewer_validator",),
        }
        sic = REPO_ROOT / "Ships_in_Company/fsif"
        balance = "Mission balance may be lopsided:"
        def detached(name):
            return f"Standalone ship '{name}' has a wing-member-style name (prefix '{name.split()[0]}')."

        expected_warnings = {
            sic / "sic_1_4.fsif": [balance],
            sic / "sic_2_2.fsif": [detached("Gamma 4")],
            sic / "sic_2_3.fsif": [balance],
            sic / "sic_3_1.fsif": [
                "Friendly ship 'Sounder' has cargo defined ('Survey crew')",
                "Mission has 2 potentially important larger-than-fighter/bomber ship(s) "
                "(Sounder (GTT Elysium), Lamia (SC Lilith))",
                balance,
            ],
            sic / "sic_3_2.fsif": [balance],
            sic / "sic_3_3.fsif": [detached(f"{wing} {i}") for wing, count in
                                    (("Beta", 3), ("Gamma", 4)) for i in range(1, count + 1)],
        }
        report_dir = tempfile.TemporaryDirectory()
        self.addCleanup(report_dir.cleanup)
        report = Path(report_dir.name) / "diagnostics.json"
        expected_records = {
            "sic_1_4": [("MISSION_BALANCE", ("mission",))],
            "sic_2_2": [("STANDALONE_WING_MEMBER_NAME", ("Gamma 4",))],
            "sic_2_3": [("MISSION_BALANCE", ("mission",))],
            "sic_3_1": [("MISSION_BALANCE", ("mission",)), ("FRIENDLY_CARGO_HIDDEN", ("Sounder",)),
                        ("MISSING_ESCORT_LISTING", ("Sounder", "Lamia"))],
            "sic_3_2": [("MISSION_BALANCE", ("mission",))],
            "sic_3_3": [("STANDALONE_WING_MEMBER_NAME", (f"{wing} {i}",))
                        for wing, count in (("Beta", 3), ("Gamma", 4)) for i in range(1, count + 1)],
        }
        for folder in ("Ships_in_Company", "Vega_Requiem", "missions", "campaigns"):
            for source in sorted((REPO_ROOT / folder).rglob("*")):
                if source.suffix not in (".fsif", ".fcif") and not source.name.endswith("_story.txt"):
                    continue
                with self.subTest(example=source.relative_to(REPO_ROOT)):
                    module, *flags = validators[source.suffix]
                    if source.parent == sic:
                        flags.extend(["--diagnostics-json", str(report)])
                    result = subprocess.run(
                        [sys.executable, "-m", module, str(source), *flags],
                        cwd=REPO_ROOT, env={**os.environ, "PYTHONIOENCODING": "utf-8"},
                        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                        encoding="utf-8", timeout=60,
                    )
                    self.assertEqual(result.returncode, 0, result.stdout)
                    if source.parent == sic:
                        data = json.loads(report.read_text(encoding="utf-8"))
                        self.assertCountEqual([(d["code"], tuple(d["subjects"])) for d in data["diagnostics"]],
                                              expected_records.get(source.stem, []))
                    self.assertNotIn("Remove whitespace before '$}'", result.stdout)
                    # The FCIF feature showcase uses deliberately minimal missions and placeholder slots.
                    # Vega Requiem's balance and naming advisories are outside this clean-run check.
                    if folder in ("Ships_in_Company", "missions") or source.suffix == ".txt":
                        self.check_warnings(result.stdout, expected_warnings.get(source, []))

    def check_warnings(self, output, expected):
        self.assertEqual(output.count("[WARNING]"), int(bool(expected)), output)
        if expected:
            self.assertIn(f"[WARNING] [Validator] Warnings ({len(expected)}):", output)
            bullets = [line[4:] for line in output.splitlines() if line.startswith("  - ")]
            self.assertEqual(len(bullets), len(expected), output)
            for subject in expected:
                self.assertEqual(sum(b.startswith(subject) for b in bullets), 1, output)

    def test_unexpected_warning_bullets_fail(self):
        for extra in ("New warning", "Known warning"):
            with self.assertRaises(AssertionError):
                self.check_warnings("[WARNING] [Validator] Warnings (1):\n  - Known warning\n  - " + extra,
                                    ["Known warning"])


if __name__ == "__main__":
    unittest.main()
