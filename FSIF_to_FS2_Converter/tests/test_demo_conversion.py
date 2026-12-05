"""End-to-end conversion tests for the standalone missions and both bundled campaigns."""

import tempfile
import unittest
from pathlib import Path

import yaml

from _fsif_test_helpers import REPO_ROOT, SilencedTestCase
from FSIF_to_FS2_Converter.fsif_to_fs2 import process_mission
from FCIF_to_FC2_Converter.fcif_to_fc2 import process_campaign


class DemoConversionTesting(SilencedTestCase):
    def test_demo_missions_conversion(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            for folder in ("missions", "campaigns", "Vega_Requiem"):
                paths = sorted((REPO_ROOT / folder).rglob("*.fsif"))
                self.assertTrue(paths, f"No missions found in {folder}")
                for source in paths:
                    with self.subTest(source=source.name):
                        output = Path(tmpdir) / source.with_suffix(".fs2").name
                        self.assertTrue(process_mission(source, output, {"enabled": True, "dry_run": True}))
                        self.assertTrue(output.is_file())

    def test_demo_campaigns_conversion(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            for folder in ("campaigns", "Vega_Requiem"):
                paths = sorted((REPO_ROOT / folder).rglob("*.fcif"))
                self.assertTrue(paths, f"No campaigns found in {folder}")
                for source in paths:
                    with self.subTest(source=source.name):
                        output = Path(tmpdir) / source.with_suffix(".fc2").name
                        self.assertTrue(process_campaign(source, output))
                        self.assertTrue(output.is_file())
                        entries = yaml.safe_load(source.read_text(encoding="utf-8"))["missions"]
                        bundled = {p.with_suffix(".fs2").name for p in (source.parent / "fsif").glob("*.fsif")}
                        missing = {entry["filename"] for entry in entries} - bundled
                        expected = {"demo_m05.fs2", "demo_m06.fs2"} if source.stem == "campaign_demo" else set()
                        self.assertEqual(missing, expected)


if __name__ == "__main__":
    unittest.main()
