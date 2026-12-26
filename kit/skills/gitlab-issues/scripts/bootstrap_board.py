#!/usr/bin/env python3
"""Idempotent GitLab Free Kanban board bootstrapper via native glab CLI.

Creates all 15 Kanban column labels, 8 auxiliary KPI labels, and adds the
15 column lists in exact order to the project's default GitLab Issue Board.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any
from urllib.parse import quote

from gitlab_env import load_gitlab_env, resolve_default_project


def load_project_config(target_dir: Path | None = None) -> dict[str, Any]:
    """Load `.agents/project-config.json` from target_dir (or cwd) if present."""
    base = (target_dir or Path.cwd()).resolve()
    cfg_path = base / ".agents" / "project-config.json"
    if not cfg_path.is_file():
        return {}
    try:
        data = json.loads(cfg_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


KANBAN_COLUMNS: list[dict[str, str]] = [
    {"name": "RefinBacklog", "color": "#64748B", "description": "Historias planejadas e priorizadas para refinamento"},
    {"name": "Refin", "color": "#0EA5E9", "description": "Refinamento da historia"},
    {"name": "ProtBacklog", "color": "#64748B", "description": "Backlog de historias a serem prototipadas"},
    {"name": "Prototype", "color": "#0284C7", "description": "Prototipacao da historia"},
    {"name": "DevBacklog", "color": "#475569", "description": "Backlog de historias a serem desenvolvidas"},
    {"name": "Development", "color": "#2563EB", "description": "Desenvolvimento da historia"},
    {"name": "QABacklog", "color": "#475569", "description": "Backlog de historias a serem testadas"},
    {"name": "QA", "color": "#D97706", "description": "Execucao dos testes e correcoes"},
    {"name": "Done", "color": "#16A34A", "description": "Desenvolvimento e QA concluidos"},
    {"name": "StagingBacklog", "color": "#64748B", "description": "Backlog de historias para validacao em Staging"},
    {"name": "StagingValidation", "color": "#0D9488", "description": "Em validacao no ambiente de Staging"},
    {"name": "StagingValidated", "color": "#059669", "description": "Validado em Staging"},
    {"name": "PreProdBacklog", "color": "#64748B", "description": "Backlog de historias para validacao em PreProd"},
    {"name": "PreProdValidation", "color": "#0891B2", "description": "Em validacao no ambiente de PreProd"},
    {"name": "PreProdValidated", "color": "#15803D", "description": "Validado em PreProd, pronto para Producao"},
]

AUX_LABELS: list[dict[str, str]] = [
    {"name": "Blocked", "color": "#DC2626", "description": "Impedimento ativo (pausa eficiencia de fluxo)"},
    {"name": "type:feature", "color": "#2563EB", "description": "Nova funcionalidade ou melhoria"},
    {"name": "type:bug", "color": "#DC2626", "description": "Correcao de defeito"},
    {"name": "type:chore", "color": "#64748B", "description": "Manutencao tecnica, refactor ou infra"},
    {"name": "type:docs", "color": "#0D9488", "description": "Documentacao"},
    {"name": "prio:high", "color": "#EA580C", "description": "Prioridade alta"},
    {"name": "prio:medium", "color": "#CA8A04", "description": "Prioridade media"},
    {"name": "prio:low", "color": "#64748B", "description": "Prioridade baixa"},
    {"name": "sp:1", "color": "#4F46E5", "description": "Estimativa Fibonacci: 1 Story Point (trivial)"},
    {"name": "sp:2", "color": "#4338CA", "description": "Estimativa Fibonacci: 2 Story Points (pequena)"},
    {"name": "sp:3", "color": "#3730A3", "description": "Estimativa Fibonacci: 3 Story Points (baixa-media)"},
    {"name": "sp:5", "color": "#312E81", "description": "Estimativa Fibonacci: 5 Story Points (media)"},
    {"name": "sp:8", "color": "#1E3A8A", "description": "Estimativa Fibonacci: 8 Story Points (media-alta)"},
    {"name": "sp:13", "color": "#1E1B4B", "description": "Estimativa Fibonacci: 13 Story Points (alta)"},
    {"name": "sp:21", "color": "#0F172A", "description": "Estimativa Fibonacci: 21 Story Points (muito alta)"},
    {"name": "sp:34", "color": "#090D16", "description": "Estimativa Fibonacci: 34 Story Points (epica)"},
    {"name": "sp:55", "color": "#020617", "description": "Estimativa Fibonacci: 55 Story Points (maxima)"},
]


def run_glab_api(
    endpoint: str,
    method: str = "GET",
    fields: dict[str, Any] | None = None,
    paginate: bool = False,
    env: dict[str, str] | None = None,
) -> Any:
    """Execute a glab api call and return parsed JSON."""
    cmd = ["glab", "api", endpoint, "--method", method]
    if paginate:
        cmd.append("--paginate")
    if fields:
        for key, value in fields.items():
            cmd.extend(["-f", f"{key}={value}"])

    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", env=env)
    if proc.returncode != 0:
        err = proc.stderr.strip() or proc.stdout.strip()
        raise RuntimeError(f"glab api failed ({method} {endpoint}): {err}")

    output = proc.stdout.strip()
    if not output:
        return None
    return json.loads(output)


def resolve_project_path(project: str | None) -> str:
    """Return URL-encoded project path or glab's :fullpath placeholder."""
    if not project:
        return ":fullpath"
    if project.isdigit():
        return project
    return quote(project, safe="")


def audit_board(project: str | None, target_dir: Path | None = None) -> dict[str, Any]:
    """Read-only audit of GitLab labels and default Issue Board columns."""
    cfg = load_project_config(target_dir)
    kanban_cfg = cfg.get("kanban") if isinstance(cfg.get("kanban"), dict) else {}
    provider = str(kanban_cfg.get("provider", "gitlab")).lower() if kanban_cfg else "gitlab"
    if provider != "gitlab":
        return {"provider": provider, "skipped": True, "missingLabels": [], "missingColumns": []}

    dotenv_vals, proc_env = load_gitlab_env()
    cfg_project = str(kanban_cfg.get("project") or "").strip() or None
    effective_project = resolve_default_project(project or cfg_project, dotenv_vals, proc_env)
    proj = resolve_project_path(effective_project)
    all_labels = KANBAN_COLUMNS + AUX_LABELS

    try:
        existing_raw = run_glab_api(f"projects/{proj}/labels", paginate=True, env=proc_env) or []
        existing_names = {lbl["name"] for lbl in existing_raw}
        missing_labels = [lbl["name"] for lbl in all_labels if lbl["name"] not in existing_names]

        boards = run_glab_api(f"projects/{proj}/boards", env=proc_env) or []
        existing_cols: set[str] = set()
        if boards:
            existing_cols = {
                lst["label"]["name"]
                for lst in boards[0].get("lists", [])
                if lst.get("label") and lst["label"].get("name")
            }
        missing_cols = [col["name"] for col in KANBAN_COLUMNS if col["name"] not in existing_cols]
        return {
            "provider": provider,
            "project": effective_project,
            "skipped": False,
            "online": True,
            "missingLabels": missing_labels,
            "missingColumns": missing_cols,
        }
    except RuntimeError as exc:
        return {
            "provider": provider,
            "project": effective_project,
            "skipped": False,
            "online": False,
            "error": str(exc),
            "missingLabels": [],
            "missingColumns": [],
        }


def bootstrap(project: str | None, dry_run: bool = False, target_dir: Path | None = None) -> None:
    cfg = load_project_config(target_dir)
    kanban_cfg = cfg.get("kanban") if isinstance(cfg.get("kanban"), dict) else {}
    provider = str(kanban_cfg.get("provider", "gitlab")).lower() if kanban_cfg else "gitlab"
    if provider != "gitlab":
        print(f"[SKIP] kanban.provider={provider} (GitLab board bootstrap not applicable).")
        return

    dotenv_vals, proc_env = load_gitlab_env()
    cfg_project = str(kanban_cfg.get("project") or "").strip() or None
    effective_project = resolve_default_project(project or cfg_project, dotenv_vals, proc_env)
    proj = resolve_project_path(effective_project)
    all_labels = KANBAN_COLUMNS + AUX_LABELS

    if dry_run:
        print(f"[DRY-RUN] Target project: {proj}")
        print(f"[DRY-RUN] Would ensure {len(all_labels)} labels exist:")
        for lbl in all_labels:
            print(f"  - {lbl['name']} ({lbl['color']}): {lbl['description']}")
        print(f"[DRY-RUN] Would ensure {len(KANBAN_COLUMNS)} board columns in exact order:")
        for idx, col in enumerate(KANBAN_COLUMNS, start=1):
            print(f"  {idx:02d}. {col['name']}")
        return

    print(f"Fetching existing labels for project '{proj}'...")
    existing_raw = run_glab_api(f"projects/{proj}/labels", paginate=True, env=proc_env) or []
    existing_by_name: dict[str, dict[str, Any]] = {lbl["name"]: lbl for lbl in existing_raw}

    created_labels = 0
    for lbl in all_labels:
        if lbl["name"] in existing_by_name:
            continue
        created = run_glab_api(
            f"projects/{proj}/labels",
            method="POST",
            fields={
                "name": lbl["name"],
                "color": lbl["color"],
                "description": lbl["description"],
            },
            env=proc_env,
        )
        existing_by_name[lbl["name"]] = created
        created_labels += 1
        print(f"  [+] Created label: {lbl['name']}")

    print(f"Labels ready: {created_labels} created, {len(all_labels) - created_labels} already existed.")

    print("Fetching default Issue Board...")
    boards = run_glab_api(f"projects/{proj}/boards", env=proc_env) or []
    if not boards:
        print("  [*] No board found; creating default 'Development' board...")
        try:
            created_board = run_glab_api(
                f"projects/{proj}/boards",
                method="POST",
                fields={"name": "Development"},
                env=proc_env,
            )
            boards = [created_board] if created_board else []
        except RuntimeError as exc:
            raise RuntimeError(
                f"Could not auto-create board ({exc}). Open Plan > Issue Boards once in GitLab UI to initialize, then re-run."
            ) from exc

    board = boards[0]
    board_id = board["id"]
    existing_list_labels = {
        lst["label"]["name"]
        for lst in board.get("lists", [])
        if lst.get("label") and lst["label"].get("name")
    }

    added_lists = 0
    for col in KANBAN_COLUMNS:
        if col["name"] in existing_list_labels:
            continue
        label_id = existing_by_name[col["name"]]["id"]
        run_glab_api(
            f"projects/{proj}/boards/{board_id}/lists",
            method="POST",
            fields={"label_id": label_id},
            env=proc_env,
        )
        added_lists += 1
        print(f"  [+] Added board column: {col['name']}")

    print(f"Board '{board.get('name', board_id)}' ready: {added_lists} columns added, {len(KANBAN_COLUMNS) - added_lists} already existed.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Bootstrap GitLab Free Kanban labels and board columns.")
    parser.add_argument("--project", help="GitLab project path (e.g. group/repo). Defaults to project-config.json or git repo.")
    parser.add_argument("--target", type=Path, help="Target repository directory containing .agents/project-config.json.")
    parser.add_argument("--audit", action="store_true", help="Read-only audit of missing labels and board columns.")
    parser.add_argument("--json", action="store_true", help="Output audit result as JSON.")
    parser.add_argument("--dry-run", action="store_true", help="Print planned changes without calling GitLab API.")
    args = parser.parse_args()

    try:
        if args.audit:
            report = audit_board(project=args.project, target_dir=args.target)
            if args.json:
                print(json.dumps(report, indent=2))
            elif report.get("skipped"):
                print(f"[SKIP] kanban.provider={report['provider']}")
            elif not report.get("online", True):
                print(f"[OFFLINE] Could not reach GitLab for {report.get('project')}: {report.get('error')}")
            else:
                print(f"[AUDIT] GitLab board '{report.get('project')}': {len(report['missingLabels'])} missing labels, {len(report['missingColumns'])} missing columns.")
            return 0
        bootstrap(project=args.project, dry_run=args.dry_run, target_dir=args.target)
        return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
