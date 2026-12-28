#!/usr/bin/env python3
"""Local repository adapter for /portfolio sync (stdlib-only, zero-PII)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def read_estimates_map(repo_path: Path) -> dict[str, dict[str, Any]]:
    """Read docs/metrics/estimates.jsonl and return latest spDraft/spBaseline/spRevised per issue_iid."""
    ledger = repo_path / "docs" / "metrics" / "estimates.jsonl"
    if not ledger.is_file():
        return {}

    estimates: dict[str, dict[str, Any]] = {}
    for raw_line in ledger.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        issue_id = entry.get("issue_iid")
        if issue_id is None:
            continue
        key = str(issue_id)
        rec = estimates.setdefault(key, {"spDraft": None, "spBaseline": None, "spRevised": None})
        event = entry.get("event")
        if event == "draft":
            draft_val = entry.get("sp_draft")
            if draft_val is None:
                draft_val = entry.get("sp")
            if draft_val is not None:
                rec["spDraft"] = draft_val
        elif entry.get("sp_draft") is not None:
            rec["spDraft"] = entry.get("sp_draft")
        if event == "baseline" or (rec["spBaseline"] is None and entry.get("sp_baseline") is not None):
            rec["spBaseline"] = entry.get("sp_baseline", entry.get("sp"))
        if event == "revised" or entry.get("sp_revised") is not None:
            rec["spRevised"] = entry.get("sp_revised", entry.get("sp"))
    return estimates


def read_public_team_map(repo_path: Path) -> list[dict[str, Any]]:
    """Read public .agents/team-map.json users only (never reads team-contacts.local.json)."""
    team_path = repo_path / ".agents" / "team-map.json"
    if not team_path.is_file():
        return []
    try:
        data = json.loads(team_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []

    users = []
    for u in data.get("users", []):
        if not isinstance(u, dict) or not u.get("id"):
            continue
        users.append(
            {
                "id": str(u["id"]),
                "name": str(u.get("name", u["id"])),
                "handles": dict(u.get("handles", {})) if isinstance(u.get("handles"), dict) else {},
                "roles": list(u.get("roles", [])) if isinstance(u.get("roles"), list) else [],
            }
        )
    return users


def read_local_issues_fallback(repo_path: Path) -> list[dict[str, Any]]:
    """Read optional local issues fixture (docs/portfolio/local-issues.json) if present."""
    for rel in (
        Path("docs") / "portfolio" / "local-issues.json",
        Path(".agents") / "portfolio-issues.json",
    ):
        candidate = repo_path / rel
        if candidate.is_file():
            try:
                data = json.loads(candidate.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    return data
                if isinstance(data, dict) and isinstance(data.get("issues"), list):
                    return data["issues"]
            except (OSError, json.JSONDecodeError):
                return []
    return []


def read_local_satellite(hub_root: Path, sat_cfg: dict[str, Any]) -> dict[str, Any]:
    """Read local satellite metadata, estimates, public team-map, and optional local issues."""
    raw_local = sat_cfg.get("localPath")
    if not raw_local:
        return {"available": False, "path": None, "estimates": {}, "team": [], "issues": []}

    sat_path = Path(raw_local)
    if not sat_path.is_absolute():
        sat_path = (hub_root / sat_path).resolve()

    if not sat_path.is_dir():
        return {"available": False, "path": str(sat_path), "estimates": {}, "team": [], "issues": []}

    return {
        "available": True,
        "path": str(sat_path),
        "estimates": read_estimates_map(sat_path),
        "team": read_public_team_map(sat_path),
        "issues": read_local_issues_fallback(sat_path),
    }
