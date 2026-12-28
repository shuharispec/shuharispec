#!/usr/bin/env python3
"""Unit tests for estimate_sp.py (open linear D1-D4 rubric, infinite Fibonacci, baseline/revise)."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import estimate_sp as esp


class TestEstimateSp(unittest.TestCase):
    def test_infinite_fibonacci_mapping(self) -> None:
        cases = {
            (0, 0, 0, 1): 1,
            (1, 0.5, 0, 0.5): 2,
            (1, 1, 0, 1): 3,
            (2, 1, 1, 1): 5,
            (3, 2, 1, 2): 8,
            (4, 3, 2, 3): 13,
            (8, 5, 3, 4): 21,
            (14, 10, 4, 6): 34,
            (24, 16, 5, 10): 55,
            (40, 25, 8, 16): 89,
            (65, 40, 10, 29): 144,
        }
        for (d1, d2, d3, d4), sp in cases.items():
            _, _, got = esp.validate_scores(d1, d2, d3, d4)
            self.assertEqual(got, sp, f"Failed for {(d1, d2, d3, d4)}")

    def test_negative_dimension_raises(self) -> None:
        with self.assertRaises(ValueError):
            esp.validate_scores(-0.5, 0, 0, 0)
        with self.assertRaises(ValueError):
            esp.nearest_fibonacci(-1)

    def test_baseline_and_revise_preserves_baseline(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Path(tmp) / "estimates.jsonl"
            rc1 = esp.main([
                "score", "--issue", "32",
                "--d1", "2", "--d2", "1.5", "--d3", "1", "--d4", "1.5",
                "--event", "baseline", "--anchor", "#14",
                "--file", str(ledger),
            ])
            self.assertEqual(rc1, 0)

            rc2 = esp.main([
                "revise", "--issue", "32",
                "--d1", "3", "--d2", "2", "--d3", "1", "--d4", "2",
                "--reason", "Approved extra modal state in Prototype",
                "--file", str(ledger),
            ])
            self.assertEqual(rc2, 0)

            rows = esp.load_estimates(ledger)
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]["event"], "baseline")
            self.assertEqual(rows[0]["sp_baseline"], 5)
            self.assertEqual(rows[1]["event"], "revised")
            self.assertEqual(rows[1]["sp_baseline"], 5)
            self.assertEqual(rows[1]["sp_revised"], 8)

            summary = esp.summarize_audit(rows)
            self.assertEqual(len(summary), 1)
            self.assertEqual(summary[0]["effective_sp"], 8)
            self.assertEqual(summary[0]["scope_drift"], 3)

    def test_revise_requires_non_empty_reason(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Path(tmp) / "estimates.jsonl"
            rc = esp.main([
                "revise", "--issue", "32",
                "--d1", "2", "--d2", "2", "--d3", "1", "--d4", "2",
                "--reason", "   ",
                "--file", str(ledger),
            ])
            self.assertEqual(rc, 2)

    def test_refin_hours_and_budget_with_env_rates(self) -> None:
        self.assertEqual(esp.estimate_refin_hours(8, "infra"), 0.45)
        self.assertEqual(esp.estimate_refin_hours(13, "business"), 1.09)
        self.assertEqual(esp.estimate_refin_hours(13, "regulatory"), 1.45)

        with tempfile.TemporaryDirectory() as tmp:
            ledger = Path(tmp) / "estimates.jsonl"
            env_file = Path(tmp) / ".env"
            env_file.write_text("COST_CURRENCY=BRL\nCOST_PER_SP=45\nCOST_HOURLY_CONSULTING=150\n", encoding="utf-8")

            rc1 = esp.main([
                "score", "--issue", "10",
                "--d1", "3", "--d2", "2", "--d3", "1", "--d4", "2",
                "--refin-tier", "infra", "--event", "baseline",
                "--file", str(ledger),
            ])
            rc2 = esp.main([
                "score", "--issue", "11",
                "--d1", "5", "--d2", "3.5", "--d3", "2", "--d4", "2.5",
                "--refin-tier", "regulatory", "--event", "baseline",
                "--file", str(ledger),
            ])
            self.assertEqual(rc1, 0)
            self.assertEqual(rc2, 0)

            rows = esp.load_estimates(ledger)
            # Privacy check: never persist monetary rates in estimates.jsonl
            for r in rows:
                self.assertNotIn("dev_cost", r)
                self.assertNotIn("refin_cost", r)
                self.assertIn("refin_hours", r)

            audit = esp.summarize_audit(rows)
            budget = esp.compute_budget(audit, cost_per_sp=45.0, hourly_consulting=150.0, meetings_hours=2.0)
            self.assertEqual(budget["total_sp"], 21)
            self.assertEqual(budget["dev_cost"], 945.0)
            self.assertEqual(budget["total_refin_hours"], 1.9)
            self.assertEqual(budget["refin_cost"], 285.0)
            self.assertEqual(budget["meetings_cost"], 300.0)
            self.assertEqual(budget["grand_total"], 1530.0)

            rc_budget = esp.main(["budget", "--file", str(ledger), "--env", str(env_file), "--meetings-hours", "2"])
            self.assertEqual(rc_budget, 0)

    def test_draft_estimation_lifecycle_and_budget_isolation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Path(tmp) / "estimates.jsonl"
            # Issue 10: draft only
            rc_draft = esp.main([
                "score", "--issue", "10",
                "--d1", "2", "--d2", "1", "--d3", "1", "--d4", "1",
                "--event", "draft", "--stage", "Open",
                "--file", str(ledger),
            ])
            # Issue 11: draft -> baseline progression
            rc_d11 = esp.main([
                "score", "--issue", "11",
                "--d1", "2", "--d2", "1", "--d3", "1", "--d4", "1",
                "--event", "draft", "--stage", "RefinBacklog",
                "--file", str(ledger),
            ])
            rc_b11 = esp.main([
                "score", "--issue", "11",
                "--d1", "3", "--d2", "2", "--d3", "1", "--d4", "2",
                "--event", "baseline", "--stage", "Refin",
                "--file", str(ledger),
            ])
            self.assertEqual((rc_draft, rc_d11, rc_b11), (0, 0, 0))

            rows = esp.load_estimates(ledger)
            self.assertEqual(rows[0]["sp_draft"], 5)
            self.assertIsNone(rows[0]["sp_baseline"])
            self.assertIsNone(esp.find_baseline_sp(rows, 10))
            self.assertEqual(esp.find_baseline_sp(rows, 11), 8)

            audit = {r["issue_iid"]: r for r in esp.summarize_audit(rows)}
            self.assertFalse(audit[10]["is_committed"])
            self.assertIsNone(audit[10]["effective_sp"])
            self.assertEqual(audit[10]["sp_draft"], 5)
            self.assertTrue(audit[11]["is_committed"])
            self.assertEqual(audit[11]["effective_sp"], 8)
            self.assertEqual(audit[11]["draft_to_baseline_delta"], 3)

            # Default budget excludes draft-only #10
            committed_budget = esp.compute_budget(list(audit.values()), cost_per_sp=100.0, hourly_consulting=50.0)
            self.assertEqual(committed_budget["total_sp"], 8)
            self.assertEqual(committed_budget["excluded_drafts"], 1)
            self.assertFalse(committed_budget["includes_drafts"])
            self.assertEqual(len(committed_budget["items"]), 1)

            # --include-drafts includes #10 marked is_draft=True
            rom_budget = esp.compute_budget(
                list(audit.values()), cost_per_sp=100.0, hourly_consulting=50.0, include_drafts=True
            )
            self.assertEqual(rom_budget["total_sp"], 13)
            self.assertTrue(rom_budget["includes_drafts"])
            self.assertEqual(len(rom_budget["items"]), 2)
            self.assertTrue(next(i for i in rom_budget["items"] if i["issue_iid"] == 10)["is_draft"])


if __name__ == "__main__":
    unittest.main()
