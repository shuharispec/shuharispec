#!/usr/bin/env python3
"""Unit tests for GitLab Kanban KPI engine and bootstrap label consistency."""

from __future__ import annotations

import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR))

import bootstrap_board  # noqa: E402
import gitlab_env  # noqa: E402
import kanban_kpi  # noqa: E402


class TestKanbanKpi(unittest.TestCase):
    def test_stage_order_matches_bootstrap_columns(self) -> None:
        bootstrap_names = [col["name"] for col in bootstrap_board.KANBAN_COLUMNS]
        self.assertEqual(kanban_kpi.STAGE_ORDER, bootstrap_names)
        self.assertEqual(len(kanban_kpi.STAGE_ORDER), 15)
        self.assertIn("StagingValidated", kanban_kpi.STAGE_ORDER)
        self.assertNotIn("EvoValidating", kanban_kpi.STAGE_ORDER)

    def test_percentile_interpolation(self) -> None:
        self.assertIsNone(kanban_kpi.percentile([], 50))
        self.assertEqual(kanban_kpi.percentile([7.0], 85), 7.0)
        self.assertAlmostEqual(kanban_kpi.percentile([1.0, 2.0, 3.0, 4.0], 50), 2.5)
        self.assertAlmostEqual(kanban_kpi.percentile([1.0, 2.0, 3.0, 4.0], 85), 3.55)

    def test_stage_metrics_and_flow_efficiency_with_blocked(self) -> None:
        now = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)
        issue = {
            "iid": 101,
            "title": "Test flow calculation",
            "state": "closed",
            "labels": ["type:feature", "prio:high"],
            "created_at": "2026-11-20T00:00:00Z",
            "closed_at": "2026-11-25T00:00:00Z",  # 5 days total lead time
        }
        events = [
            # 24h in RefinBacklog (Queue)
            {"action": "add", "label": {"name": "RefinBacklog"}, "created_at": "2026-11-20T00:00:00Z"},
            {"action": "remove", "label": {"name": "RefinBacklog"}, "created_at": "2026-11-21T00:00:00Z"},
            # 24h in DevBacklog (Queue) -> discovery = 1 day
            {"action": "add", "label": {"name": "DevBacklog"}, "created_at": "2026-11-21T00:00:00Z"},
            {"action": "remove", "label": {"name": "DevBacklog"}, "created_at": "2026-11-22T00:00:00Z"},
            # 48h in Development (Active), with 12h Blocked -> net active = 36h
            {"action": "add", "label": {"name": "Development"}, "created_at": "2026-11-22T00:00:00Z"},
            {"action": "add", "label": {"name": "Blocked"}, "created_at": "2026-11-22T12:00:00Z"},
            {"action": "remove", "label": {"name": "Blocked"}, "created_at": "2026-11-23T00:00:00Z"},
            {"action": "remove", "label": {"name": "Development"}, "created_at": "2026-11-24T00:00:00Z"},
            # 24h in Done (Queue) -> delivery cycle = 2 days, release = 1 day
            {"action": "add", "label": {"name": "Done"}, "created_at": "2026-11-24T00:00:00Z"},
            {"action": "remove", "label": {"name": "Done"}, "created_at": "2026-11-25T00:00:00Z"},
        ]

        metrics = kanban_kpi.compute_stage_metrics(issue, events, now)
        self.assertAlmostEqual(metrics["lead_days"], 5.0)
        self.assertAlmostEqual(metrics["discovery_days"], 1.0)
        self.assertAlmostEqual(metrics["delivery_cycle_days"], 2.0)
        self.assertAlmostEqual(metrics["release_days"], 1.0)
        self.assertAlmostEqual(metrics["blocked_hours"], 12.0)
        self.assertAlmostEqual(metrics["active_hours"], 36.0)
        self.assertAlmostEqual(metrics["queue_hours"], 72.0)
        # Flow efficiency = 36 / (36 + 72 + 12) * 100 = 30.0%
        self.assertAlmostEqual(metrics["flow_efficiency_pct"], 30.0)

    def test_mock_pipeline_and_html_render(self) -> None:
        now = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)
        proj, issues, events, mrs = kanban_kpi.generate_mock_data(now)
        kpis = kanban_kpi.compute_kpis(issues, events, mrs, now)

        self.assertEqual(kpis["total_issues"], 24)
        self.assertEqual(kpis["closed_issues"], 18)
        self.assertEqual(kpis["open_issues"], 6)
        self.assertGreater(kpis["lead_time_p50"], 0)
        self.assertGreater(kpis["delivery_cycle_p50"], 0)
        self.assertGreater(kpis["flow_efficiency_avg"], 0)
        self.assertEqual(len(kpis["stage_bottlenecks"]), 15)

        html_out = kanban_kpi.render_html(kpis, project_name=proj, generated_at=now, is_mock=True)
        self.assertIn("<!DOCTYPE html>", html_out)
        self.assertIn("KPIs", html_out)
        self.assertIn('data-tab="kpis"', html_out)
        self.assertIn('data-tab="roadmap"', html_out)
        self.assertIn('data-tab="database"', html_out)
        self.assertNotIn('data-tab="flow"', html_out)
        self.assertNotIn('data-tab="fibonacci"', html_out)

    def test_resolve_dashboard_title(self) -> None:
        self.assertEqual(kanban_kpi._resolve_dashboard_title("example-org/my-app"), "My App KPIs")
        self.assertEqual(kanban_kpi._resolve_dashboard_title("shuharispec/shuharispec"), "ShuhariSpec KPIs")
        self.assertEqual(kanban_kpi._resolve_dashboard_title("org/app", "Custom Title"), "Custom Title")

    def test_gitlab_env_loader_normalizes_host(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            env_file = Path(tmp) / ".env"
            env_file.write_text(
                "GITLAB_HOST=https://gitlab.com/\nGITLAB_TOKEN=dummy_token\nGITLAB_PROJECT_ID=12345\n",
                encoding="utf-8",
            )
            vals, proc_env = gitlab_env.load_gitlab_env(env_path=env_file)
            self.assertEqual(vals["GITLAB_PROJECT_ID"], "12345")
            self.assertEqual(proc_env["GITLAB_HOST"], "gitlab.com")
            self.assertEqual(gitlab_env.default_project_id(vals, proc_env), "12345")

    def test_parse_gitlab_remote_url(self) -> None:
        self.assertEqual(
            gitlab_env.parse_gitlab_remote_url("https://gitlab.com/shuharispec/shuharispec.git"),
            "shuharispec/shuharispec",
        )
        self.assertEqual(
            gitlab_env.parse_gitlab_remote_url("git@gitlab.com:example-org/my-app.git"),
            "example-org/my-app",
        )
        self.assertIsNone(gitlab_env.parse_gitlab_remote_url(""))

    def test_kpi_ignores_unlabeled_draft_estimates(self) -> None:
        import dashboard_v2

        now = datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)
        issues = [
            {
                "iid": 10,
                "title": "Draft-only issue without sp:* label",
                "state": "opened",
                "labels": ["RefinBacklog", "type:feature", "prio:high"],
                "created_at": "2026-12-27T00:00:00Z",
            },
            {
                "iid": 11,
                "title": "Done issue with committed sp:8 label",
                "state": "closed",
                "labels": ["Done", "type:feature", "prio:high", "sp:8"],
                "created_at": "2026-12-26T00:00:00Z",
                "closed_at": "2026-12-28T00:00:00Z",
            },
        ]
        kpis = kanban_kpi.compute_kpis(issues, {}, [], now)
        fib = dashboard_v2.compute_fibonacci_metrics(issues, kpis["per_issue_metrics"], now)
        self.assertEqual(fib["completed_sp"], 8)
        self.assertEqual(fib["open_sp"], 0)
        self.assertNotIn(10, fib["sp_by_iid"])


if __name__ == "__main__":
    unittest.main()
