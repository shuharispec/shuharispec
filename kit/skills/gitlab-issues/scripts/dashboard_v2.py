#!/usr/bin/env python3
"""Project Indicators Dashboard v2 Analytics & 5-Tab HTML Renderer.

Extends `kanban_kpi.py` with:
1. Fibonacci Story Points (`sp:1`, `sp:2`, `sp:3`, `sp:5`, `sp:8`, `sp:13`) & Velocity
2. Active Team Effort Hours by Role/Stage/Issue/Member (`docs/metrics/worklog.jsonl`) & Hours/SP
3. Planned Roadmap parsing from `PLAN.md` + GitLab Milestones
4. Interactive 17-Stage Development Flow diagram (Upstream / Downstream / Release)
"""

from __future__ import annotations

import html
import re
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from worklog import CANONICAL_ROLES, load_worklog, summarize_worklog

FIBONACCI_SCALE: tuple[int, ...] = (1, 2, 3, 5, 8, 13)
SP_LABEL_RE = re.compile(r"^sp:(\d+)$", re.IGNORECASE)
PHASE_HEADING_RE = re.compile(r"^##\s+(Phase\s+[^\n]+|MVP[^\n]*)$", re.IGNORECASE)
DELIVERABLE_RE = re.compile(r"^\s*-\s*\[(x|X| )\]\s+(.+)$")
ISSUE_REF_RE = re.compile(r"#(\d+)")


def is_fibonacci_sp(val: int) -> bool:
    """Return True if `val` is a positive Fibonacci number (1, 2, 3, 5, 8, 13, 21, 34, 55, 89...)."""
    if val <= 0:
        return False
    a, b = 1, 1
    while a < val:
        a, b = b, a + b
    return a == val


def extract_story_points(labels: list[str]) -> int | None:
    """Extract open-ended Fibonacci Story Points from `sp:N` label (last valid label wins; returns None if absent)."""
    found: int | None = None
    for lbl in labels:
        match = SP_LABEL_RE.match(lbl.strip())
        if match:
            val = int(match.group(1))
            if is_fibonacci_sp(val):
                found = val
    return found


def compute_fibonacci_metrics(
    issues: list[dict[str, Any]],
    per_issue_metrics: list[dict[str, Any]],
    now: datetime,
) -> dict[str, Any]:
    """Compute Story Point totals, weekly velocity, distribution, and cycle time by SP."""
    metrics_by_iid = {int(m["iid"]): m for m in per_issue_metrics}
    total_sp = 0
    completed_sp = 0
    open_sp = 0
    estimated_count = 0
    unestimated_count = 0
    distribution: dict[int, int] = {sp: 0 for sp in FIBONACCI_SCALE}
    cycle_by_sp: dict[int, list[float]] = {sp: [] for sp in FIBONACCI_SCALE}
    sp_by_iid: dict[int, int] = {}

    # 8-week velocity buckets (ISO week)
    week_labels: list[str] = []
    for offset in range(7, -1, -1):
        day = now - timedelta(weeks=offset)
        iso_year, iso_week, _ = day.isocalendar()
        wk = f"{iso_year}-W{iso_week:02d}"
        if wk not in week_labels:
            week_labels.append(wk)
    weekly_sp: dict[str, int] = {wk: 0 for wk in week_labels}

    for issue in issues:
        iid = int(issue["iid"])
        sp = extract_story_points(issue.get("labels") or [])
        if sp is None:
            unestimated_count += 1
            continue
        estimated_count += 1
        sp_by_iid[iid] = sp
        total_sp += sp
        distribution[sp] = distribution.get(sp, 0) + 1

        is_closed = issue.get("state") == "closed"
        if is_closed:
            completed_sp += sp
            closed_raw = issue.get("closed_at")
            if closed_raw:
                try:
                    dt = datetime.fromisoformat(closed_raw.replace("Z", "+00:00"))
                    iso_year, iso_week, _ = dt.isocalendar()
                    wk = f"{iso_year}-W{iso_week:02d}"
                    if wk in weekly_sp:
                        weekly_sp[wk] += sp
                except ValueError:
                    pass
            m = metrics_by_iid.get(iid)
            if m and m.get("delivery_cycle_days") is not None:
                cycle_by_sp.setdefault(sp, []).append(float(m["delivery_cycle_days"]))
        else:
            open_sp += sp

    avg_cycle_by_sp = {
        sp: (round(sum(vals) / len(vals), 2) if vals else None)
        for sp, vals in cycle_by_sp.items()
    }
    avg_weekly_velocity = round(sum(weekly_sp.values()) / max(len(week_labels), 1), 2)

    return {
        "total_sp": total_sp,
        "completed_sp": completed_sp,
        "open_sp": open_sp,
        "estimated_issues": estimated_count,
        "unestimated_issues": unestimated_count,
        "sp_by_iid": sp_by_iid,
        "distribution": distribution,
        "avg_cycle_days_by_sp": avg_cycle_by_sp,
        "weekly_velocity": [{"week": wk, "sp": weekly_sp[wk]} for wk in week_labels],
        "avg_weekly_velocity_sp": avg_weekly_velocity,
    }


def parse_plan_roadmap(
    plan_path: Path | None,
    issues: list[dict[str, Any]],
    milestones: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Parse planned phases & deliverables from PLAN.md and/or GitLab Milestones."""
    issues_by_iid = {int(i["iid"]): i for i in issues}
    phases: list[dict[str, Any]] = []

    if plan_path and plan_path.is_file():
        current_phase: dict[str, Any] | None = None
        for raw_line in plan_path.read_text(encoding="utf-8", errors="replace").splitlines():
            heading_match = PHASE_HEADING_RE.match(raw_line.strip())
            if heading_match:
                if current_phase is not None:
                    phases.append(current_phase)
                current_phase = {
                    "name": heading_match.group(1).strip(),
                    "source": "PLAN.md",
                    "due_date": None,
                    "deliverables": [],
                    "issue_iids": set(),
                }
                continue

            if current_phase is not None:
                deliv_match = DELIVERABLE_RE.match(raw_line)
                if deliv_match:
                    done = deliv_match.group(1).lower() == "x"
                    text = deliv_match.group(2).strip()
                    refs = [int(r) for r in ISSUE_REF_RE.findall(text)]
                    current_phase["issue_iids"].update(refs)
                    current_phase["deliverables"].append(
                        {"text": text, "done": done, "issues": refs}
                    )
        if current_phase is not None:
            phases.append(current_phase)

    # Enrich each phase with SP and completion percentage
    enriched: list[dict[str, Any]] = []
    for p in phases:
        deliverables = p["deliverables"]
        total_d = len(deliverables)
        done_d = sum(1 for d in deliverables if d["done"])
        iids = sorted(p["issue_iids"])
        phase_sp_total = 0
        phase_sp_done = 0
        for iid in iids:
            iss = issues_by_iid.get(iid)
            if not iss:
                continue
            sp = extract_story_points(iss.get("labels") or []) or 0
            phase_sp_total += sp
            if iss.get("state") == "closed":
                phase_sp_done += sp

        pct = round((done_d / total_d) * 100.0, 1) if total_d > 0 else 0.0
        status = "Completed" if total_d > 0 and done_d == total_d else ("In Progress" if done_d > 0 else "Planned")
        enriched.append(
            {
                "name": p["name"],
                "source": p["source"],
                "due_date": p["due_date"],
                "total_deliverables": total_d,
                "done_deliverables": done_d,
                "progress_pct": pct,
                "status": status,
                "issue_iids": iids,
                "sp_total": phase_sp_total,
                "sp_done": phase_sp_done,
                "deliverables": deliverables,
            }
        )

    # Append GitLab Milestones if present
    for ms in milestones or []:
        ms_title = ms.get("title") or "Milestone"
        ms_issues = [i for i in issues if (i.get("milestone") or {}).get("id") == ms.get("id")]
        total_i = len(ms_issues)
        done_i = sum(1 for i in ms_issues if i.get("state") == "closed")
        sp_total = sum(extract_story_points(i.get("labels") or []) or 0 for i in ms_issues)
        sp_done = sum(
            (extract_story_points(i.get("labels") or []) or 0)
            for i in ms_issues
            if i.get("state") == "closed"
        )
        pct = round((done_i / total_i) * 100.0, 1) if total_i > 0 else 0.0
        enriched.append(
            {
                "name": f"Milestone: {ms_title}",
                "source": "GitLab Milestone",
                "due_date": ms.get("due_date"),
                "total_deliverables": total_i,
                "done_deliverables": done_i,
                "progress_pct": pct,
                "status": "Completed" if ms.get("state") == "closed" else ("In Progress" if done_i > 0 else "Planned"),
                "issue_iids": [int(i["iid"]) for i in ms_issues],
                "sp_total": sp_total,
                "sp_done": sp_done,
                "deliverables": [
                    {"text": f"#{i['iid']} {i.get('title', '')}", "done": i.get("state") == "closed", "issues": [int(i["iid"])]}
                    for i in ms_issues
                ],
            }
        )

    return enriched


def compute_v2_analytics(
    issues: list[dict[str, Any]],
    kpis: dict[str, Any],
    now: datetime,
    worklog_path: Path | None = None,
    plan_path: Path | None = None,
    milestones: list[dict[str, Any]] | None = None,
    worklog_entries_override: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Compute Fibonacci, Active Worklog Effort, Hours/SP, and Planned Roadmap analytics."""
    per_issue = kpis.get("per_issue_metrics") or []
    fib = compute_fibonacci_metrics(issues, per_issue, now)

    entries = worklog_entries_override if worklog_entries_override is not None else (load_worklog(worklog_path) if worklog_path else [])
    wl = summarize_worklog(entries)

    # Compute Hours per Story Point for issues that have both worklog hours and SP
    sp_by_iid = fib["sp_by_iid"]
    tracked_hours_with_sp = 0.0
    tracked_sp_with_hours = 0
    for iid_str, hrs in wl["by_issue_hours"].items():
        iid = int(iid_str)
        if iid in sp_by_iid and hrs > 0:
            tracked_hours_with_sp += hrs
            tracked_sp_with_hours += sp_by_iid[iid]

    hours_per_sp = (
        round(tracked_hours_with_sp / tracked_sp_with_hours, 2)
        if tracked_sp_with_hours > 0
        else None
    )

    # Active Flow Efficiency = Active Effort Hours / Elapsed Lead Time Hours (for tracked issues)
    roadmap = parse_plan_roadmap(plan_path, issues, milestones)
    total_deliv = sum(p["total_deliverables"] for p in roadmap)
    done_deliv = sum(p["done_deliverables"] for p in roadmap)
    roadmap_pct = round((done_deliv / total_deliv) * 100.0, 1) if total_deliv > 0 else 0.0

    # Live WIP count per Kanban stage (including Open and Closed)
    stage_counts: dict[str, int] = defaultdict(int)
    for iss in issues:
        if iss.get("state") == "closed":
            stage_counts["Closed"] += 1
        else:
            matched = False
            for lbl in iss.get("labels") or []:
                if lbl in {
                    "RefinBacklog", "Refin", "ProtBacklog", "Prototype",
                    "DevBacklog", "Development", "QABacklog", "QA", "Done",
                    "StagingBacklog", "StagingValidation", "StagingValidated",
                    "PreProdBacklog", "PreProdValidation", "PreProdValidated",
                }:
                    stage_counts[lbl] += 1
                    matched = True
                    break
            if not matched:
                stage_counts["Open"] += 1

    return {
        "fibonacci": fib,
        "worklog": wl,
        "worklog_entries": entries,
        "hours_per_sp": hours_per_sp,
        "roadmap": roadmap,
        "roadmap_progress_pct": roadmap_pct,
        "roadmap_done": done_deliv,
        "roadmap_total": total_deliv,
        "stage_counts": dict(stage_counts),
    }


def _render_role_bars(by_role_hours: dict[str, float]) -> str:
    max_h = max(by_role_hours.values(), default=0.0) or 1.0
    colors = {
        "PO/Refin": "#0EA5E9",
        "UX/Proto": "#14B8A6",
        "Dev": "#2563EB",
        "QA": "#D97706",
        "Release/DevOps": "#10B981",
    }
    rows: list[str] = []
    for role in CANONICAL_ROLES:
        hrs = by_role_hours.get(role, 0.0)
        pct = min(100.0, (hrs / max_h) * 100.0) if hrs > 0 else 0.0
        color = colors.get(role, "#38BDF8")
        rows.append(
            f"<tr>"
            f"<td><strong>{html.escape(role)}</strong></td>"
            f"<td><div class='bar-track'><div class='bar-fill' style='width:{pct:.1f}%;background:{color};'></div></div></td>"
            f"<td class='num'>{hrs:.2f}h</td>"
            f"<td class='num'>{hrs * 60:.0f}m</td>"
            f"</tr>"
        )
    return "\n".join(rows)


def _render_velocity_svg(weekly_velocity: list[dict[str, Any]]) -> str:
    width, height = 560, 220
    pad_l, pad_r, pad_t, pad_b = 42, 16, 20, 34
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b
    max_sp = max((w["sp"] for w in weekly_velocity), default=0)
    max_sp = max(max_sp, 5)
    bar_slot = plot_w / max(len(weekly_velocity), 1)
    bar_w = max(14.0, bar_slot * 0.56)

    parts = [f'<svg viewBox="0 0 {width} {height}" class="chart-svg" role="img" aria-label="Weekly Fibonacci Velocity">']
    for frac in (0.0, 0.5, 1.0):
        y = pad_t + plot_h * (1 - frac)
        val = int(round(max_sp * frac))
        parts.append(f'<line x1="{pad_l}" y1="{y:.1f}" x2="{width - pad_r}" y2="{y:.1f}" stroke="#1E293B" stroke-width="1"/>')
        parts.append(f'<text x="{pad_l - 8}" y="{y + 4:.1f}" text-anchor="end" fill="#94A3B8" font-size="10">{val}</text>')

    for idx, bucket in enumerate(weekly_velocity):
        sp = bucket["sp"]
        x = pad_l + idx * bar_slot + (bar_slot - bar_w) / 2
        h = (sp / max_sp) * plot_h if max_sp > 0 else 0.0
        y = pad_t + plot_h - h
        parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w:.1f}" height="{h:.1f}" rx="4" fill="#38BDF8"/>')
        if sp > 0:
            parts.append(f'<text x="{x + bar_w / 2:.1f}" y="{y - 5:.1f}" text-anchor="middle" fill="#E2E8F0" font-size="10" font-weight="600">{sp}</text>')
        parts.append(f'<text x="{x + bar_w / 2:.1f}" y="{height - 10}" text-anchor="middle" fill="#94A3B8" font-size="10">{bucket["week"][-3:]}</text>')

    parts.append("</svg>")
    return "\n".join(parts)


def render_v2_tabs_sections(
    v2: dict[str, Any],
    kpis: dict[str, Any],
    issues: list[dict[str, Any]],
) -> dict[str, str]:
    """Render HTML fragments for Tabs 2, 3, 4, and 5."""
    issues_by_iid = {int(i["iid"]): i for i in issues}
    wl = v2["worklog"]
    fib = v2["fibonacci"]
    hours_per_sp = v2["hours_per_sp"]

    # --- TAB 2: Team Effort & Hours ---
    role_rows = _render_role_bars(wl["by_role_hours"])
    member_rows = "\n".join(
        f"<tr><td><strong>{html.escape(m)}</strong></td><td class='num'>{h:.2f}h</td><td class='num'>{h * 60:.0f}m</td></tr>"
        for m, h in wl["by_member_hours"].items()
    ) or "<tr><td colspan='3' style='color:var(--muted);text-align:center;padding:16px;'>No worklog entries recorded yet. Run worklog.py log or import-transcript.</td></tr>"

    issue_effort_rows_list: list[str] = []
    for iid_str, hrs in sorted(wl["by_issue_hours"].items(), key=lambda kv: -kv[1]):
        iid = int(iid_str)
        iss = issues_by_iid.get(iid)
        title = html.escape((iss or {}).get("title") or f"Issue #{iid}")
        sp = fib["sp_by_iid"].get(iid)
        sp_badge = f"<span class='pill pill-type'>sp:{sp}</span>" if sp else "<span class='pill'>—</span>"
        h_per_sp = f"{hrs / sp:.2f}h/SP" if sp else "—"
        issue_effort_rows_list.append(
            f"<tr><td><strong>#{iid}</strong> {title}</td><td>{sp_badge}</td><td class='num'>{hrs:.2f}h</td><td class='num'>{h_per_sp}</td></tr>"
        )
    issue_effort_rows = "\n".join(issue_effort_rows_list) or "<tr><td colspan='4' style='color:var(--muted);text-align:center;padding:16px;'>No issue-level effort logged yet.</td></tr>"

    tab_effort = f"""
    <section class="kpi-grid">
      <div class="card"><div class="kpi-label">Total Active Hours</div><div class="kpi-value accent-sky">{wl["total_hours"]:.2f}h</div><div class="kpi-sub">{wl["entries_count"]} logged sessions (15m idle cutoff)</div></div>
      <div class="card"><div class="kpi-label">Hours per Story Point</div><div class="kpi-value accent-emerald">{f"{hours_per_sp:.2f}h" if hours_per_sp is not None else "—"}</div><div class="kpi-sub">AI-assisted active effort / Fibonacci SP</div></div>
      <div class="card"><div class="kpi-label">PO / Refin + UX / Proto</div><div class="kpi-value">{wl["by_role_hours"].get("PO/Refin", 0.0) + wl["by_role_hours"].get("UX/Proto", 0.0):.2f}h</div><div class="kpi-sub">Upstream discovery &amp; prototyping effort</div></div>
      <div class="card"><div class="kpi-label">Dev + QA + Release</div><div class="kpi-value accent-amber">{wl["by_role_hours"].get("Dev", 0.0) + wl["by_role_hours"].get("QA", 0.0) + wl["by_role_hours"].get("Release/DevOps", 0.0):.2f}h</div><div class="kpi-sub">Downstream delivery &amp; verification effort</div></div>
    </section>
    <section class="charts-grid">
      <div class="card">
        <h2 class="panel-title">Active Hours by Canonical Role</h2>
        <p class="panel-sub">Captured from ShuhariSpec start/finish workflows &amp; Antigravity transcripts (gaps &gt; 15m excluded)</p>
        <table><thead><tr><th>Role</th><th>Distribution</th><th class="num">Hours</th><th class="num">Minutes</th></tr></thead><tbody>{role_rows}</tbody></table>
      </div>
      <div class="card">
        <h2 class="panel-title">Active Hours by Team Member</h2>
        <p class="panel-sub">Total active effort recorded per team member</p>
        <table><thead><tr><th>Member</th><th class="num">Hours</th><th class="num">Minutes</th></tr></thead><tbody>{member_rows}</tbody></table>
      </div>
    </section>
    <section class="stack">
      <div class="card">
        <h2 class="panel-title">Effort Breakdown by Issue (Hours vs. Fibonacci SP)</h2>
        <p class="panel-sub">Direct correlation between estimated complexity (sp:*) and real AI-assisted active hours</p>
        <table><thead><tr><th>Issue</th><th>Estimate</th><th class="num">Active Hours</th><th class="num">Rate (h/SP)</th></tr></thead><tbody>{issue_effort_rows}</tbody></table>
      </div>
    </section>
    """

    # --- TAB 3: Fibonacci & Velocity ---
    vel_svg = _render_velocity_svg(fib["weekly_velocity"])
    dist_rows_list: list[str] = []
    for sp in FIBONACCI_SCALE:
        avg_cyc = fib["avg_cycle_days_by_sp"][sp]
        avg_str = f"{avg_cyc:.2f}d" if avg_cyc is not None else "—"
        dist_rows_list.append(
            f"<tr><td><span class='pill pill-type'>sp:{sp}</span></td>"
            f"<td class='num'>{fib['distribution'][sp]}</td>"
            f"<td class='num'>{fib['distribution'][sp] * sp} SP</td>"
            f"<td class='num'>{avg_str}</td></tr>"
        )
    dist_rows = "\n".join(dist_rows_list)
    tab_fibonacci = f"""
    <section class="kpi-grid">
      <div class="card"><div class="kpi-label">Completed Story Points</div><div class="kpi-value accent-emerald">{fib["completed_sp"]} SP</div><div class="kpi-sub">Out of {fib["total_sp"]} total estimated SP</div></div>
      <div class="card"><div class="kpi-label">Open Backlog SP</div><div class="kpi-value accent-amber">{fib["open_sp"]} SP</div><div class="kpi-sub">Remaining estimated scope</div></div>
      <div class="card"><div class="kpi-label">Weekly Velocity (8w Avg)</div><div class="kpi-value accent-sky">{fib["avg_weekly_velocity_sp"]:.1f} SP</div><div class="kpi-sub">Closed Fibonacci points / week</div></div>
      <div class="card"><div class="kpi-label">Estimation Coverage</div><div class="kpi-value">{fib["estimated_issues"]} / {fib["estimated_issues"] + fib["unestimated_issues"]}</div><div class="kpi-sub">{fib["unestimated_issues"]} issue(s) missing sp:* label</div></div>
    </section>
    <section class="charts-grid">
      <div class="card">
        <h2 class="panel-title">Weekly Fibonacci Velocity (Last 8 Weeks)</h2>
        <p class="panel-sub">Sum of sp:* Story Points closed per ISO week</p>
        {vel_svg}
      </div>
      <div class="card">
        <h2 class="panel-title">Fibonacci Scale Distribution &amp; Avg Cycle Time</h2>
        <p class="panel-sub">Issues grouped by sp:1..sp:13 (stories &gt; 13 must be split in /refin)</p>
        <table><thead><tr><th>Size</th><th class="num">Issues</th><th class="num">Total SP</th><th class="num">Avg Cycle</th></tr></thead><tbody>{dist_rows}</tbody></table>
      </div>
    </section>
    """

    # --- TAB 4: Planned Roadmap ---
    roadmap_cards: list[str] = []
    for phase in v2["roadmap"]:
        badge_cls = "pill-active" if phase["status"] == "Completed" else ("pill-warn" if phase["status"] == "In Progress" else "pill-queue")
        deliv_items = "".join(
            f"<li style='margin:4px 0;color:{'#A7F3D0' if d['done'] else '#CBD5E1'};'>"
            f"{'&#10003;' if d['done'] else '&#9711;'} {html.escape(d['text'])}</li>"
            for d in phase["deliverables"][:10]
        )
        sp_meta = f" &middot; {phase['sp_done']}/{phase['sp_total']} SP" if phase["sp_total"] > 0 else ""
        roadmap_cards.append(
            f"<div class='card' style='margin-bottom:14px;'>"
            f"<div style='display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;'>"
            f"<div><h3 style='margin:0;font-size:15px;'>{html.escape(phase['name'])}</h3>"
            f"<span class='panel-sub'>{html.escape(phase['source'])} &middot; {phase['done_deliverables']}/{phase['total_deliverables']} deliverables{sp_meta}</span></div>"
            f"<span class='pill {badge_cls}'>{phase['status']} ({phase['progress_pct']:.0f}%)</span>"
            f"</div>"
            f"<div class='bar-track' style='margin:10px 0 12px;height:10px;'><div class='bar-fill' style='width:{phase['progress_pct']:.1f}%;background:#10B981;'></div></div>"
            f"<ul style='margin:0;padding-left:18px;font-size:12px;list-style:none;'>{deliv_items}</ul>"
            f"</div>"
        )
    roadmap_html = "\n".join(roadmap_cards) or "<div class='card'><p class='panel-sub'>No PLAN.md phases or GitLab Milestones found. Pass --plan path/to/PLAN.md.</p></div>"

    tab_roadmap = f"""
    <section class="kpi-grid">
      <div class="card"><div class="kpi-label">Overall Roadmap Progress</div><div class="kpi-value accent-emerald">{v2["roadmap_progress_pct"]:.1f}%</div><div class="kpi-sub">{v2["roadmap_done"]} of {v2["roadmap_total"]} deliverables completed</div></div>
      <div class="card"><div class="kpi-label">Planned Phases / Milestones</div><div class="kpi-value">{len(v2["roadmap"])}</div><div class="kpi-sub">Parsed from PLAN.md &amp; GitLab Milestones</div></div>
    </section>
    <section class="stack">{roadmap_html}</section>
    """

    # --- TAB 5: Development Flow (17 Stages) ---
    sc = v2["stage_counts"]
    dwell_by_stage = {b["stage"]: b for b in kpis.get("stage_bottlenecks") or []}
    groups = [
        ("Upstream (Discovery)", "#0EA5E9", ["Open", "RefinBacklog", "Refin", "ProtBacklog", "Prototype"]),
        ("Downstream (Delivery)", "#2563EB", ["DevBacklog", "Development", "QABacklog", "QA", "Done"]),
        ("Release Pipeline (Promotion)", "#10B981", ["StagingBacklog", "StagingValidation", "StagingValidated", "PreProdBacklog", "PreProdValidation", "PreProdValidated", "Closed"]),
    ]
    flow_lanes: list[str] = []
    for g_name, g_color, g_stages in groups:
        nodes = []
        for st in g_stages:
            cnt = sc.get(st, 0)
            avg_h = (dwell_by_stage.get(st) or {}).get("avg_hours")
            avg_str = f"{avg_h:.1f}h avg" if avg_h else "—"
            nodes.append(
                f"<div class='flow-node' style='border-top:3px solid {g_color};'>"
                f"<div class='flow-stage'>{html.escape(st)}</div>"
                f"<div class='flow-count'>{cnt}</div>"
                f"<div class='flow-meta'>{avg_str}</div>"
                f"</div>"
            )
        flow_lanes.append(
            f"<div class='card' style='margin-bottom:14px;'>"
            f"<h3 class='panel-title' style='color:{g_color};'>{html.escape(g_name)}</h3>"
            f"<div class='flow-row'>{''.join(nodes)}</div>"
            f"</div>"
        )

    tab_flow = f"""
    <section class="stack">
      <div class="card">
        <h2 class="panel-title">17-Stage Development Flow &amp; Environment Promotion</h2>
        <p class="panel-sub">Feature-Branch Promotion: Local (Development) &rarr; Dev (QA) &rarr; Staging (main) &rarr; PreProd (vX.Y.Z-rc.N) &rarr; Prod (vX.Y.Z)</p>
      </div>
      {''.join(flow_lanes)}
    </section>
    """

    return {
        "effort": tab_effort,
        "fibonacci": tab_fibonacci,
        "roadmap": tab_roadmap,
        "flow": tab_flow,
    }
