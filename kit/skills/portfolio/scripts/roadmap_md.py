#!/usr/bin/env python3
"""Deterministic Markdown roadmap summary generator for /portfolio roadmap."""

from __future__ import annotations

from typing import Any


def render_roadmap_md(
    cpm_result: dict[str, Any],
    conflicts: list[dict[str, Any]] | None = None,
    prioritization: dict[str, Any] | None = None,
    lang: str = "en",
) -> str:
    """Render deterministic Markdown summary (no wall-clock timestamps; only capturedAt)."""
    hub = str(cpm_result.get("hub") or "portfolio-hub")
    captured_at = str(cpm_result.get("capturedAt") or "")
    cp_days = int(cpm_result.get("criticalPathDurationDays") or 0)
    cp_keys = cpm_result.get("criticalPathKeys") or []
    sched = cpm_result.get("scheduling") or {}
    items = cpm_result.get("items") or []
    warnings = cpm_result.get("warnings") or []
    conflicts = conflicts or []

    title = "Roadmap de Governança de Portfólio" if lang == "pt-BR" else "Portfolio Governance Roadmap"
    lines: list[str] = [
        f"# {title} — `{hub}`",
        "",
        f"- **Snapshot:** `{captured_at}`",
        (
            f"- **Scheduler:** `mode={sched.get('mode', 'serial')}`, "
            f"`workdaysOnly={sched.get('workdaysOnly', True)}`, "
            f"`defaultDays={sched.get('defaultDays', 3)}`, "
            f"`bugSlotDays={sched.get('bugSlotDays', 1)}`"
        ),
        f"- **Critical Path Duration:** `{cp_days}` workdays (`{' -> '.join(cp_keys) if cp_keys else 'none'}`)",
        f"- **Items:** `{len(items)}` total (`{len(warnings)}` unscheduled)",
        f"- **Resource Conflicts:** `{len(conflicts)}`",
        "",
    ]
    obj_summaries = cpm_result.get("objectivesSummary") or []
    if obj_summaries:
        lines.extend(
            [
                "## Executive Summary by Business Objective",
                "",
                "| Objective | Weight | Health | Progress | Remaining SP | Projected End | Milestones |",
                "| :--- | :---: | :--- | :---: | :---: | :---: | :--- |",
            ]
        )
        for o in obj_summaries:
            ms_str = ", ".join(
                f"{m['title']} ({m['targetDate']}: `{m['status']}` {m['varianceDays']:+d}d)"
                for m in (o.get("milestones") or [])
            ) or "—"
            lines.append(
                f"| `{o['id']}` {o['title']} | {int(o['weight'])} | `{o['health']}` | {o['doneItems']}/{o['totalItems']} | {o['remainingSp']} | {o.get('projectedEndDate') or '—'} | {ms_str} |"
            )
        lines.append("")

    lines.extend(
        [
            "## Items & Queue Schedule",
            "",
            "| Queue | Key | Objective | Stage | Effort | Window | Guardrail | CP | Drift |",
            "| :---: | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
        ]
    )

    ranked_map = {r["key"]: r["rankScore"] for r in (prioritization or {}).get("ranked", [])}
    ordered_items = sorted(
        items,
        key=lambda x: (
            int(x.get("queueOrder") or 99999),
            -ranked_map.get(x["key"], 0.0),
            x["key"],
        ),
    )
    for it in ordered_items:
        q_ord = str(it.get("queueOrder") or "—")
        win = f"{it['startDate']} -> {it['endDate']} ({it['durationDays']}d)" if it.get("startDate") else "—"
        cp = "YES" if it.get("isCriticalPath") else "no"
        eff_src = it.get("effortSource") or "none"
        eff_sp = it.get("spEffective")
        if eff_src == "bug":
            effort = "0 SP (`bug`)"
        elif eff_src == "default_est":
            effort = f"`~est` ({it.get('durationDays', 3)}d)"
        elif eff_src == "post_dev":
            effort = f"`0d` ({it.get('stage') or 'post-Dev'})"
        elif eff_src == "paused":
            effort = "`paused`"
        elif eff_sp is not None:
            effort = f"{eff_sp} SP (`{eff_src}`)"
        else:
            effort = "—"

        tight = it.get("tightestGuardrail")
        if isinstance(tight, dict):
            vd = int(tight.get("varianceDays") or 0)
            guardrail = f"{tight['label']} ({tight['targetDate']}: `{vd:+d}d`)"
        else:
            guardrail = "—"

        drift = f"{it['driftDays']:+d}d" if it.get("driftDays") else "0d"
        lines.append(
            f"| {q_ord} | `{it['key']}` | {it.get('objectiveId') or '—'} | {it.get('stage') or '—'} | {effort} | {win} | {guardrail} | {cp} | {drift} |"
        )

    if conflicts:
        lines.extend(["", "## Shared-Resource Conflicts", ""])
        for c in conflicts:
            refs = ", ".join(f"`{x['key']}`" for x in c["items"])
            lines.append(
                f"- **{c['severity']}** `{c['userId']}` ({c['overlapStart']} -> {c['overlapEnd']}, active {c['activeCount']}/{c['wipLimit']} WIP): {refs}"
            )

    if warnings:
        lines.extend(["", "## Unscheduled Warnings", ""])
        for w in warnings:
            lines.append(f"- `{w['key']}`: {w['message']}")

    return "\n".join(lines) + "\n"
