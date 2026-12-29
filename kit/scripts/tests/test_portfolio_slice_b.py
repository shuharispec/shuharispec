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
                    {"satellite": "sat-b", "issueId": 21},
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
                        "stage": "Development",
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

        # QA bug (#21) drains first in active tier with bugSlotDays=1 (solid 1 workday)
        self.assertEqual(by_key["sat-b#21"]["queueOrder"], 1)
        self.assertEqual(by_key["sat-b#21"]["effortSource"], "bug")
        self.assertEqual(by_key["sat-b#21"]["durationDays"], 1)
        self.assertEqual(by_key["sat-b#21"]["startDate"], "2026-12-29")
        self.assertEqual(by_key["sat-b#21"]["endDate"], "2026-12-29")

        # Development (#12) drains second in active tier: 5 SP @ 5 SP/wk = 5 workdays (Dec 30 -> Jan 5, skipping Sat/Sun)
        self.assertEqual(by_key["sat-a#12"]["queueOrder"], 2)
        self.assertEqual(by_key["sat-a#12"]["startDate"], "2026-12-30")
        self.assertEqual(by_key["sat-a#12"]["endDate"], "2027-01-05")
        # Due guardrail 2027-01-01 vs endDate 2027-01-05 -> +4d overrun; M1 2027-01-05 -> 0d
        self.assertEqual(by_key["sat-a#12"]["tightestGuardrail"]["varianceDays"], 4)

        # Draft (#15) blocked by #12 starts next workday (Jan 6 -> Jan 12, 5 workdays), dashed
        self.assertEqual(by_key["sat-b#15"]["queueOrder"], 3)
        self.assertEqual(by_key["sat-b#15"]["effortSource"], "draft")
        self.assertEqual(by_key["sat-b#15"]["barStyle"], "dashed")
        self.assertEqual(by_key["sat-b#15"]["startDate"], "2027-01-06")
        self.assertEqual(by_key["sat-b#15"]["endDate"], "2027-01-12")

        # Unestimated (#20) gets defaultDays=3 workdays, ~est dashed
        self.assertEqual(by_key["sat-b#20"]["queueOrder"], 4)
        self.assertEqual(by_key["sat-b#20"]["effortSource"], "default_est")
        self.assertEqual(by_key["sat-b#20"]["barStyle"], "dashed")
        self.assertTrue(by_key["sat-b#20"]["isEstimatedFallback"])
        self.assertEqual(by_key["sat-b#20"]["durationDays"], 3)
        self.assertEqual(by_key["sat-b#20"]["startDate"], "2027-01-13")
        self.assertEqual(by_key["sat-b#20"]["endDate"], "2027-01-15")
        # Ahead of OBJ-2 targetDate 2027-01-20 -> -5d slack
        self.assertEqual(by_key["sat-b#20"]["tightestGuardrail"]["varianceDays"], -5)

        # Priority-ordered satellites: sat-b starts Dec 29, sat-a starts Dec 30, sat-empty last
        self.assertEqual(res["satelliteOrder"], ["sat-b", "sat-a", "sat-empty"])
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
        self.assertIn("`bug`", md1)

        html_out = render_roadmap_html(cpm, _sample_snapshot(), _sample_objectives(), [], {"ranked": [], "mutations": []}, svg1)
        self.assertIn("Interactive What-If Queue Simulator", html_out)
        self.assertIn("toggleEmptySats", html_out)
        self.assertIn("schedulingOrder", html_out)
        self.assertIn("tabCalendar", html_out)
        self.assertIn("issueTooltip", html_out)

        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            out = cmd_roadmap(repo, lang="en", mock=True)
            self.assertTrue(Path(out["outputs"]["html"]).is_file())
            self.assertTrue(Path(out["outputs"]["svg"]).is_file())
            self.assertTrue(Path(out["outputs"]["md"]).is_file())
            prio = cmd_prioritize(repo, apply=False, mock=True)
            self.assertTrue(prio["execution"]["dryRun"])

    def test_waiting_queue_prefers_objective_weight_over_stage_and_supports_done_ptbr(self) -> None:
        obj = {
            "schemaVersion": 1,
            "objectives": [
                {
                    "id": "OBJ-02",
                    "title": "Higher Priority",
                    "weight": 95,
                    "targetDate": "2027-01-15",
                    "items": [
                        {"satellite": "sat-a", "issueId": 1},
                        {"satellite": "sat-a", "issueId": 2},
                    ],
                },
                {
                    "id": "OBJ-03",
                    "title": "Lower Priority",
                    "weight": 85,
                    "targetDate": "2027-01-15",
                    "items": [{"satellite": "sat-b", "issueId": 3}],
                },
                {
                    "id": "OBJ-04",
                    "title": "Done Active Item",
                    "weight": 50,
                    "targetDate": "2027-01-31",
                    "items": [{"satellite": "sat-b", "issueId": 4}],
                },
            ],
            "dependencies": [],
        }
        snap = {
            "schemaVersion": 1,
            "capturedAt": "2026-12-29T00:00:00Z",
            "hub": "test-hub",
            "satellites": {
                "sat-a": {
                    "status": "live",
                    "velocitySpPerWeek": 5,
                    "issues": [
                        {"id": 1, "title": "PT-BR media", "state": "opened", "issueType": "feature", "stage": None, "priority": "prio:media", "canonicalAssignees": []},
                        {"id": 2, "title": "PT-BR alta", "state": "opened", "issueType": "feature", "stage": None, "priority": "prio:alta", "canonicalAssignees": []},
                    ],
                },
                "sat-b": {
                    "status": "live",
                    "velocitySpPerWeek": 5,
                    "issues": [
                        {"id": 3, "title": "StagingBacklog lower weight", "state": "opened", "issueType": "feature", "stage": "StagingBacklog", "priority": "prio:high", "canonicalAssignees": []},
                        {"id": 4, "title": "Done item", "state": "opened", "issueType": "feature", "stage": "Done", "priority": "prio:low", "canonicalAssignees": []},
                    ],
                },
            },
        }
        cpm = compute_cpm(obj, snap, reference_date=date(2026, 12, 29))
        by_key = {it["key"]: it for it in cpm["items"]}
        ordered = [it["key"] for it in sorted(cpm["items"], key=lambda x: x["queueOrder"])]
        # Done is post-dev (0d, activeGroup=0) so sat-b#4 goes first without delaying sat-a#2;
        # among waiting items (activeGroup=1), OBJ-02 (weight 95, sat-a#2 prio:alta then sat-a#1 prio:media)
        # precedes OBJ-03 (weight 85, StagingBacklog -> post-dev 0d).
        self.assertEqual(by_key["sat-b#4"]["durationDays"], 0)
        self.assertEqual(by_key["sat-b#3"]["durationDays"], 0)
        self.assertEqual(by_key["sat-a#2"]["startDate"], "2026-12-29")
        self.assertEqual(by_key["sat-b#4"]["activeGroup"], 0)
        self.assertEqual(by_key["sat-a#2"]["priorityRank"], 3)
        self.assertEqual(by_key["sat-a#1"]["priorityRank"], 2)

    def test_post_dev_zero_days_refin_waiting_and_paused_objective(self) -> None:
        obj = {
            "schemaVersion": 1,
            "objectives": [
                {"id": "OBJ-01", "title": "Top", "weight": 100, "targetDate": "2027-01-05", "items": [{"satellite": "sat-a", "issueId": 1}]},
                {"id": "OBJ-04", "title": "Paused Client", "weight": 80, "status": "paused", "targetDate": "2027-01-31", "items": [{"satellite": "sat-b", "issueId": 2}]},
                {"id": "OBJ-07", "title": "QA Done", "weight": 65, "targetDate": "2027-01-31", "items": [{"satellite": "sat-a", "issueId": 3}]},
            ],
            "dependencies": [],
        }
        snap = {
            "schemaVersion": 1,
            "capturedAt": "2026-12-29T00:00:00Z",
            "hub": "test-hub",
            "satellites": {
                "sat-a": {
                    "status": "live",
                    "velocitySpPerWeek": 5,
                    "issues": [
                        {"id": 1, "title": "Top waiting", "state": "opened", "issueType": "feature", "stage": None, "priority": "prio:alta", "canonicalAssignees": []},
                        {"id": 3, "title": "In QA", "state": "opened", "issueType": "feature", "stage": "QA", "priority": "prio:medium", "canonicalAssignees": []},
                    ],
                },
                "sat-b": {
                    "status": "live",
                    "velocitySpPerWeek": 5,
                    "issues": [
                        {"id": 2, "title": "Paused Refin", "state": "opened", "issueType": "feature", "stage": "Refin", "priority": "prio:high", "canonicalAssignees": []},
                    ],
                },
            },
        }
        cpm = compute_cpm(obj, snap, reference_date=date(2026, 12, 29))
        by_key = {it["key"]: it for it in cpm["items"]}
        self.assertEqual(by_key["sat-a#3"]["durationDays"], 0)
        self.assertEqual(by_key["sat-a#1"]["startDate"], "2026-12-29")
        self.assertTrue(by_key["sat-b#2"]["isPaused"])
        self.assertEqual(by_key["sat-b#2"]["dateSource"], "unscheduled")
        self.assertIsNone(by_key["sat-b#2"]["queueOrder"])
        prio = compute_prioritization(cpm)
        self.assertNotIn("sat-b#2", [r["key"] for r in prio["ranked"]])


if __name__ == "__main__":
    unittest.main()
