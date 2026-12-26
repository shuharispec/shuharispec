#!/usr/bin/env python3
"""Deterministic schedule simulator & executive vector SVG Gantt generator for /estimates."""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

I18N: dict[str, dict[str, str]] = {
    "en": {
        "title_prefix": "Executive Timeline",
        "business_days": "business days",
        "bd_short": "b.d.",
        "week_prefix": "W",
        "wave_col": "WAVE / SCOPE",
        "refin": "Refinement",
        "build": "Construction",
        "uat": "UAT / Sign-off",
        "milestone": "Approved Milestone",
        "milestone_hint": "(End of UAT window)",
        "uat_free": "free",
        "per_day": "h/day",
        "refin_short": "Refin",
        "us_label": "USs",
        "default_cadence": "Alternating Cadence: Mon/Wed/Fri 2h Refin + 2h Build | Tue/Thu 4h Deep Work",
        "pipeline_prefix": "Continuous Pipeline",
        "deep_work": "Deep Work",
        "full_uat": "Full UAT",
        "refin_days_label": "Mon/Wed/Fri",
        "deep_days_label": "Tue/Thu",
    },
    "pt-BR": {
        "title_prefix": "Cronograma Executivo",
        "business_days": "dias úteis",
        "bd_short": "d.u.",
        "week_prefix": "S",
        "wave_col": "WAVE / ESCOPO",
        "refin": "Refinamento",
        "build": "Construção",
        "uat": "Homologação (UAT)",
        "milestone": "Marco Homologado",
        "milestone_hint": "(Fim da janela UAT)",
        "uat_free": "livres",
        "per_day": "h/dia",
        "refin_short": "Refin",
        "us_label": "USs",
        "default_cadence": "Cadência Alternada: Seg/Qua/Sex 2h Refin + 2h Dev | Ter/Qui 4h Deep Work",
        "pipeline_prefix": "Fluxo Contínuo em Esteira",
        "deep_work": "Deep Work",
        "full_uat": "UAT Pleno",
        "refin_days_label": "Seg/Qua/Sex",
        "deep_days_label": "Ter/Qui",
    },
}


def fmt_num(value: float, lang: str, decimals: int = 1) -> str:
    text = f"{value:.{decimals}f}"
    return text.replace(".", ",") if lang == "pt-BR" else text


def simulate_schedule(plan: dict[str, Any]) -> dict[str, Any]:
    """Run a discrete business-day pipeline simulation across all waves."""
    waves_in = plan.get("waves", [])
    if not waves_in:
        raise ValueError("Plan must contain at least one wave in 'waves'.")

    dev_cap = float(plan.get("dev_capacity_hours", 4.0))
    dev_min_per_sp = float(plan.get("dev_minutes_per_sp", 10.0))
    cadence = plan.get("cadence", {})
    refin_days = set(cadence.get("refin_days", [0, 2, 4]))
    refin_session_h = float(cadence.get("refin_hours_per_session", 2.0))

    if dev_cap <= 0:
        raise ValueError("dev_capacity_hours must be > 0.")
    if refin_session_h < 0 or refin_session_h > dev_cap:
        raise ValueError("refin_hours_per_session must be between 0 and dev_capacity_hours.")

    n = len(waves_in)
    tot_ref = [float(w["refin_hours"]) for w in waves_in]
    rem_ref = list(tot_ref)
    tot_dev = [float(w["sp"]) * dev_min_per_sp / 60.0 for w in waves_in]
    rem_dev = list(tot_dev)

    ref_start: list[int | None] = [None] * n
    ref_end: list[int | None] = [None] * n
    dev_start: list[int | None] = [None] * n
    dev_end: list[int | None] = [None] * n

    day = 0
    max_days = 1000
    while (sum(rem_ref) > 1e-6 or sum(rem_dev) > 1e-6) and day < max_days:
        day += 1
        dow = (day - 1) % 5
        avail_ref = refin_session_h if dow in refin_days else 0.0
        avail_dev = (dev_cap - avail_ref) if dow in refin_days else dev_cap

        r_left = avail_ref
        for i in range(n):
            if r_left <= 1e-6:
                break
            if rem_ref[i] > 1e-6:
                if ref_start[i] is None:
                    ref_start[i] = day
                used = min(r_left, rem_ref[i])
                rem_ref[i] -= used
                r_left -= used
                if rem_ref[i] <= 1e-6:
                    rem_ref[i] = 0.0
                    ref_end[i] = day

        # Reallocate leftover refinement slot once all waves are refined
        if sum(rem_ref) <= 1e-6 and r_left > 1e-6:
            avail_dev += r_left

        d_left = avail_dev
        for i in range(n):
            if d_left <= 1e-6:
                break
            if rem_dev[i] > 1e-6:
                ref_frac = 1.0 if tot_ref[i] <= 1e-6 else (tot_ref[i] - rem_ref[i]) / tot_ref[i]
                max_allowed = ref_frac * tot_dev[i]
                built_so_far = tot_dev[i] - rem_dev[i]
                buildable = max(0.0, max_allowed - built_so_far)
                if buildable > 1e-6:
                    if dev_start[i] is None:
                        dev_start[i] = day
                    used = min(d_left, buildable, rem_dev[i])
                    rem_dev[i] -= used
                    d_left -= used
                    if rem_dev[i] <= 1e-6:
                        rem_dev[i] = 0.0
                        dev_end[i] = day

    sim_waves: list[dict[str, Any]] = []
    max_uat_end = 0
    for i, w in enumerate(waves_in):
        rs = ref_start[i] or 1
        re = ref_end[i] or rs
        ds = dev_start[i] or rs
        de = dev_end[i] or ds
        uat_start_lag = int(w.get("uat_start_lag", 2))
        uat_close_lag = int(w.get("uat_close_lag", 3 if w.get("highlight") else 2))
        us_day = ds + uat_start_lag
        ue_day = de + uat_close_lag
        max_uat_end = max(max_uat_end, ue_day)
        sim_waves.append(
            {
                "id": str(w["id"]),
                "title": str(w["title"]),
                "us_count": int(w["us_count"]),
                "sp": int(w["sp"]),
                "refin_hours": round(tot_ref[i], 2),
                "dev_hours": round(tot_dev[i], 2),
                "ref_start": rs,
                "ref_end": re,
                "dev_start": ds,
                "dev_end": de,
                "uat_start": us_day,
                "uat_end": ue_day,
                "milestone_tag": str(w.get("milestone_tag", "")),
                "highlight": bool(w.get("highlight", False)),
                "milestone_color": str(w.get("milestone_color", "#047857" if w.get("highlight") else "#0F172A")),
            }
        )

    total_refin = round(sum(tot_ref), 2)
    total_dev = round(sum(tot_dev), 2)
    total_sp = sum(w["sp"] for w in sim_waves)
    total_us = sum(w["us_count"] for w in sim_waves)

    participants_sim: list[dict[str, Any]] = []
    total_uat_free = 0.0
    for p in plan.get("participants", []):
        daily = float(p["daily_hours"])
        is_dev = bool(p.get("is_dev", False))
        cycle_total = round(daily * max_uat_end, 1)
        uat_free = 0.0 if is_dev else round(max(0.0, cycle_total - total_refin), 1)
        if not is_dev:
            total_uat_free += uat_free
        participants_sim.append(
            {
                "name": str(p["name"]),
                "role": str(p.get("role", "")),
                "daily_hours": daily,
                "is_dev": is_dev,
                "cycle_total_hours": cycle_total,
                "uat_free_hours": uat_free,
                "color": str(p.get("color", "#059669" if is_dev else "#D97706")),
            }
        )

    return {
        "project": str(plan.get("project", "project")),
        "total_days": max_uat_end,
        "production_end": max(w["dev_end"] for w in sim_waves),
        "total_us": total_us,
        "total_sp": total_sp,
        "total_refin_hours": total_refin,
        "total_dev_hours": total_dev,
        "total_uat_free_hours": round(total_uat_free, 1),
        "dev_capacity_hours": dev_cap,
        "refin_hours_per_session": refin_session_h,
        "waves": sim_waves,
        "participants": participants_sim,
    }


def build_svg(plan: dict[str, Any], sim: dict[str, Any], lang: str = "en") -> str:
    """Render an executive vector Gantt SVG from simulated schedule data."""
    t = I18N.get(lang, I18N["en"])
    waves = sim["waves"]
    total_days = max(sim["total_days"], 5)

    w_svg = 1160
    row_h = 68
    top_grid = 152
    bot_grid = top_grid + len(waves) * row_h
    footer_h = 74 if sim["participants"] else 20
    h_svg = bot_grid + footer_h

    x0 = 252
    x1 = 1042  # 118px right margin for milestone pills
    day_w = (x1 - x0) / total_days

    def dx(day_start: int) -> float:
        return x0 + (day_start - 1) * day_w

    def dw(day_start: int, day_end: int) -> float:
        return (day_end - day_start + 1) * day_w

    # Build week columns (5 business days each)
    weeks: list[tuple[str, int, int]] = []
    wk_idx = 1
    d_cur = 1
    while d_cur <= total_days:
        d_end = min(d_cur + 4, total_days)
        weeks.append((f"{t['week_prefix']}{wk_idx}", d_cur, d_end))
        wk_idx += 1
        d_cur = d_end + 1

    # Header KPI pills (up to 3)
    kpis_in = plan.get("kpis")
    if not kpis_in:
        highlighted = [w for w in waves if w["highlight"]]
        if not highlighted:
            highlighted = [waves[-1]]
        kpis_in = []
        cum_sp = 0
        pill_colors = ["#34D399", "#38BDF8", "#FBBF24"]
        for w in waves:
            cum_sp += w["sp"]
            if w in highlighted:
                tag = w["milestone_tag"] or w["id"]
                kpis_in.append(
                    {
                        "value": f"{w['uat_end']} {t['business_days']}",
                        "label": f"{tag} ({cum_sp} SP)",
                        "color": pill_colors[len(kpis_in) % len(pill_colors)],
                    }
                )
        kpis_in = kpis_in[:3]

    cadence_label = str(plan.get("cadence", {}).get("label") or t["default_cadence"])
    subtitle = (
        f"{t['pipeline_prefix']} · {cadence_label} · "
        f"{sim['total_us']} {t['us_label']} · {sim['total_sp']} SP"
    )
    title = f"{t['title_prefix']} — {sim['project']} (D+1 – D+{total_days})"

    out: list[str] = []
    out.append(
        f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w_svg} {h_svg}" width="{w_svg}" height="{h_svg}" role="img" aria-label="{escape(title)}">
  <defs>
    <style>
      text {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Inter, Helvetica, Arial, sans-serif; }}
    </style>
    <clipPath id="card-clip">
      <rect x="1" y="1" width="{w_svg-2}" height="{h_svg-2}" rx="12" ry="12"/>
    </clipPath>
  </defs>

  <rect x="1" y="1" width="{w_svg-2}" height="{h_svg-2}" rx="12" ry="12" fill="#FFFFFF" stroke="#CBD5E1" stroke-width="1.5"/>

  <g clip-path="url(#card-clip)">
    <rect x="0" y="0" width="{w_svg}" height="78" fill="#0F172A"/>
    <text x="24" y="33" fill="#FFFFFF" font-size="19" font-weight="700" letter-spacing="-0.2">{escape(title)}</text>
    <text x="24" y="56" fill="#94A3B8" font-size="11.5" font-weight="400">{escape(subtitle)}</text>'''
    )

    # Render KPI pills right-aligned in header
    pill_w_hdr = 124
    pill_gap = 10
    start_x_hdr = w_svg - 22 - len(kpis_in) * pill_w_hdr - max(0, len(kpis_in) - 1) * pill_gap
    for idx, kpi in enumerate(kpis_in):
        kx = start_x_hdr + idx * (pill_w_hdr + pill_gap)
        kcol = str(kpi.get("color", "#34D399"))
        out.append(
            f'    <rect x="{kx}" y="20" width="{pill_w_hdr}" height="38" rx="8" fill="#1E293B" stroke="#334155" stroke-width="1"/>'
        )
        out.append(
            f'    <text x="{kx + pill_w_hdr/2:.1f}" y="36" fill="{kcol}" font-size="13" font-weight="700" text-anchor="middle">{escape(str(kpi["value"]))}</text>'
        )
        out.append(
            f'    <text x="{kx + pill_w_hdr/2:.1f}" y="51" fill="#94A3B8" font-size="10" text-anchor="middle">{escape(str(kpi["label"]))}</text>'
        )

    # Legend strip
    ref_tot_str = fmt_num(sim["total_refin_hours"], lang, 1)
    dev_tot_str = fmt_num(sim["total_dev_hours"], lang, 1)
    uat_free_str = fmt_num(sim["total_uat_free_hours"], lang, 0)
    out.append(
        f'''
    <rect x="0" y="78" width="{w_svg}" height="38" fill="#F8FAFC"/>
    <line x1="0" y1="116" x2="{w_svg}" y2="116" stroke="#E2E8F0" stroke-width="1"/>

    <rect x="24" y="91" width="14" height="12" rx="3" fill="#2563EB"/>
    <text x="44" y="101" fill="#1E293B" font-size="11.5" font-weight="600">{escape(t['refin'])}</text>
    <text x="126" y="101" fill="#64748B" font-size="11">({ref_tot_str}h)</text>

    <rect x="220" y="91" width="14" height="12" rx="3" fill="#059669"/>
    <text x="240" y="101" fill="#1E293B" font-size="11.5" font-weight="600">{escape(t['build'])}</text>
    <text x="322" y="101" fill="#64748B" font-size="11">({dev_tot_str}h)</text>

    <rect x="424" y="91" width="14" height="12" rx="3" fill="#D97706"/>
    <text x="444" y="101" fill="#1E293B" font-size="11.5" font-weight="600">{escape(t['uat'])}</text>
    <text x="568" y="101" fill="#64748B" font-size="11">({uat_free_str}h {escape(t['uat_free'])})</text>

    <polygon points="736,91 742,97 736,103 730,97" fill="#0F172A"/>
    <text x="750" y="101" fill="#1E293B" font-size="11.5" font-weight="600">{escape(t['milestone'])}</text>
    <text x="874" y="101" fill="#64748B" font-size="11">{escape(t['milestone_hint'])}</text>'''
    )

    # Week header bar
    out.append(f'    <rect x="0" y="116" width="{w_svg}" height="36" fill="#F1F5F9"/>')
    out.append(f'    <line x1="0" y1="152" x2="{w_svg}" y2="152" stroke="#CBD5E1" stroke-width="1"/>')
    out.append(
        f'    <text x="24" y="139" fill="#475569" font-size="11.5" font-weight="700">{escape(t["wave_col"])}</text>'
    )

    for idx, (wk, ds, de) in enumerate(weeks):
        wx = dx(ds)
        ww = dw(ds, de)
        bg = "#FFFFFF" if idx % 2 == 0 else "#F8FAFC"
        out.append(
            f'    <rect x="{wx:.1f}" y="{top_grid}" width="{ww:.1f}" height="{bot_grid - top_grid}" fill="{bg}"/>'
        )
        out.append(
            f'    <line x1="{wx:.1f}" y1="116" x2="{wx:.1f}" y2="{bot_grid}" stroke="#E2E8F0" stroke-width="1"/>'
        )
        cx = wx + ww / 2
        out.append(
            f'    <text x="{cx:.1f}" y="132" fill="#0F172A" font-size="11.5" font-weight="700" text-anchor="middle">{escape(wk)}</text>'
        )
        out.append(
            f'    <text x="{cx:.1f}" y="146" fill="#64748B" font-size="10" text-anchor="middle">D+{ds}–{de}</text>'
        )

    out.append(f'    <line x1="{x1:.1f}" y1="116" x2="{x1:.1f}" y2="{bot_grid}" stroke="#CBD5E1" stroke-width="1"/>')

    # Vertical dashed milestone lines for highlighted waves
    for w in waves:
        if w["highlight"]:
            mx = dx(w["uat_end"]) + day_w
            out.append(
                f'    <line x1="{mx:.1f}" y1="{top_grid}" x2="{mx:.1f}" y2="{bot_grid}" stroke="{w["milestone_color"]}" stroke-width="1.2" stroke-dasharray="4,4" opacity="0.45"/>'
            )

    # Wave rows
    for i, w in enumerate(waves):
        ry = top_grid + i * row_h
        if i > 0:
            out.append(f'    <line x1="0" y1="{ry}" x2="{w_svg}" y2="{ry}" stroke="#E2E8F0" stroke-width="1"/>')

        badge_col = "#0F172A" if i < len(waves) - 1 or len(waves) <= 2 else "#475569"
        meta = f"{w['us_count']} {t['us_label']} · {w['sp']} SP · {fmt_num(w['refin_hours'], lang, 1)}h {t['refin_short']}"
        out.append(f'    <rect x="20" y="{ry+12}" width="54" height="20" rx="5" fill="{badge_col}"/>')
        out.append(
            f'    <text x="47" y="{ry+26}" fill="#FFFFFF" font-size="11" font-weight="700" text-anchor="middle">{escape(w["id"])}</text>'
        )
        out.append(
            f'    <text x="82" y="{ry+26}" fill="#0F172A" font-size="12" font-weight="700">{escape(w["title"])}</text>'
        )
        out.append(
            f'    <text x="22" y="{ry+48}" fill="#64748B" font-size="10.5">{escape(meta)}</text>'
        )

        bars = [
            ((w["ref_start"], w["ref_end"]), ry + 11, "#2563EB"),
            ((w["dev_start"], w["dev_end"]), ry + 28, "#059669"),
            ((w["uat_start"], w["uat_end"]), ry + 45, "#D97706"),
        ]
        for (bs, be), by, fill in bars:
            bx = dx(bs) + 1.5
            bw = max(dw(bs, be) - 3.0, 10.0)
            blabel = f"D+{bs}–{be}" if bs != be else f"D+{bs}"
            out.append(f'    <rect x="{bx:.1f}" y="{by}" width="{bw:.1f}" height="13" rx="3.5" fill="{fill}"/>')
            if bw >= 50:
                out.append(
                    f'    <text x="{bx + bw/2:.1f}" y="{by + 10}" fill="#FFFFFF" font-size="9.5" font-weight="600" text-anchor="middle">{blabel}</text>'
                )

        mx = dx(w["uat_end"]) + day_w
        my = ry + 51.5
        mcol = w["milestone_color"]
        out.append(
            f'    <polygon points="{mx:.1f},{my-6.5:.1f} {mx+6.5:.1f},{my:.1f} {mx:.1f},{my+6.5:.1f} {mx-6.5:.1f},{my:.1f}" fill="{mcol}" stroke="#FFFFFF" stroke-width="1.5"/>'
        )

        mlabel = f"D+{w['uat_end']} {w['milestone_tag']} ✓".replace("  ", " ")
        pill_w = len(mlabel) * 6.5 + 16
        px = mx + 10
        py = ry + 41
        pill_bg = mcol if w["highlight"] else "#F1F5F9"
        pill_fg = "#FFFFFF" if w["highlight"] else "#0F172A"
        pill_st = mcol if w["highlight"] else "#CBD5E1"
        out.append(
            f'    <rect x="{px:.1f}" y="{py}" width="{pill_w:.1f}" height="20" rx="5" fill="{pill_bg}" stroke="{pill_st}" stroke-width="1"/>'
        )
        out.append(
            f'    <text x="{px + pill_w/2:.1f}" y="{py + 13.5}" fill="{pill_fg}" font-size="10.5" font-weight="700" text-anchor="middle">{escape(mlabel)}</text>'
        )

    # Footer participant capacity cards
    participants = sim["participants"][:3]
    if participants:
        out.append(f'    <rect x="0" y="{bot_grid}" width="{w_svg}" height="{footer_h}" fill="#F8FAFC"/>')
        out.append(f'    <line x1="0" y1="{bot_grid}" x2="{w_svg}" y2="{bot_grid}" stroke="#CBD5E1" stroke-width="1"/>')
        card_gap = 16
        card_w = (w_svg - 40 - card_gap * (len(participants) - 1)) / len(participants)
        ref_h = sim["refin_hours_per_session"]
        for idx, p in enumerate(participants):
            cx = 20 + idx * (card_w + card_gap)
            cy = bot_grid + 13
            daily = p["daily_hours"]
            rem_on_ref = max(0.0, daily - ref_h)
            if p["is_dev"]:
                title_p = f"{p['name']} · {fmt_num(daily, lang, 0)}{t['per_day']} ({fmt_num(p['cycle_total_hours'], lang, 0)}h)"
                desc_p = (
                    f"{t['refin_days_label']}: {fmt_num(ref_h, lang, 0)}h {t['refin_short']} + "
                    f"{fmt_num(rem_on_ref, lang, 0)}h Dev  |  {t['deep_days_label']}: {fmt_num(daily, lang, 0)}h {t['deep_work']}"
                )
            else:
                title_p = f"{p['name']} · {fmt_num(daily, lang, 0)}{t['per_day']} ({fmt_num(p['uat_free_hours'], lang, 0)}h UAT)"
                desc_p = (
                    f"{t['refin_days_label']}: {fmt_num(ref_h, lang, 0)}h {t['refin_short']} + "
                    f"{fmt_num(rem_on_ref, lang, 0)}h UAT  |  {t['deep_days_label']}: {fmt_num(daily, lang, 0)}h {t['full_uat']}"
                )
            out.append(
                f'    <rect x="{cx:.1f}" y="{cy}" width="{card_w:.1f}" height="48" rx="8" fill="#FFFFFF" stroke="#E2E8F0" stroke-width="1"/>'
            )
            out.append(f'    <rect x="{cx:.1f}" y="{cy}" width="5" height="48" rx="2" fill="{p["color"]}"/>')
            out.append(
                f'    <text x="{cx + 16:.1f}" y="{cy + 19}" fill="#0F172A" font-size="11.5" font-weight="700">{escape(title_p)}</text>'
            )
            out.append(
                f'    <text x="{cx + 16:.1f}" y="{cy + 37}" fill="#475569" font-size="10.5">{escape(desc_p)}</text>'
            )

    out.append("  </g>\n</svg>\n")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Simulate delivery schedule and render vector Gantt SVG.")
    parser.add_argument("--plan", required=True, help="Path to JSON schedule plan.")
    parser.add_argument("--out", required=True, help="Output SVG file path.")
    parser.add_argument("--lang", choices=["en", "pt-BR"], default="en", help="Output language (default: en).")
    parser.add_argument("--print-summary", action="store_true", help="Print simulated schedule JSON to stdout.")
    args = parser.parse_args(argv)

    plan_path = Path(args.plan)
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    sim = simulate_schedule(plan)
    svg = build_svg(plan, sim, lang=args.lang)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(svg, encoding="utf-8")

    if args.print_summary:
        print(json.dumps(sim, indent=2, ensure_ascii=False))
    else:
        print(f"SVG written to {out_path} ({len(svg)} bytes, D+1..D+{sim['total_days']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
