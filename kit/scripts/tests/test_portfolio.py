from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TOOLKIT = Path(__file__).resolve().parents[2]
PORTFOLIO_SCRIPTS = TOOLKIT / "skills" / "portfolio" / "scripts"
sys.path.insert(0, str(PORTFOLIO_SCRIPTS))

import gitlab_adapter  # noqa: E402
import portfolio  # noqa: E402


class PortfolioEngineTests(unittest.TestCase):
    def test_init_and_idempotent_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            hub = Path(tmp) / "brand-and-ops"
            hub.mkdir()

            res_init = portfolio.cmd_init(hub, name="brand-and-ops")
            self.assertEqual("hub", res_init["role"])
            self.assertTrue((hub / "docs" / "portfolio" / "objectives.json").is_file())
            self.assertTrue((hub / "docs" / "portfolio" / "snapshots" / ".gitkeep").is_file())
            self.assertFalse((hub / ".agents" / "skills").exists())

            first = portfolio.cmd_link(
                hub,
                satellite_id="content-studio",
                local_path="../content-studio",
                provider="gitlab",
                project_slug="shuharispec/content-studio",
                velocity=13.0,
            )
            self.assertEqual("added", first["status"])

            second = portfolio.cmd_link(
                hub,
                satellite_id="content-studio",
                velocity=21.0,
            )
            self.assertEqual("updated", second["status"])
            cfg = json.loads((hub / ".agents" / "project-config.json").read_text(encoding="utf-8"))
            self.assertEqual(1, len(cfg["portfolio"]["satellites"]))
            self.assertEqual(21.0, cfg["portfolio"]["satellites"][0]["velocitySpPerWeek"])

    def test_sync_hybrid_merges_local_estimates_and_zero_pii_team_with_drift(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            hub = root / "hub"
            sat = root / "content-studio"
            hub.mkdir()
            sat.mkdir()

            # Satellite local estimates.jsonl
            (sat / "docs" / "metrics").mkdir(parents=True)
            (sat / "docs" / "metrics" / "estimates.jsonl").write_text(
                json.dumps({"issue_iid": 15, "event": "baseline", "sp_baseline": 8}) + "\n",
                encoding="utf-8",
            )
            # Satellite public team-map.json + private team-contacts.local.json (must NEVER leak)
            (sat / ".agents").mkdir(parents=True)
            (sat / ".agents" / "team-map.json").write_text(
                json.dumps(
                    {
                        "users": [
                            {
                                "id": "wladimir",
                                "name": "Wladimir",
                                "handles": {"gitlab": "wladimir_l_com"},
                                "roles": ["Dev"],
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            (sat / ".agents" / "team-contacts.local.json").write_text(
                json.dumps({"wladimir": {"phone": "+5511999999999", "personalEmail": "secret@example.com"}}),
                encoding="utf-8",
            )

            portfolio.cmd_init(hub, name="brand-and-ops")
            portfolio.cmd_link(
                hub,
                satellite_id="content-studio",
                local_path="../content-studio",
                provider="gitlab",
                project_slug="shuharispec/content-studio",
                velocity=13.0,
            )

            remote_v1 = [
                gitlab_adapter.normalize_gitlab_issue(
                    {
                        "iid": 15,
                        "title": "Landing page launch",
                        "state": "opened",
                        "labels": ["Development", "prio:high"],
                        "due_date": "2027-01-10",
                        "milestone": {"title": "v1.0", "due_date": "2027-01-15"},
                        "assignees": [{"username": "wladimir_l_com"}],
                    }
                )
            ]
            with mock.patch.object(portfolio, "fetch_gitlab_issues", return_value=(remote_v1, None)):
                snap1 = portfolio.cmd_sync(hub)

            sat1 = snap1["snapshot"]["satellites"]["content-studio"]
            self.assertEqual("live", sat1["status"])
            self.assertTrue(sat1["sources"]["local"])
            self.assertTrue(sat1["sources"]["remote"])
            self.assertEqual(8, sat1["issues"][0]["spBaseline"])
            self.assertEqual(["wladimir"], sat1["issues"][0]["canonicalAssignees"])
            snap1_text = Path(snap1["snapshotPath"]).read_text(encoding="utf-8")
            self.assertNotIn("+5511999999999", snap1_text)
            self.assertNotIn("secret@example.com", snap1_text)

            # Second sync with shifted due_date -> drift detected, first snapshot untouched
            remote_v2 = [
                gitlab_adapter.normalize_gitlab_issue(
                    {
                        "iid": 15,
                        "title": "Landing page launch",
                        "state": "opened",
                        "labels": ["QABacklog", "prio:high"],
                        "due_date": "2027-01-15",
                        "milestone": {"title": "v1.0", "due_date": "2027-01-15"},
                        "assignees": [{"username": "wladimir_l_com"}],
                    }
                )
            ]
            with mock.patch.object(portfolio, "fetch_gitlab_issues", return_value=(remote_v2, None)):
                snap2 = portfolio.cmd_sync(hub)

            self.assertEqual(2, snap2["driftCount"])
            due_drift = next(c for c in snap2["snapshot"]["drift"]["changes"] if c["field"] == "dueDate")
            self.assertEqual(5, due_drift["deltaDays"])
            self.assertNotEqual(snap1["snapshotPath"], snap2["snapshotPath"])

    def test_sync_offline_falls_back_to_cached_snapshot_with_staleness_warning(self):
        with tempfile.TemporaryDirectory() as tmp:
            hub = Path(tmp) / "hub"
            hub.mkdir()
            portfolio.cmd_init(hub, name="brand-and-ops")
            portfolio.cmd_link(
                hub,
                satellite_id="content-studio",
                provider="gitlab",
                project_slug="shuharispec/content-studio",
            )

            live_issues = [
                gitlab_adapter.normalize_gitlab_issue(
                    {"iid": 20, "title": "Cached issue", "state": "opened", "labels": ["DevBacklog"]}
                )
            ]
            with mock.patch.object(portfolio, "fetch_gitlab_issues", return_value=(live_issues, None)):
                portfolio.cmd_sync(hub)

            with mock.patch.object(portfolio, "fetch_gitlab_issues", return_value=([], "network timeout")):
                cached_res = portfolio.cmd_sync(hub)

            sat_entry = cached_res["snapshot"]["satellites"]["content-studio"]
            self.assertEqual("cached", sat_entry["status"])
            self.assertIn("network timeout", sat_entry["staleWarning"])
            self.assertEqual(1, len(sat_entry["issues"]))

    def test_sync_mock_mode_writes_valid_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            hub = Path(tmp) / "hub"
            hub.mkdir()
            portfolio.cmd_init(hub, name="mock-hub")
            res = portfolio.cmd_sync(hub, mock=True)
            self.assertEqual(3, res["satelliteCount"])
            self.assertTrue(Path(res["snapshotPath"]).is_file())

    def test_sync_sp_cascade_draft_label_and_bug_invariant(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            hub = root / "hub"
            sat = root / "sat"
            hub.mkdir()
            (sat / "docs" / "metrics").mkdir(parents=True)
            (sat / "docs" / "metrics" / "estimates.jsonl").write_text(
                "\n".join([
                    json.dumps({"issue_iid": 1, "event": "draft", "sp_draft": 5}),
                    json.dumps({"issue_iid": 1, "event": "baseline", "sp_baseline": 8}),
                    json.dumps({"issue_iid": 1, "event": "revised", "sp_baseline": 8, "sp_revised": 13}),
                    json.dumps({"issue_iid": 2, "event": "draft", "sp_draft": 5}),
                    json.dumps({"issue_iid": 4, "event": "draft", "sp_draft": 3}),
                ]) + "\n",
                encoding="utf-8",
            )

            portfolio.cmd_init(hub, name="cascade-hub")
            portfolio.cmd_link(
                hub,
                satellite_id="sat",
                local_path="../sat",
                provider="gitlab",
                project_slug="shuharispec/sat",
                velocity=10.0,
            )

            remote = [
                gitlab_adapter.normalize_gitlab_issue({"iid": 1, "title": "Revised wins", "state": "opened", "labels": ["Development", "type:feature", "sp:8"]}),
                gitlab_adapter.normalize_gitlab_issue({"iid": 2, "title": "Draft only", "state": "opened", "labels": ["RefinBacklog", "type:feature"]}),
                gitlab_adapter.normalize_gitlab_issue({"iid": 3, "title": "Label fallback", "state": "opened", "labels": ["DevBacklog", "type:chore", "sp:3"]}),
                gitlab_adapter.normalize_gitlab_issue({"iid": 4, "title": "Bug zero SP", "state": "opened", "labels": ["QA", "type:bug", "sp:5"]}),
                gitlab_adapter.normalize_gitlab_issue({"iid": 5, "title": "No estimate", "state": "opened", "labels": ["Open", "type:feature"]}),
            ]
            with mock.patch.object(portfolio, "fetch_gitlab_issues", return_value=(remote, None)):
                res = portfolio.cmd_sync(hub)

            by_id = {i["id"]: i for i in res["snapshot"]["satellites"]["sat"]["issues"]}
            self.assertEqual((by_id[1]["spEffective"], by_id[1]["spSource"]), (13, "revised"))
            self.assertEqual(by_id[1]["spDraft"], 5)
            self.assertEqual(by_id[1]["spLabel"], 8)
            self.assertEqual((by_id[2]["spEffective"], by_id[2]["spSource"]), (5, "draft"))
            self.assertEqual((by_id[3]["spEffective"], by_id[3]["spSource"]), (3, "label"))
            self.assertEqual(by_id[3]["issueType"], "chore")
            self.assertEqual((by_id[4]["spEffective"], by_id[4]["spSource"], by_id[4]["issueType"]), (0, "bug", "bug"))
            self.assertEqual((by_id[5]["spEffective"], by_id[5]["spSource"]), (None, "none"))


if __name__ == "__main__":
    unittest.main()
