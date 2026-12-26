#!/usr/bin/env python3
"""Unit tests for kaizen_queue.py (Continuous Improvement Queue & Helpdesk Engine)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from kaizen_queue import (
    DEFAULT_SHUHARISPEC_PROJECT,
    DEFAULT_QUEUE_PATH,
    append_queue_records,
    build_gitlab_issue_payload,
    build_triage_report,
    build_user_ticket_entry,
    compute_fingerprint,
    format_triage_markdown,
    infer_proposed_solution,
    infer_session_repo,
    infer_target_project,
    load_kaizen_config,
    main,
    read_queue_records,
    replay_queue_state,
    scan_antigravity_transcript,
    scan_brain_directory,
    scan_gemini_cli_log,
)


class TestRoutingAndFingerprinting(unittest.TestCase):
    def test_infer_target_project_routes_kit_vs_app(self) -> None:
        self.assertEqual(
            infer_target_project(
                "Error running .agents/skills/gitlab-issues/scripts/worklog.py",
                current_project="example-org/my-app",
            ),
            DEFAULT_SHUHARISPEC_PROJECT,
        )
        self.assertEqual(
            infer_target_project(
                "glab issue view 18 failed with tls: failed to verify certificate",
                command="glab issue view 18",
                current_project="example-org/my-app",
            ),
            DEFAULT_SHUHARISPEC_PROJECT,
        )
        self.assertEqual(
            infer_target_project(
                "NullReferenceException in AppService.cs when saving partner",
                files=["src/MyApp.Api/Services/AppService.cs"],
                current_project="example-org/my-app",
            ),
            "example-org/my-app",
        )

    def test_fingerprint_normalizes_volatile_tokens(self) -> None:
        fp1 = compute_fingerprint(
            "cli",
            r"Command exited with code 1 at C:\Users\dev\file.py line 42 for #18",
        )
        fp2 = compute_fingerprint(
            "cli",
            r"Command exited with code 1 at D:\other\dir\file.py line 99 for #45",
        )
        self.assertEqual(fp1, fp2)


class TestPostSessionScanners(unittest.TestCase):
    def test_antigravity_transcript_scan_and_idempotency(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            session_dir = Path(tmp) / "sess-abc123" / ".system_generated" / "logs"
            session_dir.mkdir(parents=True)
            transcript = session_dir / "transcript.jsonl"
            events = [
                {"timestamp": "2026-12-13T18:00:00Z", "role": "user", "content": "/dev start #18"},
                {
                    "timestamp": "2026-12-13T18:01:00Z",
                    "command": "glab issue view 18",
                    "exit_code": 1,
                    "output": "Get https://gitlab.com: tls: failed to verify certificate",
                },
                {
                    "timestamp": "2026-12-13T18:01:15Z",
                    "command": "glab issue view 18 (BypassSandbox)",
                    "exit_code": 0,
                    "output": "Command exited with code 0",
                },
                {
                    "timestamp": "2026-12-13T18:05:00Z",
                    "command": "dotnet test src/my-app.Tests",
                    "exit_code": 1,
                    "output": "FAILED: AppServiceTests.CreatePartner_ShouldValidateCnpj",
                },
                {
                    "timestamp": "2026-12-13T18:06:00Z",
                    "command": "dotnet test src/my-app.Tests",
                    "exit_code": 0,
                    "output": "All tests passed",
                },
                # Unrecovered error at end should not be captured as self-correction
                {
                    "timestamp": "2026-12-13T18:10:00Z",
                    "exit_code": 1,
                    "output": "Unrecovered random blip",
                },
            ]
            transcript.write_text("\n".join(json.dumps(e) for e in events) + "\n", encoding="utf-8")

            found = scan_antigravity_transcript(
                transcript,
                current_project="example-org/my-app",
            )
            self.assertEqual(len(found), 2)
            self.assertEqual(found[0]["target_project"], DEFAULT_SHUHARISPEC_PROJECT)
            self.assertEqual(found[1]["target_project"], "example-org/my-app")
            self.assertEqual(found[0]["context"]["issue_iid"], 18)

            # Re-scanning the same session with existing keys must yield 0 duplicates
            queue_file = Path(tmp) / "kaizen-queue.jsonl"
            append_queue_records(queue_file, found)
            rc = main(
                [
                    "scan",
                    "--transcript",
                    str(transcript),
                    "--file",
                    str(queue_file),
                    "--source-repo",
                    "example-org/my-app",
                ]
            )
            self.assertEqual(rc, 0)
            self.assertEqual(len(read_queue_records(queue_file)), 2)

    def test_gemini_cli_log_scan(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            chat_log = Path(tmp) / "gemini-session.json"
            payload = {
                "sessionId": "gem-001",
                "messages": [
                    {"timestamp": "2026-12-13T19:00:00Z", "content": "Working on #18"},
                    {
                        "timestamp": "2026-12-13T19:01:00Z",
                        "exit_code": 1,
                        "output": "SyntaxError: unterminated string literal in PowerShell python -c",
                    },
                    {
                        "timestamp": "2026-12-13T19:01:30Z",
                        "exit_code": 0,
                        "output": "Command exited with code 0",
                    },
                ],
            }
            chat_log.write_text(json.dumps(payload), encoding="utf-8")
            found = scan_gemini_cli_log(chat_log, current_project="shuharispec/shuharispec")
            self.assertEqual(len(found), 1)
            self.assertEqual(found[0]["source"], "gemini_cli")
            self.assertEqual(found[0]["context"]["session_id"], "gem-001")

    def test_scan_brain_directory_skips_other_repos_and_read_file_noise(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            brain = Path(tmp) / "brain"

            # Session 1: my-app real failure + read_file noise that must be ignored
            s1 = brain / "sess-ps" / ".system_generated" / "logs"
            s1.mkdir(parents=True)
            s1_events = [
                {"timestamp": "2026-12-13T10:00:00Z", "content": r"Working in C:\workspace\shuharispec"},
                {
                    "timestamp": "2026-12-13T10:01:00Z",
                    "content": "Showing lines 1-50 of 100\n38: except ImportError:\n593: > FAILED task.",
                },
                {
                    "timestamp": "2026-12-13T10:02:00Z",
                    "exit_code": 1,
                    "output": "Created At: 2026-12-13\nCommand exited with code 1.\nerror CS1002: ; expected",
                },
                {
                    "timestamp": "2026-12-13T10:02:30Z",
                    "exit_code": 0,
                    "output": "Completed At: 2026-12-13\nBuild succeeded.",
                },
            ]
            (s1 / "transcript.jsonl").write_text("\n".join(json.dumps(e) for e in s1_events) + "\n", encoding="utf-8")

            # Session 2: Unrelated repo (rgmf-plan) -> must be skipped when only_known_repos=True
            s2 = brain / "sess-other" / ".system_generated" / "logs"
            s2.mkdir(parents=True)
            s2_events = [
                {"timestamp": "2026-12-13T11:00:00Z", "content": r"Working in C:\workspace\example-plan"},
                {"timestamp": "2026-12-13T11:01:00Z", "exit_code": 1, "output": "PermissionError: xlsx locked"},
                {"timestamp": "2026-12-13T11:02:00Z", "exit_code": 0, "output": "Command exited with code 0"},
            ]
            (s2 / "transcript.jsonl").write_text("\n".join(json.dumps(e) for e in s2_events) + "\n", encoding="utf-8")

            found, stats = scan_brain_directory(brain, only_known_repos=True)
            self.assertEqual(stats["transcripts_found"], 2)
            self.assertEqual(stats["transcripts_scanned"], 1)
            self.assertEqual(stats["skipped_other_repo"], 1)
            self.assertEqual(len(found), 1)
            self.assertEqual(found[0]["target_project"], "shuharispec/shuharispec")
            self.assertIn("error CS1002", found[0]["error_signal"])
            self.assertNotIn("Completed At:", found[0]["proposed_solution"])

    def test_false_positives_on_exit_code_zero_and_benign_outputs_ignored(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            session_dir = Path(tmp) / "sess-fp" / ".system_generated" / "logs"
            session_dir.mkdir(parents=True)
            transcript = session_dir / "transcript.jsonl"
            benign_outputs = [
                "Command exited with code 0.\n\nCommand output:\nSwitched to branch 'dev'",
                "Command exited with code 0.\n\nCommand output:\nSwitched to a new branch 'refin/1-foundation-cli-sqlite-plugin'",
                "Command exited with code 0.\n\nCommand output:\n✔ parseArgs extracts command, flags, and --target (0.914ms)\nFAILED test name in doc",
                "Command exited with code 0.\n\nCommand output:\nShowing 3 pipelines on shuharispec/shuharispec\nERROR: sample in log",
                "Command exited with code 0.\n\nCommand output:\nWrote D:\\repos\\ShuhariSpec\\kit\\DEPENDENCY_GRAPH.md",
                "Command exited with code 0.\n\nCommand output:\nteam findings: 0",
                "Command exited with code 0.\n\nCommand output:\n[OK] Relatorio salvo em: D:\\repos\\linkedin\\research\\2026-12-22_email-sync.md",
                "Command exited with code 0.\n\nCommand output:\nFullName\n---\nTrue\n{",
                "Command exited with code 0.\n\nCommand output:\nwarning: in the working copy of 'docs/metrics/retro-queue.jsonl', LF will be replaced by CRLF",
                "Partial read (lines 1-30 of 83)\nERROR: reading retro_queue.py source",
                "[DRY-RUN] Scanned 53/332 transcript(s) -> 187 self-correction event(s)\n## Project: `shuharispec/shuharispec` (105 clusters)\nERROR: sample",
            ]
            events: list[dict[str, object]] = [
                {"type": "USER_INPUT", "content": "Fix ERROR: FAILED in retro_queue.py"},
                {
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [{"name": "run_command", "args": {"CommandLine": "git grep ERROR:"}}],
                },
            ]
            for i, out in enumerate(benign_outputs):
                events.append(
                    {
                        "type": "GENERIC",
                        "exit_code": 0 if i < 9 else None,
                        "timestamp": f"2026-12-22T10:{i:02d}:00Z",
                        "content": out,
                    }
                )
            # Trailing success event to ensure recovery lookahead would trigger if any false positive leaked
            events.append({"type": "GENERIC", "exit_code": 0, "content": "Command exited with code 0.\nOK"})
            transcript.write_text("\n".join(json.dumps(e) for e in events) + "\n", encoding="utf-8")

            found = scan_antigravity_transcript(transcript, current_project=DEFAULT_SHUHARISPEC_PROJECT)
            self.assertEqual(found, [])

    def test_cross_repo_isolation_with_global_plugin_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            brain = Path(tmp) / "brain"

            # Foreign repo session that loads global ShuhariSpec plugin SKILL.md
            s_foreign = brain / "sess-tiktok" / ".system_generated" / "logs"
            s_foreign.mkdir(parents=True)
            foreign_events = [
                {
                    "type": "USER_INPUT",
                    "content": r"Read C:\Users\wladi\.gemini\config\plugins\shuharispec\skills\dev\SKILL.md",
                },
                {
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [{"name": "read_file", "args": {"Path": r"D:\repos\TikTokManager\tests\test_auth_service.py"}}],
                },
                {
                    "type": "GENERIC",
                    "exit_code": 1,
                    "timestamp": "2026-12-22T12:00:00Z",
                    "content": "Command exited with code 1.\nFAILED tests/test_auth_service.py::test_send_inbox_draft",
                },
                {
                    "type": "GENERIC",
                    "exit_code": 0,
                    "timestamp": "2026-12-22T12:01:00Z",
                    "content": "Command exited with code 0.\nAll tests passed",
                },
            ]
            (s_foreign / "transcript.jsonl").write_text(
                "\n".join(json.dumps(e) for e in foreign_events) + "\n", encoding="utf-8"
            )

            # Must detect tiktokmanager (not shuharispec) when plugin paths are present
            self.assertIsNone(infer_session_repo(foreign_events, default_project=None, only_known_repos=True))
            self.assertEqual(
                infer_session_repo(foreign_events, default_project=None, only_known_repos=False),
                "tiktokmanager",
            )

            # Filtering to shuharispec skips foreign repo
            found_mk, stats_mk = scan_brain_directory(brain, target_repo=DEFAULT_SHUHARISPEC_PROJECT)
            self.assertEqual(found_mk, [])
            self.assertEqual(stats_mk["skipped_other_repo"], 1)

            # --all-repos attributes the failure to tiktokmanager, never shuharispec
            found_all, stats_all = scan_brain_directory(brain, all_repos=True)
            self.assertEqual(stats_all["transcripts_scanned"], 1)
            self.assertEqual(len(found_all), 1)
            self.assertEqual(found_all[0]["target_project"], "tiktokmanager")

    def test_cluster_normalization_collapses_volatile_errors(self) -> None:
        # 1. Git cannot lock ref across different branch names
        e_ref1 = "fatal: cannot lock ref 'refs/heads/refin/1-foundation': unable to create directory for .git/refs/heads/refin/1-foundation"
        e_ref2 = "fatal: cannot lock ref 'refs/heads/fix/55-retro': unable to create directory for .git/refs/heads/fix/55-retro"
        self.assertEqual(compute_fingerprint("cli", e_ref1), compute_fingerprint("cli", e_ref2))
        self.assertEqual(infer_proposed_solution("cli", e_ref1), infer_proposed_solution("cli", e_ref2))

        # 2. PowerShell PT-BR line/char parse errors
        e_ps1 = "No linha:1 caractere:491\n+ token inesperado"
        e_ps2 = "No linha:10 caractere:28\n+ token inesperado"
        self.assertEqual(compute_fingerprint("cli", e_ps1), compute_fingerprint("cli", e_ps2))
        self.assertEqual(infer_proposed_solution("cli", e_ps1), infer_proposed_solution("cli", e_ps2))

        # 3. Select-String unreadable file paths
        e_ss1 = r"Select-String : O arquivo D:\repos\ShuhariSpec\a.py não pode ser lido"
        e_ss2 = r"Select-String : O arquivo D:\repos\ShuhariSpec\b.py não pode ser lido"
        self.assertEqual(compute_fingerprint("cli", e_ss1), compute_fingerprint("cli", e_ss2))
        self.assertEqual(infer_proposed_solution("cli", e_ss1), infer_proposed_solution("cli", e_ss2))


class TestTicketsTriageAndResolution(unittest.TestCase):
    def test_triage_groups_by_solution_and_ranks_priority(self) -> None:
        e1 = build_user_ticket_entry(
            title="glab fails in default sandbox",
            details="TLS certificate failure inside sandbox",
            kind="bug",
            severity="high",
            proposed_solution="Standardize glab sandbox retry wrapper",
            current_project="example-org/my-app",
            reporter="wladimir",
        )
        e2 = build_user_ticket_entry(
            title="glab issue list fails with x509 error",
            details="Same TLS issue on another command",
            kind="friction",
            severity="medium",
            proposed_solution="Standardize glab sandbox retry wrapper",
            current_project="example-org/my-app",
            reporter="alice",
        )
        e3 = build_user_ticket_entry(
            title="Add CSV export to partners grid",
            details="Users want CSV export button",
            kind="improvement",
            severity="low",
            proposed_solution="Implement CSV export endpoint and button",
            current_project="example-org/my-app",
            reporter="bob",
        )

        report = build_triage_report([e1, e2, e3])
        self.assertEqual(report["active_entries"], 3)
        self.assertEqual(report["cluster_count"], 2)
        self.assertIn(DEFAULT_SHUHARISPEC_PROJECT, report["projects"])
        self.assertIn("example-org/my-app", report["projects"])

        mk_cluster = report["projects"][DEFAULT_SHUHARISPEC_PROJECT][0]
        self.assertEqual(mk_cluster["occurrences"], 2)
        self.assertEqual(mk_cluster["priority_label"], "prio:high")

        ps_cluster = report["projects"]["example-org/my-app"][0]
        self.assertEqual(ps_cluster["occurrences"], 1)
        self.assertEqual(ps_cluster["priority_label"], "prio:medium")

        md = format_triage_markdown(report)
        self.assertIn(DEFAULT_SHUHARISPEC_PROJECT, md)
        self.assertIn("example-org/my-app", md)

    def test_resolve_lifecycle_and_dry_run_gitlab_payload(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            queue_file = Path(tmp) / "kaizen-queue.jsonl"
            e1 = build_user_ticket_entry(
                title="Fix CNPJ validation bug",
                details="Invalid CNPJ accepted on update",
                kind="bug",
                severity="high",
                proposed_solution="Validate CNPJ on PUT /partners",
                current_project="example-org/my-app",
            )
            append_queue_records(queue_file, [e1])

            # Dry-run promotion should not alter queue
            rc_dry = main(
                [
                    "resolve",
                    "--file",
                    str(queue_file),
                    "--entry-ids",
                    e1["id"],
                    "--status",
                    "promoted",
                    "--create-issue",
                    "--dry-run",
                ]
            )
            self.assertEqual(rc_dry, 0)
            self.assertEqual(replay_queue_state(read_queue_records(queue_file))[0]["status"], "pending")

            # Verify glab payload targets RefinBacklog and correct project
            cmd, body = build_gitlab_issue_payload(
                title="fix(partners): validate CNPJ on update",
                target_project="example-org/my-app",
                issue_type="type:bug",
                priority="prio:high",
                solution_group="Validate CNPJ on PUT /partners",
                entries=[e1],
            )
            self.assertIn("--repo", cmd)
            self.assertIn("example-org/my-app", cmd)
            self.assertIn("RefinBacklog,type:bug,prio:high", cmd)
            self.assertIn(e1["id"], body)

            # Live deferred -> promoted transition
            rc_def = main(
                [
                    "resolve",
                    "--file",
                    str(queue_file),
                    "--entry-ids",
                    e1["id"],
                    "--status",
                    "deferred",
                    "--note",
                    "Next sprint",
                ]
            )
            self.assertEqual(rc_def, 0)
            self.assertEqual(replay_queue_state(read_queue_records(queue_file))[0]["status"], "deferred")

            rc_prom = main(
                [
                    "resolve",
                    "--file",
                    str(queue_file),
                    "--entry-ids",
                    e1["id"],
                    "--status",
                    "promoted",
                    "--issue-ref",
                    "example-org/my-app#99",
                ]
            )
            self.assertEqual(rc_prom, 0)
            replayed = replay_queue_state(read_queue_records(queue_file))
            self.assertEqual(replayed[0]["status"], "promoted")
            self.assertEqual(replayed[0]["issue_ref"], "example-org/my-app#99")
            # Active triage should now be empty
            self.assertEqual(build_triage_report(read_queue_records(queue_file))["active_entries"], 0)

    def test_legacy_retro_and_learn_fallbacks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            metrics_dir = root / "docs" / "metrics"
            metrics_dir.mkdir(parents=True)
            agents_dir = root / ".agents"
            agents_dir.mkdir(parents=True)

            # Fallback queue read: retro-queue.jsonl when kaizen-queue.jsonl is absent
            legacy_retro_queue = metrics_dir / "retro-queue.jsonl"
            e_retro = build_user_ticket_entry(title="Legacy retro entry", details="Legacy details", target_project="example-org/app")
            append_queue_records(legacy_retro_queue, [e_retro])

            import os

            old_cwd = Path.cwd()
            try:
                os.chdir(root)
                records = read_queue_records(DEFAULT_QUEUE_PATH)
                self.assertEqual(len(records), 1)
                self.assertEqual(records[0]["title"], "Legacy retro entry")

                # Fallback config read: .agents/retro-config.json
                (agents_dir / "retro-config.json").write_text(
                    json.dumps({"project": "example-org/from-retro"}), encoding="utf-8"
                )
                self.assertEqual(load_kaizen_config(root).get("project"), "example-org/from-retro")

                # Precedence: kaizen-config.json overrides retro-config.json
                (agents_dir / "kaizen-config.json").write_text(
                    json.dumps({"project": "example-org/from-kaizen"}), encoding="utf-8"
                )
                self.assertEqual(load_kaizen_config(root).get("project"), "example-org/from-kaizen")
            finally:
                os.chdir(old_cwd)


if __name__ == "__main__":
    unittest.main()
