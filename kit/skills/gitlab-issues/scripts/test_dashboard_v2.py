import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import dashboard_v2
import kanban_kpi
import worklog


class WorklogAndDashboardV2Tests(unittest.TestCase):
    def test_compute_active_minutes_excludes_idle_gaps_over_15m(self) -> None:
        base = datetime(2026, 12, 9, 18, 0, 0, tzinfo=timezone.utc)
        timestamps = [
            base,
            base + timedelta(minutes=5),
            base + timedelta(minutes=12),
            base + timedelta(minutes=52),  # 40-min idle gap -> counts as 1m turn
            base + timedelta(minutes=58),  # +6m active
        ]
        active = worklog.compute_active_minutes(timestamps, idle_cutoff_minutes=15.0)
        self.assertAlmostEqual(active, 19.0, places=2)

    def test_append_worklog_deduplicates_by_session(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "worklog.jsonl"
            entry = {
                "timestamp": "2026-12-09T19:00:00Z",
                "issue_iid": 31,
                "role": "Dev",
                "stage": "Development",
                "member": "wladimir_l_com",
                "active_minutes": 12.0,
                "session_id": "conv-123",
            }
            self.assertEqual(worklog.append_worklog_entries(path, [entry]), 1)
            self.assertEqual(worklog.append_worklog_entries(path, [entry]), 0)
            summary = worklog.summarize_worklog(worklog.load_worklog(path))
            self.assertEqual(summary["total_minutes"], 12.0)
            self.assertEqual(summary["by_role_hours"]["Dev"], 0.2)

    def test_extract_story_points_validates_fibonacci_scale(self) -> None:
        self.assertEqual(dashboard_v2.extract_story_points(["type:feature", "sp:8"]), 8)
        self.assertEqual(dashboard_v2.extract_story_points(["sp:13"]), 13)
        self.assertEqual(dashboard_v2.extract_story_points(["sp:21"]), 21)
        self.assertEqual(dashboard_v2.extract_story_points(["sp:34"]), 34)
        self.assertIsNone(dashboard_v2.extract_story_points(["sp:4"]))
        self.assertIsNone(dashboard_v2.extract_story_points(["sp:20"]))
        self.assertIsNone(dashboard_v2.extract_story_points(["type:bug"]))

    def test_parse_plan_roadmap_and_render_5_tabs(self) -> None:
        now = datetime(2026, 12, 9, 20, 0, 0, tzinfo=timezone.utc)
        project_name, issues, events, mrs = kanban_kpi.generate_mock_data(now)
        issues[0]["labels"].append("sp:8")
        issues[1]["labels"].append("sp:3")

        with tempfile.TemporaryDirectory() as tmp:
            plan = Path(tmp) / "PLAN.md"
            plan.write_text(
                "## Phase 1 — Core\n- [x] Build core API (#1)\n- [ ] Add E2E (#2)\n",
                encoding="utf-8",
            )
            wl = Path(tmp) / "worklog.jsonl"
            worklog.append_worklog_entries(
                wl,
                [
                    {
                        "timestamp": "2026-12-09T18:30:00Z",
                        "issue_iid": 1,
                        "role": "Dev",
                        "stage": "Development",
                        "member": "wladimir_l_com",
                        "active_minutes": 48.0,
                        "session_id": "s1",
                    }
                ],
            )
            kpis = kanban_kpi.compute_kpis(issues, events, mrs, now)
            v2 = dashboard_v2.compute_v2_analytics(issues, kpis, now, worklog_path=wl, plan_path=plan)
            self.assertEqual(v2["roadmap_progress_pct"], 50.0)
            self.assertEqual(v2["hours_per_sp"], 0.1)

            html_doc = kanban_kpi.render_html(kpis, project_name, now, is_mock=True, v2=v2, issues=issues)
            self.assertIn('data-tab="kpis"', html_doc)
            self.assertIn('data-tab="roadmap"', html_doc)
            self.assertIn('data-tab="database"', html_doc)
            self.assertNotIn('data-tab="effort"', html_doc)
            self.assertNotIn('data-tab="fibonacci"', html_doc)
            self.assertNotIn('data-tab="flow"', html_doc)
            self.assertNotIn("cdn.jsdelivr.net", html_doc)


if __name__ == "__main__":
    unittest.main()
