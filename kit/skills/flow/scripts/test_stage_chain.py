import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
KIT_SCRIPTS_DIR = Path(__file__).resolve().parents[3] / "scripts"
for p in (SCRIPTS_DIR, KIT_SCRIPTS_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import generate_team_map as gtm  # noqa: E402
import stage_chain as sc  # noqa: E402


class StageChainTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _setup_team(self, users: list[dict], profile: str = "app") -> None:
        (self.repo / ".agents").mkdir(parents=True, exist_ok=True)
        (self.repo / ".agents" / "project-config.json").write_text(
            json.dumps({"schemaVersion": 1, "projectName": "demo", "profile": profile}),
            encoding="utf-8",
        )
        gtm.init_team_map(self.repo, project_name="demo")
        map_path = self.repo / gtm.TEAM_MAP_REL
        data = json.loads(map_path.read_text("utf-8"))
        data["users"] = users
        map_path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def test_scenario_1_upstream_jump_smart_collapse(self) -> None:
        self._setup_team(
            [
                {
                    "id": "wladimir",
                    "name": "Wladimir",
                    "kind": "internal",
                    "roles": ["PO", "TechLead", "Dev"],
                    "handles": {"gitlab": "@wlad"},
                }
            ],
            profile="toolkit",
        )
        res = sc.evaluate_chain(
            self.repo,
            "/dev start",
            issue_id=36,
            current_stage="Refin",
            needs_prototype=False,
            glab_handle="wlad",
        )
        self.assertTrue(res["allowed"])
        self.assertTrue(res["upstreamCollapsed"])
        self.assertNotIn("Prototype", res["intermediateStages"])
        self.assertIn("Prototype", res["skippedStages"])
        self.assertEqual(res["kpiAnchorStamps"], ["Development"])
        self.assertTrue(any("/estimates" in g for g in res["requiredGuards"]))
        self.assertIn("[Flow/Chain]", res["auditNoteDraft"])

    def test_scenario_2_downstream_dev_to_qa_with_verify_and_sync_guards(self) -> None:
        self._setup_team(
            [
                {
                    "id": "alice",
                    "name": "Alice",
                    "kind": "internal",
                    "roles": ["Dev", "QA"],
                    "handles": {"gitlab": "@alice"},
                }
            ],
            profile="app",
        )
        res = sc.evaluate_chain(
            self.repo,
            "qa start",
            issue_id=42,
            current_stage="Development",
            has_branch_commits=True,
            tests_passed=True,
            glab_handle="@alice",
        )
        self.assertTrue(res["allowed"])
        self.assertTrue(any("/dev check" in g for g in res["requiredGuards"]))
        self.assertTrue(any("/refin sync" in g for g in res["requiredGuards"]))
        self.assertIn("QABacklog", res["intermediateStages"])
        self.assertEqual(res["kpiAnchorStamps"], ["QA"])

        # Failing tests must halt at Development
        failed = sc.evaluate_chain(
            self.repo,
            "qa start",
            issue_id=42,
            current_stage="Development",
            has_branch_commits=True,
            tests_passed=False,
            glab_handle="@alice",
        )
        self.assertFalse(failed["allowed"])
        self.assertEqual(failed["pauseStage"], "Development")

    def test_scenario_3_unauthorized_jump_blocked_with_missing_roles_and_public_contacts(self) -> None:
        self._setup_team(
            [
                {
                    "id": "dev-only",
                    "name": "Dev Only",
                    "kind": "internal",
                    "roles": ["Dev"],
                    "handles": {"gitlab": "@devonly"},
                },
                {
                    "id": "qa-lead",
                    "name": "Maria QA",
                    "kind": "internal",
                    "roles": ["QA"],
                    "handles": {"gitlab": "@mariaqa"},
                },
                {
                    "id": "ops-lead",
                    "name": "Carlos Ops",
                    "kind": "internal",
                    "roles": ["DevOps"],
                    "handles": {"gitlab": "@carlosops"},
                },
            ]
        )
        # Ensure local PII contacts never leak into responsibleContacts
        (self.repo / gtm.LOCAL_CONTACTS_REL).write_text(
            json.dumps({"schemaVersion": 1, "users": {"qa-lead": {"phone": "+55 31 99999-0000"}}}),
            encoding="utf-8",
        )
        res = sc.evaluate_chain(
            self.repo,
            "/release staging",
            issue_id=36,
            current_stage="Development",
            has_branch_commits=True,
            glab_handle="devonly",
        )
        self.assertFalse(res["allowed"])
        self.assertEqual(res["reason"], "missing_role_ownership")
        self.assertEqual(res["missingRoles"], ["QA", "DevOps"])
        self.assertEqual(res["responsibleContacts"]["QA"][0]["id"], "qa-lead")
        self.assertNotIn("+55 31 99999-0000", json.dumps(res))

    def test_scenario_4_fail_closed_when_team_map_missing(self) -> None:
        res = sc.evaluate_chain(self.repo, "/dev start", issue_id=36, current_stage="Refin")
        self.assertFalse(res["allowed"])
        self.assertEqual(res["reason"], "team_map_missing")
        self.assertTrue(any("/team init" in b for b in res["blockers"]))

    def test_scenario_5_chain_safe_pause_on_missing_code_or_prototype(self) -> None:
        self._setup_team(
            [
                {
                    "id": "full-owner",
                    "name": "Full Owner",
                    "kind": "internal",
                    "roles": ["PO", "TechLead", "UX", "Dev", "QA", "DevOps"],
                    "handles": {"gitlab": "@full"},
                }
            ]
        )
        no_code = sc.evaluate_chain(
            self.repo,
            "/qa start",
            issue_id=36,
            current_stage="Refin",
            needs_prototype=False,
            has_branch_commits=False,
            glab_handle="full",
        )
        self.assertFalse(no_code["allowed"])
        self.assertEqual(no_code["reason"], "chain_safe_pause")
        self.assertEqual(no_code["pauseStage"], "Development")

        no_proto = sc.evaluate_chain(
            self.repo,
            "/dev start",
            issue_id=36,
            current_stage="Refin",
            needs_prototype=True,
            has_prototype=False,
            glab_handle="full",
        )
        self.assertFalse(no_proto["allowed"])
        self.assertEqual(no_proto["pauseStage"], "Prototype")

    def test_kpi_anchor_stamping_across_refin_and_done(self) -> None:
        self._setup_team(
            [
                {
                    "id": "solo",
                    "name": "Solo",
                    "kind": "internal",
                    "roles": ["Business", "PO", "TechLead", "Dev", "QA", "DevOps"],
                    "handles": {"gitlab": "@solo"},
                }
            ]
        )
        res = sc.evaluate_chain(
            self.repo,
            "/release staging",
            issue_id=10,
            current_stage="Open",
            needs_prototype=False,
            has_branch_commits=True,
            glab_handle="solo",
        )
        self.assertTrue(res["allowed"])
        self.assertEqual(res["kpiAnchorStamps"], ["Refin", "Done", "StagingBacklog"])

    def test_backward_transition_blocked(self) -> None:
        res = sc.evaluate_chain(self.repo, "/refin start", issue_id=10, current_stage="QA")
        self.assertFalse(res["allowed"])
        self.assertEqual(res["reason"], "backward_transition_blocked")

    def test_needs_prototype_metadata_ignores_inline_prose_and_skips_past_prototype(self) -> None:
        desc = (
            "## Context & References\n"
            "- **Needs Prototype:** `false` (CLI only)\n\n"
            "## Business Rules\n"
            "- When `needs-prototype: true` without prototype, pause.\n"
        )
        self.assertIs(sc.parse_needs_prototype_from_markdown(desc), False)
        self.assertIs(sc.parse_needs_prototype_from_markdown("needs-prototype: true\n"), True)

        # Already past Prototype (QA -> StagingBacklog) must NEVER pause at Prototype
        self._setup_team(
            [
                {
                    "id": "qa-ops",
                    "name": "QA Ops",
                    "kind": "internal",
                    "roles": ["QA", "DevOps"],
                    "handles": {"gitlab": "@qaops"},
                }
            ],
            profile="toolkit",
        )
        res = sc.evaluate_chain(
            self.repo,
            "release staging",
            issue_id=36,
            current_stage="QA",
            needs_prototype=True,
            has_prototype=False,
            glab_handle="qaops",
        )
        self.assertTrue(res["allowed"])
        self.assertIsNone(res["pauseStage"])
        self.assertEqual(res["kpiAnchorStamps"], ["Done", "StagingBacklog"])

    def test_plugin_mode_standalone_without_generate_team_map(self) -> None:
        """Simulate running stage_chain.py from global plugin dir against a downstream repo with no kit/scripts."""
        plugin_tmp = tempfile.TemporaryDirectory()
        self.addCleanup(plugin_tmp.cleanup)
        isolated_script = Path(plugin_tmp.name) / "plugins" / "shuharispec" / "skills" / "flow" / "scripts" / "stage_chain.py"
        isolated_script.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(SCRIPTS_DIR / "stage_chain.py", isolated_script)

        # Downstream repo has ONLY .agents/team-map.json and .agents/project-config.json
        self._setup_team(
            [
                {
                    "id": "downstream-user",
                    "name": "Downstream Dev",
                    "kind": "internal",
                    "roles": ["PO", "TechLead", "Dev"],
                    "handles": {"gitlab": "@ddev"},
                }
            ],
            profile="app",
        )
        proc = subprocess.run(
            [
                sys.executable,
                str(isolated_script),
                "--repo",
                str(self.repo),
                "--issue",
                "99",
                "--target-cmd",
                "dev start",
                "--current-stage",
                "Refin",
                "--user",
                "downstream-user",
                "--needs-prototype",
                "false",
                "--json",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr + proc.stdout)
        payload = json.loads(proc.stdout)
        self.assertTrue(payload["allowed"])
        self.assertEqual(payload["actor"]["id"], "downstream-user")
        self.assertTrue(payload["upstreamCollapsed"])

    def test_release_chain_blocks_when_delivery_commit_not_merged_into_main(self) -> None:
        self._setup_team(
            [
                {
                    "id": "rel-owner",
                    "name": "Release Owner",
                    "kind": "internal",
                    "roles": ["PO", "Business", "QA", "DevOps"],
                    "handles": {"gitlab": "@relowner"},
                }
            ],
            profile="toolkit",
        )
        subprocess.run(["git", "init", "-b", "main"], cwd=self.repo, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=self.repo, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Tester"], cwd=self.repo, check=True, capture_output=True)
        (self.repo / "README.md").write_text("init\n", encoding="utf-8")
        subprocess.run(["git", "add", "README.md"], cwd=self.repo, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "chore: init"], cwd=self.repo, check=True, capture_output=True)

        # Create unmerged fix/3 branch
        subprocess.run(["git", "checkout", "-b", "fix/3-demo"], cwd=self.repo, check=True, capture_output=True)
        (self.repo / "fix.txt").write_text("fix\n", encoding="utf-8")
        subprocess.run(["git", "add", "fix.txt"], cwd=self.repo, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "fix(#3): unmerged change"], cwd=self.repo, check=True, capture_output=True)

        # Return to main with only a release bump referencing #3
        subprocess.run(["git", "checkout", "main"], cwd=self.repo, check=True, capture_output=True)
        (self.repo / "VERSION").write_text("1.2.0\n", encoding="utf-8")
        subprocess.run(["git", "add", "VERSION"], cwd=self.repo, check=True, capture_output=True)
        subprocess.run(
            ["git", "commit", "-m", "chore(release): bump version to 1.2.0 (Refs #3)"],
            cwd=self.repo,
            check=True,
            capture_output=True,
        )

        blocked = sc.evaluate_chain(
            self.repo,
            "release prod",
            issue_id=3,
            current_stage="Done",
            glab_handle="relowner",
        )
        self.assertFalse(blocked["allowed"])
        self.assertEqual(blocked["reason"], "chain_safe_pause")
        self.assertEqual(blocked["pauseStage"], "StagingBacklog")

        # Once fix/3 is merged into main, release chain is allowed
        subprocess.run(
            ["git", "merge", "--no-ff", "fix/3-demo", "-m", "Merge fix/3-demo into main"],
            cwd=self.repo,
            check=True,
            capture_output=True,
        )
        allowed = sc.evaluate_chain(
            self.repo,
            "release prod",
            issue_id=3,
            current_stage="Done",
            glab_handle="relowner",
        )
        self.assertTrue(allowed["allowed"])
        self.assertTrue(any("trace_issue.py --verify-merged" in g for g in allowed["requiredGuards"]))


if __name__ == "__main__":
    unittest.main()
