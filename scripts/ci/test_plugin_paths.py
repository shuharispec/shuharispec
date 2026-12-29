#!/usr/bin/env python3
"""Unit tests for scripts/ci/check_plugin_paths.py."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_plugin_paths  # noqa: E402


class CheckPluginPathsTests(unittest.TestCase):
    def test_repo_skills_pass_packaged_plugin_check(self) -> None:
        repo_root = Path(__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory(prefix="shuharispec-test-pkg-") as tmp:
            packaged = check_plugin_paths.build_packaged_antigravity_plugin(repo_root, Path(tmp))
            errors = check_plugin_paths.collect_skill_path_errors(repo_root, packaged)
            self.assertEqual([], errors)

    def test_detects_forbidden_and_missing_paths(self) -> None:
        with tempfile.TemporaryDirectory(prefix="shuharispec-neg-") as tmp:
            root = Path(tmp)
            skill_dir = root / "kit" / "skills" / "demo"
            skill_dir.mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text(
                "Run `python .agents/skills/demo/scripts/x.py` and `node <plugin-root>/bin/missing.js`.\n",
                encoding="utf-8",
            )
            packaged = root / "packaged"
            packaged.mkdir()
            errors = check_plugin_paths.collect_skill_path_errors(root, packaged)
            self.assertEqual(2, len(errors))
            self.assertIn("hardcoded_agents_kit_path", errors[0])
            self.assertIn("missing_packaged_path", errors[1])


if __name__ == "__main__":
    unittest.main()
