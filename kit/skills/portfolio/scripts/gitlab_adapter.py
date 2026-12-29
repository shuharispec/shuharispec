#!/usr/bin/env python3
"""GitLab remote adapter for /portfolio sync (stdlib-only, read-only)."""

from __future__ import annotations

import json
import os
import re
import subprocess
import urllib.parse
from pathlib import Path
from typing import Any


SP_LABEL_RE = re.compile(r"^sp:(\d+)$", re.IGNORECASE)
TYPE_LABEL_RE = re.compile(r"^type:(feature|bug|chore|docs)$", re.IGNORECASE)


KANBAN_STAGES = {
    "Open",
    "RefinBacklog",
    "Refin",
    "ProtBacklog",
    "Prototype",
    "DevBacklog",
    "Development",
    "QABacklog",
    "QA",
    "Done",
    "StagingBacklog",
    "StagingValidation",
    "StagingValidated",
    "PreProdBacklog",
    "PreProdValidation",
    "PreProdValidated",
    "Closed",
}


def _load_dotenv_into_env(hub_root: Path) -> dict[str, str]:
    env = os.environ.copy()
    for base in (hub_root, Path(__file__).resolve().parents[4]):
        dotenv = base / ".env"
        if dotenv.is_file():
            for raw_line in dotenv.read_text(encoding="utf-8").splitlines():
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k = k.strip()
                v = v.strip().strip('"').strip("'")
                if k and k not in env:
                    env[k] = v
            break
    host = env.get("GITLAB_HOST", "").strip()
    if host.startswith("https://"):
        env["GITLAB_HOST"] = host[len("https://") :].strip("/")
    elif host.startswith("http://"):
        env["GITLAB_HOST"] = host[len("http://") :].strip("/")
    return env


def normalize_gitlab_issue(raw: dict[str, Any]) -> dict[str, Any]:
    """Normalize a GitLab REST issue payload into the portfolio snapshot schema."""
    labels = [str(lbl) for lbl in raw.get("labels", [])]
    stage = next((lbl for lbl in labels if lbl in KANBAN_STAGES), None)
    priority = next((lbl for lbl in labels if lbl.startswith("prio:")), None)

    sp_label: int | None = None
    issue_type: str | None = None
    for lbl in labels:
        if sp_label is None:
            m_sp = SP_LABEL_RE.match(lbl.strip())
            if m_sp:
                sp_label = int(m_sp.group(1))
        if issue_type is None:
            m_type = TYPE_LABEL_RE.match(lbl.strip())
            if m_type:
                issue_type = m_type.group(1).lower()

    milestone_raw = raw.get("milestone")
    milestone = None
    if isinstance(milestone_raw, dict) and milestone_raw.get("title"):
        milestone = {
            "title": str(milestone_raw["title"]),
            "dueDate": milestone_raw.get("due_date"),
        }

    assignees: list[str] = []
    for user in raw.get("assignees", []) or []:
        if isinstance(user, dict) and user.get("username"):
            assignees.append(str(user["username"]))
    if not assignees and isinstance(raw.get("assignee"), dict) and raw["assignee"].get("username"):
        assignees.append(str(raw["assignee"]["username"]))

    return {
        "id": raw.get("iid", raw.get("id")),
        "title": str(raw.get("title", "")),
        "state": str(raw.get("state", "opened")),
        "issueType": issue_type,
        "stage": stage,
        "priority": priority,
        "spDraft": None,
        "spBaseline": None,
        "spRevised": None,
        "spLabel": sp_label,
        "spEffective": None,
        "spSource": None,
        "dueDate": raw.get("due_date"),
        "milestone": milestone,
        "assignees": assignees,
        "canonicalAssignees": [],
    }


def fetch_gitlab_issues(project_slug: str, hub_root: Path) -> tuple[list[dict[str, Any]], str | None]:
    """Fetch open issues for a GitLab project via `glab api`. Returns (issues, error)."""
    if not project_slug:
        return [], "Missing kanban.project slug for GitLab satellite."

    encoded = urllib.parse.quote(project_slug, safe="")
    endpoint = f"projects/{encoded}/issues?state=opened&per_page=100"
    env = _load_dotenv_into_env(hub_root)

    try:
        proc = subprocess.run(
            ["glab", "api", endpoint],
            cwd=str(hub_root),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=15,
        )
    except FileNotFoundError:
        return [], "glab CLI not found in PATH."
    except subprocess.TimeoutExpired:
        return [], f"Timed out fetching GitLab issues for {project_slug}."
    except OSError as exc:
        return [], f"Failed invoking glab for {project_slug}: {exc}"

    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "Unknown glab error").strip().splitlines()[0]
        return [], f"glab api error for {project_slug}: {err}"

    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        return [], f"Invalid JSON from glab for {project_slug}: {exc}"

    if not isinstance(payload, list):
        return [], f"Unexpected GitLab API response shape for {project_slug}."

    return [normalize_gitlab_issue(item) for item in payload if isinstance(item, dict)], None
