#!/usr/bin/env python3
"""Unit tests for delivery_metrics.py (screens, tables, business rules & JSONL persistence)."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import delivery_metrics as dm


class TestDeliveryMetrics(unittest.TestCase):
    def test_classify_git_diff_screens_tables_and_rules(self) -> None:
        name_status = [
            "A\tsrc/frontend/src/app/pages/ledger/LedgerPage.tsx",
            "M\tsrc/frontend/src/app/views/DashboardView.tsx",
            "M\tsrc/frontend/src/app/views/DashboardView.spec.tsx",
            "A\tsrc/backend/Migrations/20261210_AddCapTableLedger.sql",
            "M\tdocs/features/cap-table.md",
        ]
        unified = "\n".join(
            [
                "+++ b/src/backend/Migrations/20261210_AddCapTableLedger.sql",
                "+CREATE TABLE cap_table_ledger (id uuid primary key);",
                "+ALTER TABLE shareholders ADD COLUMN vested_pct numeric;",
                "+++ b/docs/features/cap-table.md",
                "-### Scenario: Export legacy CSV",
                "+### Scenario: Export filtered ledger CSV",
                "+### Scenario: Audit immutable ledger hash",
                "+- **BR-01:** Entries are append-only.",
                "+++ b/src/frontend/src/app/views/DashboardView.spec.tsx",
                "+  it('renders ledger summary', () => {});",
                "+  test('exports csv cleanly', () => {});",
            ]
        )
        res = dm.classify_git_diff(name_status, unified)
        self.assertEqual(res["screens_created"], 1)
        self.assertEqual(res["screens_modified"], 1)
        self.assertEqual(res["screens_total"], 2)
        self.assertEqual(res["tables_created"], 1)
        self.assertEqual(res["tables_modified"], 1)
        self.assertEqual(res["tables_total"], 2)
        # 1 removed + 3 added => 1 modified + 2 net added = 3 total
        self.assertEqual(res["business_rules_modified"], 1)
        self.assertEqual(res["business_rules_added"], 2)
        self.assertEqual(res["business_rules_total"], 3)
        self.assertEqual(res["tests_created"], 2)
        self.assertEqual(res["tests_total"], 2)

    def test_record_and_precedence_confirmed_over_estimated(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "delivery.jsonl"
            dm.record_delivery_metric(
                path,
                {
                    "issue_iid": 14,
                    "screens_created": 1,
                    "screens_modified": 0,
                    "tables_created": 0,
                    "tables_modified": 0,
                    "business_rules_added": 2,
                    "business_rules_modified": 0,
                    "source": "confirmed",
                },
            )
            dm.record_delivery_metric(
                path,
                {
                    "issue_iid": 14,
                    "screens_created": 9,
                    "source": "git_estimated",
                },
            )
            loaded = dm.load_delivery_metrics(path)
            self.assertEqual(loaded[14]["source"], "confirmed")
            self.assertEqual(loaded[14]["screens_total"], 1)
            self.assertEqual(loaded[14]["business_rules_total"], 2)


if __name__ == "__main__":
    unittest.main()
