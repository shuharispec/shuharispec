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
    items = cpm_result.get("items") or []
    warnings = cpm_result.get("warnings") or []
    conflicts = conflicts or []

    title = "Roadmap de Governança de Portfólio" if lang == "pt-BR" else "Portfolio Governance Roadmap"
    lines: list[str] = [
        f"# {title} — `{hub}`",
        "",
        f"- **Snapshot:** `{captured_at}`",
        f"- **Critical Path Duration:** `{cp_days}` days (`{' -> '.join(cp_keys) if cp_keys else 'none'}`)",
        f"- **Items:** `{len(items)}` total (`{len(warnings)}` unscheduled)",
        f"- **Resource Conflicts:** `{len(conflicts)}`",
        "",
        "## Items & Schedule",
        "",
        "| Key | Objective | Stage | Date Source | Window | Slack | CP | SP | Drift |",
        "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
    ]

    ranked_map = {r["key"]: r["rankScore"] for r in (prioritization or {}).get("ranked", [])}
    for it in sorted(items, key=lambda x: (-ranked_map.get(x["key"], 0.0), x["key"])):
        win = f"{it['startDate']} -> {it['endDate']}" if it.get("startDate") else "—"
        slack = f"{it['slack']}d" if it.get("slack") is not None else "—"
        cp = "YES" if it.get("isCriticalPath") else "no"
        sp = f"{it['spBaseline']}->{it['spRevised']}" if it.get("spRevised") is not None else str(it.get("spBaseline") or "—")
        drift = f"{it['driftDays']:+d}d" if it.get("driftDays") else "0d"
        lines.append(
            f"| `{it['key']}` | {it.get('objectiveId') or '—'} | {it.get('stage') or '—'} | {it['dateSource']} | {win} | {slack} | {cp} | {sp} | {drift} |"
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
