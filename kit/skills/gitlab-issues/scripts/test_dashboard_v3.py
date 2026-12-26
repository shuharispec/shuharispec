#!/usr/bin/env python3
"""Unit tests for Dashboard v3 (Refin-to-Done LT in min, 8 metrics, Cumulative & Historical views)."""

from __future__ import annotations

import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dashboard_v2 as d2
import dashboard_v3 as d3
import kanban_kpi as kpi
import worklog as wl


class TestDashboardV3(unittest.TestCase):
    def test_refin_to_done_minutes_and_v3_cumulative_historical(self) -> None:
        now = datetime(2026, 12, 11, 18, 0, tzinfo=timezone.utc)
        issues = [
            {
                "iid": 101,
                "title": "Build Ledger Screen",
                "state": "closed",
                "labels": ["type:feature", "prio:high", "sp:5"],
                "created_at": "2026-12-08T08:00:00Z",
                "closed_at": "2026-12-08T18:00:00Z",
                "web_url": "https://gitlab.com/example/repo/-/issues/101",
            },
            {
                "iid": 102,
                "title": "Add Export Rule",
                "state": "closed",
                "labels": ["type:feature", "prio:medium", "sp:3"],
                "created_at": "2026-12-10T09:00:00Z",
                "closed_at": "2026-12-10T15:00:00Z",
                "web_url": "https://gitlab.com/example/repo/-/issues/102",
            },
        ]
        events_by_iid = {
            # Issue 101: Refin 10:00 -> Done 14:00 = 240 min (0.5 workday)
            101: [
                {"action": "add", "label": {"name": "Refin"}, "created_at": "2026-12-08T10:00:00Z"},
                {"action": "remove", "label": {"name": "Refin"}, "created_at": "2026-12-08T11:00:00Z"},
                {"action": "add", "label": {"name": "Development"}, "created_at": "2026-12-08T11:00:00Z"},
                {"action": "remove", "label": {"name": "Development"}, "created_at": "2026-12-08T13:30:00Z"},
                {"action": "add", "label": {"name": "Done"}, "created_at": "2026-12-08T14:00:00Z"},
            ],
            # Issue 102: Refin 10:00 -> Done 14:00 = 240 min (0.5 workday)
            102: [
                {"action": "add", "label": {"name": "Refin"}, "created_at": "2026-12-10T10:00:00Z"},
                {"action": "add", "label": {"name": "Done"}, "created_at": "2026-12-10T14:00:00Z"},
            ],
        }
        worklog_entries = [
            {
                "timestamp": "2026-12-08T14:00:00Z",
                "issue_iid": 101,
                "role": "Dev",
                "stage": "Development",
                "member": "alice",
                "active_minutes": 120.0,
                "input_tokens": 100_000,
                "output_tokens": 20_000,
                "cache_read_tokens": 300_000,
                "total_tokens": 420_000,
                "model": "gemini-4-neon-medium",
                "cost_usd": 1.20,
            },
            {
                "timestamp": "2026-12-10T14:00:00Z",
                "issue_iid": 102,
                "role": "QA",
                "stage": "QA",
                "member": "alice",
                "active_minutes": 120.0,
                "input_tokens": 80_000,
                "output_tokens": 10_000,
                "cache_read_tokens": 200_000,
                "total_tokens": 290_000,
                "model": "gemini-4-neon-medium",
                "cost_usd": 0.80,
            },
        ]
        delivery_by_iid = {
            101: {"screens_total": 2, "tables_total": 1, "business_rules_total": 4, "tests_total": 3, "source": "confirmed"},
            102: {"screens_total": 1, "tables_total": 1, "business_rules_total": 2, "tests_total": 2, "source": "git_estimated"},
        }

        kpis = kpi.compute_kpis(issues, events_by_iid, [], now)
        self.assertEqual(kpis["refin_to_done_p50_min"], 240.0)
        self.assertEqual(kpis["refin_to_done_avg_min"], 240.0)

        wl_summary = wl.summarize_worklog(worklog_entries)
        v3 = d3.compute_v3_efficiency_metrics(issues, kpis, wl_summary, delivery_by_iid, now, workday_minutes=480.0)
        c = v3["cumulative"]
        # Option B: each issue had 120m active workload window inside its 240m wall-clock span -> 240m total useful LT!
        self.assertEqual(c["lt_minutes_total"], 240.0)
        self.assertEqual(c["lt_minutes_avg"], 120.0)
        self.assertEqual(c["lt_wall_minutes_avg"], 240.0)
        self.assertEqual(c["lt_window_count"], 2)
        self.assertEqual(c["confirmed_count"], 1)
        self.assertEqual(c["estimated_count"], 1)
        # 4.0h active = 0.5 FTE (8h) days -> per_fte_day = 2x totals
        self.assertEqual(c["fte_days"], 0.5)
        self.assertEqual(c["metrics"]["issues"]["total"], 2)
        self.assertEqual(c["metrics"]["issues"]["per_workload_day"], 1.0)
        self.assertEqual(c["metrics"]["issues"]["per_fte_day"], 4.0)
        self.assertEqual(c["metrics"]["sp"]["per_fte_day"], 16.0)
        self.assertEqual(c["metrics"]["tests"]["total"], 5)
        self.assertEqual(c["metrics"]["deliverables"]["per_fte_day"], 32.0)
        # 240 active min / 240 useful LT min = 100.0%
        self.assertEqual(c["work_efficiency_pct"], 100.0)
        # $2.00 / 8 SP = $0.25/SP
        self.assertEqual(c["cost_per_sp"], 0.25)

        # 2 distinct workload days (2026-12-08 and 2026-12-10), anchored to earliest date 2026-12-08 -> 4 days through 2026-12-11
        self.assertEqual(c["workload_days"], 2)
        self.assertEqual(c["project_start_date"], "2026-12-08")
        self.assertEqual(c["metrics"]["sp"]["per_workload_day"], 4.0)
        self.assertEqual(c["metrics"]["deliverables"]["total"], 16)
        self.assertEqual(c["metrics"]["deliverables"]["per_workload_day"], 8.0)
        self.assertEqual(c["metrics"]["bugs_closed"]["total"], 0)
        self.assertEqual(len(v3["historical_by_day"]), 4)
        self.assertEqual(len(v3["historical_by_issue"]), 2)
        self.assertEqual(len(v3["historical_by_week"]), 1)

        v2 = d2.compute_v2_analytics(issues, kpis, now, worklog_entries_override=worklog_entries)
        html_out = kpi.render_html(kpis, "example-org/my-app", now, is_mock=False, v2=v2, issues=issues, v3=v3)
        self.assertIn("<h1>My App KPIs</h1>", html_out)
        self.assertIn("1. Lead Time (Média / US)", html_out)
        self.assertIn("2. US Entregues", html_out)
        self.assertIn("4. BR + Telas + Tabelas + Testes", html_out)
        self.assertIn("6. Custo Tokens", html_out)
        self.assertIn("7. Total Hours (Esforço)", html_out)
        self.assertIn('data-metric="issues_count"', html_out)
        self.assertIn('data-tab="kpis"', html_out)
        self.assertIn('data-tab="roadmap"', html_out)
        self.assertIn('data-tab="database"', html_out)
        self.assertIn('class="v3-pill-btn active" data-rate-mode="fte"', html_out)
        self.assertIn('class="v3-pill-btn" data-rate-mode="real"', html_out)
        self.assertIn('data-fte="4.0 / dia 8h">4.0 / dia 8h</strong>', html_out)
        self.assertIn("v4-historical-multiples", html_out)
        self.assertIn("v4-daily-throughput", html_out)
        self.assertNotIn("Active Hours by Canonical Role", html_out)
        self.assertIn("Total Hours (Esforço) por Etapa do Processo", html_out)
        self.assertNotIn("#8B5CF6", html_out)

    def test_overnight_worklog_session_splits_out_idle_gap(self) -> None:
        # Session spanning 33h overnight with only 60m active should yield 60m active window, not 2000m
        entries = [
            {
                "started_at": "2026-12-04T12:00:00Z",
                "ended_at": "2026-12-05T21:00:00Z",
                "active_minutes": 60.0,
            }
        ]
        windows = wl.build_active_windows(entries, gap_minutes=15.0)
        self.assertEqual(len(windows), 2)
        ov = wl.compute_overlap_minutes(
            datetime(2026, 12, 4, 11, 0, tzinfo=timezone.utc),
            datetime(2026, 12, 5, 22, 0, tzinfo=timezone.utc),
            windows,
        )
        self.assertAlmostEqual(ov, 60.0, places=1)

    def test_readme_kpi_block_idempotent_update(self) -> None:
        import tempfile

        now = datetime(2026, 12, 13, 17, 0, tzinfo=timezone.utc)
        proj, issues, events, mrs = kpi.generate_mock_data(now)
        wl_entries, delivery_by_iid = d3.generate_mock_v3_extras(issues, now)
        kpis = kpi.compute_kpis(issues, events, mrs, now, start_date="2026-12-02")
        v2 = d2.compute_v2_analytics(issues, kpis, now, worklog_entries_override=wl_entries)
        v3 = d3.compute_v3_efficiency_metrics(issues, kpis, v2["worklog"], delivery_by_iid, now, start_date="2026-12-02")

        block = d3.render_readme_kpi_block(
            v3, kpis, v2["worklog"], now, title="My App KPIs", pages_url="https://example-org.gitlab.io/my-app/kpi.html"
        )
        self.assertIn("My App KPIs", block)
        self.assertIn("https://example-org.gitlab.io/my-app/kpi.html", block)
        self.assertIn("BR + Telas + Tabelas + Testes", block)

        with tempfile.TemporaryDirectory() as tmp:
            readme = Path(tmp) / "README.md"
            readme.write_text("# Top\n\n<!-- KPI-DASHBOARD:START -->\nold\n<!-- KPI-DASHBOARD:END -->\n\n# Bottom\n", encoding="utf-8")
            kpi.update_readme_kpi_section(readme, block)
            updated = readme.read_text(encoding="utf-8")
            self.assertIn("# Top", updated)
            self.assertIn("# Bottom", updated)
            self.assertNotIn("\nold\n", updated)
            self.assertIn("US Entregues", updated)
            # README block must never leak commercial TCO / hourly rates / margins
            self.assertNotIn("TCO / SP Done", updated)
            self.assertNotIn("COST_TARGET_PER_SP", updated)
            self.assertNotIn("Margem vs. Target", updated)

    def test_economic_engine_tco_rework_overhead_inception_and_curve(self) -> None:
        import gitlab_env

        now = datetime(2026, 12, 16, 16, 0, tzinfo=timezone.utc)
        issues = [
            {
                "iid": 101,
                "title": "Feature A (5 SP)",
                "state": "closed",
                "labels": ["type:feature", "sp:5"],
                "created_at": "2026-12-15T09:00:00Z",
                "closed_at": "2026-12-15T12:00:00Z",
                "web_url": "https://gitlab.example/101",
            },
            {
                "iid": 102,
                "title": "Feature B (21 SP open-ended Fibonacci)",
                "state": "closed",
                "labels": ["type:feature", "sp:21"],
                "created_at": "2026-12-15T12:00:00Z",
                "closed_at": "2026-12-15T16:00:00Z",
                "web_url": "https://gitlab.example/102",
            },
            {
                "iid": 103,
                "title": "Bug Rework (0 SP)",
                "state": "closed",
                "labels": ["type:bug"],
                "created_at": "2026-12-16T09:00:00Z",
                "closed_at": "2026-12-16T10:00:00Z",
                "web_url": "https://gitlab.example/103",
            },
        ]
        events = {
            101: [
                {"action": "add", "label": {"name": "Refin"}, "created_at": "2026-12-15T09:00:00Z"},
                {"action": "add", "label": {"name": "Done"}, "created_at": "2026-12-15T12:00:00Z"},
            ],
            102: [
                {"action": "add", "label": {"name": "Refin"}, "created_at": "2026-12-15T12:00:00Z"},
                {"action": "add", "label": {"name": "Done"}, "created_at": "2026-12-15T16:00:00Z"},
            ],
            103: [
                {"action": "add", "label": {"name": "Refin"}, "created_at": "2026-12-16T09:00:00Z"},
                {"action": "add", "label": {"name": "Done"}, "created_at": "2026-12-16T10:00:00Z"},
            ],
        }
        wl_entries = [
            # Issue 101: 1h Dev (180) + 1h QA (150) = 330 human; AI = 10 USD * 5.80 = 58 -> (388)*1.2 = 465.60
            {"timestamp": "2026-12-15T10:00:00Z", "issue_iid": 101, "role": "Dev", "stage": "Development", "phase": "delivery", "active_minutes": 60.0, "total_tokens": 10000, "cost_usd": 10.0},
            {"timestamp": "2026-12-15T11:30:00Z", "issue_iid": 101, "role": "QA", "stage": "QA", "phase": "delivery", "active_minutes": 60.0, "total_tokens": 2000, "cost_usd": 0.0},
            # Issue 102: 2h Dev (360) + AI 0 -> 360 * 1.2 = 432.00
            {"timestamp": "2026-12-15T15:00:00Z", "issue_iid": 102, "role": "Dev", "stage": "Development", "phase": "delivery", "active_minutes": 120.0, "total_tokens": 5000, "cost_usd": 0.0},
            # Issue 103 (Bug rework): 1h Dev (180) + AI 0 -> 180 * 1.2 = 216.00
            {"timestamp": "2026-12-16T09:45:00Z", "issue_iid": 103, "role": "Dev", "stage": "Development", "phase": "delivery", "active_minutes": 60.0, "total_tokens": 1000, "cost_usd": 0.0},
            # Lean Inception (isolated, MUST NOT inflate TCO / SP Done): 2h PO/Refin (300) + AI 5 USD (29) -> 329 * 1.2 = 394.80
            {"timestamp": "2026-12-14T10:00:00Z", "issue_iid": 101, "role": "PO/Refin", "stage": "Inception", "phase": "inception", "active_minutes": 120.0, "total_tokens": 8000, "cost_usd": 5.0},
        ]

        cost_cfg = gitlab_env.load_cost_config(
            env_path=Path("__nonexistent__.env"),
            environ={
                "COST_CURRENCY": "BRL",
                "COST_USD_TO_BRL": "5.80",
                "COST_HOURLY_DEFAULT": "150",
                "COST_HOURLY_DEV": "180",
                "COST_OVERHEAD_PCT": "20",
                "COST_TARGET_PER_SP": "300",
                "COST_AI_MODE": "api",
            },
        )
        self.assertIsNotNone(cost_cfg)
        assert cost_cfg is not None

        kpis = kpi.compute_kpis(issues, events, [], now)
        v2 = d2.compute_v2_analytics(issues, kpis, now, worklog_entries_override=wl_entries)
        v3 = d3.compute_v3_efficiency_metrics(
            issues, kpis, v2["worklog"], {}, now,
            cost_config=cost_cfg, auto_load_cost_config=False, profile="app",
        )
        econ = v3["economics"]
        self.assertIsNotNone(econ)
        assert econ is not None

        # Total delivery TCO = 465.60 + 432.00 + 216.00 = 1113.60 over 26 SP (5 + 21; bug = 0 SP)
        self.assertEqual(econ["total_sp_done"], 26)
        self.assertAlmostEqual(econ["total_delivery_tco"], 1113.60, places=2)
        self.assertAlmostEqual(econ["tco_per_sp_mean"], round(1113.60 / 26, 2), places=2)
        self.assertAlmostEqual(econ["bug_rework_tco"], 216.00, places=2)
        self.assertAlmostEqual(econ["rework_pct"], round((216.0 / 1113.6) * 100.0, 1), places=1)
        self.assertAlmostEqual(econ["margin_per_sp"], round(300.0 - econ["tco_per_sp_mean"], 2), places=2)
        self.assertEqual(econ["profile"], "app")

        # Lean Inception strictly isolated
        self.assertEqual(econ["lean_inception"]["entries_count"], 1)
        self.assertAlmostEqual(econ["lean_inception"]["hours"], 2.0, places=2)
        self.assertAlmostEqual(econ["lean_inception"]["tco_total"], 394.80, places=2)

        # Open-ended Fibonacci curve includes both sp:5 and sp:21
        tiers = [pt["sp_tier"] for pt in econ["non_linearity_curve"]]
        self.assertEqual(tiers, [5, 21])

        # HTML renders Economic section normally
        html_full = kpi.render_html(kpis, "example-org/my-app", now, is_mock=False, v2=v2, issues=issues, v3=v3, redact_costs=False)
        self.assertIn("v4-economic-engine", html_full)
        self.assertIn("Lean Inception", html_full)
        self.assertIn("sp:21", html_full)

        # Scenario 3: --redact-costs strips commercial figures from HTML & --summary
        html_pub = kpi.render_html(kpis, "example-org/my-app", now, is_mock=False, v2=v2, issues=issues, v3=v3, redact_costs=True)
        self.assertNotIn("v4-economic-engine", html_pub)
        self.assertIn("Commercial Costs Redacted", html_pub)
        self.assertNotIn("300.00/SP", html_pub)

        summary_pub = kpi.build_summary(kpis, "example-org/my-app", Path("out.html"), now, is_mock=False, v2=v2, v3=v3, redact_costs=True)
        self.assertTrue(summary_pub["v3_cumulative"]["economics"]["redacted"])
        self.assertNotIn("tco_per_sp_mean", summary_pub["v3_cumulative"]["economics"])
        self.assertNotIn("margin_per_sp", summary_pub["v3_cumulative"]["economics"])

    def test_economic_engine_subscription_mode_and_graceful_fallback(self) -> None:
        import gitlab_env

        # Scenario 5: Absent .env cost keys -> graceful fallback (None)
        self.assertIsNone(gitlab_env.load_cost_config(env_path=Path("__nonexistent__.env"), environ={}))

        now = datetime(2026, 12, 16, 16, 0, tzinfo=timezone.utc)
        issues = [
            {
                "iid": 201,
                "title": "Chore 2 SP",
                "state": "closed",
                "labels": ["type:chore", "sp:2"],
                "created_at": "2026-12-16T10:00:00Z",
                "closed_at": "2026-12-16T12:00:00Z",
            }
        ]
        events = {
            201: [
                {"action": "add", "label": {"name": "Refin"}, "created_at": "2026-12-16T10:00:00Z"},
                {"action": "add", "label": {"name": "Done"}, "created_at": "2026-12-16T12:00:00Z"},
            ]
        }
        wl_entries = [
            {"timestamp": "2026-12-16T11:00:00Z", "issue_iid": 201, "role": "Dev", "stage": "Development", "active_minutes": 120.0, "total_tokens": 50000, "cost_usd": 50.0}
        ]
        kpis = kpi.compute_kpis(issues, events, [], now)
        v2 = d2.compute_v2_analytics(issues, kpis, now, worklog_entries_override=wl_entries)

        # Fallback produces economics=None and clean HTML without Economic Engine
        v3_none = d3.compute_v3_efficiency_metrics(issues, kpis, v2["worklog"], {}, now, cost_config=None, auto_load_cost_config=False)
        self.assertIsNone(v3_none["economics"])
        html_none = kpi.render_html(kpis, "shuharispec/shuharispec", now, is_mock=False, v2=v2, issues=issues, v3=v3_none)
        self.assertNotIn("v4-economic-engine", html_none)

        # Scenario 2: COST_AI_MODE=subscription uses prorated plan hourly rate instead of API token cost
        cost_cfg_sub = gitlab_env.load_cost_config(
            env_path=Path("__nonexistent__.env"),
            environ={
                "COST_CURRENCY": "BRL",
                "COST_HOURLY_DEFAULT": "100",
                "COST_AI_MODE": "subscription",
                "COST_OVERHEAD_PCT": "10",
            },
        )
        v3_sub = d3.compute_v3_efficiency_metrics(issues, kpis, v2["worklog"], {}, now, cost_config=cost_cfg_sub, auto_load_cost_config=False, profile="toolkit")
        econ_sub = v3_sub["economics"]
        self.assertIsNotNone(econ_sub)
        assert econ_sub is not None
        # 2h * 100 = 200 human; subscription 2h * 1.25 = 2.50 AI -> (202.50) * 1.10 = 222.75
        self.assertEqual(econ_sub["ai_mode"], "subscription")
        self.assertAlmostEqual(econ_sub["total_delivery_ai"], 2.50, places=2)
        self.assertAlmostEqual(econ_sub["total_delivery_tco"], 222.75, places=2)

    def test_private_worklog_resolution_and_cost_per_sp_fallback(self) -> None:
        import tempfile
        import gitlab_env

        # 1. resolve_worklog_path prefers .private/metrics/worklog.jsonl over docs/metrics/worklog.jsonl
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            legacy = root / "docs" / "metrics" / "worklog.jsonl"
            legacy.parent.mkdir(parents=True)
            legacy.write_text("", encoding="utf-8")
            self.assertEqual(gitlab_env.resolve_worklog_path(None, repo_path=root), legacy)

            priv = root / ".private" / "metrics" / "worklog.jsonl"
            priv.parent.mkdir(parents=True)
            priv.write_text("", encoding="utf-8")
            self.assertEqual(gitlab_env.resolve_worklog_path(None, repo_path=root), priv)

        # 2. COST_PER_SP works standalone (without COST_HOURLY_*) and as fallback for unlogged issues
        cost_cfg = gitlab_env.load_cost_config(
            env_path=Path("__nonexistent__.env"),
            environ={
                "COST_CURRENCY": "BRL",
                "COST_PER_SP": "50",
                "COST_TARGET_PER_SP": "300",
            },
        )
        self.assertIsNotNone(cost_cfg)
        assert cost_cfg is not None
        self.assertAlmostEqual(cost_cfg["cost_per_sp"], 50.0, places=2)

        now = datetime(2026, 12, 16, 18, 0, tzinfo=timezone.utc)
        issues = [
            {
                "iid": 301,
                "title": "Unlogged 8 SP Feature",
                "state": "closed",
                "labels": ["type:feature", "sp:8"],
                "created_at": "2026-12-16T10:00:00Z",
                "closed_at": "2026-12-16T14:00:00Z",
            }
        ]
        events = {
            301: [
                {"action": "add", "label": {"name": "Refin"}, "created_at": "2026-12-16T10:00:00Z"},
                {"action": "add", "label": {"name": "Done"}, "created_at": "2026-12-16T14:00:00Z"},
            ]
        }
        kpis = kpi.compute_kpis(issues, events, [], now)
        v2 = d2.compute_v2_analytics(issues, kpis, now, worklog_entries_override=[])
        v3 = d3.compute_v3_efficiency_metrics(
            issues, kpis, v2["worklog"], {}, now,
            cost_config=cost_cfg, auto_load_cost_config=False, profile="app",
        )
        econ = v3["economics"]
        self.assertIsNotNone(econ)
        assert econ is not None
        # 8 SP * 50 BRL/SP = 400.00 BRL
        self.assertEqual(econ["fallback_sp_issues"], 1)
        self.assertAlmostEqual(econ["total_delivery_tco"], 400.00, places=2)
        self.assertAlmostEqual(econ["tco_per_sp_mean"], 50.00, places=2)
        self.assertAlmostEqual(econ["margin_per_sp"], 250.00, places=2)


if __name__ == "__main__":
    unittest.main()
