#!/usr/bin/env python3
"""Deterministic static vector SVG roadmap generator for /portfolio roadmap."""

from __future__ import annotations

from datetime import date
from typing import Any
from xml.sax.saxutils import escape

I18N_SVG: dict[str, dict[str, str]] = {
    "en": {
        "title": "Portfolio Governance Roadmap",
        "snapshot": "Snapshot",
        "cp": "Critical Path",
        "days": "days",
        "unscheduled": "Unscheduled",
        "dated": "Official Date",
        "projected": "Projected (dashed)",
        "cp_legend": "Critical Path",
    },
    "pt-BR": {
        "title": "Roadmap de Governanca de Portfolio",
        "snapshot": "Snapshot",
        "cp": "Caminho Critico",
        "days": "dias",
        "unscheduled": "Sem Prazo",
        "dated": "Data Oficial",
        "projected": "Projetado (tracejado)",
        "cp_legend": "Caminho Critico",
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
    items = cpm_result.get("items", [])

    scheduled = [i for i in items if i.get("dateSource") != "unscheduled" and i.get("startDate") and i.get("endDate")]
    unscheduled = [i for i in items if i.get("dateSource") == "unscheduled"]

    if scheduled:
        min_d = min(date.fromisoformat(i["startDate"][:10]) for i in scheduled)
        max_d = max(date.fromisoformat(i["endDate"][:10]) for i in scheduled)
        span_days = max(1, (max_d - min_d).days + 1)
    else:
        min_d = date(2026, 1, 1)
        span_days = 1

    chart_x = 240
    chart_w = 700
    row_h = 36
    top_y = 84
    height = max(180, top_y + len(scheduled) * row_h + 44)

    lines: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 980 {height}" width="980" height="{height}">',
        '  <rect width="980" height="100%" fill="#0B1120" rx="10" />',
        f'  <text x="20" y="32" fill="#F8FAFC" font-size="16" font-weight="700" font-family="sans-serif">{escape(t["title"])} — {escape(hub)}</text>',
        f'  <text x="20" y="52" fill="#94A3B8" font-size="11" font-family="sans-serif">{escape(t["snapshot"])}: {escape(captured_at)} | {escape(t["cp"])}: {cp_days} {escape(t["days"])} | {escape(t["unscheduled"])}: {len(unscheduled)} | Conflicts: {len(conflicts or [])}</text>',
        '  <line x1="20" y1="66" x2="960" y2="66" stroke="#1E293B" stroke-width="1" />',
    ]

    for idx, item in enumerate(scheduled):
        y = top_y + idx * row_h
        s_d = date.fromisoformat(item["startDate"][:10])
        e_d = date.fromisoformat(item["endDate"][:10])
        x = chart_x + ((s_d - min_d).days / span_days) * chart_w
        w = max(44.0, (((e_d - s_d).days + 1) / span_days) * chart_w)
        is_cp = bool(item.get("isCriticalPath"))
        is_proj = item.get("dateSource") == "projected"
        stroke = "#F43F5E" if is_cp else "#38BDF8"
        fill = "rgba(244,63,94,0.16)" if is_cp else "rgba(56,189,248,0.16)"
        dash = ' stroke-dasharray="6,4"' if is_proj else ""
        label = escape(str(item.get("title", ""))[:30])

        lines.append(
            f'  <text x="20" y="{y + 18}" fill="#94A3B8" font-size="11" font-family="monospace">{escape(str(item["key"]))}</text>'
        )
        lines.append(
            f'  <rect x="{x:.1f}" y="{y}" width="{w:.1f}" height="26" rx="6" fill="{fill}" stroke="{stroke}" stroke-width="{2 if is_cp else 1.5}"{dash} />'
        )
        lines.append(
            f'  <text x="{x + 8:.1f}" y="{y + 17}" fill="#F8FAFC" font-size="11" font-family="sans-serif">{label}</text>'
        )

    ly = height - 22
    lines.append(
        f'  <text x="20" y="{ly}" fill="#94A3B8" font-size="10.5" font-family="sans-serif">Legend: [Solid] {escape(t["dated"])} | [Dashed] {escape(t["projected"])} | [Red] {escape(t["cp_legend"])}</text>'
    )
    lines.append("</svg>")
    return "\n".join(lines) + "\n"
