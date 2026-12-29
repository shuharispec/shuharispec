#!/usr/bin/env python3
"""ShuhariSpec /portfolio CLI engine (Slice A: init, link, sync)."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from gitlab_adapter import fetch_gitlab_issues  # noqa: E402
from local_adapter import read_local_satellite  # noqa: E402
from cpm_engine import CycleError, compute_cpm  # noqa: E402
from prioritize import apply_prioritization, compute_prioritization  # noqa: E402
from resource_conflicts import detect_resource_conflicts  # noqa: E402
from roadmap_html import render_roadmap_html  # noqa: E402
from roadmap_md import render_roadmap_md  # noqa: E402
from roadmap_svg import render_roadmap_svg  # noqa: E402


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _load_project_config(repo: Path) -> dict[str, Any]:
    cfg_path = repo / ".agents" / "project-config.json"
    if not cfg_path.is_file():
        return {
            "schemaVersion": 1,
            "projectName": repo.name,
            "projectType": "new",
            "profile": "toolkit",
            "workingLanguage": "en",
            "kitMode": "plugin",
            "role": "hub",
            "kanban": {"provider": "none"},
            "git": {"host": "none", "branches": {"integration": "main", "staging": "main"}},
            "ci": {"provider": "none"},
            "testing": {"runner": "none"},
            "portfolio": {"satellites": []},
        }
    return _read_json(cfg_path)


def cmd_init(repo: Path, name: str | None = None) -> dict[str, Any]:
    """Scaffold docs/portfolio/ and mark project role as 'hub'."""
    portfolio_dir = repo / "docs" / "portfolio"
    snapshots_dir = portfolio_dir / "snapshots"
    snapshots_dir.mkdir(parents=True, exist_ok=True)

    gitkeep = snapshots_dir / ".gitkeep"
    if not gitkeep.exists():
        gitkeep.write_text("", encoding="utf-8")

    objectives_path = portfolio_dir / "objectives.json"
    if not objectives_path.exists():
        _write_json(objectives_path, {"schemaVersion": 1, "objectives": [], "dependencies": []})

    readme_path = portfolio_dir / "README.md"
    if not readme_path.exists():
        readme_path.write_text(
            "# Portfolio Governance Hub\n\n"
            "- **Objectives & Dependencies:** `docs/portfolio/objectives.json`\n"
            "- **Snapshots:** `docs/portfolio/snapshots/` (immutable, generated on demand via `/portfolio sync`)\n",
            encoding="utf-8",
        )

    cfg_path = repo / ".agents" / "project-config.json"
    cfg = _load_project_config(repo)
    if name:
        cfg["projectName"] = name
    cfg["role"] = "hub"
    portfolio_cfg = cfg.setdefault("portfolio", {})
    portfolio_cfg.setdefault("satellites", [])
    _write_json(cfg_path, cfg)

    return {
        "action": "init",
        "repo": str(repo),
        "role": "hub",
        "objectives": str(objectives_path),
        "snapshotsDir": str(snapshots_dir),
    }


def cmd_link(
    repo: Path,
    satellite_id: str,
    name: str | None = None,
    local_path: str | None = None,
    provider: str | None = None,
    project_slug: str | None = None,
    url: str | None = None,
    velocity: float | None = None,
) -> dict[str, Any]:
    """Idempotently register or update a satellite in Hub .agents/project-config.json."""
    cfg_path = repo / ".agents" / "project-config.json"
    cfg = _load_project_config(repo)
    cfg["role"] = "hub"
    portfolio_cfg = cfg.setdefault("portfolio", {})
    satellites: list[dict[str, Any]] = portfolio_cfg.setdefault("satellites", [])

    entry: dict[str, Any] = {"id": satellite_id}
    if name:
        entry["name"] = name
    if local_path:
        entry["localPath"] = local_path
    if provider or project_slug or url:
        kanban: dict[str, Any] = {}
        if provider:
            kanban["provider"] = provider
        if project_slug:
            kanban["project"] = project_slug
        if url:
            kanban["url"] = url
        entry["kanban"] = kanban
    if velocity is not None:
        entry["velocitySpPerWeek"] = velocity

    existing_idx = next((i for i, s in enumerate(satellites) if s.get("id") == satellite_id), None)
    if existing_idx is not None:
        merged = dict(satellites[existing_idx])
        merged.update(entry)
        satellites[existing_idx] = merged
        status = "updated"
    else:
        satellites.append(entry)
        status = "added"

    _write_json(cfg_path, cfg)
    return {"action": "link", "status": status, "satellite": entry}


def _find_latest_snapshot(snapshots_dir: Path) -> tuple[Path | None, dict[str, Any] | None]:
    if not snapshots_dir.is_dir():
        return None, None
    files = sorted(p for p in snapshots_dir.glob("*.json") if p.is_file())
    if not files:
        return None, None
    latest = files[-1]
    try:
        return latest, _read_json(latest)
    except (OSError, json.JSONDecodeError):
        return latest, None


def _resolve_canonical_assignees(assignees: list[str], team: list[dict[str, Any]]) -> list[str]:
    if not assignees or not team:
        return []
    handle_to_id: dict[str, str] = {}
    for member in team:
        uid = str(member.get("id", ""))
        if not uid:
            continue
        handle_to_id[uid.lower()] = uid
        handles = member.get("handles", {})
        if isinstance(handles, dict):
            for h in handles.values():
                if h:
                    handle_to_id[str(h).lstrip("@").lower()] = uid
    resolved: list[str] = []
    for raw in assignees:
        canonical = handle_to_id.get(str(raw).lstrip("@").lower())
        if canonical and canonical not in resolved:
            resolved.append(canonical)
    return resolved


def _parse_iso_date(val: str | None) -> date | None:
    if not val:
        return None
    try:
        return date.fromisoformat(str(val)[:10])
    except ValueError:
        return None


def _compute_drift(
    prev_snapshot: dict[str, Any] | None,
    current_satellites: dict[str, Any],
) -> dict[str, Any]:
    if not prev_snapshot:
        return {"comparedTo": None, "changes": []}

    prev_sats = prev_snapshot.get("satellites", {})
    changes: list[dict[str, Any]] = []

    for sat_id, sat_data in current_satellites.items():
        prev_sat = prev_sats.get(sat_id)
        if not isinstance(prev_sat, dict):
            continue
        prev_by_id = {str(i.get("id")): i for i in prev_sat.get("issues", [])}
        for issue in sat_data.get("issues", []):
            iid = issue.get("id")
            prev_issue = prev_by_id.get(str(iid))
            if not prev_issue:
                continue

            for field in ("spDraft", "spBaseline", "spRevised", "spEffective", "stage", "priority"):
                old_val = prev_issue.get(field)
                new_val = issue.get(field)
                if old_val != new_val:
                    changes.append(
                        {
                            "satellite": sat_id,
                            "issueId": iid,
                            "field": field,
                            "baseline": old_val,
                            "current": new_val,
                            "deltaDays": None,
                        }
                    )

            old_due = prev_issue.get("dueDate")
            new_due = issue.get("dueDate")
            if old_due != new_due:
                d_old = _parse_iso_date(old_due)
                d_new = _parse_iso_date(new_due)
                delta = (d_new - d_old).days if (d_old and d_new) else None
                changes.append(
                    {
                        "satellite": sat_id,
                        "issueId": iid,
                        "field": "dueDate",
                        "baseline": old_due,
                        "current": new_due,
                        "deltaDays": delta,
                    }
                )

    return {"comparedTo": prev_snapshot.get("capturedAt"), "changes": changes}


def _mock_satellites() -> dict[str, Any]:
    return {
        "shuharispec": {
            "status": "live",
            "staleWarning": None,
            "sources": {"local": True, "remote": True},
            "velocitySpPerWeek": 13,
            "team": [{"id": "wladimir", "name": "Wladimir", "handles": {"gitlab": "wladimir_l_com"}, "roles": ["PO", "Dev"]}],
            "issues": [
                {
                    "id": 10,
                    "title": "Progressive draft-to-baseline SP & adapter sync",
                    "state": "opened",
                    "issueType": "feature",
                    "stage": "QA",
                    "priority": "prio:high",
                    "spDraft": 5,
                    "spBaseline": 8,
                    "spRevised": None,
                    "spLabel": 8,
                    "spEffective": 8,
                    "spSource": "baseline",
                    "dueDate": "2027-01-01",
                    "milestone": {"title": "v1.2.0", "dueDate": "2027-01-06"},
                    "assignees": ["wladimir_l_com"],
                    "canonicalAssignees": ["wladimir"],
                },
                {
                    "id": 11,
                    "title": "Queue-based capacity scheduler & What-If simulator",
                    "state": "opened",
                    "issueType": "feature",
                    "stage": "Development",
                    "priority": "prio:high",
                    "spDraft": 8,
                    "spBaseline": 13,
                    "spRevised": None,
                    "spLabel": 13,
                    "spEffective": 13,
                    "spSource": "baseline",
                    "dueDate": None,
                    "milestone": {"title": "v1.2.0", "dueDate": "2027-01-06"},
                    "assignees": ["wladimir_l_com"],
                    "canonicalAssignees": ["wladimir"],
                },
            ],
        },
        "content-studio": {
            "status": "live",
            "staleWarning": None,
            "sources": {"local": True, "remote": True},
            "velocitySpPerWeek": 10,
            "team": [{"id": "wladimir", "name": "Wladimir", "handles": {"gitlab": "wladimir_l_com"}, "roles": ["Dev"]}],
            "issues": [
                {
                    "id": 15,
                    "title": "Launch ecosystem landing page",
                    "state": "opened",
                    "issueType": "feature",
                    "stage": "DevBacklog",
                    "priority": "prio:high",
                    "spDraft": 8,
                    "spBaseline": None,
                    "spRevised": None,
                    "spLabel": None,
                    "spEffective": 8,
                    "spSource": "draft",
                    "dueDate": None,
                    "milestone": {"title": "v1.0", "dueDate": "2027-01-11"},
                    "assignees": ["wladimir_l_com"],
                    "canonicalAssignees": ["wladimir"],
                },
                {
                    "id": 18,
                    "title": "Draft onboarding checklist",
                    "state": "opened",
                    "issueType": "feature",
                    "stage": "RefinBacklog",
                    "priority": "prio:low",
                    "spDraft": None,
                    "spBaseline": None,
                    "spRevised": None,
                    "spLabel": None,
                    "spEffective": None,
                    "spSource": "none",
                    "dueDate": None,
                    "milestone": None,
                    "assignees": ["wladimir_l_com"],
                    "canonicalAssignees": ["wladimir"],
                },
            ],
        },
        "empty-archive": {
            "status": "live",
            "staleWarning": None,
            "sources": {"local": True, "remote": True},
            "velocitySpPerWeek": 5,
            "team": [],
            "issues": [],
        },
    }


def _next_snapshot_path(snapshots_dir: Path, now: datetime) -> Path:
    stem = now.strftime("%Y-%m-%dT%H-%M-%SZ")
    candidate = snapshots_dir / f"{stem}.json"
    idx = 1
    while candidate.exists():
        candidate = snapshots_dir / f"{stem}-{idx}.json"
        idx += 1
    return candidate


def cmd_sync(
    repo: Path,
    only_satellite: str | None = None,
    offline: bool = False,
    mock: bool = False,
) -> dict[str, Any]:
    """Pull satellite data on demand and write an immutable snapshot."""
    cfg = _load_project_config(repo)
    hub_name = cfg.get("projectName", repo.name)
    snapshots_dir = repo / "docs" / "portfolio" / "snapshots"
    snapshots_dir.mkdir(parents=True, exist_ok=True)
    _, prev_snapshot = _find_latest_snapshot(snapshots_dir)

    now = datetime.now(timezone.utc)
    captured_at = now.strftime("%Y-%m-%dT%H:%M:%SZ")

    if mock:
        satellites_out = _mock_satellites()
    else:
        sat_configs = cfg.get("portfolio", {}).get("satellites", [])
        if only_satellite:
            sat_configs = [s for s in sat_configs if s.get("id") == only_satellite]

        satellites_out: dict[str, Any] = {}
        for sat_cfg in sat_configs:
            sat_id = str(sat_cfg.get("id"))
            local_data = read_local_satellite(repo, sat_cfg)
            estimates = local_data["estimates"]
            team = local_data["team"]

            kanban_cfg = sat_cfg.get("kanban") or {}
            provider = str(kanban_cfg.get("provider", "none")).lower()
            project_slug = kanban_cfg.get("project", "")

            remote_issues: list[dict[str, Any]] = []
            remote_ok = False
            remote_err: str | None = None
            if provider == "gitlab" and not offline:
                remote_issues, remote_err = fetch_gitlab_issues(project_slug, repo)
                remote_ok = remote_err is None

            if remote_ok:
                raw_issues = remote_issues
            elif local_data["available"] and local_data["issues"]:
                raw_issues = [dict(i) for i in local_data["issues"]]
            else:
                raw_issues = []

            prev_sat = (prev_snapshot or {}).get("satellites", {}).get(sat_id)
            if not remote_ok and not (local_data["available"] and local_data["issues"]) and isinstance(prev_sat, dict):
                cached_entry = dict(prev_sat)
                cached_entry["status"] = "cached"
                prev_ts = (prev_snapshot or {}).get("capturedAt", "unknown")
                reason = remote_err or ("offline mode" if offline else "satellite unreachable")
                cached_entry["staleWarning"] = f"Using cached snapshot from {prev_ts} ({reason})."
                satellites_out[sat_id] = cached_entry
                continue

            merged_issues: list[dict[str, Any]] = []
            for issue in raw_issues:
                iid = issue.get("id")
                est = estimates.get(str(iid), {})
                sp_draft = est.get("spDraft") if est.get("spDraft") is not None else issue.get("spDraft")
                sp_base = est.get("spBaseline") if est.get("spBaseline") is not None else issue.get("spBaseline")
                sp_rev = est.get("spRevised") if est.get("spRevised") is not None else issue.get("spRevised")
                sp_label = issue.get("spLabel")
                issue_type = issue.get("issueType")
                if issue_type == "bug":
                    sp_eff: int | float | None = 0
                    sp_src = "bug"
                elif sp_rev is not None:
                    sp_eff = sp_rev
                    sp_src = "revised"
                elif sp_base is not None:
                    sp_eff = sp_base
                    sp_src = "baseline"
                elif sp_draft is not None:
                    sp_eff = sp_draft
                    sp_src = "draft"
                elif sp_label is not None:
                    sp_eff = sp_label
                    sp_src = "label"
                else:
                    sp_eff = None
                    sp_src = "none"

                assignees = list(issue.get("assignees", []))
                canonical = _resolve_canonical_assignees(assignees, team)
                merged_issues.append(
                    {
                        "id": iid,
                        "title": issue.get("title", ""),
                        "state": issue.get("state", "opened"),
                        "issueType": issue_type,
                        "stage": issue.get("stage"),
                        "priority": issue.get("priority"),
                        "spDraft": sp_draft,
                        "spBaseline": sp_base,
                        "spRevised": sp_rev,
                        "spLabel": sp_label,
                        "spEffective": sp_eff,
                        "spSource": sp_src,
                        "dueDate": issue.get("dueDate"),
                        "milestone": issue.get("milestone"),
                        "assignees": assignees,
                        "canonicalAssignees": canonical,
                    }
                )

            stale_warning = None
            status = "live"
            if remote_err and local_data["available"]:
                stale_warning = f"Remote unavailable ({remote_err}); synced from localPath."

            satellites_out[sat_id] = {
                "status": status,
                "staleWarning": stale_warning,
                "sources": {"local": bool(local_data["available"]), "remote": remote_ok},
                "velocitySpPerWeek": sat_cfg.get("velocitySpPerWeek"),
                "team": team,
                "issues": merged_issues,
            }

    drift = _compute_drift(prev_snapshot, satellites_out)
    snapshot = {
        "schemaVersion": 1,
        "capturedAt": captured_at,
        "hub": hub_name,
        "satellites": satellites_out,
        "drift": drift,
    }

    out_path = _next_snapshot_path(snapshots_dir, now)
    _write_json(out_path, snapshot)
    return {
        "action": "sync",
        "snapshotPath": str(out_path),
        "capturedAt": captured_at,
        "satelliteCount": len(satellites_out),
        "driftCount": len(drift["changes"]),
        "snapshot": snapshot,
    }


def _mock_objectives() -> dict[str, Any]:
    return {
        "schemaVersion": 1,
        "objectives": [
            {
                "id": "OBJ-1",
                "title": "Launch ShuhariSpec Ecosystem",
                "weight": 100,
                "targetDate": "2027-01-14",
                "items": [
                    {"satellite": "shuharispec", "issueId": 10, "kind": "story"},
                    {"satellite": "shuharispec", "issueId": 11, "kind": "story"},
                    {"satellite": "content-studio", "issueId": 15, "kind": "epic"},
                ],
            }
        ],
        "dependencies": [
            {
                "from": {"satellite": "shuharispec", "issueId": 10},
                "to": {"satellite": "shuharispec", "issueId": 11},
                "type": "blocks",
                "note": "Draft/Adapter SP fields required by scheduler",
            },
            {
                "from": {"satellite": "shuharispec", "issueId": 11},
                "to": {"satellite": "content-studio", "issueId": 15},
                "type": "blocks",
                "note": "Portfolio roadmap ready before launch",
            },
        ],
    }


def _load_hub_inputs(repo: Path, mock: bool = False) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    cfg = _load_project_config(repo)
    if mock:
        snap = {
            "schemaVersion": 1,
            "capturedAt": "2026-12-28T20:00:00Z",
            "hub": cfg.get("projectName", repo.name),
            "satellites": _mock_satellites(),
            "drift": {"comparedTo": None, "changes": []},
        }
        return cfg, _mock_objectives(), snap

    obj_path = repo / "docs" / "portfolio" / "objectives.json"
    objectives = _read_json(obj_path) if obj_path.is_file() else {"schemaVersion": 1, "objectives": [], "dependencies": []}
    _, snap = _find_latest_snapshot(repo / "docs" / "portfolio" / "snapshots")
    if snap is None:
        raise FileNotFoundError("No portfolio snapshot found. Run `/portfolio sync` first or pass `--mock`.")
    return cfg, objectives, snap


def cmd_prioritize(repo: Path, apply: bool = False, confirmed: bool = False, mock: bool = False) -> dict[str, Any]:
    cfg, objectives, snap = _load_hub_inputs(repo, mock=mock)
    cpm = compute_cpm(objectives, snap, project_config=cfg)
    conflicts = detect_resource_conflicts(cpm, cfg)
    plan = compute_prioritization(cpm, cfg)
    applied = apply_prioritization(plan, confirmed=confirmed) if apply else {"applied": False, "dryRun": True}
    return {
        "action": "prioritize",
        "criticalPathKeys": cpm["criticalPathKeys"],
        "conflicts": conflicts,
        "plan": plan,
        "execution": applied,
    }


def cmd_roadmap(repo: Path, lang: str = "en", mock: bool = False) -> dict[str, Any]:
    cfg, objectives, snap = _load_hub_inputs(repo, mock=mock)
    cpm = compute_cpm(objectives, snap, project_config=cfg)
    conflicts = detect_resource_conflicts(cpm, cfg)
    plan = compute_prioritization(cpm, cfg)

    svg_text = render_roadmap_svg(cpm, conflicts=conflicts, lang=lang)
    md_text = render_roadmap_md(cpm, conflicts=conflicts, prioritization=plan, lang=lang)
    html_text = render_roadmap_html(cpm, snap, objectives, conflicts, plan, svg_markup=svg_text, lang=lang, project_config=cfg)

    svg_path = repo / "docs" / "portfolio" / "roadmap.svg"
    md_path = repo / "docs" / "portfolio" / "ROADMAP.md"
    html_path = repo / "reports" / "portfolio-roadmap.html"
    for p, content in ((svg_path, svg_text), (md_path, md_text), (html_path, html_text)):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")

    return {
        "action": "roadmap",
        "capturedAt": cpm["capturedAt"],
        "criticalPathDurationDays": cpm["criticalPathDurationDays"],
        "conflictCount": len(conflicts),
        "outputs": {"html": str(html_path), "svg": str(svg_path), "md": str(md_path)},
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ShuhariSpec /portfolio governance CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Initialize Hub docs/portfolio/ scaffolding")
    p_init.add_argument("--repo", default=".", help="Hub repository path")
    p_init.add_argument("--name", default=None, help="Optional Hub projectName")

    p_link = sub.add_parser("link", help="Register or update a satellite repository")
    p_link.add_argument("--repo", default=".", help="Hub repository path")
    p_link.add_argument("--satellite", required=True, help="Satellite slug id")
    p_link.add_argument("--name", default=None, help="Display name")
    p_link.add_argument("--local-path", default=None, help="Relative or absolute local repo path")
    p_link.add_argument("--provider", default=None, help="Kanban provider (gitlab, none, ...)")
    p_link.add_argument("--project", default=None, help="Remote Kanban project slug")
    p_link.add_argument("--url", default=None, help="Remote Kanban URL")
    p_link.add_argument("--velocity", type=float, default=None, help="Satellite velocity (SP/week)")

    p_sync = sub.add_parser("sync", help="Pull on-demand satellite snapshot")
    p_sync.add_argument("--repo", default=".", help="Hub repository path")
    p_sync.add_argument("--satellite", default=None, help="Optional single satellite id")
    p_sync.add_argument("--offline", action="store_true", help="Skip remote API calls")
    p_sync.add_argument("--mock", action="store_true", help="Generate mock 2-satellite snapshot")
    p_sync.add_argument("--json", action="store_true", help="Print full JSON result")

    p_prio = sub.add_parser("prioritize", help="Rank items by objective weight & CPM, with 1 OK Gate --apply")
    p_prio.add_argument("--repo", default=".", help="Hub repository path")
    p_prio.add_argument("--apply", action="store_true", help="Apply priority swaps across satellites")
    p_prio.add_argument("--yes", action="store_true", help="Explicit 1 OK confirmation for --apply")
    p_prio.add_argument("--mock", action="store_true", help="Use mock snapshot & objectives")
    p_prio.add_argument("--json", action="store_true", help="Print full JSON result")

    p_road = sub.add_parser("roadmap", help="Generate Dual-View HTML, deterministic SVG, and Markdown roadmap")
    p_road.add_argument("--repo", default=".", help="Hub repository path")
    p_road.add_argument("--lang", default="en", choices=["en", "pt-BR"], help="Output language")
    p_road.add_argument("--mock", action="store_true", help="Use mock snapshot & objectives")
    p_road.add_argument("--json", action="store_true", help="Print full JSON result")

    args = parser.parse_args(argv)
    repo = Path(args.repo).resolve()

    if args.command == "init":
        res = cmd_init(repo, name=args.name)
        print(json.dumps(res, indent=2))
        return 0
    if args.command == "link":
        res = cmd_link(
            repo,
            satellite_id=args.satellite,
            name=args.name,
            local_path=args.local_path,
            provider=args.provider,
            project_slug=args.project,
            url=args.url,
            velocity=args.velocity,
        )
        print(json.dumps(res, indent=2))
        return 0
    if args.command == "sync":
        res = cmd_sync(repo, only_satellite=args.satellite, offline=args.offline, mock=args.mock)
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            print(f"[OK] Snapshot written: {res['snapshotPath']} ({res['satelliteCount']} satellites, {res['driftCount']} drift changes)")
        return 0
    if args.command in ("prioritize", "roadmap"):
        try:
            res = (
                cmd_prioritize(repo, apply=args.apply, confirmed=args.yes, mock=args.mock)
                if args.command == "prioritize"
                else cmd_roadmap(repo, lang=args.lang, mock=args.mock)
            )
        except (CycleError, FileNotFoundError) as exc:
            print(f"[ERROR] {exc}", file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(res, indent=2))
        elif args.command == "prioritize":
            print(f"[OK] Ranked {len(res['plan']['ranked'])} items; {res['plan']['mutationCount']} priority swap(s) proposed.")
        else:
            print(f"[OK] Roadmap generated: {res['outputs']['html']} | {res['outputs']['svg']} | {res['outputs']['md']}")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
