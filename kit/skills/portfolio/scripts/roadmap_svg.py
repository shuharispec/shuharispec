#!/usr/bin/env python3
"""Deterministic static vector SVG roadmap generator for /portfolio roadmap."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any
from xml.sax.saxutils import escape

I18N_SVG: dict[str, dict[str, str]] = {
    "en": {
        "title": "Portfolio Governance Roadmap",
        "snapshot": "Snapshot",
        "cp": "Critical Path",
        "days": "workdays",
        "unscheduled": "Unscheduled",
        "solid": "Committed SP",
        "dashed": "Draft / ~est",
        "guardrail": "Guardrail",
    },
    "pt-BR": {
        "title": "Roadmap de Governanca de Portfolio",
        "snapshot": "Snapshot",
        "cp": "Caminho Critico",
        "days": "dias uteis",
        "unscheduled": "Sem Prazo",
        "solid": "SP Comprometido",
        "dashed": "Rascunho / ~est",
        "guardrail": "Guardrail",
    },
}


def render_roadmap_svg(
    cpm_result: dict[str, Any],
    conflicts: list[dict[str, Any]] | None = None,
    lang: str = "en",
) -> str:
    """Render a deterministic SVG (no wall-clock timestamps; only snapshot capturedAt)."""
    t = I18N_SVG.get(lang, I18N_SVG["en"])
    hub = str(cpm_result.get("hub") or "portfolio-hub")
    captured_at = str(cpm_result.get("capturedAt") or "")
    cp_days = int(cpm_result.get("criticalPathDurationDays") or 0)
    sched_mode = str((cpm_result.get("scheduling") or {}).get("mode") or "serial")
    items = cpm_result.get("items", [])
    guardrails = cpm_result.get("guardrails") or []
    sat_order = cpm_result.get("satelliteOrder") or []
    sat_rank = {sid: idx for idx, sid in enumerate(sat_order)}

    done_release_stages = {
        "Done", "StagingBacklog", "StagingValidation", "StagingValidated",
        "PreProdBacklog", "PreProdValidation", "PreProdValidated", "Closed",
    }
    scheduled = [
        i for i in items
        if i.get("dateSource") != "unscheduled"
        and i.get("startDate")
        and i.get("endDate")
        and str(i.get("stage") or "") not in done_release_stages
    ]
    scheduled.sort(
        key=lambda i: (
            sat_rank.get(str(i.get("satellite")), 999),
            int(i.get("queueOrder") or 9999),
            str(i.get("key")),
        )
    )
    unscheduled = [i for i in items if i.get("dateSource") == "unscheduled"]

    if scheduled:
        min_d = min(date.fromisoformat(i["startDate"][:10]) for i in scheduled)
        max_bar_d = max(date.fromisoformat(i["endDate"][:10]) for i in scheduled) + timedelta(days=1)
        g_dates = [date.fromisoformat(g["targetDate"][:10]) for g in guardrails if g.get("targetDate")]
        max_d = max([max_bar_d, *g_dates])
        span_days = max(1, (max_d - min_d).days)
    else:
        min_d = date(2026, 1, 1)
        span_days = 1

    chart_x = 240
    chart_w = 700
    row_h = 36
    top_y = 92
    height = max(190, top_y + len(scheduled) * row_h + 44)

    lines: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 980 {height}" width="980" height="{height}">',
        '  <rect width="980" height="100%" fill="#0B1120" rx="10" />',
        f'  <text x="20" y="32" fill="#F8FAFC" font-size="16" font-weight="700" font-family="sans-serif">{escape(t["title"])} — {escape(hub)}</text>',
        f'  <text x="20" y="52" fill="#94A3B8" font-size="11" font-family="sans-serif">{escape(t["snapshot"])}: {escape(captured_at)} | Mode: {escape(sched_mode)} | {escape(t["cp"])}: {cp_days} {escape(t["days"])} | {escape(t["unscheduled"])}: {len(unscheduled)} | Conflicts: {len(conflicts or [])}</text>',
        '  <line x1="20" y1="66" x2="960" y2="66" stroke="#1E293B" stroke-width="1" />',
    ]

    # Vertical Milestone / Objective / Due Guardrail markers
    for g in guardrails:
        gd = date.fromisoformat(g["targetDate"][:10])
        gx = chart_x + max(0.0, min(1.0, (gd - min_d).days / span_days)) * chart_w
        g_color = "#EF4444" if g.get("isOverrun") else "#F59E0B"
        g_label = escape(f"{g['label']} ({g['targetDate'][5:]})")
        lines.append(
            f'  <line x1="{gx:.1f}" y1="74" x2="{gx:.1f}" y2="{height - 34}" stroke="{g_color}" stroke-width="1.5" stroke-dasharray="4,3" />'
        )
        lines.append(
            f'  <text x="{gx:.1f}" y="82" text-anchor="middle" fill="{g_color}" font-size="9.5" font-weight="700" font-family="sans-serif">{g_label}</text>'
        )

    for idx, item in enumerate(scheduled):
        y = top_y + idx * row_h
        s_d = date.fromisoformat(item["startDate"][:10])
        is_post_dev = item.get("dateSource") == "post_dev" or int(item.get("durationDays") or 0) == 0
        e_d = s_d if is_post_dev else date.fromisoformat(item["endDate"][:10]) + timedelta(days=1)
        x = chart_x + ((s_d - min_d).days / span_days) * chart_w
        w = 8.0 if is_post_dev else max(6.0, ((e_d - s_d).days / span_days) * chart_w)
        is_cp = bool(item.get("isCriticalPath"))
        is_dashed = item.get("barStyle") == "dashed" or item.get("dateSource") in ("draft", "estimated", "projected")
        if item.get("dateSource") == "projected" and item.get("effortSource") != "draft":
            is_dashed = item.get("barStyle") == "dashed"
        is_bug = item.get("effortSource") == "bug"
        stroke = "#F43F5E" if is_cp else ("#EF4444" if is_bug else ("#F59E0B" if is_dashed else "#38BDF8"))
        fill = "rgba(244,63,94,0.16)" if is_cp else ("rgba(239,68,68,0.14)" if is_bug else ("rgba(245,158,11,0.12)" if is_dashed else "rgba(56,189,248,0.16)"))
        dash = ' stroke-dasharray="6,4"' if is_dashed else ""
        tight = item.get("tightestGuardrail")
        var_suffix = ""
        if isinstance(tight, dict) and tight.get("varianceDays") is not None:
            vd = int(tight["varianceDays"])
            var_suffix = f" ({vd:+d}d)"
        elif item.get("isEstimatedFallback"):
            var_suffix = " (~est)"
        label = escape(f"#{item['id']} {str(item.get('title', ''))[:24]}{var_suffix}")

        lines.append(
            f'  <text x="20" y="{y + 18}" fill="#94A3B8" font-size="11" font-family="monospace">{escape(str(item["key"]))}</text>'
        )
        lines.append(
            f'  <rect x="{x:.1f}" y="{y}" width="{w:.1f}" height="26" rx="6" fill="{fill}" stroke="{stroke}" stroke-width="{2 if is_cp else 1.5}"{dash} />'
        )
        lines.append(
            f'  <text x="{x + 8:.1f}" y="{y + 17}" fill="#F8FAFC" font-size="11" font-family="sans-serif">{label}</text>'
        )

    ly = height - 18
    lines.append(
        f'  <text x="20" y="{ly}" fill="#94A3B8" font-size="10.5" font-family="sans-serif">Legend: [Solid] {escape(t["solid"])} | [Dashed] {escape(t["dashed"])} | [Vertical] {escape(t["guardrail"])}</text>'
    )
    lines.append("</svg>")
    return "\n".join(lines) + "\n"
