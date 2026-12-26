#!/usr/bin/env python3
"""Unit tests for render_timeline_svg.py."""

from __future__ import annotations

import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from render_timeline_svg import build_svg, main, simulate_schedule


SAMPLE_PLAN = {
    "project": "example-app",
    "dev_capacity_hours": 4.0,
    "dev_minutes_per_sp": 10.0,
    "cadence": {
        "refin_days": [0, 2, 4],
        "refin_hours_per_session": 2.0,
    },
    "participants": [
        {"name": "Tech Lead / Dev", "daily_hours": 4.0, "is_dev": True, "color": "#059669"},
        {"name": "Marcio (Business/UAT)", "daily_hours": 6.0, "is_dev": False, "color": "#D97706"},
        {"name": "Shony (Business/UAT)", "daily_hours": 4.0, "is_dev": False, "color": "#2563EB"},
    ],
    "waves": [
        {"id": "Wave 0", "title": "Foundation & Security", "us_count": 7, "sp": 71, "refin_hours": 3.99, "uat_close_lag": 2},
        {"id": "Wave 1", "title": "Core Operational", "us_count": 17, "sp": 214, "refin_hours": 18.66, "uat_close_lag": 3, "milestone_tag": "MVP", "highlight": True},
        {"id": "Wave 2", "title": "Liquidity & Finance", "us_count": 7, "sp": 81, "refin_hours": 7.01, "uat_close_lag": 2},
        {"id": "Wave 3", "title": "Legal, Tax & ERP", "us_count": 7, "sp": 86, "refin_hours": 7.57, "uat_close_lag": 3, "milestone_tag": "Brasil", "highlight": True, "milestone_color": "#0369A1"},
        {"id": "Wave 4", "title": "CVM / BACEN", "us_count": 3, "sp": 34, "refin_hours": 3.79, "uat_close_lag": 3, "milestone_tag": "Total", "highlight": True, "milestone_color": "#0F172A"},
    ],
}


class TestRenderTimelineSvg(unittest.TestCase):
    def test_simulate_schedule_matches_expected_milestones(self) -> None:
        sim = simulate_schedule(SAMPLE_PLAN)
        self.assertEqual(sim["total_us"], 41)
        self.assertEqual(sim["total_sp"], 486)
        self.assertAlmostEqual(sim["total_refin_hours"], 41.02, places=2)
        self.assertAlmostEqual(sim["total_dev_hours"], 81.0, places=2)
        self.assertEqual(sim["production_end"], 35)
        self.assertEqual(sim["total_days"], 38)
        self.assertEqual(sim["waves"][0]["uat_end"], 6)
        self.assertEqual(sim["waves"][1]["uat_end"], 23)
        self.assertEqual(sim["waves"][3]["uat_end"], 35)
        self.assertEqual(sim["waves"][4]["uat_end"], 38)
        self.assertAlmostEqual(sim["total_uat_free_hours"], 298.0, places=1)

    def test_build_svg_valid_xml_en_and_ptbr(self) -> None:
        sim = simulate_schedule(SAMPLE_PLAN)
        for lang in ("en", "pt-BR"):
            svg = build_svg(SAMPLE_PLAN, sim, lang=lang)
            root = ET.fromstring(svg)
            self.assertTrue(root.tag.endswith("svg"))
            self.assertIn("example-app", svg)
            self.assertIn("D+38 Total", svg)

    def test_cli_end_to_end(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            plan_file = Path(tmp) / "plan.json"
            out_svg = Path(tmp) / "timeline.svg"
            plan_file.write_text(json.dumps(SAMPLE_PLAN), encoding="utf-8")
            rc = main(["--plan", str(plan_file), "--out", str(out_svg), "--lang", "pt-BR"])
            self.assertEqual(rc, 0)
            self.assertTrue(out_svg.exists())
            ET.parse(out_svg)


if __name__ == "__main__":
    unittest.main()
