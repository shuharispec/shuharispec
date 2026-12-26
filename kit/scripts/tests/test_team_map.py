import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import generate_team_map as gtm  # noqa: E402


class TeamMapTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_dogfood_shuharispec_repo_is_valid(self) -> None:
        root = gtm.default_repo_root()
        ok, errors = gtm.validate_team_map(root)
        self.assertTrue(ok, f"ShuhariSpec team-map validation failed: {errors}")

    def test_init_and_render_pt_br_without_pii(self) -> None:
        gtm.init_team_map(self.repo, project_name="projeto-alpha", language="pt-BR", with_local_template=True)
        map_path = self.repo / gtm.TEAM_MAP_REL
        data = json.loads(map_path.read_text("utf-8"))
        data["users"] = [
            {
                "id": "ana-silva",
                "name": "Ana Silva",
                "kind": "internal",
                "roles": ["PO", "QA"],
                "handles": {"gitlab": "@anasilva"},
                "preferredChannels": ["gitlab"],
            },
            {
                "id": "cliente-acme",
                "name": "Carlos Cliente",
                "kind": "external",
                "roles": ["Business"],
                "handles": {},
                "preferredChannels": [],
            },
        ]
        map_path.write_text(json.dumps(data, indent=2), encoding="utf-8")

        # Add local sensitive contact that must NEVER appear in MD/HTML
        local_path = self.repo / gtm.LOCAL_CONTACTS_REL
        local_path.write_text(
            json.dumps({"schemaVersion": 1, "users": {"cliente-acme": {"phone": "+55 31 99999-8888"}}}),
            encoding="utf-8",
        )

        md_path, html_path = gtm.render_outputs(self.repo)
        md_text = md_path.read_text("utf-8")
        html_text = html_path.read_text("utf-8")

        self.assertIn("Mapa de Usuários, Papéis & Plano de Comunicação", md_text)
        self.assertIn("Ana Silva", md_text)
        self.assertIn("Carlos Cliente", html_text)
        self.assertNotIn("+55 31 99999-8888", md_text)
        self.assertNotIn("+55 31 99999-8888", html_text)

    def test_cross_project_user_import(self) -> None:
        src_repo = self.repo / "src"
        dst_repo = self.repo / "dst"
        src_repo.mkdir()
        dst_repo.mkdir()

        gtm.init_team_map(src_repo, project_name="proj-a")
        src_map = src_repo / gtm.TEAM_MAP_REL
        sdata = json.loads(src_map.read_text("utf-8"))
        sdata["users"].append(
            {
                "id": "joao-dev",
                "name": "Joao Souza",
                "kind": "internal",
                "roles": ["Dev"],
                "handles": {"gitlab": "@joao"},
                "preferredChannels": ["gitlab"],
            }
        )
        src_map.write_text(json.dumps(sdata, indent=2), encoding="utf-8")

        gtm.init_team_map(dst_repo, project_name="proj-b")
        imported = gtm.import_user(src_repo, dst_repo, "joao-dev", roles=["TechLead", "QA"])
        self.assertEqual(imported["id"], "joao-dev")
        self.assertEqual(imported["roles"], ["TechLead", "QA"])
        self.assertEqual(imported["handles"], {"gitlab": "@joao"})

        # Source project roles remain untouched
        src_after = json.loads(src_map.read_text("utf-8"))
        self.assertEqual(src_after["users"][0]["roles"], ["Dev"])

    def test_pii_guardrail_and_gitignore_enforcement(self) -> None:
        gtm.init_team_map(self.repo, project_name="guard-test")
        map_path = self.repo / gtm.TEAM_MAP_REL
        data = json.loads(map_path.read_text("utf-8"))
        data["users"].append(
            {
                "id": "bob",
                "name": "Bob",
                "kind": "internal",
                "roles": ["Dev"],
                "handles": {"phone": "+55 31 98888-7777"},
            }
        )
        map_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        ok, errors = gtm.validate_team_map(self.repo)
        self.assertFalse(ok)
        self.assertTrue(any("PII guardrail" in e for e in errors))

        # Fix PII, then remove .gitignore rule
        data["users"][0]["handles"] = {"gitlab": "@bob"}
        map_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        (self.repo / ".gitignore").write_text("node_modules/\n", encoding="utf-8")
        ok2, errors2 = gtm.validate_team_map(self.repo)
        self.assertFalse(ok2)
        self.assertTrue(any(".gitignore" in e for e in errors2))

    def test_hybrid_merge_at_read_time(self) -> None:
        gtm.init_team_map(self.repo, project_name="merge-test")
        map_path = self.repo / gtm.TEAM_MAP_REL
        data = json.loads(map_path.read_text("utf-8"))
        data["users"].append(
            {
                "id": "maria-qa",
                "name": "Maria",
                "kind": "internal",
                "roles": ["QA"],
                "handles": {"gitlab": "@maria"},
            }
        )
        map_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        (self.repo / gtm.LOCAL_CONTACTS_REL).write_text(
            json.dumps({"schemaVersion": 1, "users": {"maria-qa": {"phone": "+55 11 91234-5678"}}}),
            encoding="utf-8",
        )

        view = gtm.show_team_map(self.repo, role="QA")
        self.assertEqual(len(view["users"]), 1)
        self.assertEqual(view["users"][0]["localContacts"]["phone"], "+55 11 91234-5678")
        # Public file must remain untouched
        self.assertNotIn("localContacts", map_path.read_text("utf-8"))

    def test_resolve_handoff_targets_mentions_and_external_drafts_no_pii_in_gitlab(self) -> None:
        gtm.init_team_map(self.repo, project_name="handoff-test")
        map_path = self.repo / gtm.TEAM_MAP_REL
        data = json.loads(map_path.read_text("utf-8"))
        data["channels"].append(
            {
                "id": "whatsapp-alerts",
                "tool": "whatsapp",
                "name": "WhatsApp Alerts",
                "purpose": "Urgent QA handoffs",
                "skillAdapter": "whatsapp",
            }
        )
        data["users"].append(
            {
                "id": "maria-qa",
                "name": "Maria QA",
                "kind": "internal",
                "roles": ["QA"],
                "handles": {"gitlab": "@maria_qa"},
                "preferredChannels": ["gitlab", "whatsapp-alerts"],
            }
        )
        data["communicationPlan"].append(
            {
                "id": "dev-to-qa-wa",
                "eventType": "handoff",
                "trigger": "Development -> QABacklog",
                "channelId": "whatsapp-alerts",
                "responsibleRoles": ["Dev"],
                "notifiedRoles": ["QA"],
                "cadenceOrSla": "Immediate",
                "messageTemplate": "QA alert for {issue}: {url} {mentions}",
            }
        )
        map_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        (self.repo / gtm.LOCAL_CONTACTS_REL).write_text(
            json.dumps({"schemaVersion": 1, "users": {"maria-qa": {"phone": "+55 31 99999-0000"}}}),
            encoding="utf-8",
        )

        res = gtm.resolve_handoff_targets(
            self.repo,
            "Dev -> QABacklog",
            issue="31",
            title="Workflow integration",
            url="https://gitlab.example/mr/20",
        )
        self.assertTrue(res["found"])
        self.assertEqual(res["gitlabMentions"], ["@maria_qa"])
        self.assertIn("@maria_qa", res["gitlabNoteDraft"])
        self.assertIn("#31", res["gitlabNoteDraft"])
        self.assertNotIn("+55 31 99999-0000", res["gitlabNoteDraft"])
        self.assertEqual(len(res["externalDrafts"]), 1)
        ext = res["externalDrafts"][0]
        self.assertEqual(ext["tool"], "whatsapp")
        self.assertEqual(ext["skillAdapter"], "whatsapp")
        self.assertTrue(ext["requiresConfirmation"])
        self.assertEqual(ext["recipients"][0]["localContacts"]["phone"], "+55 31 99999-0000")

    def test_resolve_handoff_targets_graceful_fallback_when_map_missing(self) -> None:
        res = gtm.resolve_handoff_targets(self.repo, "Dev -> QABacklog", issue="99")
        self.assertFalse(res["found"])
        self.assertEqual(res["gitlabMentions"], [])
        self.assertEqual(res["gitlabNoteDraft"], "")
        self.assertEqual(res["externalDrafts"], [])

    def test_resolve_actor_override_glab_git_fail_closed_and_no_pii(self) -> None:
        missing = gtm.resolve_actor(self.repo)
        self.assertFalse(missing["found"])
        self.assertFalse(missing["resolved"])
        self.assertIn("/team init", missing["error"])

        gtm.init_team_map(self.repo, project_name="actor-test")
        map_path = self.repo / gtm.TEAM_MAP_REL
        data = json.loads(map_path.read_text("utf-8"))
        data["users"] = [
            {
                "id": "maria-qa",
                "name": "Maria QA",
                "kind": "internal",
                "roles": ["Dev", "QA"],
                "handles": {"gitlab": "@maria_qa"},
            }
        ]
        map_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        (self.repo / gtm.LOCAL_CONTACTS_REL).write_text(
            json.dumps({"schemaVersion": 1, "users": {"maria-qa": {"phone": "+55 31 99999-0000"}}}),
            encoding="utf-8",
        )

        by_glab = gtm.resolve_actor(self.repo, glab_handle="maria_qa", git_user_name="Other")
        self.assertTrue(by_glab["resolved"])
        self.assertEqual(by_glab["source"], "glab")
        self.assertEqual(by_glab["actor"]["roles"], ["Dev", "QA"])
        self.assertNotIn("localContacts", by_glab["actor"])

        by_git = gtm.resolve_actor(self.repo, glab_handle="", git_user_name="Maria QA")
        self.assertTrue(by_git["resolved"])
        self.assertEqual(by_git["source"], "git")

        by_override = gtm.resolve_actor(self.repo, user_override="maria-qa", glab_handle="", git_user_name="")
        self.assertTrue(by_override["resolved"])
        self.assertEqual(by_override["source"], "override")

        unknown = gtm.resolve_actor(self.repo, user_override="ghost")
        self.assertFalse(unknown["resolved"])


if __name__ == "__main__":
    unittest.main()
