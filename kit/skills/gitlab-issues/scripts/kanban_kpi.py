#!/usr/bin/env python3
"""GitLab Free 17-Stage Kanban KPI Engine & Standalone HTML Dashboard Generator.

Fetches issues, resource_label_events, and merge_requests via native `glab api`
(or generates a realistic synthetic dataset with `--mock`) and outputs a
self-contained HTML dashboard with inline SVG charts.
"""

from __future__ import annotations

import argparse
import html
import json
import math
import random
import subprocess
import sys
import webbrowser
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

from gitlab_env import load_cost_config, load_gitlab_env, resolve_default_project, resolve_kanban_profile, resolve_worklog_path
from dashboard_v2 import compute_v2_analytics, render_v2_tabs_sections
from dashboard_v3 import (
    compute_v3_efficiency_metrics,
    generate_mock_v3_extras,
    redact_economic_summary,
    render_readme_kpi_block,
    render_v4_database_tab,
    render_v4_kpis_tab,
)
from delivery_metrics import resolve_delivery_metrics_for_issues


STAGE_ORDER: list[str] = [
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
]

ACTIVE_STAGES: set[str] = {
    "Refin",
    "Prototype",
    "Development",
    "QA",
    "StagingValidation",
    "PreProdValidation",
}

QUEUE_STAGES: set[str] = set(STAGE_ORDER) - ACTIVE_STAGES

STAGE_GROUPS: dict[str, str] = {
    "RefinBacklog": "Upstream",
    "Refin": "Upstream",
    "ProtBacklog": "Upstream",
    "Prototype": "Upstream",
    "DevBacklog": "Downstream",
    "Development": "Downstream",
    "QABacklog": "Downstream",
    "QA": "Downstream",
    "Done": "Downstream",
    "StagingBacklog": "Release",
    "StagingValidation": "Release",
    "StagingValidated": "Release",
    "PreProdBacklog": "Release",
    "PreProdValidation": "Release",
    "PreProdValidated": "Release",
}


def parse_iso(ts: str | None) -> datetime | None:
    """Parse ISO-8601 timestamp string into timezone-aware UTC datetime."""
    if not ts:
        return None
    normalized = ts.replace("Z", "+00:00")
    dt = datetime.fromisoformat(normalized)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def percentile(values: list[float], pct: float) -> float | None:
    """Compute linear-interpolated percentile (0-100) for a list of floats."""
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (pct / 100.0) * (len(ordered) - 1)
    low = int(math.floor(rank))
    high = int(math.ceil(rank))
    if low == high:
        return ordered[low]
    weight = rank - low
    return ordered[low] * (1.0 - weight) + ordered[high] * weight


def extract_issue_type(labels: list[str]) -> str:
    for lbl in labels:
        if lbl.startswith("type:"):
            return lbl.split(":", 1)[1]
    return "other"


def extract_priority(labels: list[str]) -> str:
    for lbl in labels:
        if lbl.startswith("prio:"):
            return lbl.split(":", 1)[1]
    return "none"


def compute_stage_metrics(
    issue: dict[str, Any],
    events: list[dict[str, Any]],
    now: datetime,
) -> dict[str, Any]:
    """Reconstruct stage dwell times and flow metrics for a single issue."""
    created_at = parse_iso(issue.get("created_at")) or now
    closed_at = parse_iso(issue.get("closed_at"))
    is_closed = issue.get("state") == "closed" and closed_at is not None
    end_time = closed_at if is_closed and closed_at else now

    sorted_events = sorted(
        events,
        key=lambda e: parse_iso(e.get("created_at")) or created_at,
    )

    open_since: dict[str, datetime] = {}
    first_seen: dict[str, datetime] = {}
    stage_seconds: dict[str, float] = defaultdict(float)
    blocked_seconds = 0.0

    for ev in sorted_events:
        lbl_obj = ev.get("label") or {}
        lbl_name = lbl_obj.get("name")
        if not lbl_name or (lbl_name not in STAGE_GROUPS and lbl_name != "Blocked"):
            continue
        ev_time = parse_iso(ev.get("created_at"))
        if not ev_time:
            continue
        action = ev.get("action")
        if action == "add":
            if lbl_name not in first_seen:
                first_seen[lbl_name] = ev_time
            if lbl_name not in open_since:
                open_since[lbl_name] = ev_time
        elif action == "remove":
            start = open_since.pop(lbl_name, None)
            if start and ev_time > start:
                delta = (ev_time - start).total_seconds()
                if lbl_name == "Blocked":
                    blocked_seconds += delta
                else:
                    stage_seconds[lbl_name] += delta

    for lbl_name, start in open_since.items():
        if end_time > start:
            delta = (end_time - start).total_seconds()
            if lbl_name == "Blocked":
                blocked_seconds += delta
            else:
                stage_seconds[lbl_name] += delta

    stage_hours = {stage: secs / 3600.0 for stage, secs in stage_seconds.items()}
    blocked_hours = blocked_seconds / 3600.0
    raw_active_hours = sum(stage_hours.get(s, 0.0) for s in ACTIVE_STAGES)
    active_hours = max(0.0, raw_active_hours - blocked_hours)
    queue_hours = sum(stage_hours.get(s, 0.0) for s in QUEUE_STAGES)

    denom = active_hours + queue_hours + blocked_hours
    flow_eff = (active_hours / denom * 100.0) if denom > 0 else None

    lead_days = ((closed_at - created_at).total_seconds() / 86400.0) if (is_closed and closed_at) else None

    disc_start = first_seen.get("RefinBacklog") or first_seen.get("Refin")
    disc_end = first_seen.get("DevBacklog") or first_seen.get("Development")
    discovery_days = (
        (disc_end - disc_start).total_seconds() / 86400.0
        if (disc_start and disc_end and disc_end >= disc_start)
        else None
    )

    dev_start = first_seen.get("Development")
    dev_end = first_seen.get("Done") or (closed_at if is_closed else None)
    delivery_cycle_days = (
        (dev_end - dev_start).total_seconds() / 86400.0
        if (dev_start and dev_end and dev_end >= dev_start)
        else None
    )

    done_start = first_seen.get("Done")
    release_days = (
        (closed_at - done_start).total_seconds() / 86400.0
        if (done_start and is_closed and closed_at and closed_at >= done_start)
        else None
    )

    refin_start = first_seen.get("Refin") or first_seen.get("RefinBacklog")
    done_at = done_start or (closed_at if is_closed else None)
    refin_to_done_minutes = (
        round((done_at - refin_start).total_seconds() / 60.0, 2)
        if (refin_start and done_at and done_at >= refin_start)
        else None
    )

    labels = issue.get("labels") or []
    if is_closed:
        current_stage = "Closed"
    else:
        matched = [s for s in STAGE_ORDER if s in labels]
        current_stage = matched[-1] if matched else "Open"

    aging_start = dev_start or first_seen.get("Refin") or created_at
    aging_days = None if is_closed else max(0.0, (now - aging_start).total_seconds() / 86400.0)

    return {
        "iid": issue.get("iid"),
        "title": issue.get("title", ""),
        "web_url": issue.get("web_url", ""),
        "state": issue.get("state", "opened"),
        "issue_type": extract_issue_type(labels),
        "priority": extract_priority(labels),
        "is_blocked": "Blocked" in labels,
        "is_cancelled": "Cancelled" in labels,
        "current_stage": current_stage,
        "created_at": created_at,
        "closed_at": closed_at,
        "stage_hours": stage_hours,
        "active_hours": active_hours,
        "queue_hours": queue_hours,
        "blocked_hours": blocked_hours,
        "flow_efficiency_pct": flow_eff,
        "lead_days": lead_days,
        "discovery_days": discovery_days,
        "delivery_cycle_days": delivery_cycle_days,
        "release_days": release_days,
        "refin_to_done_minutes": refin_to_done_minutes,
        "refin_start": refin_start,
        "done_at": done_at,
        "aging_days": aging_days,
    }


def compute_kpis(
    issues: list[dict[str, Any]],
    events_by_iid: dict[int, list[dict[str, Any]]],
    merge_requests: list[dict[str, Any]],
    now: datetime,
    start_date: str | None = None,
) -> dict[str, Any]:
    """Aggregate all Kanban KPIs across issues and merge requests."""
    analyzed = [
        compute_stage_metrics(issue, events_by_iid.get(issue["iid"], []), now)
        for issue in issues
    ]

    closed = [a for a in analyzed if a["state"] == "closed" and not a["is_cancelled"]]
    opened = [a for a in analyzed if a["state"] != "closed"]

    lead_vals = [a["lead_days"] for a in closed if a["lead_days"] is not None]
    refin_done_min_vals = [
        a["refin_to_done_minutes"]
        for a in analyzed
        if not a["is_cancelled"] and a["refin_to_done_minutes"] is not None
    ]
    disc_vals = [a["discovery_days"] for a in analyzed if a["discovery_days"] is not None]
    cycle_vals = [a["delivery_cycle_days"] for a in closed if a["delivery_cycle_days"] is not None]
    rel_vals = [a["release_days"] for a in closed if a["release_days"] is not None]
    flow_vals = [a["flow_efficiency_pct"] for a in analyzed if a["flow_efficiency_pct"] is not None]

    # Weekly throughput for the last 8 ISO weeks
    week_keys: list[str] = []
    for offset in range(7, -1, -1):
        d = now - timedelta(weeks=offset)
        iso = d.isocalendar()
        wk = f"{iso.year}-W{iso.week:02d}"
        if wk not in week_keys:
            week_keys.append(wk)

    throughput_map: dict[str, dict[str, int]] = {
        wk: {"feature": 0, "bug": 0, "chore": 0, "docs": 0, "other": 0, "total": 0}
        for wk in week_keys
    }
    for a in closed:
        if not a["closed_at"]:
            continue
        iso = a["closed_at"].isocalendar()
        wk = f"{iso.year}-W{iso.week:02d}"
        if wk in throughput_map:
            t = a["issue_type"] if a["issue_type"] in ("feature", "bug", "chore", "docs") else "other"
            throughput_map[wk][t] += 1
            throughput_map[wk]["total"] += 1

    weekly_throughput = [{"week": wk, **throughput_map[wk]} for wk in week_keys]
    avg_weekly_throughput = (
        sum(w["total"] for w in weekly_throughput) / len(weekly_throughput)
        if weekly_throughput
        else 0.0
    )

    # Daily throughput (up to last 30 calendar days, clamped to project start_date or earliest activity)
    today_date = now.date()
    min_30d = today_date - timedelta(days=29)
    effective_start = min_30d
    if start_date:
        try:
            parsed_start = datetime.strptime(start_date, "%Y-%m-%d").date()
            effective_start = max(min_30d, min(parsed_start, today_date))
        except ValueError:
            pass
    else:
        closed_dates = [
            (a["closed_at"] or a["done_at"]).date()
            for a in closed
            if (a["closed_at"] or a["done_at"]) is not None
        ]
        if closed_dates:
            effective_start = max(min_30d, min(min(closed_dates), today_date))

    num_days = (today_date - effective_start).days + 1
    day_keys: list[str] = [
        (effective_start + timedelta(days=offset)).strftime("%Y-%m-%d")
        for offset in range(num_days)
    ]

    daily_map: dict[str, dict[str, int]] = {
        dk: {"feature": 0, "bug": 0, "chore": 0, "docs": 0, "other": 0, "total": 0}
        for dk in day_keys
    }
    for a in closed:
        ts_ref = a["closed_at"] or a["done_at"]
        if not ts_ref:
            continue
        dk = ts_ref.strftime("%Y-%m-%d")
        if dk in daily_map:
            t = a["issue_type"] if a["issue_type"] in ("feature", "bug", "chore", "docs") else "other"
            daily_map[dk][t] += 1
            daily_map[dk]["total"] += 1

    daily_throughput_30d = [
        {"date": dk, "label": f"{dk[8:10]}/{dk[5:7]}", **daily_map[dk]}
        for dk in day_keys
    ]

    # Bottleneck dwell time per stage
    stage_samples: dict[str, list[float]] = {s: [] for s in STAGE_ORDER}
    for a in analyzed:
        for stage, hrs in a["stage_hours"].items():
            if stage in stage_samples and hrs > 0:
                stage_samples[stage].append(hrs)

    stage_bottlenecks = []
    for stage in STAGE_ORDER:
        samples = stage_samples[stage]
        stage_bottlenecks.append(
            {
                "stage": stage,
                "group": STAGE_GROUPS[stage],
                "is_active": stage in ACTIVE_STAGES,
                "avg_hours": (sum(samples) / len(samples)) if samples else 0.0,
                "median_hours": percentile(samples, 50) or 0.0,
                "count": len(samples),
            }
        )

    # Board counts
    board_counts: dict[str, int] = {"Open": 0, **{s: 0 for s in STAGE_ORDER}, "Closed": len(closed)}
    for a in opened:
        st = a["current_stage"]
        board_counts[st] = board_counts.get(st, 0) + 1

    wip_active = sum(board_counts[s] for s in ACTIVE_STAGES)
    blocked_open = sum(1 for a in opened if a["is_blocked"])

    delivery_cycle_p50 = percentile(cycle_vals, 50)
    delivery_cycle_p85 = percentile(cycle_vals, 85)

    aging_wip = sorted(opened, key=lambda a: a["aging_days"] or 0.0, reverse=True)
    for item in aging_wip:
        item["is_aging_risk"] = bool(
            delivery_cycle_p85 is not None
            and item["aging_days"] is not None
            and item["aging_days"] > delivery_cycle_p85
        )

    bugs_closed = sum(1 for a in closed if a["issue_type"] == "bug")
    bug_ratio_pct = (bugs_closed / len(closed) * 100.0) if closed else 0.0

    mr_hours: list[float] = []
    for mr in merge_requests:
        if mr.get("state") != "merged":
            continue
        c_at = parse_iso(mr.get("created_at"))
        m_at = parse_iso(mr.get("merged_at"))
        if c_at and m_at and m_at >= c_at:
            mr_hours.append((m_at - c_at).total_seconds() / 3600.0)

    scatter_points = sorted(
        [
            {
                "iid": a["iid"],
                "title": a["title"],
                "closed_at": a["closed_at"],
                "cycle_days": a["delivery_cycle_days"] if a["delivery_cycle_days"] is not None else a["lead_days"],
                "lead_days": a["lead_days"],
                "issue_type": a["issue_type"],
            }
            for a in closed
            if a["closed_at"] and (a["delivery_cycle_days"] is not None or a["lead_days"] is not None)
        ],
        key=lambda p: p["closed_at"],
    )

    return {
        "total_issues": len(analyzed),
        "open_issues": len(opened),
        "closed_issues": len(closed),
        "lead_time_p50": percentile(lead_vals, 50),
        "lead_time_p85": percentile(lead_vals, 85),
        "refin_to_done_p50_min": percentile(refin_done_min_vals, 50),
        "refin_to_done_p85_min": percentile(refin_done_min_vals, 85),
        "refin_to_done_avg_min": (sum(refin_done_min_vals) / len(refin_done_min_vals)) if refin_done_min_vals else None,
        "discovery_p50": percentile(disc_vals, 50),
        "delivery_cycle_p50": delivery_cycle_p50,
        "delivery_cycle_p85": delivery_cycle_p85,
        "release_p50": percentile(rel_vals, 50),
        "flow_efficiency_avg": (sum(flow_vals) / len(flow_vals)) if flow_vals else None,
        "avg_weekly_throughput": avg_weekly_throughput,
        "weekly_throughput": weekly_throughput,
        "daily_throughput_30d": daily_throughput_30d,
        "stage_bottlenecks": stage_bottlenecks,
        "board_counts": board_counts,
        "wip_active": wip_active,
        "blocked_open": blocked_open,
        "aging_wip": aging_wip,
        "bugs_closed": bugs_closed,
        "bug_ratio_pct": bug_ratio_pct,
        "mr_merged_count": len(mr_hours),
        "mr_merge_p50_hours": percentile(mr_hours, 50),
        "scatter_points": scatter_points,
        "per_issue_metrics": analyzed,
    }


def run_glab_api(endpoint: str, paginate: bool = False, env: dict[str, str] | None = None) -> Any:
    cmd = ["glab", "api", endpoint]
    if paginate:
        cmd.append("--paginate")
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", env=env)
    if proc.returncode != 0:
        err = proc.stderr.strip() or proc.stdout.strip()
        raise RuntimeError(f"glab api failed ({endpoint}): {err}")
    output = proc.stdout.strip()
    return json.loads(output) if output else []


def fetch_live_data(project: str | None) -> tuple[str, list[dict[str, Any]], dict[int, list[dict[str, Any]]], list[dict[str, Any]]]:
    dotenv_vals, proc_env = load_gitlab_env()
    effective_project = resolve_default_project(project, dotenv_vals, proc_env)
    if not effective_project:
        proj_param = ":fullpath"
    elif effective_project.isdigit():
        proj_param = effective_project
    else:
        proj_param = quote(effective_project, safe="")

    proj_info = run_glab_api(f"projects/{proj_param}", env=proc_env)
    project_name = proj_info.get("path_with_namespace") or (effective_project or "GitLab Project")

    issues = run_glab_api(f"projects/{proj_param}/issues?state=all&per_page=100", paginate=True, env=proc_env) or []
    events_by_iid: dict[int, list[dict[str, Any]]] = {}
    for issue in issues:
        iid = issue["iid"]
        events_by_iid[iid] = (
            run_glab_api(f"projects/{proj_param}/issues/{iid}/resource_label_events?per_page=100", paginate=True, env=proc_env) or []
        )

    merge_requests = (
        run_glab_api(f"projects/{proj_param}/merge_requests?state=merged&per_page=100", paginate=True, env=proc_env) or []
    )
    return project_name, issues, events_by_iid, merge_requests


def fetch_milestones(project: str | None) -> list[dict[str, Any]]:
    """Fetch GitLab project milestones (best-effort, returns [] on failure)."""
    try:
        dotenv_vals, proc_env = load_gitlab_env()
        effective_project = resolve_default_project(project, dotenv_vals, proc_env)
        if not effective_project:
            proj_param = ":fullpath"
        elif effective_project.isdigit():
            proj_param = effective_project
        else:
            proj_param = quote(effective_project, safe="")
        return run_glab_api(f"projects/{proj_param}/milestones?per_page=100", paginate=True, env=proc_env) or []
    except Exception:
        return []


def generate_mock_data(now: datetime) -> tuple[str, list[dict[str, Any]], dict[int, list[dict[str, Any]]], list[dict[str, Any]]]:
    """Generate a realistic deterministic synthetic dataset for offline preview and tests."""
    rng = random.Random(42)
    issues: list[dict[str, Any]] = []
    events_by_iid: dict[int, list[dict[str, Any]]] = {}
    merge_requests: list[dict[str, Any]] = []

    sample_titles = [
        ("Implement OAuth2 PKCE login flow", "type:feature", "prio:high"),
        ("Fix pagination race condition on board API", "type:bug", "prio:high"),
        ("Add CSV export to audit logs", "type:feature", "prio:medium"),
        ("Refactor database connection pool retry", "type:chore", "prio:medium"),
        ("Fix dark mode contrast on KPI table", "type:bug", "prio:medium"),
        ("Document Kanban handoff workflow", "type:docs", "prio:low"),
        ("Build webhook signature verification", "type:feature", "prio:high"),
        ("Optimize label events caching layer", "type:chore", "prio:medium"),
        ("Fix timezone offset in weekly throughput", "type:bug", "prio:high"),
        ("Add stage bottleneck heatmap chart", "type:feature", "prio:medium"),
        ("Create issue templates for Feature and Bug", "type:chore", "prio:low"),
        ("Implement role-based access guard", "type:feature", "prio:high"),
        ("Fix broken link in release notes", "type:bug", "prio:low"),
        ("Add E2E smoke suite for Staging", "type:chore", "prio:medium"),
        ("Support custom WIP limit thresholds", "type:feature", "prio:medium"),
        ("Add aging WIP risk indicator badge", "type:feature", "prio:medium"),
        ("Fix duplicate label event aggregation", "type:bug", "prio:high"),
        ("Upgrade Playwright runner config", "type:chore", "prio:low"),
    ]

    def iso(dt: datetime) -> str:
        return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    # 18 closed issues over the past 7 weeks
    for idx, (title, itype, prio) in enumerate(sample_titles, start=1):
        closed_dt = now - timedelta(days=rng.uniform(1.0, 48.0))
        stage_durations_hrs = [
            rng.uniform(6, 24),   # RefinBacklog
            rng.uniform(3, 12),   # Refin
            rng.uniform(4, 16),   # ProtBacklog
            rng.uniform(4, 14),   # Prototype
            rng.uniform(8, 30),   # DevBacklog
            rng.uniform(10, 44),  # Development
            rng.uniform(4, 18),   # QABacklog
            rng.uniform(4, 16),   # QA
            rng.uniform(2, 10),   # Done
            rng.uniform(4, 16),   # StagingBacklog
            rng.uniform(2, 8),    # StagingValidation
            rng.uniform(2, 6),    # StagingValidated
            rng.uniform(3, 12),   # PreProdBacklog
            rng.uniform(2, 6),    # PreProdValidation
            rng.uniform(1, 4),    # PreProdValidated
        ]
        total_hrs = sum(stage_durations_hrs) + rng.uniform(2, 12)
        cursor = closed_dt - timedelta(hours=total_hrs)
        created_dt = cursor

        evs: list[dict[str, Any]] = []
        cursor += timedelta(hours=rng.uniform(1, 6))
        for stage, dur in zip(STAGE_ORDER, stage_durations_hrs):
            evs.append({"action": "add", "label": {"name": stage}, "created_at": iso(cursor)})
            if stage == "Development" and idx % 5 == 0:
                blk_start = cursor + timedelta(hours=dur * 0.3)
                blk_end = blk_start + timedelta(hours=rng.uniform(4, 10))
                evs.append({"action": "add", "label": {"name": "Blocked"}, "created_at": iso(blk_start)})
                evs.append({"action": "remove", "label": {"name": "Blocked"}, "created_at": iso(blk_end)})
            cursor += timedelta(hours=dur)
            evs.append({"action": "remove", "label": {"name": stage}, "created_at": iso(cursor)})

        sp_choices = [1, 2, 3, 5, 8]
        sp_label = f"sp:{sp_choices[idx % len(sp_choices)]}"
        issues.append(
            {
                "iid": idx,
                "title": title,
                "state": "closed",
                "labels": [itype, prio, sp_label],
                "created_at": iso(created_dt),
                "closed_at": iso(closed_dt),
                "web_url": f"https://gitlab.com/shuharispec/shuharispec/-/issues/{idx}",
            }
        )
        events_by_iid[idx] = evs

        mr_created = closed_dt - timedelta(hours=rng.uniform(14, 48))
        mr_merged = mr_created + timedelta(hours=rng.uniform(2, 26))
        merge_requests.append(
            {
                "iid": idx,
                "state": "merged",
                "created_at": iso(mr_created),
                "merged_at": iso(mr_merged),
            }
        )

    # 6 open issues in various Kanban stages
    open_specs = [
        (19, "Add GitLab Pages auto-deploy for KPI report", "Development", "type:feature", "prio:high", 8.5, False),
        (20, "Fix flaky retry in API pagination", "QA", "type:bug", "prio:high", 4.2, False),
        (21, "Validate SSO callback in Staging", "StagingValidation", "type:feature", "prio:medium", 3.1, True),
        (22, "Prototype Sprint vs Kanban toggle", "Prototype", "type:feature", "prio:medium", 2.0, False),
        (23, "Refine automated WIP Slack/Teams alert", "Refin", "type:feature", "prio:low", 1.4, False),
        (24, "Explore multi-project portfolio KPI rollup", "Open", "type:chore", "prio:low", 5.0, False),
    ]
    for iid, title, stage, itype, prio, age_days, is_blocked in open_specs:
        created_dt = now - timedelta(days=age_days)
        labels = [itype, prio]
        evs = []
        if stage != "Open":
            labels.append(stage)
            stage_idx = STAGE_ORDER.index(stage)
            step = age_days / max(1, stage_idx + 1)
            cursor = created_dt
            for s in STAGE_ORDER[:stage_idx]:
                evs.append({"action": "add", "label": {"name": s}, "created_at": iso(cursor)})
                cursor += timedelta(days=step)
                evs.append({"action": "remove", "label": {"name": s}, "created_at": iso(cursor)})
            evs.append({"action": "add", "label": {"name": stage}, "created_at": iso(cursor)})
        if is_blocked:
            labels.append("Blocked")
            evs.append({"action": "add", "label": {"name": "Blocked"}, "created_at": iso(now - timedelta(hours=18))})

        issues.append(
            {
                "iid": iid,
                "title": title,
                "state": "opened",
                "labels": labels,
                "created_at": iso(created_dt),
                "closed_at": None,
                "web_url": f"https://gitlab.com/shuharispec/shuharispec/-/issues/{iid}",
            }
        )
        events_by_iid[iid] = evs

    return "shuharispec/shuharispec (MOCK)", issues, events_by_iid, merge_requests


def fmt_num(val: float | None, suffix: str = "d", digits: int = 1) -> str:
    if val is None:
        return "—"
    return f"{val:.{digits}f}{suffix}"


def build_scatter_svg(kpis: dict[str, Any]) -> str:
    points = kpis["scatter_points"]
    width, height = 560, 240
    pad_l, pad_r, pad_t, pad_b = 44, 20, 18, 34
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b

    if not points:
        return (
            f'<svg viewBox="0 0 {width} {height}" class="chart-svg">'
            '<text x="50%" y="50%" text-anchor="middle" fill="#94A3B8" font-size="13">'
            "No closed issues yet — complete issues to populate Cycle Time Scatterplot</text></svg>"
        )

    max_y = max([p["cycle_days"] for p in points] + [kpis["delivery_cycle_p85"] or 1.0, 2.0]) * 1.15
    min_ts = points[0]["closed_at"].timestamp()
    max_ts = points[-1]["closed_at"].timestamp()
    span_ts = max(max_ts - min_ts, 86400.0)

    def sx(dt: datetime) -> float:
        return pad_l + ((dt.timestamp() - min_ts) / span_ts) * plot_w

    def sy(days: float) -> float:
        return pad_t + plot_h - (days / max_y) * plot_h

    type_colors = {"feature": "#38BDF8", "bug": "#EF4444", "chore": "#94A3B8", "docs": "#10B981", "other": "#64748B"}
    parts = [f'<svg viewBox="0 0 {width} {height}" class="chart-svg">']

    # Horizontal grid lines
    for i in range(5):
        val = max_y * i / 4.0
        y = sy(val)
        parts.append(f'<line x1="{pad_l}" y1="{y:.1f}" x2="{width - pad_r}" y2="{y:.1f}" stroke="#1E293B" stroke-width="1"/>')
        parts.append(f'<text x="{pad_l - 6}" y="{y + 4:.1f}" text-anchor="end" fill="#64748B" font-size="10">{val:.1f}d</text>')

    # P50 and P85 lines
    for label, val, color in (
        ("P50", kpis["delivery_cycle_p50"], "#10B981"),
        ("P85", kpis["delivery_cycle_p85"], "#F59E0B"),
    ):
        if val is not None:
            y = sy(val)
            parts.append(
                f'<line x1="{pad_l}" y1="{y:.1f}" x2="{width - pad_r}" y2="{y:.1f}" '
                f'stroke="{color}" stroke-width="1.5" stroke-dasharray="5,4"/>'
            )
            parts.append(
                f'<text x="{width - pad_r - 2}" y="{y - 4:.1f}" text-anchor="end" fill="{color}" font-size="10" font-weight="600">'
                f"{label}: {val:.1f}d</text>"
            )

    # Scatter dots
    for p in points:
        cx = sx(p["closed_at"])
        cy = sy(p["cycle_days"])
        color = type_colors.get(p["issue_type"], "#38BDF8")
        tip = html.escape(f"#{p['iid']} {p['title']} — Cycle: {p['cycle_days']:.1f}d ({p['issue_type']})")
        parts.append(
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="5" fill="{color}" fill-opacity="0.88" stroke="#0B1120" stroke-width="1.2">'
            f"<title>{tip}</title></circle>"
        )

    # X axis labels (first & last date)
    parts.append(
        f'<text x="{pad_l}" y="{height - 10}" fill="#64748B" font-size="10">{points[0]["closed_at"].strftime("%Y-%m-%d")}</text>'
    )
    parts.append(
        f'<text x="{width - pad_r}" y="{height - 10}" text-anchor="end" fill="#64748B" font-size="10">{points[-1]["closed_at"].strftime("%Y-%m-%d")}</text>'
    )
    parts.append("</svg>")
    return "".join(parts)


def build_throughput_svg(kpis: dict[str, Any]) -> str:
    weeks = kpis["weekly_throughput"]
    width, height = 560, 240
    pad_l, pad_r, pad_t, pad_b = 36, 16, 18, 36
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b
    max_total = max([w["total"] for w in weeks] + [4])

    parts = [f'<svg viewBox="0 0 {width} {height}" class="chart-svg">']
    for i in range(5):
        val = max_total * i / 4.0
        y = pad_t + plot_h - (val / max_total) * plot_h
        parts.append(f'<line x1="{pad_l}" y1="{y:.1f}" x2="{width - pad_r}" y2="{y:.1f}" stroke="#1E293B" stroke-width="1"/>')
        parts.append(f'<text x="{pad_l - 6}" y="{y + 4:.1f}" text-anchor="end" fill="#64748B" font-size="10">{int(round(val))}</text>')

    bar_slot = plot_w / max(1, len(weeks))
    bar_w = min(38.0, bar_slot * 0.62)
    stack_defs = [("feature", "#2563EB"), ("bug", "#EF4444"), ("chore", "#64748B"), ("docs", "#10B981"), ("other", "#475569")]

    for idx, wk in enumerate(weeks):
        x = pad_l + idx * bar_slot + (bar_slot - bar_w) / 2.0
        y_cursor = pad_t + plot_h
        for key, color in stack_defs:
            cnt = wk[key]
            if cnt <= 0:
                continue
            h = (cnt / max_total) * plot_h
            y_cursor -= h
            parts.append(
                f'<rect x="{x:.1f}" y="{y_cursor:.1f}" width="{bar_w:.1f}" height="{h:.1f}" rx="2" fill="{color}">'
                f'<title>{wk["week"]} — {key}: {cnt}</title></rect>'
            )
        if wk["total"] > 0:
            parts.append(
                f'<text x="{x + bar_w / 2:.1f}" y="{y_cursor - 5:.1f}" text-anchor="middle" fill="#E2E8F0" font-size="10" font-weight="600">{wk["total"]}</text>'
            )
        short_wk = wk["week"].split("-")[1]
        parts.append(
            f'<text x="{x + bar_w / 2:.1f}" y="{height - 12}" text-anchor="middle" fill="#64748B" font-size="10">{short_wk}</text>'
        )

    parts.append("</svg>")
    return "".join(parts)


def _resolve_dashboard_title(project_name: str, custom_title: str | None = None) -> str:
    if custom_title and custom_title.strip():
        return custom_title.strip()
    slug = project_name.split("/")[-1].strip()
    lower = slug.lower()
    if lower == "shuharispec":
        return "ShuhariSpec KPIs"
    if not slug:
        return "Kanban KPIs"
    return f"{slug.replace('-', ' ').replace('_', ' ').title()} KPIs"


def render_html(
    kpis: dict[str, Any],
    project_name: str,
    generated_at: datetime,
    is_mock: bool,
    v2: dict[str, Any] | None = None,
    issues: list[dict[str, Any]] | None = None,
    v3: dict[str, Any] | None = None,
    title: str | None = None,
    redact_costs: bool = False,
) -> str:
    worklog_summary = (v2 or {}).get("worklog") or {
        "entries_count": 0,
        "total_minutes": 0.0,
        "total_hours": 0.0,
        "by_role_hours": {},
        "by_stage_hours": {},
        "by_issue_minutes": {},
        "by_issue_tokens": {},
        "by_issue_cost_usd": {},
        "workload_dates": [],
        "workload_days_count": 0,
    }
    if v3 is None:
        v3 = compute_v3_efficiency_metrics(
            issues=issues or [],
            kpis=kpis,
            worklog_summary=worklog_summary,
            delivery_by_iid={},
            now=generated_at,
        )

    v2_tabs = (
        render_v2_tabs_sections(v2, kpis, issues or [])
        if v2 is not None
        else {"roadmap": '<div class="card"><p class="muted" style="text-align:center;padding:24px;">Nenhum PLAN.md ou Milestone configurado.</p></div>'}
    )
    kpis_tab_html = render_v4_kpis_tab(v3, kpis, worklog_summary, redact_costs=redact_costs)
    roadmap_tab_html = v2_tabs["roadmap"]
    database_tab_html = render_v4_database_tab(v3, kpis, worklog_summary)

    dashboard_title = _resolve_dashboard_title(project_name, title)
    wd_count = v3["cumulative"]["workload_days"]
    delivered_count = v3["cumulative"]["delivered_issues"]
    mode_badge = '<span class="badge badge-amber">MOCK PREVIEW</span>' if is_mock else '<span class="badge badge-emerald">LIVE GITLAB</span>'

    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{html.escape(dashboard_title)}</title>
  <style>
    :root {{
      --bg: #0B1120;
      --surface: #111827;
      --surface-2: #162033;
      --border: #1E293B;
      --text: #F8FAFC;
      --muted: #94A3B8;
      --sky: #38BDF8;
      --teal: #14B8A6;
      --blue: #2563EB;
      --emerald: #10B981;
      --amber: #F59E0B;
      --red: #EF4444;
      --slate: #475569;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
      padding: 28px 24px 48px;
    }}
    .container {{ max-width: 1280px; margin: 0 auto; }}
    header {{
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      flex-wrap: wrap;
      gap: 12px;
      margin-bottom: 20px;
      padding-bottom: 16px;
      border-bottom: 1px solid var(--border);
    }}
    h1 {{ margin: 0; font-size: 24px; font-weight: 700; letter-spacing: -0.02em; }}
    .subtitle {{ color: var(--muted); font-size: 13px; margin-top: 4px; }}
    .meta {{ display: flex; align-items: center; gap: 10px; font-size: 12px; color: var(--muted); flex-wrap: wrap; }}
    .badge {{
      display: inline-block;
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 11px;
      font-weight: 600;
      letter-spacing: 0.02em;
    }}
    .badge-emerald {{ background: rgba(16,185,129,0.16); color: #34D399; border: 1px solid rgba(16,185,129,0.35); }}
    .badge-amber {{ background: rgba(245,158,11,0.16); color: #FBBF24; border: 1px solid rgba(245,158,11,0.35); }}
    .badge-red {{ background: rgba(239,68,68,0.16); color: #F87171; border: 1px solid rgba(239,68,68,0.35); }}
    .badge-sky {{ background: rgba(56,189,248,0.16); color: #38BDF8; border: 1px solid rgba(56,189,248,0.35); }}
    .badge-slate {{ background: rgba(148,163,184,0.14); color: #CBD5E1; border: 1px solid rgba(148,163,184,0.28); }}

    .tabs-bar {{
      display: flex;
      gap: 8px;
      flex-wrap: wrap;
      margin-bottom: 22px;
      border-bottom: 1px solid var(--border);
      padding-bottom: 10px;
    }}
    .tab-btn {{
      background: var(--surface);
      color: var(--muted);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 8px 16px;
      font-size: 13px;
      font-weight: 600;
      cursor: pointer;
      transition: all 0.15s ease;
    }}
    .tab-btn:hover {{ color: var(--text); border-color: var(--sky); }}
    .tab-btn.active {{
      background: rgba(56,189,248,0.16);
      color: #38BDF8;
      border-color: rgba(56,189,248,0.45);
    }}
    .tab-panel {{ display: none; }}
    .tab-panel.active {{ display: block; }}

    .v4-section-head {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-bottom: 14px;
    }}
    .kpi-grid, .kpi-grid-7 {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      gap: 14px;
      margin-bottom: 22px;
    }}
    @media (min-width: 1100px) {{
      .kpi-grid-7 {{ grid-template-columns: repeat(4, minmax(0, 1fr)); }}
    }}
    .card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 16px 18px;
    }}
    .kpi-hero {{ display: flex; flex-direction: column; justify-content: space-between; }}
    .kpi-label {{ font-size: 11px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.05em; font-weight: 600; }}
    .kpi-value {{ font-size: 28px; font-weight: 700; margin: 6px 0 2px; letter-spacing: -0.02em; font-variant-numeric: tabular-nums; }}
    .kpi-daily {{ font-size: 13px; color: var(--text); margin-bottom: 4px; font-variant-numeric: tabular-nums; }}
    .kpi-sub {{ font-size: 12px; color: var(--muted); }}
    .accent-sky {{ color: var(--sky); }}
    .accent-teal {{ color: var(--teal); }}
    .accent-emerald {{ color: var(--emerald); }}
    .accent-amber {{ color: var(--amber); }}
    .accent-red {{ color: var(--red); }}

    .charts-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(460px, 1fr));
      gap: 16px;
      margin-bottom: 22px;
    }}
    .panel-title {{ font-size: 14px; font-weight: 600; margin: 0 0 4px; }}
    .panel-sub {{ font-size: 12px; color: var(--muted); margin: 0 0 14px; }}
    .chart-svg {{ width: 100%; height: auto; display: block; }}
    .legend {{ display: flex; gap: 14px; flex-wrap: wrap; font-size: 11px; color: var(--muted); margin-top: 8px; }}
    .dot {{ display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 5px; }}

    .chip-bar {{
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      margin: 14px 0 12px;
      align-items: center;
    }}
    .metric-chip {{
      background: var(--surface-2);
      color: var(--muted);
      border: 1px solid var(--border);
      border-radius: 999px;
      padding: 5px 12px;
      font-size: 12px;
      font-weight: 600;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      transition: all 0.15s ease;
    }}
    .metric-chip:hover {{ color: var(--text); border-color: var(--slate); }}
    .metric-chip.active {{
      background: rgba(56,189,248,0.14);
      color: var(--text);
      border-color: rgba(56,189,248,0.5);
    }}
    .multiples-stack {{ display: flex; flex-direction: column; gap: 10px; }}
    .multiple-strip {{
      background: var(--surface-2);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 10px 12px 6px;
    }}
    .multiple-head {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-size: 12px;
      margin-bottom: 4px;
      flex-wrap: wrap;
      gap: 6px;
    }}

    .formula-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
      gap: 12px;
    }}
    .formula-box {{
      background: var(--surface-2);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 12px 14px;
    }}

    table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
    th {{
      text-align: left;
      font-size: 11px;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      color: var(--muted);
      padding: 10px 10px;
      border-bottom: 1px solid var(--border);
    }}
    td {{ padding: 9px 10px; border-bottom: 1px solid rgba(30,41,59,0.65); }}
    tr:last-child td {{ border-bottom: none; }}
    .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 12px; }}
    .num {{ text-align: right; font-variant-numeric: tabular-nums; }}
    .muted {{ color: var(--muted); }}
    .bar-cell {{ width: 34%; }}
    .bar-track {{ background: var(--surface-2); border-radius: 6px; height: 10px; overflow: hidden; }}
    .bar-fill {{ height: 100%; border-radius: 6px; }}
    a {{ color: var(--sky); text-decoration: none; }}
    a:hover {{ text-decoration: underline; }}
    .stack {{ display: flex; flex-direction: column; gap: 20px; }}
    .pill {{
      display: inline-block;
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 11px;
      font-weight: 600;
      background: rgba(148,163,184,0.14);
      color: #CBD5E1;
    }}
    .pill-type {{ background: rgba(56,189,248,0.16); color: #38BDF8; }}
    .pill-active {{ background: rgba(16,185,129,0.16); color: #34D399; }}
    .pill-warn {{ background: rgba(245,158,11,0.16); color: #FBBF24; }}
    .pill-queue {{ background: rgba(148,163,184,0.14); color: #CBD5E1; }}
    .v3-chart-header {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 12px;
    }}
    .v3-controls {{ display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }}
    .v3-pill-btn {{
      background: var(--surface-2);
      color: var(--muted);
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 6px 10px;
      font-size: 12px;
      font-weight: 600;
      cursor: pointer;
    }}
    .v3-pill-btn:hover {{ color: var(--text); border-color: var(--sky); }}
    .v3-pill-btn.active {{
      background: rgba(56,189,248,0.16);
      color: #38BDF8;
      border-color: rgba(56,189,248,0.45);
    }}
    .v3-select {{
      background: var(--surface-2);
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 6px 10px;
      font-size: 12px;
      font-weight: 500;
    }}
    .v3-alert {{
      background: rgba(245,158,11,0.12);
      border: 1px solid rgba(245,158,11,0.35);
      color: #FBBF24;
      border-radius: 8px;
      padding: 10px 14px;
      font-size: 12px;
      margin-bottom: 16px;
    }}
  </style>
</head>
<body>
  <div class="container">
    <header>
      <div>
        <h1>{html.escape(dashboard_title)}</h1>
        <div class="subtitle">{html.escape(project_name)} &middot; {wd_count} dias com workload &middot; {delivered_count} issues entregues</div>
      </div>
      <div class="meta">
        {mode_badge}
        <span>Gerado em {generated_at.strftime("%Y-%m-%d %H:%M UTC")}</span>
        <span>Issues: {kpis["total_issues"]} ({kpis["open_issues"]} abertas / {kpis["closed_issues"]} fechadas)</span>
      </div>
    </header>

    <nav class="tabs-bar" role="tablist" aria-label="Abas do Painel">
      <button type="button" class="tab-btn active" role="tab" aria-selected="true" data-tab="kpis">KPIs</button>
      <button type="button" class="tab-btn" role="tab" aria-selected="false" data-tab="roadmap">Roadmap</button>
      <button type="button" class="tab-btn" role="tab" aria-selected="false" data-tab="database">Base de Dados</button>
    </nav>

    <div id="tab-kpis" class="tab-panel active" role="tabpanel">{kpis_tab_html}</div>
    <div id="tab-roadmap" class="tab-panel" role="tabpanel">{roadmap_tab_html}</div>
    <div id="tab-database" class="tab-panel" role="tabpanel">{database_tab_html}</div>
  </div>
  <script>
    (function() {{
      const buttons = document.querySelectorAll('.tab-btn');
      const panels = document.querySelectorAll('.tab-panel');
      buttons.forEach((btn) => {{
        btn.addEventListener('click', () => {{
          const target = btn.getAttribute('data-tab');
          buttons.forEach((b) => {{
            const active = b === btn;
            b.classList.toggle('active', active);
            b.setAttribute('aria-selected', active ? 'true' : 'false');
          }});
          panels.forEach((p) => {{
            p.classList.toggle('active', p.id === 'tab-' + target);
          }});
        }});
      }});
    }})();
  </script>
</body>
</html>
"""


def _round_opt(val: float | None, digits: int = 2) -> float | None:
    return round(val, digits) if val is not None else None


def build_summary(
    kpis: dict[str, Any],
    project_name: str,
    output_path: Path,
    generated_at: datetime,
    is_mock: bool,
    v2: dict[str, Any] | None = None,
    v3: dict[str, Any] | None = None,
    redact_costs: bool = False,
) -> dict[str, Any]:
    """Build a compact JSON-serializable KPI summary for CLI/chat reporting."""
    bottlenecks_with_samples = [b for b in kpis["stage_bottlenecks"] if b["count"] > 0]
    top_bottleneck_raw = (
        max(bottlenecks_with_samples, key=lambda b: b["avg_hours"])
        if bottlenecks_with_samples
        else None
    )
    top_bottleneck = (
        {
            "stage": top_bottleneck_raw["stage"],
            "avg_hours": round(top_bottleneck_raw["avg_hours"], 1),
            "samples": top_bottleneck_raw["count"],
        }
        if top_bottleneck_raw
        else None
    )

    v3_cumulative: dict[str, Any] | None = None
    if v3 and v3.get("cumulative"):
        v3_cumulative = dict(v3["cumulative"])
        if redact_costs and "economics" in v3_cumulative:
            v3_cumulative["economics"] = redact_economic_summary(v3_cumulative.get("economics"))

    return {
        "project": project_name,
        "output": str(output_path.resolve()),
        "generated_at": generated_at.isoformat(),
        "is_mock": is_mock,
        "redact_costs": redact_costs,
        "total_issues": kpis["total_issues"],
        "open_issues": kpis["open_issues"],
        "closed_issues": kpis["closed_issues"],
        "wip_active": kpis["wip_active"],
        "blocked_open": kpis["blocked_open"],
        "aging_risk_count": sum(1 for item in kpis["aging_wip"] if item.get("is_aging_risk")),
        "lead_time_p50_days": _round_opt(kpis["lead_time_p50"], 2),
        "lead_time_p85_days": _round_opt(kpis["lead_time_p85"], 2),
        "delivery_cycle_p50_days": _round_opt(kpis["delivery_cycle_p50"], 2),
        "delivery_cycle_p85_days": _round_opt(kpis["delivery_cycle_p85"], 2),
        "flow_efficiency_pct": _round_opt(kpis["flow_efficiency_avg"], 1),
        "avg_weekly_throughput": round(kpis["avg_weekly_throughput"], 2),
        "bug_ratio_pct": round(kpis["bug_ratio_pct"], 1),
        "top_bottleneck": top_bottleneck,
        "story_points_completed": v2["fibonacci"]["completed_sp"] if v2 else 0,
        "story_points_open": v2["fibonacci"]["open_sp"] if v2 else 0,
        "active_hours_total": v2["worklog"]["total_hours"] if v2 else 0.0,
        "hours_per_sp": v2["hours_per_sp"] if v2 else None,
        "roadmap_progress_pct": v2["roadmap_progress_pct"] if v2 else 0.0,
        "refin_to_done_p50_min": _round_opt(kpis.get("refin_to_done_p50_min"), 1),
        "refin_to_done_p85_min": _round_opt(kpis.get("refin_to_done_p85_min"), 1),
        "v3_cumulative": v3_cumulative,
    }


README_MARKER_START = "<!-- KPI-DASHBOARD:START -->"
README_MARKER_END = "<!-- KPI-DASHBOARD:END -->"


def update_readme_kpi_section(readme_path: Path, markdown_block: str) -> None:
    """Idempotently inject or replace the KPI summary section inside a README.md file."""
    wrapped = f"{README_MARKER_START}\n{markdown_block}\n{README_MARKER_END}"
    if readme_path.is_file():
        content = readme_path.read_text(encoding="utf-8")
        if README_MARKER_START in content and README_MARKER_END in content:
            before, rest = content.split(README_MARKER_START, 1)
            _, after = rest.split(README_MARKER_END, 1)
            new_content = before + wrapped + after
        else:
            sep = "\n\n---\n\n" if content.strip() else ""
            new_content = content.rstrip() + sep + wrapped + "\n"
    else:
        readme_path.parent.mkdir(parents=True, exist_ok=True)
        new_content = wrapped + "\n"
    readme_path.write_text(new_content, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate standalone HTML GitLab Kanban KPI dashboard.")
    parser.add_argument("--project", help="GitLab project path (e.g. group/repo). Defaults to current git repo.")
    parser.add_argument("--title", default=None, help="Optional dashboard HTML title (defaults to '<Project> KPIs').")
    parser.add_argument("--output", default="reports/kanban-kpi.html", help="Output HTML file path.")
    parser.add_argument("--worklog", default=None, help="Optional path to worklog.jsonl (auto-detects .private/metrics/worklog.jsonl, fallback docs/metrics/worklog.jsonl).")
    parser.add_argument("--delivery", default=None, help="Optional path to docs/metrics/delivery.jsonl for screens/tables/business-rules.")
    parser.add_argument("--repo", default=None, help="Optional local Git repo path for historical Git-diff delivery fallback.")
    parser.add_argument("--workday-minutes", type=float, default=480.0, help="Minutes per workday for /day throughput rates (default: 480 = 8h).")
    parser.add_argument("--start-date", default=None, help="Optional project start date (YYYY-MM-DD) to anchor daily charts.")
    parser.add_argument("--plan", default=None, help="Optional path to PLAN.md for Planned Roadmap parsing.")
    parser.add_argument("--readme", default=None, help="Optional README.md path to update the executive KPI summary block.")
    parser.add_argument("--pages-url", default=None, help="Optional live GitLab Pages URL linked from the README KPI block.")
    parser.add_argument("--profile", choices=["app", "toolkit"], default=None, help="Optional project profile for economic segmentation (defaults to KANBAN_PROFILE or auto-detect).")
    parser.add_argument("--redact-costs", "--public", action="store_true", dest="redact_costs", help="Strip commercial hourly rates, TCO currency values, and margins from HTML and --summary output.")
    parser.add_argument("--mock", action="store_true", help="Generate dashboard from synthetic mock dataset (offline).")
    parser.add_argument("--summary", action="store_true", help="Print compact JSON KPI summary to stdout.")
    parser.add_argument("--open", action="store_true", dest="open_browser", help="Open generated HTML report in the default browser.")
    args = parser.parse_args()

    now = datetime.now(timezone.utc)
    try:
        mock_worklog_entries: list[dict[str, Any]] | None = None
        if args.mock:
            project_name, issues, events_by_iid, mrs = generate_mock_data(now)
            milestones: list[dict[str, Any]] = []
            mock_worklog_entries, delivery_by_iid = generate_mock_v3_extras(issues, now)
        else:
            project_name, issues, events_by_iid, mrs = fetch_live_data(args.project)
            milestones = fetch_milestones(args.project)
            delivery_by_iid = resolve_delivery_metrics_for_issues(
                [int(i["iid"]) for i in issues],
                delivery_path=Path(args.delivery) if args.delivery else None,
                repo_path=Path(args.repo) if args.repo else None,
            )

        kpis = compute_kpis(issues, events_by_iid, mrs, now, start_date=args.start_date)
        resolved_worklog = resolve_worklog_path(
            Path(args.worklog) if args.worklog else None,
            repo_path=Path(args.repo) if args.repo else None,
        )
        v2 = compute_v2_analytics(
            issues=issues,
            kpis=kpis,
            now=now,
            worklog_path=resolved_worklog,
            plan_path=Path(args.plan) if args.plan else None,
            milestones=milestones,
            worklog_entries_override=mock_worklog_entries,
        )
        profile = resolve_kanban_profile(args.profile, project_name=project_name)
        cost_config = load_cost_config()
        v3 = compute_v3_efficiency_metrics(
            issues=issues,
            kpis=kpis,
            worklog_summary=v2["worklog"],
            delivery_by_iid=delivery_by_iid,
            now=now,
            workday_minutes=args.workday_minutes,
            start_date=args.start_date,
            cost_config=cost_config,
            auto_load_cost_config=False,
            profile=profile,
        )
        html_doc = render_html(
            kpis,
            project_name=project_name,
            generated_at=now,
            is_mock=args.mock,
            v2=v2,
            issues=issues,
            v3=v3,
            title=args.title,
            redact_costs=args.redact_costs,
        )

        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(html_doc, encoding="utf-8")

        if args.readme:
            readme_block = render_readme_kpi_block(
                v3=v3,
                kpis=kpis,
                worklog_summary=v2["worklog"],
                generated_at=now,
                title=_resolve_dashboard_title(project_name, args.title),
                pages_url=args.pages_url,
            )
            update_readme_kpi_section(Path(args.readme), readme_block)

        if args.summary:
            summary = build_summary(
                kpis,
                project_name,
                out_path,
                now,
                args.mock,
                v2=v2,
                v3=v3,
                redact_costs=args.redact_costs,
            )
            print(json.dumps(summary, indent=2))
        else:
            print(f"Dashboard generated: {out_path.resolve()} ({kpis['total_issues']} issues analyzed)")

        if args.open_browser:
            webbrowser.open(out_path.resolve().as_uri())

        return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
