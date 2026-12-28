#!/usr/bin/env python3
"""Unit tests for /portfolio Slice B (CPM, Cycle Detection, Prioritization, Conflicts, Roadmaps)."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "skills" / "portfolio" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from cpm_engine import CycleError, compute_cpm  # noqa: E402
from portfolio import cmd_prioritize, cmd_roadmap  # noqa: E402
from prioritize import apply_prioritization, compute_prioritization  # noqa: E402
from resource_conflicts import detect_resource_conflicts  # noqa: E402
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
                "targetDate": "2027-02-15",
                "items": [
                    {"satellite": "sat-a", "issueId": 12},
                    {"satellite": "sat-b", "issueId": 15},
                ],
            },
            {
                "id": "OBJ-2",
                "title": "Docs Polish",
                "weight": 40,
                "targetDate": "2027-02-20",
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
                "velocitySpPerWeek": 7,
                "issues": [
                    {
                        "id": 12,
                        "title": "Dated critical item",
                        "state": "opened",
                        "stage": "Development",
                        "priority": "prio:medium",
                        "spBaseline": 7,
                        "spRevised": None,
                        "dueDate": "2027-01-14",
                        "canonicalAssignees": ["wladimir-lotufo"],
                    }
                ],
            },
            "sat-b": {
                "status": "cached",
                "staleWarning": "Using cached snapshot",
                "velocitySpPerWeek": 7,
                "issues": [
                    {
                        "id": 15,
                        "title": "Projected critical item",
                        "state": "opened",
                        "stage": "DevBacklog",
                        "priority": "prio:low",
                        "spBaseline": 14,
                        "spRevised": None,
                        "dueDate": None,
                        "canonicalAssignees": ["wladimir-lotufo"],
                    },
                    {
                        "id": 20,
                        "title": "Unscheduled item",
                        "state": "opened",
                        "stage": "Open",
                        "priority": "prio:low",
                        "spBaseline": None,
                        "spRevised": None,
                        "dueDate": None,
                        "canonicalAssignees": [],
                    },
                ],
            },
        },
        "drift": {"comparedTo": None, "changes": []},
    }


class TestPortfolioSliceB(unittest.TestCase):
    def test_cpm_hybrid_dates_and_critical_path(self) -> None:
        res = compute_cpm(_sample_objectives(), _sample_snapshot())
        by_key = {i["key"]: i for i in res["items"]}

        self.assertEqual(by_key["sat-a#12"]["dateSource"], "dated")
        self.assertTrue(by_key["sat-a#12"]["isCriticalPath"])
        self.assertEqual(by_key["sat-b#15"]["dateSource"], "projected")
        self.assertTrue(by_key["sat-b#15"]["isCriticalPath"])
        self.assertEqual(by_key["sat-b#20"]["dateSource"], "unscheduled")
        self.assertFalse(by_key["sat-b#20"]["isCriticalPath"])
        self.assertEqual(len(res["warnings"]), 1)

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

    def test_shared_assignee_high_conflict_no_pii(self) -> None:
        snap = _sample_snapshot()
        # Make sat-b#15 overlap sat-a#12 on official dates while both are on Critical Path
        snap["satellites"]["sat-b"]["issues"][0]["dueDate"] = "2027-01-14"
        cpm = compute_cpm(_sample_objectives(), snap)
        conflicts = detect_resource_conflicts(cpm)
        self.assertEqual(len(conflicts), 1)
        self.assertEqual(conflicts[0]["severity"], "HIGH")
        self.assertEqual(conflicts[0]["userId"], "wladimir-lotufo")
        self.assertNotIn("email", str(conflicts[0]).lower())

    def test_deterministic_svg_and_markdown_plus_cli_mock(self) -> None:
        cpm = compute_cpm(_sample_objectives(), _sample_snapshot())
        svg1 = render_roadmap_svg(cpm, lang="en")
        svg2 = render_roadmap_svg(cpm, lang="en")
        self.assertEqual(svg1, svg2)
        self.assertIn("stroke-dasharray", svg1)

        md1 = render_roadmap_md(cpm, lang="pt-BR")
        md2 = render_roadmap_md(cpm, lang="pt-BR")
        self.assertEqual(md1, md2)

        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            out = cmd_roadmap(repo, lang="en", mock=True)
            self.assertTrue(Path(out["outputs"]["html"]).is_file())
            self.assertTrue(Path(out["outputs"]["svg"]).is_file())
            self.assertTrue(Path(out["outputs"]["md"]).is_file())
            prio = cmd_prioritize(repo, apply=False, mock=True)
            self.assertTrue(prio["execution"]["dryRun"])


if __name__ == "__main__":
    unittest.main()
