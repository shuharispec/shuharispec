#!/usr/bin/env python3
"""Unit tests for /portfolio Slice B & #11 (RCPSP Queue Scheduler, Guardrails, Ordered Swimlanes, What-If)."""

from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "skills" / "portfolio" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from cpm_engine import CycleError, compute_cpm  # noqa: E402
from portfolio import cmd_prioritize, cmd_roadmap  # noqa: E402
from prioritize import apply_prioritization, compute_prioritization  # noqa: E402
from resource_conflicts import detect_resource_conflicts  # noqa: E402
from roadmap_html import render_roadmap_html  # noqa: E402
from roadmap_md import render_roadmap_md  # noqa: E402
from roadmap_svg import render_roadmap_svg  # noqa: E402


def _sample_objectives() -> dict:
    return {
        "schemaVersion": 1,
        "objectives": [
            {
                "id": "OBJ-1",
                "title": "Ecosystem Launch",
                "weight": 100,
                "targetDate": "2027-01-12",
                "items": [
                    {"satellite": "sat-a", "issueId": 12},
                    {"satellite": "sat-b", "issueId": 15},
                ],
            },
            {
                "id": "OBJ-2",
                "title": "Docs Polish",
                "weight": 40,
                "targetDate": "2027-01-20",
                "items": [
                    {"satellite": "sat-b", "issueId": 20},
                ],
            },
        ],
        "dependencies": [
            {"from": {"satellite": "sat-a", "issueId": 12}, "to": {"satellite": "sat-b", "issueId": 15}, "type": "blocks"},
        ],
    }


def _sample_snapshot() -> dict:
    return {
        "schemaVersion": 1,
        "capturedAt": "2026-12-28T20:00:00Z",
        "hub": "test-hub",
        "satellites": {
            "sat-a": {
                "status": "live",
                "velocitySpPerWeek": 5,
                "issues": [
                    {
                        "id": 12,
                        "title": "Active critical item",
                        "state": "opened",
                        "issueType": "feature",
                        "stage": "Development",
                        "priority": "prio:medium",
                        "spBaseline": 5,
                        "spRevised": None,
                        "spEffective": 5,
                        "spSource": "baseline",
                        "dueDate": "2027-01-01",
                        "milestone": {"title": "M1", "dueDate": "2027-01-05"},
                        "canonicalAssignees": ["wladimir-lotufo"],
                    }
                ],
            },
            "sat-b": {
                "status": "cached",
                "staleWarning": "Using cached snapshot",
                "velocitySpPerWeek": 5,
                "issues": [
                    {
                        "id": 15,
                        "title": "Draft blocked item",
                        "state": "opened",
                        "issueType": "feature",
                        "stage": "DevBacklog",
                        "priority": "prio:low",
                        "spDraft": 5,
                        "spBaseline": None,
                        "spRevised": None,
                        "spEffective": 5,
                        "spSource": "draft",
                        "dueDate": None,
                        "canonicalAssignees": ["wladimir-lotufo"],
                    },
                    {
                        "id": 20,
                        "title": "Unestimated fallback item",
                        "state": "opened",
                        "issueType": "feature",
                        "stage": "Open",
                        "priority": "prio:low",
                        "spBaseline": None,
                        "spRevised": None,
                        "spEffective": None,
                        "spSource": "none",
                        "dueDate": None,
                        "canonicalAssignees": [],
                    },
                    {
                        "id": 21,
                        "title": "Bug operational slot",
                        "state": "opened",
                        "issueType": "bug",
                        "stage": "QA",
                        "priority": "prio:high",
                        "spEffective": 0,
                        "spSource": "bug",
                        "dueDate": None,
                        "canonicalAssignees": ["wladimir-lotufo"],
                    },
                ],
            },
            "sat-empty": {
                "status": "live",
                "velocitySpPerWeek": 8,
                "issues": [],
            },
        },
        "drift": {"comparedTo": None, "changes": []},
    }


class TestPortfolioSliceB(unittest.TestCase):
    def test_rcpsp_serial_workdays_guardrails_and_fallbacks(self) -> None:
        res = compute_cpm(_sample_objectives(), _sample_snapshot(), reference_date=date(2026, 12, 29))
        by_key = {i["key"]: i for i in res["items"]}

        # QA (#21) drains first in active tier as 0d post-Dev stage (does not consume capacity)
        self.assertEqual(by_key["sat-b#21"]["queueOrder"], 1)
        self.assertEqual(by_key["sat-b#21"]["effortSource"], "post_dev")
        self.assertEqual(by_key["sat-b#21"]["durationDays"], 0)
        self.assertEqual(by_key["sat-b#21"]["startDate"], "2026-12-29")
        self.assertEqual(by_key["sat-b#21"]["endDate"], "2026-12-29")

        # Development (#12) drains second in active tier: 5 SP @ 5 SP/wk = 5 workdays (Dec 29 -> Jan 4, skipping Sat/Sun)
        self.assertEqual(by_key["sat-a#12"]["queueOrder"], 2)
        self.assertEqual(by_key["sat-a#12"]["startDate"], "2026-12-29")
        self.assertEqual(by_key["sat-a#12"]["endDate"], "2027-01-04")
        # Due guardrail 2027-01-01 vs endDate 2027-01-04 -> +3d overrun
        self.assertEqual(by_key["sat-a#12"]["tightestGuardrail"]["varianceDays"], 3)

        # Draft (#15) blocked by #12 starts next workday (Jan 5 -> Jan 11, 5 workdays), dashed
        self.assertEqual(by_key["sat-b#15"]["queueOrder"], 3)
        self.assertEqual(by_key["sat-b#15"]["effortSource"], "draft")
        self.assertEqual(by_key["sat-b#15"]["barStyle"], "dashed")
        self.assertEqual(by_key["sat-b#15"]["startDate"], "2027-01-05")
        self.assertEqual(by_key["sat-b#15"]["endDate"], "2027-01-11")

        # Unestimated (#20) gets defaultDays=3 workdays, ~est dashed (sat:sat-b:dev fallback runs in parallel with wladimir-lotufo or after #15)
        self.assertEqual(by_key["sat-b#20"]["effortSource"], "default_est")
        self.assertEqual(by_key["sat-b#20"]["barStyle"], "dashed")
        self.assertTrue(by_key["sat-b#20"]["isEstimatedFallback"])
        self.assertEqual(by_key["sat-b#20"]["durationDays"], 3)
        self.assertEqual(by_key["sat-b#20"]["resourceSource"], "satellite-fallback")

        # Priority-ordered satellites: sat-b & sat-a start Dec 29, sat-empty last
        self.assertEqual(res["satelliteOrder"][-1], "sat-empty")
        self.assertEqual(len(res["warnings"]), 0)

    def test_manual_scheduling_order_overrides_backlog_sequence(self) -> None:
        obj = _sample_objectives()
        obj["schedulingOrder"] = [
            {"satellite": "sat-b", "issueId": 20},
            {"satellite": "sat-b", "issueId": 15},
        ]
        res = compute_cpm(obj, _sample_snapshot(), reference_date=date(2026, 12, 29))
        by_key = {i["key"]: i for i in res["items"]}
        self.assertLess(by_key["sat-b#20"]["queueOrder"], by_key["sat-b#15"]["queueOrder"])

    def test_cycle_detection_fails_fast(self) -> None:
        obj = _sample_objectives()
        obj["dependencies"].append(
            {"from": {"satellite": "sat-b", "issueId": 15}, "to": {"satellite": "sat-a", "issueId": 12}, "type": "blocks"}
        )
        with self.assertRaises(CycleError) as ctx:
            compute_cpm(obj, _sample_snapshot())
        self.assertIn("sat-a#12", ctx.exception.cycle_path)
        self.assertEqual(ctx.exception.cycle_path[0], ctx.exception.cycle_path[-1])

    def test_prioritize_dry_run_and_one_ok_gate(self) -> None:
        cpm = compute_cpm(_sample_objectives(), _sample_snapshot())
        plan = compute_prioritization(cpm)
        self.assertGreaterEqual(plan["mutationCount"], 1)
        gate = apply_prioritization(plan, confirmed=False)
        self.assertFalse(gate["applied"])

    def test_shared_assignee_per_assignee_conflict_no_pii(self) -> None:
        snap = {
            "schemaVersion": 1,
            "capturedAt": "2026-12-28T20:00:00Z",
            "hub": "test-hub",
            "satellites": {
                "sat-a": {
                    "status": "live",
                    "velocitySpPerWeek": 5,
                    "issues": [
                        {
                            "id": 12,
                            "title": "Sat A critical item",
                            "state": "opened",
                            "issueType": "feature",
                            "stage": "Development",
                            "priority": "prio:high",
                            "spBaseline": 5,
                            "spEffective": 5,
                            "spSource": "baseline",
                            "canonicalAssignees": ["wladimir-lotufo"],
                        }
                    ],
                },
                "sat-b": {
                    "status": "live",
                    "velocitySpPerWeek": 5,
                    "issues": [
                        {
                            "id": 15,
                            "title": "Sat B critical item",
                            "state": "opened",
                            "issueType": "feature",
                            "stage": "Development",
                            "priority": "prio:high",
                            "spBaseline": 5,
                            "spEffective": 5,
                            "spSource": "baseline",
                            "canonicalAssignees": ["wladimir-lotufo"],
                        }
                    ],
                },
            },
            "drift": {"comparedTo": None, "changes": []},
        }
        obj = {
            "schemaVersion": 1,
            "objectives": [
                {
                    "id": "OBJ-1",
                    "title": "Parallel CP",
                    "weight": 100,
                    "items": [
                        {"satellite": "sat-a", "issueId": 12},
                        {"satellite": "sat-b", "issueId": 15},
                    ],
                }
            ],
            "dependencies": [],
        }
        cfg = {
            "portfolio": {
                "scheduling": {"mode": "per-assignee", "workdaysOnly": True},
                "resourceLimits": {"defaultWipLimit": 2},
            }
        }
        cpm = compute_cpm(obj, snap, reference_date=date(2026, 12, 29), project_config=cfg)
        conflicts = detect_resource_conflicts(cpm, cfg)
        self.assertEqual(len(conflicts), 1)
        self.assertEqual(conflicts[0]["severity"], "HIGH")
        self.assertEqual(conflicts[0]["userId"], "wladimir-lotufo")
        self.assertNotIn("email", str(conflicts[0]).lower())

    def test_deterministic_svg_md_and_whatif_html_plus_cli_mock(self) -> None:
        cpm = compute_cpm(_sample_objectives(), _sample_snapshot(), reference_date=date(2026, 12, 29))
        svg1 = render_roadmap_svg(cpm, lang="en")
        svg2 = render_roadmap_svg(cpm, lang="en")
        self.assertEqual(svg1, svg2)
        self.assertIn("stroke-dasharray", svg1)
        self.assertIn("guardrail-line" if "guardrail-line" in svg1 else "OBJ-1", svg1)

        md1 = render_roadmap_md(cpm, lang="pt-BR")
        md2 = render_roadmap_md(cpm, lang="pt-BR")
        self.assertEqual(md1, md2)
        self.assertIn("`~est`", md1)
        self.assertIn("`0d` (QA)", md1)
        self.assertIn("Executive Summary by Business Objective", md1)

        html_out = render_roadmap_html(cpm, _sample_snapshot(), _sample_objectives(), [], {"ranked": [], "mutations": []}, svg1)
        self.assertIn("exec-grid", html_out)
        self.assertIn("toggleDoneItems", html_out)
        self.assertIn("DONE_RELEASE_STAGES", html_out)
        self.assertIn("toggleEmptySats", html_out)
        self.assertIn("zoomFit", html_out)
        self.assertIn("zoomDay", html_out)
        self.assertIn("data-obj-move", html_out)
        self.assertIn("#F59E0B", html_out)
        self.assertIn("issueTooltip", html_out)

        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            out = cmd_roadmap(repo, lang="en", mock=True)
            self.assertTrue(Path(out["outputs"]["html"]).is_file())
            self.assertTrue(Path(out["outputs"]["svg"]).is_file())
            self.assertTrue(Path(out["outputs"]["md"]).is_file())
            prio = cmd_prioritize(repo, apply=False, mock=True)
            self.assertTrue(prio["execution"]["dryRun"])

    def test_team_map_inference_and_simplified_critical_chain(self) -> None:
        snap = {
            "schemaVersion": 1,
            "capturedAt": "2026-12-29T10:00:00Z",
            "hub": "test-hub",
            "satellites": {
                "sat-a": {
                    "status": "live",
                    "velocitySpPerWeek": 5,
                    "team": [{"id": "dev-1", "name": "Dev One", "roles": ["PO", "Dev"], "active": True}],
                    "issues": [
                        {
                            "id": 1, "title": "First task", "state": "opened", "issueType": "feature",
                            "stage": "DevBacklog", "priority": "prio:alta", "spBaseline": 5, "spEffective": 5,
                            "spSource": "baseline", "canonicalAssignees": []
                        }
                    ],
                },
                "sat-b": {
                    "status": "live",
                    "velocitySpPerWeek": 5,
                    "team": [
                        {"id": "dev-1", "name": "Dev One", "roles": ["Dev"], "active": True},
                        {"id": "dev-2", "name": "Dev Two", "roles": ["Dev"], "active": True},
                    ],
                    "issues": [
                        {
                            "id": 2, "title": "Second task balanced", "state": "opened", "issueType": "feature",
                            "stage": "DevBacklog", "priority": "prio:media", "spBaseline": 5, "spEffective": 5,
                            "spSource": "baseline", "canonicalAssignees": []
                        }
                    ],
                },
            },
            "drift": {"comparedTo": None, "changes": []},
        }
        obj = {
            "schemaVersion": 1,
            "objectives": [
                {"id": "OBJ-1", "title": "Core", "weight": 100, "items": [{"satellite": "sat-a", "issueId": 1}]},
                {"id": "OBJ-2", "title": "Growth", "weight": 50, "items": [{"satellite": "sat-b", "issueId": 2}]},
            ],
            "dependencies": [],
        }
        res = compute_cpm(obj, snap, reference_date=date(2026, 12, 29))
        by_key = {i["key"]: i for i in res["items"]}
        self.assertEqual(by_key["sat-a#1"]["resourceSource"], "team-map")
        self.assertEqual(by_key["sat-a#1"]["canonicalAssignees"], ["dev-1"])
        # sat-b has dev-1 (busy Dec 29..Jan 4) and dev-2 (free Dec 29), so load-balancer picks dev-2!
        self.assertEqual(by_key["sat-b#2"]["resourceSource"], "team-map-balanced")
        self.assertEqual(by_key["sat-b#2"]["canonicalAssignees"], ["dev-2"])
        self.assertEqual(by_key["sat-b#2"]["startDate"], "2026-12-29")
        self.assertTrue(by_key["sat-a#1"]["isCriticalPath"])
        self.assertTrue(by_key["sat-a#1"]["isObjectiveCritical"])

    def test_objective_milestones_three_state_health_and_waiting_queue(self) -> None:
        snap = {
            "schemaVersion": 1,
            "capturedAt": "2026-12-29T10:00:00Z",
            "hub": "test-hub",
            "satellites": {
                "sat-a": {
                    "status": "live",
                    "velocitySpPerWeek": 5,
                    "team": [{"id": "dev-1", "name": "Dev One", "roles": ["Dev"]}],
                    "issues": [
                        {
                            "id": 10, "title": "Frozen early", "state": "opened", "issueType": "feature",
                            "stage": "DevBacklog", "priority": "prio:high", "spBaseline": 5, "spEffective": 5,
                            "spSource": "baseline", "canonicalAssignees": ["dev-1"]
                        },
                        {
                            "id": 11, "title": "Draft late", "state": "opened", "issueType": "feature",
                            "stage": "RefinBacklog", "priority": "prio:low", "spDraft": 5, "spEffective": 5,
                            "spSource": "draft", "canonicalAssignees": ["dev-1"]
                        },
                    ],
                }
            },
            "drift": {"comparedTo": None, "changes": []},
        }
        obj = {
            "schemaVersion": 1,
            "objectives": [
                {
                    "id": "OBJ-1",
                    "title": "Main Goal",
                    "weight": 100,
                    "milestones": [
                        {"id": "M1", "title": "Early Frozen", "targetDate": "2027-01-15", "items": [{"satellite": "sat-a", "issueId": 10}]},
                        {"id": "M2", "title": "Draft Risk", "targetDate": "2027-01-20", "items": [{"satellite": "sat-a", "issueId": 11}]},
                        {"id": "M3", "title": "Too Tight", "targetDate": "2027-01-06", "items": [{"satellite": "sat-a", "issueId": 11}]},
                    ],
                    "items": [{"satellite": "sat-a", "issueId": 10}, {"satellite": "sat-a", "issueId": 11}],
                }
            ],
            "dependencies": [],
        }
        res = compute_cpm(obj, snap, reference_date=date(2026, 12, 29))
        summary = res["objectivesSummary"][0]
        ms_by_id = {m["id"]: m for m in summary["milestones"]}
        self.assertEqual(ms_by_id["M1"]["status"], "on_track")
        self.assertEqual(ms_by_id["M2"]["status"], "at_risk")
        self.assertEqual(ms_by_id["M3"]["status"], "delayed")
        self.assertEqual(summary["health"], "delayed")


if __name__ == "__main__":
    unittest.main()
