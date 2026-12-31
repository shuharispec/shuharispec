#!/usr/bin/env python3
"""Unit tests for dual-profile GitLab CI Kanban sync decision and monotonic label logic."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sync_kanban  # noqa: E402


class TestSyncKanban(unittest.TestCase):
    def test_upstream_refin_push_and_merge(self) -> None:
        push_action = sync_kanban.decide_action({"CI_COMMIT_BRANCH": "refin/4-api-contract"})
        self.assertEqual(push_action["mode"], "issue")
        self.assertEqual(push_action["issue_id"], 4)
        self.assertEqual(push_action["target_stage"], "Refin")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            spec = root / "docs" / "specs" / "issue-4.md"
            spec.parent.mkdir(parents=True)
            spec.write_text("---\nneeds-prototype: true\n---\n# Spec\n", encoding="utf-8")

            merge_proto = sync_kanban.decide_action(
                {
                    "CI_COMMIT_BRANCH": "main",
                    "CI_DEFAULT_BRANCH": "main",
                    "CI_COMMIT_MESSAGE": "Merge branch 'refin/4-api-contract' into 'main'",
                },
                repo_root=root,
            )
            self.assertEqual(merge_proto["target_stage"], "ProtBacklog")

            spec.write_text("# Spec without prototype\n", encoding="utf-8")
            merge_dev = sync_kanban.decide_action(
                {
                    "CI_COMMIT_BRANCH": "main",
                    "CI_DEFAULT_BRANCH": "main",
                    "CI_COMMIT_MESSAGE": "Merge branch 'refin/4-api-contract' into 'main'",
                },
                repo_root=root,
            )
            self.assertEqual(merge_dev["target_stage"], "DevBacklog")

    def test_app_profile_dev_and_selective_staging_promotion(self) -> None:
        # In `app` profile (default), Ready MR stays in Development until merged into `dev`
        ready_mr_app = sync_kanban.decide_action(
            {
                "KANBAN_PROFILE": "app",
                "CI_PIPELINE_SOURCE": "merge_request_event",
                "CI_MERGE_REQUEST_SOURCE_BRANCH_NAME": "feature/43-pause-campaign",
                "CI_MERGE_REQUEST_TITLE": "feat(#43): pause campaign",
            }
        )
        self.assertIsNone(ready_mr_app)

        # Merge into `dev` moves feature -> QABacklog and also transitions referenced QA bugs (`Refs #50`)
        dev_actions = sync_kanban.decide_actions(
            {
                "KANBAN_PROFILE": "app",
                "CI_COMMIT_BRANCH": "dev",
                "CI_DEFAULT_BRANCH": "main",
                "CI_COMMIT_MESSAGE": "Merge branch 'feature/42-budget' into 'dev'\n\nRefs #50",
            }
        )
        self.assertEqual(len(dev_actions), 2)
        self.assertEqual(dev_actions[0]["issue_id"], 42)
        self.assertEqual(dev_actions[0]["target_stage"], "QABacklog")
        self.assertEqual(dev_actions[1]["issue_id"], 50)
        self.assertEqual(dev_actions[1]["target_stage"], "QABacklog")

        # Selective promotion of approved feature/43 into `main` -> StagingBacklog
        staging_action = sync_kanban.decide_action(
            {
                "KANBAN_PROFILE": "app",
                "CI_COMMIT_BRANCH": "main",
                "CI_DEFAULT_BRANCH": "main",
                "CI_COMMIT_MESSAGE": "Merge branch 'feature/43-pause-campaign' into 'main'",
            }
        )
        self.assertEqual(staging_action["issue_id"], 43)
        self.assertEqual(staging_action["target_stage"], "StagingBacklog")

    def test_toolkit_profile_single_branch_events(self) -> None:
        proto_push = sync_kanban.decide_action(
            {"KANBAN_PROFILE": "toolkit", "CI_COMMIT_BRANCH": "proto/6-partner-ui"}
        )
        self.assertEqual(proto_push["target_stage"], "Prototype")

        dev_push = sync_kanban.decide_action(
            {"KANBAN_PROFILE": "toolkit", "CI_COMMIT_BRANCH": "feature/5-scaffold"}
        )
        self.assertEqual(dev_push["target_stage"], "Development")

        draft_mr = sync_kanban.decide_action(
            {
                "KANBAN_PROFILE": "toolkit",
                "CI_PIPELINE_SOURCE": "merge_request_event",
                "CI_MERGE_REQUEST_SOURCE_BRANCH_NAME": "feature/5-scaffold",
                "CI_MERGE_REQUEST_TITLE": "Draft: scaffold solution",
            }
        )
        self.assertIsNone(draft_mr)

        ready_mr = sync_kanban.decide_action(
            {
                "KANBAN_PROFILE": "toolkit",
                "CI_PIPELINE_SOURCE": "merge_request_event",
                "CI_MERGE_REQUEST_SOURCE_BRANCH_NAME": "feature/5-scaffold",
                "CI_MERGE_REQUEST_TITLE": "feat(#5): scaffold .NET 8 solution",
            }
        )
        self.assertEqual(ready_mr["target_stage"], "QABacklog")

    def test_hotfix_branch_and_release_tags_and_monotonic_guard(self) -> None:
        hotfix_push = sync_kanban.decide_action({"CI_COMMIT_BRANCH": "hotfix/99-fix-prod-auth"})
        self.assertEqual(hotfix_push["issue_id"], 99)
        self.assertEqual(hotfix_push["target_stage"], "Development")

        # Back-merge of hotfix into main should not reopen/move to StagingBacklog
        hotfix_backmerge = sync_kanban.decide_action(
            {
                "KANBAN_PROFILE": "app",
                "CI_COMMIT_BRANCH": "main",
                "CI_DEFAULT_BRANCH": "main",
                "CI_COMMIT_MESSAGE": "Merge branch 'hotfix/99-fix-prod-auth' into 'main'",
            }
        )
        self.assertIsNone(hotfix_backmerge)

        rc_actions = sync_kanban.decide_actions(
            {"CI_COMMIT_TAG": "v0.1.1-rc.1", "CI_COMMIT_MESSAGE": "Release hotfix/99-fix-prod-auth"}
        )
        self.assertEqual(rc_actions[0]["from_stage"], "StagingValidated")
        self.assertEqual(rc_actions[0]["target_stage"], "PreProdBacklog")
        self.assertFalse(rc_actions[0]["close"])
        self.assertEqual(rc_actions[1]["issue_id"], 99)
        self.assertEqual(rc_actions[1]["target_stage"], "PreProdBacklog")

        final_actions = sync_kanban.decide_actions(
            {"CI_COMMIT_TAG": "v0.1.1", "CI_COMMIT_MESSAGE": "Release hotfix/99-fix-prod-auth"}
        )
        self.assertEqual(final_actions[0]["from_stage"], "PreProdValidated")
        self.assertEqual(final_actions[0]["target_stage"], "Closed")
        self.assertTrue(final_actions[0]["close"])
        self.assertEqual(final_actions[1]["issue_id"], 99)
        self.assertTrue(final_actions[1]["close"])

        # Monotonic guard: never move backward from QABacklog to Development
        self.assertIsNone(
            sync_kanban.compute_next_labels(["QABacklog", "type:feature"], "Development")
        )
        # Forward progression swaps stage label and keeps auxiliary labels
        next_lbls = sync_kanban.compute_next_labels(["RefinBacklog", "type:docs", "prio:high"], "Refin")
        self.assertEqual(next_lbls, ["type:docs", "prio:high", "Refin"])

    def test_promote_stage_blocks_issues_with_open_merge_requests(self) -> None:
        issues = [
            {"iid": 2, "labels": ["PreProdValidated", "type:bug"]},
            {"iid": 3, "labels": ["PreProdValidated", "type:bug"]},
            {"iid": 14, "labels": ["PreProdValidated", "type:feature"]},
        ]
        open_mrs_by_iid = {
            2: [{"iid": 8, "state": "merged"}],
            3: [{"iid": 9, "state": "opened"}],
            14: [],
        }
        promotable, blocked = sync_kanban.filter_promotable_issues(issues, open_mrs_by_iid)
        self.assertEqual([i["iid"] for i in promotable], [2, 14])
        self.assertEqual(len(blocked), 1)
        self.assertEqual(blocked[0][0]["iid"], 3)
        self.assertEqual([m["iid"] for m in blocked[0][1]], [9])


if __name__ == "__main__":
    unittest.main()
