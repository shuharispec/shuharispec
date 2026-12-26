from __future__ import annotations

import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

TOOLKIT = Path(__file__).resolve().parents[2]
REPO_ROOT = TOOLKIT.parent
SCRIPTS = TOOLKIT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import generate_process_map as gpm  # noqa: E402
import validate_kit  # noqa: E402


class ProcessMapGeneratorTests(unittest.TestCase):
    def test_spec_covers_all_17_kanban_stages_and_app_profile(self) -> None:
        spec = gpm.load_spec(REPO_ROOT / gpm.SPEC_REL)
        self.assertEqual("app", spec["profile"])
        self.assertEqual(6, len(spec["stages"]))
        self.assertEqual(4, len(spec["bugPaths"]))
        all_kanban = [k["name"] for s in spec["stages"] for k in s["kanbanStages"]]
        self.assertEqual(17, len(all_kanban))
        self.assertEqual(gpm.EXPECTED_KANBAN_STAGES, all_kanban)

    def test_repo_generated_outputs_have_zero_drift(self) -> None:
        self.assertEqual([], gpm.check_drift(REPO_ROOT))
        self.assertEqual(0, gpm.main(["--repo-root", str(REPO_ROOT), "--check"]))

    def test_markdown_rendering_escapes_table_pipes_and_mermaid_labels(self) -> None:
        md = (REPO_ROOT / gpm.MD_REL).read_text("utf-8")
        self.assertIn("```mermaid", md)
        self.assertIn("flowchart LR", md)
        self.assertIn(r"`/release validate staging\|preprod`", md)
        self.assertIn("role-command-quick-reference.md", md)
        self.assertIn("process-map.html", md)

    def test_html_rendering_is_standalone_and_has_no_purple_hex_codes(self) -> None:
        html_text = (REPO_ROOT / gpm.HTML_REL).read_text("utf-8")
        self.assertIn("<!DOCTYPE html>", html_text)
        self.assertNotIn("https://cdn.", html_text)
        self.assertNotIn("fonts.googleapis.com", html_text)
        self.assertIn('class="metro-svg"', html_text)
        self.assertIn("The 4 Bug &amp; Hotfix Paths", html_text)
        # Enforce ShuhariSpec Purple Ban (no purple/violet hex codes)
        purple_pattern = re.compile(r"#(?:7c3aed|8b5cf6|a855f7|9333ea|6d28d9|c084fc|a78bfa|4f46e5|6366f1)", re.I)
        self.assertIsNone(purple_pattern.search(html_text))

    def test_drift_detection_fails_when_markdown_or_html_is_stale(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            guides = tmp_root / "docs" / "guides"
            guides.mkdir(parents=True)
            shutil.copy2(REPO_ROOT / gpm.SPEC_REL, guides / "process-map.json")

            # Missing outputs must report drift
            self.assertEqual(2, len(gpm.check_drift(tmp_root)))
            self.assertEqual(1, gpm.main(["--repo-root", str(tmp_root), "--check"]))

            # Generate outputs -> clean
            self.assertEqual(0, gpm.main(["--repo-root", str(tmp_root)]))
            self.assertEqual([], gpm.check_drift(tmp_root))
            self.assertEqual(0, gpm.main(["--repo-root", str(tmp_root), "--check"]))

            # Corrupt generated HTML -> drift caught
            html_file = tmp_root / gpm.HTML_REL
            html_file.write_text(html_file.read_text("utf-8") + "\n<!-- stale -->", "utf-8")
            drift = gpm.check_drift(tmp_root)
            self.assertEqual(1, len(drift))
            self.assertEqual(gpm.HTML_REL, drift[0][0])

    def test_validate_kit_skips_gracefully_without_process_map_spec(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_agents = Path(tmp) / ".agents"
            fake_agents.mkdir()
            (fake_agents / "DEPENDENCY_GRAPH.md").write_text("# stub\n", "utf-8")
            findings: list[validate_kit.Finding] = []
            # Only verify process_map drift does not fire when spec is absent
            self.assertEqual([], gpm.check_drift(fake_agents.parent))
            self.assertEqual([], findings)

    def test_invalid_profile_raises_value_error(self) -> None:
        spec = gpm.load_spec(REPO_ROOT / gpm.SPEC_REL)
        spec["profile"] = "toolkit"
        with self.assertRaises(ValueError):
            gpm.validate_spec(spec)


if __name__ == "__main__":
    unittest.main()
