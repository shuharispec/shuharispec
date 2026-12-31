import subprocess
import tempfile
import unittest
from pathlib import Path
import sys

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from trace_issue import trace_issue, verify_merged_into  # noqa: E402


def git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", *args],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    )


class TraceIssueTests(unittest.TestCase):
    def test_trace_detects_issue_across_local_dev_staging_preprod_and_prod(self):
        with tempfile.TemporaryDirectory(prefix="mk-trace-") as tmp:
            repo = Path(tmp)
            git(repo, "init", "-b", "main")
            git(repo, "config", "user.email", "test@example.com")
            git(repo, "config", "user.name", "Test User")

            (repo / "README.md").write_text("# init\n", encoding="utf-8")
            git(repo, "add", "README.md")
            git(repo, "commit", "-m", "chore: initial commit")
            git(repo, "tag", "v1.0.0")

            # Create dev branch and merge a feature commit for #42 into dev only
            git(repo, "checkout", "-b", "dev")
            git(repo, "checkout", "-b", "feature/42-demo")
            (repo / "feat.txt").write_text("hello\n", encoding="utf-8")
            git(repo, "add", "feat.txt")
            git(repo, "commit", "-m", "feat(#42): add demo feature")

            git(repo, "checkout", "dev")
            git(repo, "merge", "--no-ff", "feature/42-demo", "-m", "Merge feature/42-demo into dev")

            res = trace_issue(repo, "#42")
            self.assertEqual(len(res["commits"]), 2)
            self.assertIn("feature/42-demo", res["branches"])
            self.assertTrue(res["environments"]["Local"]["present"])
            self.assertTrue(res["environments"]["Dev"]["present"])
            self.assertFalse(res["environments"]["Staging"]["present"])
            self.assertFalse(res["environments"]["Prod"]["present"])

            # Promote to main (Staging) and tag v1.1.0-rc.1 (PreProd)
            git(repo, "checkout", "main")
            git(repo, "merge", "--no-ff", "feature/42-demo", "-m", "Merge feature/42-demo into main")
            git(repo, "tag", "v1.1.0-rc.1")

            res2 = trace_issue(repo, "42")
            self.assertTrue(res2["environments"]["Staging"]["present"])
            self.assertTrue(res2["environments"]["PreProd"]["present"])
            self.assertFalse(res2["environments"]["Prod"]["present"])

    def test_release_bump_commit_does_not_falsely_mark_unmerged_issue_as_released(self):
        with tempfile.TemporaryDirectory(prefix="mk-trace-release-guard-") as tmp:
            repo = Path(tmp)
            git(repo, "init", "-b", "main")
            git(repo, "config", "user.email", "test@example.com")
            git(repo, "config", "user.name", "Test User")

            (repo / "README.md").write_text("# init\n", encoding="utf-8")
            git(repo, "add", "README.md")
            git(repo, "commit", "-m", "chore: initial commit")
            git(repo, "tag", "v1.1.0")

            # Unmerged fix branch for #3
            git(repo, "checkout", "-b", "fix/3-bootstrap-templates")
            (repo / "fix.txt").write_text("fixed\n", encoding="utf-8")
            git(repo, "add", "fix.txt")
            git(repo, "commit", "-m", "fix(#3): package templates in plugin")

            # Release bump on main erroneously referencing #3 without merging fix/3
            git(repo, "checkout", "main")
            (repo / "VERSION").write_text("1.2.0\n", encoding="utf-8")
            git(repo, "add", "VERSION")
            git(repo, "commit", "-m", "chore(release): bump version to 1.2.0 (Refs #3)")
            git(repo, "tag", "v1.2.0")

            res = trace_issue(repo, "3")
            self.assertFalse(res["environments"]["Staging"]["present"])
            self.assertFalse(res["environments"]["Prod"]["present"])
            self.assertEqual(len(res["metadataCommits"]), 1)
            self.assertEqual(len(res["unmergedDeliveryCommits"]), 1)

            ver_unmerged = verify_merged_into(repo, "3", "main")
            self.assertFalse(ver_unmerged["ok"])
            self.assertEqual(len(ver_unmerged["unmergedCommits"]), 1)

            # Now merge fix/3 into main and re-verify
            git(repo, "merge", "--no-ff", "fix/3-bootstrap-templates", "-m", "Merge fix/3-bootstrap-templates into main")
            ver_merged = verify_merged_into(repo, "3", "main")
            self.assertTrue(ver_merged["ok"])
            self.assertEqual(len(ver_merged["unmergedCommits"]), 0)
            res_after = trace_issue(repo, "3")
            self.assertTrue(res_after["environments"]["Staging"]["present"])
            self.assertFalse(res_after["environments"]["Prod"]["present"])


if __name__ == "__main__":
    unittest.main()
