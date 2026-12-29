#!/usr/bin/env python3
"""Unit tests for bootstrap_repo.py (GitLab Kanban repo bootstrapper)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from bootstrap_repo import (
    KANBAN_INCLUDE_PATH,
    audit_repo,
    inject_gitlab_ci_include,
    main,
    render_kanban_sync_ci,
    resolve_source_root,
    sync_managed_files,
)


SOURCE_ROOT = Path(__file__).resolve().parents[4]


def _make_git_dir(root: Path) -> Path:
    (root / ".git").mkdir(parents=True, exist_ok=True)
    return root


class TestInjectGitLabCiInclude(unittest.TestCase):
    def test_creates_minimal_ci_when_missing(self) -> None:
        content, changed = inject_gitlab_ci_include(None)
        self.assertTrue(changed)
        self.assertIn(f"local: '{KANBAN_INCLUDE_PATH}'", content)
        self.assertTrue(content.startswith("include:\n"))

    def test_idempotent_when_already_included(self) -> None:
        existing = "include:\n  - local: '/.gitlab/kanban-sync.yml'\n\nstages:\n  - build\n"
        content, changed = inject_gitlab_ci_include(existing)
        self.assertFalse(changed)
        self.assertEqual(content, existing)

    def test_prepends_include_preserving_existing_stages_and_jobs(self) -> None:
        existing = "stages:\n  - build\n  - test\n\nbuild_job:\n  stage: build\n  script:\n    - dotnet build\n"
        content, changed = inject_gitlab_ci_include(existing)
        self.assertTrue(changed)
        self.assertIn(f"local: '{KANBAN_INCLUDE_PATH}'", content)
        self.assertIn("stages:\n  - build\n  - test", content)
        self.assertIn("dotnet build", content)

    def test_appends_to_existing_include_list(self) -> None:
        existing = "include:\n  - local: '/.gitlab/build.yml'\n\nstages:\n  - build\n"
        content, changed = inject_gitlab_ci_include(existing)
        self.assertTrue(changed)
        self.assertIn("local: '/.gitlab/build.yml'", content)
        self.assertIn(f"local: '{KANBAN_INCLUDE_PATH}'", content)

    def test_converts_single_string_include_to_list(self) -> None:
        existing = "include: '/.gitlab/base.yml'\n\nstages:\n  - test\n"
        content, changed = inject_gitlab_ci_include(existing)
        self.assertTrue(changed)
        self.assertIn("  - '/.gitlab/base.yml'", content)
        self.assertIn(f"  - local: '{KANBAN_INCLUDE_PATH}'", content)

    def test_converts_mapping_include_to_list(self) -> None:
        existing = "include:\n  local: '/.gitlab/base.yml'\n\nstages:\n  - test\n"
        content, changed = inject_gitlab_ci_include(existing)
        self.assertTrue(changed)
        self.assertIn("  - local: '/.gitlab/base.yml'", content)
        self.assertIn(f"  - local: '{KANBAN_INCLUDE_PATH}'", content)


class TestSyncManagedFiles(unittest.TestCase):
    def test_fresh_repo_and_idempotent_rerun(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = _make_git_dir(Path(tmp))
            first = dict(sync_managed_files(SOURCE_ROOT, target))
            self.assertEqual(first["scripts/ci/sync_kanban.py"], "CREATE")
            self.assertEqual(first[".githooks/commit-msg"], "CREATE")
            self.assertEqual(first[".gitlab/kanban-sync.yml"], "CREATE")
            self.assertEqual(first[".gitlab-ci.yml"], "CREATE")
            self.assertEqual(first["docs/specs/README.md"], "CREATE")
            self.assertEqual(first["docs/features/README.md"], "CREATE")
            self.assertEqual(first[".agents/kaizen-config.json"], "CREATE")
            self.assertIn("stage: .pre", (target / ".gitlab/kanban-sync.yml").read_text(encoding="utf-8"))

            second = dict(sync_managed_files(SOURCE_ROOT, target))
            self.assertTrue(all(status == "SKIP" for status in second.values()), second)

    def test_conflict_and_force_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = _make_git_dir(Path(tmp))
            sync_managed_files(SOURCE_ROOT, target)
            (target / "scripts/ci/sync_kanban.py").write_text("# modified locally\n", encoding="utf-8")

            without_force = dict(sync_managed_files(SOURCE_ROOT, target, force=False))
            self.assertTrue(without_force["scripts/ci/sync_kanban.py"].startswith("CONFLICT"))

            with_force = dict(sync_managed_files(SOURCE_ROOT, target, force=True))
            self.assertEqual(with_force["scripts/ci/sync_kanban.py"], "UPDATE")

    def test_dry_run_makes_no_writes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = _make_git_dir(Path(tmp))
            results = dict(sync_managed_files(SOURCE_ROOT, target, dry_run=True))
            self.assertEqual(results[".gitlab-ci.yml"], "CREATE")
            self.assertFalse((target / ".gitlab-ci.yml").exists())
            self.assertFalse((target / "scripts/ci/sync_kanban.py").exists())

    def test_cli_rejects_non_git_directory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            rc = main([tmp, "--dry-run"])
            self.assertEqual(rc, 1)

    def test_parameterizes_ci_from_project_config(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = _make_git_dir(Path(tmp))
            cfg_dir = target / ".agents"
            cfg_dir.mkdir(parents=True, exist_ok=True)
            (cfg_dir / "project-config.json").write_text(
                '{"profile":"toolkit","kanban":{"provider":"gitlab"},"git":{"branches":{"integration":"develop","staging":"main"}}}',
                encoding="utf-8",
            )
            sync_managed_files(SOURCE_ROOT, target)
            ci_text = (target / ".gitlab/kanban-sync.yml").read_text(encoding="utf-8")
            self.assertIn('KANBAN_PROFILE: "toolkit"', ci_text)
            self.assertIn('KANBAN_DEV_BRANCH: "develop"', ci_text)
            self.assertIn('$CI_COMMIT_BRANCH == "develop"', ci_text)

    def test_skips_cleanly_for_non_gitlab_provider(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = _make_git_dir(Path(tmp))
            cfg_dir = target / ".agents"
            cfg_dir.mkdir(parents=True, exist_ok=True)
            (cfg_dir / "project-config.json").write_text(
                '{"kanban":{"provider":"github"}}',
                encoding="utf-8",
            )
            results = dict(sync_managed_files(SOURCE_ROOT, target))
            self.assertEqual(results, {"kanban.provider": "SKIP (provider=github)"})
            self.assertFalse((target / ".gitlab/kanban-sync.yml").exists())

    def test_audit_repo_is_read_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = _make_git_dir(Path(tmp))
            report = audit_repo(SOURCE_ROOT, target)
            self.assertEqual(report["provider"], "gitlab")
            self.assertFalse(report["skipped"])
            self.assertGreater(report["pendingCount"], 0)
            self.assertFalse((target / ".gitlab/kanban-sync.yml").exists())

    def test_resolve_source_root_in_repo_and_plugin_layouts(self) -> None:
        repo_script = SOURCE_ROOT / "kit/skills/gitlab-issues/scripts/bootstrap_repo.py"
        self.assertEqual(resolve_source_root(repo_script), SOURCE_ROOT.resolve())

        with tempfile.TemporaryDirectory() as tmp:
            plugin_root = Path(tmp) / "plugins" / "shuharispec"
            plugin_script = plugin_root / "skills/gitlab-issues/scripts/bootstrap_repo.py"
            plugin_script.parent.mkdir(parents=True, exist_ok=True)
            plugin_script.write_text("# stub\n", encoding="utf-8")
            sync_tpl = plugin_root / "scripts/ci/sync_kanban.py"
            sync_tpl.parent.mkdir(parents=True, exist_ok=True)
            sync_tpl.write_text("# stub\n", encoding="utf-8")
            self.assertEqual(resolve_source_root(plugin_script), plugin_root.resolve())

    def test_audit_and_sync_from_simulated_plugin_layout(self) -> None:
        import shutil
        import subprocess
        import sys

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            plugin_root = tmp_path / "plugins" / "shuharispec"
            skill_scripts = plugin_root / "skills/gitlab-issues/scripts"
            skill_scripts.mkdir(parents=True, exist_ok=True)
            for py_name in ("bootstrap_repo.py", "bootstrap_board.py", "gitlab_env.py"):
                shutil.copy2(
                    SOURCE_ROOT / "kit/skills/gitlab-issues/scripts" / py_name,
                    skill_scripts / py_name,
                )
            for rel in (
                "scripts/ci/sync_kanban.py",
                ".githooks/commit-msg",
                ".gitlab/issue_templates/Feature.md",
                ".gitlab/issue_templates/Bug.md",
                ".gitlab/issue_templates/Chore.md",
            ):
                dst = plugin_root / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(SOURCE_ROOT / rel, dst)

            target_repo = _make_git_dir(tmp_path / "clean-target")
            audit_proc = subprocess.run(
                [sys.executable, str(skill_scripts / "bootstrap_repo.py"), str(target_repo), "--audit", "--json"],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(audit_proc.returncode, 0, audit_proc.stderr)
            self.assertIn('"pendingCount": 10', audit_proc.stdout)

            sync_proc = subprocess.run(
                [sys.executable, str(skill_scripts / "bootstrap_repo.py"), str(target_repo)],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(sync_proc.returncode, 0, sync_proc.stderr)
            self.assertTrue((target_repo / "scripts/ci/sync_kanban.py").is_file())
            self.assertTrue((target_repo / ".githooks/commit-msg").is_file())
            self.assertTrue((target_repo / ".gitlab/issue_templates/Feature.md").is_file())


if __name__ == "__main__":
    unittest.main()
