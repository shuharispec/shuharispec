#!/usr/bin/env python3
"""Standalone zero-dependency Dual-View HTML roadmap + What-If simulator for /portfolio roadmap."""

from __future__ import annotations

import json
from datetime import date, timedelta
from typing import Any
from xml.sax.saxutils import escape


def render_roadmap_html(
    cpm_result: dict[str, Any],
    snapshot_data: dict[str, Any],
    objectives_data: dict[str, Any],
    conflicts: list[dict[str, Any]],
    prioritization: dict[str, Any],
    svg_markup: str = "",
    lang: str = "en",
    project_config: dict[str, Any] | None = None,
) -> str:
    """Render standalone interactive Dual-View Portfolio Roadmap HTML with What-If simulator."""
    items = cpm_result.get("items", [])
    scheduled = [i for i in items if i.get("dateSource") != "unscheduled" and i.get("startDate") and i.get("endDate")]
    guardrails = cpm_result.get("guardrails") or []
    if scheduled:
        min_d = min(date.fromisoformat(i["startDate"][:10]) for i in scheduled)
        max_bar = max(date.fromisoformat(i["endDate"][:10]) for i in scheduled) + timedelta(days=1)
        g_dates = [date.fromisoformat(g["targetDate"][:10]) for g in guardrails if g.get("targetDate")]
        max_d = max([max_bar, *g_dates])
        if max_d <= min_d:
            max_d = min_d + timedelta(days=7)
    else:
        min_d = date.fromisoformat(str(cpm_result.get("referenceDate") or "2027-01-01")[:10])
        max_d = min_d + timedelta(days=28)

    rank_map = {r["key"]: r for r in prioritization.get("ranked", [])}
    enriched_items: list[dict[str, Any]] = []
    for it in items:
        rk = rank_map.get(it["key"], {})
        enriched_items.append(
            {
                **it,
                "rankScore": rk.get("rankScore", 0),
                "recommendedPriority": rk.get("recommendedPriority", it.get("priority") or "prio:low"),
            }
        )

    satellites_meta: dict[str, Any] = {}
    sat_repos: dict[str, str] = {}
    for sat_cfg in ((project_config or {}).get("portfolio") or {}).get("satellites", []) or []:
        sid = str(sat_cfg.get("id", ""))
        proj = ((sat_cfg.get("kanban") or {}).get("project")) or ""
        if sid and proj:
            sat_repos[sid] = str(proj)

    for sid, sdata in (snapshot_data.get("satellites") or {}).items():
        satellites_meta[sid] = {
            "name": sdata.get("name") or sid,
            "status": sdata.get("status", "live"),
            "staleWarning": sdata.get("staleWarning"),
            "velocitySpPerWeek": sdata.get("velocitySpPerWeek") or 8,
            "projectSlug": sat_repos.get(sid, f"shuharispec/{sid}"),
        }

    limits = ((project_config or {}).get("portfolio") or {}).get("resourceLimits") or {}
    payload = {
        "capturedAt": cpm_result.get("capturedAt", ""),
        "referenceDate": cpm_result.get("referenceDate", min_d.isoformat()),
        "hub": cpm_result.get("hub", "portfolio-hub"),
        "scheduling": cpm_result.get("scheduling") or {
            "mode": "serial",
            "workdaysOnly": True,
            "defaultDays": 3,
            "bugSlotDays": 1,
        },
        "resourceLimits": {
            "defaultWipLimit": int(limits.get("defaultWipLimit", 1)),
            "perUser": limits.get("perUser") or {},
        },
        "satelliteOrder": cpm_result.get("satelliteOrder") or list(satellites_meta.keys()),
        "timelineStart": min_d.isoformat(),
        "timelineEnd": max_d.isoformat(),
        "criticalPathDurationDays": cpm_result.get("criticalPathDurationDays", 0),
        "objectives": objectives_data.get("objectives", []),
        "schedulingOrder": objectives_data.get("schedulingOrder", []),
        "satellites": satellites_meta,
        "conflicts": conflicts,
        "items": enriched_items,
        "dependencies": cpm_result.get("dependencies", []),
        "mutations": prioritization.get("mutations", []),
        "defaultLang": "pt-BR" if lang == "pt-BR" else "en",
        "svgPreview": svg_markup,
    }

    payload_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    hub_esc = escape(str(payload["hub"]))
    cap_esc = escape(str(payload["capturedAt"]))

    return f"""<!DOCTYPE html>
<html lang="{escape(payload['defaultLang'])}" data-theme="dark">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Portfolio Governance Roadmap — {hub_esc}</title>
  <style>
    :root, [data-theme="dark"] {{
      --bg: #0B1120; --surface: #111827; --surface-2: #162033; --border: #1E293B;
      --border-strong: #334155; --text: #F8FAFC; --muted: #94A3B8;
      --sky: #38BDF8; --teal: #14B8A6; --amber: #F59E0B; --emerald: #10B981;
      --red: #EF4444; --cp: #F43F5E; --cp-bg: rgba(244, 63, 94, 0.16);
      --shadow: 0 10px 26px rgba(2, 6, 23, 0.45);
    }}
    [data-theme="light"] {{
      --bg: #F1F5F9; --surface: #FFFFFF; --surface-2: #F8FAFC; --border: #CBD5E1;
      --border-strong: #94A3B8; --text: #0F172A; --muted: #475569;
      --sky: #0369A1; --teal: #0F766E; --amber: #B45309; --emerald: #047857;
      --red: #B91C1C; --cp: #E11D48; --cp-bg: rgba(225, 29, 72, 0.10);
      --shadow: 0 6px 18px rgba(15, 23, 42, 0.08);
    }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif; background: var(--bg); color: var(--text); line-height: 1.45; padding: 20px 20px 64px; }}
    .wrap {{ max-width: 1640px; margin: 0 auto; }}
    header {{ display: flex; justify-content: space-between; align-items: flex-start; flex-wrap: wrap; gap: 14px; padding-bottom: 16px; border-bottom: 1px solid var(--border); margin-bottom: 16px; }}
    h1 {{ margin: 0; font-size: 22px; font-weight: 750; }}
    .subtitle {{ color: var(--muted); font-size: 13px; margin-top: 4px; }}
    .top-actions {{ display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }}
    .btn, select.ctrl {{ background: var(--surface); color: var(--text); border: 1px solid var(--border-strong); border-radius: 8px; padding: 6px 11px; font-size: 12px; font-weight: 600; cursor: pointer; }}
    .btn:hover, select.ctrl:hover {{ border-color: var(--sky); background: var(--surface-2); }}
    .btn.active {{ background: rgba(56, 189, 248, 0.16); border-color: var(--sky); color: var(--sky); }}
    .btn:disabled {{ opacity: 0.4; cursor: not-allowed; }}
    .tabs {{ display: flex; gap: 6px; flex-wrap: wrap; align-items: center; background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 8px 12px; margin-bottom: 14px; }}
    .tabs-spacer {{ flex: 1; }}
    .kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(175px, 1fr)); gap: 12px; margin-bottom: 14px; }}
    .kpi {{ background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 13px 15px; box-shadow: var(--shadow); }}
    .kpi-val {{ font-size: 22px; font-weight: 750; color: var(--sky); }}
    .kpi-val.cp {{ color: var(--cp); }}
    .kpi-val.warn {{ color: var(--amber); }}
    .kpi-val.err {{ color: var(--red); }}
    .kpi-val.ok {{ color: var(--emerald); }}
    .kpi-lbl {{ font-size: 12px; color: var(--muted); margin-top: 2px; }}
    .banners {{ display: flex; flex-direction: column; gap: 8px; margin-bottom: 14px; }}
    .banner {{ display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; padding: 11px 14px; border-radius: 10px; font-size: 13px; border: 1px solid; }}
    .banner.high {{ background: rgba(239, 68, 68, 0.12); border-color: rgba(239, 68, 68, 0.45); }}
    .banner.medium {{ background: rgba(245, 158, 11, 0.12); border-color: rgba(245, 158, 11, 0.45); }}
    .banner.stale {{ background: rgba(56, 189, 248, 0.10); border-color: rgba(56, 189, 248, 0.35); }}
    .pill {{ display: inline-flex; align-items: center; gap: 4px; font-size: 11px; font-weight: 700; padding: 2px 7px; border-radius: 999px; border: 1px solid; white-space: nowrap; }}
    .pill.cp {{ background: var(--cp-bg); color: var(--cp); border-color: rgba(244, 63, 94, 0.45); }}
    .pill.live {{ background: rgba(16, 185, 129, 0.14); color: var(--emerald); border-color: rgba(16, 185, 129, 0.35); }}
    .pill.cached {{ background: rgba(245, 158, 11, 0.14); color: var(--amber); border-color: rgba(245, 158, 11, 0.4); }}
    .pill.projected {{ background: rgba(56, 189, 248, 0.12); color: var(--sky); border-color: rgba(56, 189, 248, 0.35); }}
    .pill.draft, .pill.estimated {{ background: rgba(245, 158, 11, 0.14); color: var(--amber); border-color: rgba(245, 158, 11, 0.4); }}
    .pill.bug {{ background: rgba(239, 68, 68, 0.14); color: var(--red); border-color: rgba(239, 68, 68, 0.4); }}
    .pill.post_dev {{ background: rgba(20, 184, 166, 0.14); color: var(--teal); border-color: rgba(20, 184, 166, 0.4); }}
    .pill.paused {{ background: rgba(148, 163, 184, 0.14); color: var(--muted); border-color: var(--border-strong); }}
    .pill.slack {{ background: rgba(16, 185, 129, 0.14); color: var(--emerald); border-color: rgba(16, 185, 129, 0.4); }}
    .pill.overrun {{ background: rgba(239, 68, 68, 0.16); color: var(--red); border-color: rgba(239, 68, 68, 0.45); }}
    .pill.unscheduled {{ background: rgba(148, 163, 184, 0.14); color: var(--muted); border-color: var(--border-strong); }}
    .pill.high {{ background: rgba(239, 68, 68, 0.16); color: var(--red); border-color: rgba(239, 68, 68, 0.45); }}
    .pill.medium {{ background: rgba(245, 158, 11, 0.16); color: var(--amber); border-color: rgba(245, 158, 11, 0.45); }}
    .pill.low {{ background: rgba(148, 163, 184, 0.14); color: var(--muted); border-color: var(--border-strong); }}
    .board-card {{ background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 14px; box-shadow: var(--shadow); overflow-x: auto; margin-bottom: 14px; }}
    .legend {{ display: flex; flex-wrap: wrap; gap: 14px; align-items: center; margin-bottom: 12px; font-size: 12px; color: var(--muted); }}
    .legend-swatch {{ display: inline-block; width: 22px; height: 10px; border-radius: 4px; vertical-align: middle; margin-right: 5px; }}
    .swatch-solid {{ background: var(--sky); }}
    .swatch-dashed {{ background: repeating-linear-gradient(45deg, var(--amber), var(--amber) 4px, transparent 4px, transparent 8px); border: 1px dashed var(--amber); }}
    .swatch-cp {{ background: var(--cp-bg); border: 2px solid var(--cp); }}
    .swatch-guardrail {{ border-left: 2px dashed var(--red); height: 14px; width: 4px; }}
    .gantt-wrap {{ position: relative; min-width: 960px; }}
    .gantt-header {{ display: grid; grid-template-columns: 240px 1fr; border-bottom: 1px solid var(--border-strong); padding-bottom: 8px; margin-bottom: 14px; font-size: 11px; color: var(--muted); font-weight: 700; text-transform: uppercase; }}
    .swimlane {{ display: grid; grid-template-columns: 240px 1fr; border-bottom: 1px solid var(--border); padding: 10px 0; min-height: 76px; }}
    .swimlane:last-child {{ border-bottom: none; }}
    .lane-meta {{ padding-right: 12px; display: flex; flex-direction: column; justify-content: center; gap: 4px; }}
    .lane-title {{ font-weight: 700; font-size: 14px; display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }}
    .lane-sub {{ font-size: 11.5px; color: var(--muted); }}
    .lane-track {{ position: relative; background: repeating-linear-gradient(90deg, transparent, transparent calc(12.5% - 1px), var(--border) calc(12.5% - 1px), var(--border) 12.5%); border-radius: 8px; padding: 6px 0; display: flex; flex-direction: column; gap: 8px; min-height: 44px; }}
    .bar-row {{ position: relative; height: 34px; }}
    .gantt-bar {{ position: absolute; top: 0; height: 34px; border-radius: 8px; padding: 0 9px; display: flex; align-items: center; justify-content: space-between; gap: 6px; font-size: 12px; font-weight: 600; cursor: pointer; overflow: hidden; white-space: nowrap; border: 1.5px solid var(--sky); background: rgba(56, 189, 248, 0.16); color: var(--text); z-index: 2; }}
    .gantt-bar.dashed {{ border-style: dashed; border-color: var(--amber); background: repeating-linear-gradient(-45deg, rgba(245, 158, 11, 0.12), rgba(245, 158, 11, 0.12) 6px, rgba(15, 23, 42, 0.15) 6px, rgba(15, 23, 42, 0.15) 12px); }}
    .gantt-bar.bug-bar {{ border-color: var(--red); background: rgba(239, 68, 68, 0.14); }}
    .gantt-bar.post-dev {{ border-style: dotted; border-color: var(--teal); background: rgba(20, 184, 166, 0.10); }}
    .gantt-bar.cp {{ border-color: var(--cp); box-shadow: 0 0 0 1px rgba(244, 63, 94, 0.35); }}
    .bar-title {{ overflow: hidden; text-overflow: ellipsis; }}
    .guardrail-line {{ position: absolute; top: 0; bottom: 0; border-left: 2px dashed var(--amber); z-index: 1; pointer-events: none; }}
    .guardrail-line.overrun {{ border-left-color: var(--red); }}
    .guardrail-tag {{ position: absolute; top: -16px; transform: translateX(-50%); background: var(--surface-2); border: 1px solid var(--border-strong); border-radius: 6px; padding: 1px 6px; font-size: 10px; font-weight: 700; white-space: nowrap; }}
    svg.dep-overlay {{ position: absolute; inset: 0; width: 100%; height: 100%; pointer-events: none; z-index: 3; }}
    .whatif-grid {{ display: grid; grid-template-columns: 1.45fr 1fr; gap: 14px; margin-top: 14px; }}
    @media (max-width: 1100px) {{ .whatif-grid {{ grid-template-columns: 1fr; }} }}
    .tray {{ margin-top: 14px; background: var(--surface); border: 1px dashed var(--border-strong); border-radius: 12px; padding: 12px 14px; }}
    .tray-title {{ font-size: 13px; font-weight: 700; color: var(--amber); margin-bottom: 8px; }}
    .tray-grid {{ display: flex; flex-wrap: wrap; gap: 8px; }}
    .tray-chip {{ background: var(--surface-2); border: 1px solid var(--border-strong); border-radius: 8px; padding: 6px 10px; font-size: 12px; cursor: pointer; display: flex; align-items: center; gap: 8px; }}
    .filters {{ display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 14px; background: var(--surface); padding: 12px; border-radius: 12px; border: 1px solid var(--border); }}
    .filters input, .filters select {{ background: var(--surface-2); color: var(--text); border: 1px solid var(--border-strong); border-radius: 8px; padding: 7px 10px; font-size: 12.5px; }}
    .filters input {{ flex: 1 1 220px; }}
    .chk-label {{ display: inline-flex; align-items: center; gap: 6px; font-size: 12.5px; cursor: pointer; }}
    table {{ width: 100%; border-collapse: collapse; background: var(--surface); border-radius: 12px; overflow: hidden; border: 1px solid var(--border); box-shadow: var(--shadow); }}
    th, td {{ text-align: left; padding: 9px 11px; border-bottom: 1px solid var(--border); font-size: 12px; vertical-align: middle; }}
    th {{ background: var(--surface-2); color: var(--muted); font-size: 11px; text-transform: uppercase; }}
    tr.clickable:hover {{ background: var(--surface-2); cursor: pointer; }}
    code {{ font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 11.5px; }}
    .prio-panel {{ margin-top: 16px; background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 14px; }}
    .cmd-box {{ background: var(--surface-2); border: 1px solid var(--border-strong); border-radius: 8px; padding: 10px 12px; font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 11.5px; overflow-x: auto; white-space: pre-wrap; color: var(--sky); max-height: 220px; }}
    .drawer-backdrop {{ position: fixed; inset: 0; background: rgba(2, 6, 23, 0.55); z-index: 40; display: none; justify-content: flex-end; }}
    .drawer-backdrop.open {{ display: flex; }}
    .drawer {{ width: min(440px, 100vw); height: 100%; background: var(--surface); border-left: 1px solid var(--border-strong); padding: 20px; overflow-y: auto; }}
    .kv-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin: 14px 0; }}
    .kv {{ background: var(--surface-2); border: 1px solid var(--border); border-radius: 8px; padding: 8px 10px; }}
    .kv-k {{ font-size: 11px; color: var(--muted); text-transform: uppercase; }}
    .kv-v {{ font-size: 13px; font-weight: 700; margin-top: 2px; }}
    .muted {{ color: var(--muted); }}
    .gantt-axis {{ position: relative; height: 20px; }}
    .axis-tick {{ position: absolute; top: 0; transform: translateX(-50%); font-size: 10px; color: var(--muted); white-space: nowrap; }}
    .cal-toolbar {{ display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px; margin-bottom: 12px; }}
    .cal-months {{ display: flex; gap: 6px; flex-wrap: wrap; align-items: center; }}
    .cal-grid {{ display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 6px; }}
    .cal-dow {{ text-align: center; font-size: 11px; font-weight: 700; color: var(--muted); text-transform: uppercase; padding: 4px 0; }}
    .cal-cell {{ min-height: 108px; background: var(--surface-2); border: 1px solid var(--border); border-radius: 8px; padding: 6px; display: flex; flex-direction: column; gap: 4px; overflow: hidden; }}
    .cal-cell.out-month {{ opacity: 0.35; }}
    .cal-cell.weekend {{ background: rgba(148, 163, 184, 0.06); }}
    .cal-cell.today {{ border-color: var(--sky); box-shadow: inset 0 0 0 1px rgba(56, 189, 248, 0.35); }}
    .cal-day-hdr {{ display: flex; justify-content: space-between; align-items: center; font-size: 11px; font-weight: 700; color: var(--muted); }}
    .cal-chip {{ font-size: 11px; font-weight: 600; padding: 2px 6px; border-radius: 5px; border: 1px solid var(--sky); background: rgba(56, 189, 248, 0.14); color: var(--text); cursor: pointer; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
    .cal-chip.dashed {{ border-style: dashed; border-color: var(--amber); background: rgba(245, 158, 11, 0.14); }}
    .cal-chip.bug-bar {{ border-color: var(--red); background: rgba(239, 68, 68, 0.14); }}
    .cal-chip.cp {{ border-color: var(--cp); }}
    .cal-guardrail {{ font-size: 10px; font-weight: 700; padding: 1px 5px; border-radius: 4px; background: rgba(245, 158, 11, 0.18); color: var(--amber); border: 1px dashed var(--amber); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
    .cal-guardrail.overrun {{ background: rgba(239, 68, 68, 0.18); color: var(--red); border-color: var(--red); }}
    .issue-tooltip {{ position: fixed; z-index: 60; pointer-events: none; display: none; width: min(340px, 92vw); background: var(--surface); border: 1px solid var(--sky); border-radius: 10px; padding: 10px 12px; box-shadow: var(--shadow); font-size: 12px; color: var(--text); }}
    .issue-tooltip.visible {{ display: block; }}
    .tt-title {{ font-weight: 700; font-size: 12.5px; margin-bottom: 4px; line-height: 1.3; }}
    .tt-meta {{ color: var(--muted); font-size: 11px; margin-bottom: 6px; }}
    .tt-row {{ display: flex; justify-content: space-between; gap: 8px; font-size: 11.5px; padding: 2px 0; border-top: 1px solid var(--border); }}
    .tt-row strong {{ font-weight: 600; }}
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <div>
        <h1 id="hdrTitle">Portfolio Governance Roadmap</h1>
        <div class="subtitle">Hub: {hub_esc} • Snapshot: {cap_esc} • Queue-based RCPSP • Read-only over satellite SP &amp; dates</div>
      </div>
      <div class="top-actions">
        <select class="ctrl" id="schedModeSel" title="Scheduling Mode">
          <option value="serial">serial (Solo WIP=1)</option>
          <option value="per-assignee">per-assignee</option>
        </select>
        <button class="btn" id="toggleEmptySats">Show empty satellites (0)</button>
        <button class="btn" id="resetWhatIf">Reset What-If</button>
        <button class="btn" id="langBtn">{'EN' if payload['defaultLang'] == 'pt-BR' else 'PT-BR'}</button>
        <button class="btn" id="themeBtn">Light</button>
      </div>
    </header>
    <div class="tabs">
      <button class="btn active" data-view="macro" id="tabMacro">Macro View</button>
      <button class="btn" data-view="calendar" id="tabCalendar">Calendar View</button>
      <button class="btn" data-view="detailed" id="tabDetailed">Detailed View</button>
      <button class="btn" data-view="svg" id="tabSvg">Static SVG</button>
      <div class="tabs-spacer"></div>
      <div id="groupToggleWrap" style="display:flex;align-items:center;gap:6px;">
        <span class="muted" style="font-size:12px;" id="lblGroupBy">Group by:</span>
        <button class="btn active" id="grpSat">Satellite</button>
        <button class="btn" id="grpObj">Objective</button>
      </div>
    </div>
    <div id="mainContent"></div>
  </div>
  <div class="issue-tooltip" id="issueTooltip" role="tooltip"></div>
  <div class="drawer-backdrop" id="drawerBackdrop">
    <div class="drawer">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;">
        <span class="pill" id="drwKey"></span>
        <button class="btn" id="drwClose">Close</button>
      </div>
      <h2 id="drwTitle" style="margin:0 0 6px;"></h2>
      <div class="muted" id="drwObj"></div>
      <div class="kv-grid" id="drwKvs"></div>
      <div id="drwDeps"></div>
    </div>
  </div>
  <script>
    const DATA = {payload_json};
    const STAGE_RANK = {{
      PreProdValidation: [0, 80], StagingValidation: [0, 70], Done: [0, 65], QA: [0, 60],
      PreProdBacklog: [0, 58], StagingBacklog: [0, 56], QABacklog: [0, 54],
      Development: [0, 50], Prototype: [0, 40],
      Refin: [1, 20], DevBacklog: [1, 10], ProtBacklog: [1, 10], RefinBacklog: [1, 10], Open: [1, 0]
    }};
    const PRIO_RANK = {{ "prio:high": 3, "prio:alta": 3, "prio:medium": 2, "prio:media": 2, "prio:low": 1, "prio:baixa": 1 }};
    const I18N = {{
      en: {{
        title: "Portfolio Governance Roadmap", macro: "Macro View (Swimlanes & What-If)", calendar: "Calendar View", detailed: "Detailed View (Drill-Down)", svg: "Static SVG",
        groupBy: "Group by:", satellite: "Satellite", objective: "Objective",
        kpiObj: "Business Objectives", kpiCp: "Critical Path (Workdays / Items)", kpiConf: "Resource Conflicts",
        kpiOverrun: "Guardrail Overruns (+Nd)", kpiStale: "Stale Satellites (Cached)",
        legendSolid: "Committed SP (baseline/revised/label)", legendDashed: "Draft / ~est (defaultDays, dashed)", legendCp: "Critical Path (Slack = 0)", legendGuard: "Milestone / Objective / Due Guardrail",
        unschedTitle: "Unscheduled External References",
        whatIfTitle: "Interactive What-If Queue Simulator",
        exportTitle: "Read-Only Export (1 OK Gate required for remote mutations)",
        showEmpty: "Show empty satellites", hideEmpty: "Hide empty satellites",
        prioTitle: "Strategic Prioritization Dry-Run (1 OK Gate required for --apply)",
        searchPlaceholder: "Search issue, satellite, owner...", allObjectives: "All Objectives",
        allSatellites: "All Satellites", allSources: "All Effort Sources", cpOnly: "Critical Path Only", driftOnly: "Drift Only",
        dow: ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
        calPrev: "◀ Prev", calNext: "Next ▶", calHint: "Click any issue chip for details • Hover for full summary",
        ttWindow: "Window", ttEffort: "Effort", ttGuardrail: "Guardrail", ttOwners: "Owners", ttHint: "Click to open details"
      }},
      "pt-BR": {{
        title: "Roadmap de Governança de Portfólio", macro: "Visão Macro (Swimlanes & What-If)", calendar: "Visão de Calendário", detailed: "Visão Detalhada (Drill-Down)", svg: "SVG Estático",
        groupBy: "Agrupar por:", satellite: "Satélite", objective: "Objetivo",
        kpiObj: "Objetivos de Negócio", kpiCp: "Caminho Crítico (Dias Úteis / Itens)", kpiConf: "Conflitos de Recurso",
        kpiOverrun: "Estouros de Guardrail (+Nd)", kpiStale: "Satélites em Cache",
        legendSolid: "SP Comprometido (baseline/revised/label)", legendDashed: "Rascunho / ~est (defaultDays, tracejado)", legendCp: "Caminho Crítico (Folga = 0)", legendGuard: "Guardrail Milestone / Objetivo / Prazo",
        unschedTitle: "Referências Externas Sem Snapshot",
        whatIfTitle: "Simulador Interativo de Fila What-If",
        exportTitle: "Exportação Somente Leitura (1 OK Gate para mutações remotas)",
        showEmpty: "Mostrar satélites vazios", hideEmpty: "Ocultar satélites vazios",
        prioTitle: "Simulação de Priorização Estratégica (1 OK Gate para --apply)",
        searchPlaceholder: "Buscar issue, satélite, responsável...", allObjectives: "Todos os Objetivos",
        allSatellites: "Todos os Satélites", allSources: "Todas as Fontes", cpOnly: "Somente Caminho Crítico", driftOnly: "Somente Com Desvio",
        dow: ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"],
        calPrev: "◀ Anterior", calNext: "Próximo ▶", calHint: "Clique em qualquer issue para detalhes • Passe o mouse para tooltip completo",
        ttWindow: "Janela", ttEffort: "Esforço", ttGuardrail: "Guardrail", ttOwners: "Responsáveis", ttHint: "Clique para abrir detalhes"
      }}
    }};

    const state = {{
      view: "macro", groupBy: "satellite", lang: DATA.defaultLang, theme: "dark",
      mode: (DATA.scheduling && DATA.scheduling.mode) || "serial",
      showEmptySats: false,
      calMonth: String(DATA.timelineStart || "2027-01-01").slice(0, 7),
      manualOrder: (DATA.schedulingOrder || []).map(x => `${{x.satellite}}#${{x.issueId}}`),
      prioOverrides: {{}},
      search: "", objFilter: "", satFilter: "", srcFilter: "", cpOnly: false, driftOnly: false
    }};
    document.getElementById("schedModeSel").value = state.mode;

    function t(k) {{ return (I18N[state.lang] || I18N.en)[k] || k; }}
    function esc(s) {{ return String(s ?? "").replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;"); }}
    function parseIso(iso) {{ return new Date(String(iso).slice(0, 10) + "T00:00:00Z"); }}
    function addDays(d, n) {{ const x = new Date(d.getTime()); x.setUTCDate(x.getUTCDate() + n); return x; }}
    function toIso(d) {{ return d.toISOString().slice(0, 10); }}
    function buildCalendar(startIso, count, workdaysOnly) {{
      const out = [];
      let cur = parseIso(startIso);
      while (out.length < count) {{
        const wd = cur.getUTCDay();
        if (!workdaysOnly || (wd !== 0 && wd !== 6)) out.push(toIso(cur));
        cur = addDays(cur, 1);
      }}
      return out;
    }}
    function dateToPct(iso, startIso, endIso) {{
      const s = parseIso(startIso).getTime(), e = parseIso(endIso).getTime(), d = parseIso(iso).getTime();
      if (e <= s) return 0;
      return Math.max(0, Math.min(100, ((d - s) / (e - s)) * 100));
    }}

    function simulateSchedule() {{
      const hasEdits = state.manualOrder.length > 0 || Object.keys(state.prioOverrides).length > 0 || state.mode !== ((DATA.scheduling && DATA.scheduling.mode) || "serial");
      if (!hasEdits) {{
        return {{
          items: DATA.items,
          satelliteOrder: DATA.satelliteOrder || Object.keys(DATA.satellites),
          timelineStart: DATA.timelineStart,
          timelineEnd: DATA.timelineEnd,
          cpDays: DATA.criticalPathDurationDays
        }};
      }}
      const workdaysOnly = DATA.scheduling ? DATA.scheduling.workdaysOnly !== false : true;
      const cal = buildCalendar(DATA.referenceDate || DATA.timelineStart, 240, workdaysOnly);
      const objById = Object.fromEntries((DATA.objectives || []).map(o => [o.id, o]));
      const byKey = {{}};
      const preds = {{}};
      const succs = {{}};
      for (const raw of DATA.items) {{
        if (raw.dateSource === "unscheduled") {{ byKey[raw.key] = {{ ...raw }}; continue; }}
        const effPrio = state.prioOverrides[raw.key] || raw.priority || "prio:low";
        const [ag, sr] = STAGE_RANK[raw.stage] || [1, 0];
        byKey[raw.key] = {{
          ...raw,
          priority: effPrio,
          activeGroup: ag,
          activeStageRank: sr,
          priorityRank: PRIO_RANK[String(effPrio || "").toLowerCase()] || 0,
          durationDays: raw.durationDays === 0 ? 0 : Math.max(1, Number(raw.durationDays || 1)),
        }};
        preds[raw.key] = [];
        succs[raw.key] = [];
      }}
      for (const dep of DATA.dependencies || []) {{
        if (byKey[dep.from] && byKey[dep.to] && preds[dep.to]) {{
          preds[dep.to].push(dep.from);
          succs[dep.from].push(dep.to);
        }}
      }}
      const orderIdx = Object.fromEntries(state.manualOrder.map((k, idx) => [k, idx]));
      const remaining = new Set(Object.keys(preds));
      let serialCursor = 0;
      const userUsage = {{}};
      const seq = [];
      const defaultWip = Number((DATA.resourceLimits && DATA.resourceLimits.defaultWipLimit) || 1);
      const perUser = (DATA.resourceLimits && DATA.resourceLimits.perUser) || {{}};

      while (remaining.size > 0) {{
        const ready = [...remaining].filter(k => (preds[k] || []).every(p => !remaining.has(p)));
        ready.sort((ka, kb) => {{
          const a = byKey[ka], b = byKey[kb];
          if (a.activeGroup !== b.activeGroup) return a.activeGroup - b.activeGroup;
          const ha = ka in orderIdx ? 0 : 1, hb = kb in orderIdx ? 0 : 1;
          if (ha !== hb) return ha - hb;
          if (ha === 0 && orderIdx[ka] !== orderIdx[kb]) return orderIdx[ka] - orderIdx[kb];
          if (a.activeGroup === 0) {{
            if (a.activeStageRank !== b.activeStageRank) return b.activeStageRank - a.activeStageRank;
            if ((a.objectiveWeight || 0) !== (b.objectiveWeight || 0)) return (b.objectiveWeight || 0) - (a.objectiveWeight || 0);
          }} else {{
            if ((a.objectiveWeight || 0) !== (b.objectiveWeight || 0)) return (b.objectiveWeight || 0) - (a.objectiveWeight || 0);
            if (a.activeStageRank !== b.activeStageRank) return b.activeStageRank - a.activeStageRank;
          }}
          if (a.priorityRank !== b.priorityRank) return b.priorityRank - a.priorityRank;
          return ka.localeCompare(kb);
        }});
        const pick = ready[0];
        const n = byKey[pick];
        const dur = n.durationDays;
        const predReady = Math.max(0, ...(preds[pick] || []).map(p => Number(byKey[p].ef || 0)));
        let sIdx = predReady;
        if (dur === 0) {{
          sIdx = predReady;
        }} else if (state.mode === "serial") {{
          sIdx = Math.max(serialCursor, predReady);
          serialCursor = sIdx + dur;
        }} else {{
          const owners = (n.canonicalAssignees && n.canonicalAssignees.length) ? n.canonicalAssignees : ["__unassigned__"];
          while (true) {{
            let clash = false;
            for (const uid of owners) {{
              const wip = uid === "__unassigned__" ? 1 : Number(((perUser[uid] || {{}}).wipLimit) || defaultWip);
              const wins = userUsage[uid] || [];
              for (let slot = sIdx; slot < sIdx + dur; slot++) {{
                if (wins.filter(([ws, we]) => ws <= slot && slot <= we).length >= wip) {{ clash = true; break; }}
              }}
              if (clash) break;
            }}
            if (!clash) break;
            sIdx++;
          }}
          for (const uid of owners) {{
            userUsage[uid] = userUsage[uid] || [];
            userUsage[uid].push([sIdx, sIdx + dur - 1]);
          }}
        }}
        n.es = sIdx;
        n.ef = sIdx + dur;
        n.startDate = cal[Math.min(sIdx, cal.length - 1)];
        n.endDate = cal[Math.min(sIdx + Math.max(0, dur - 1), cal.length - 1)];
        n.queueOrder = seq.length + 1;
        const endD = parseIso(n.endDate);
        const gs = [];
        if (n.dueDate) gs.push({{ kind: "issue", label: "Due", targetDate: n.dueDate, varianceDays: Math.round((endD - parseIso(n.dueDate)) / 86400000) }});
        if (n.milestone && n.milestone.dueDate) gs.push({{ kind: "milestone", label: n.milestone.title, targetDate: n.milestone.dueDate, varianceDays: Math.round((endD - parseIso(n.milestone.dueDate)) / 86400000) }});
        const obj = n.objectiveId ? objById[n.objectiveId] : null;
        if (obj && obj.targetDate) gs.push({{ kind: "objective", label: obj.id, targetDate: obj.targetDate, varianceDays: Math.round((endD - parseIso(obj.targetDate)) / 86400000) }});
        gs.sort((a, b) => a.targetDate.localeCompare(b.targetDate) || b.varianceDays - a.varianceDays);
        n.guardrails = gs;
        n.tightestGuardrail = gs[0] || null;
        seq.push(pick);
        remaining.delete(pick);
      }}
      const projDur = Math.max(0, ...seq.map(k => byKey[k].ef));
      for (let idx = seq.length - 1; idx >= 0; idx--) {{
        const u = seq[idx], n = byKey[u];
        const lfs = (succs[u] || []).map(v => byKey[v].ls).filter(v => v !== undefined);
        n.lf = lfs.length ? Math.min(...lfs) : projDur;
        n.ls = n.lf - n.durationDays;
        n.slack = n.ls - n.es;
        n.isCriticalPath = projDur > 0 && n.slack === 0;
      }}
      const items = Object.values(byKey);
      const schedItems = items.filter(i => i.dateSource !== "unscheduled");
      const satOrder = Object.keys(DATA.satellites).sort((a, b) => {{
        const ia = schedItems.filter(x => x.satellite === a), ib = schedItems.filter(x => x.satellite === b);
        const sa = ia.length ? ia.reduce((m, x) => x.startDate < m ? x.startDate : m, ia[0].startDate) : "9999-12-31";
        const sb = ib.length ? ib.reduce((m, x) => x.startDate < m ? x.startDate : m, ib[0].startDate) : "9999-12-31";
        return sa.localeCompare(sb) || a.localeCompare(b);
      }});
      const minD = schedItems.length ? schedItems.reduce((m, i) => i.startDate < m ? i.startDate : m, schedItems[0].startDate) : DATA.timelineStart;
      const maxBar = schedItems.length ? toIso(addDays(parseIso(schedItems.reduce((m, i) => i.endDate > m ? i.endDate : m, schedItems[0].endDate)), 1)) : DATA.timelineEnd;
      const maxG = items.flatMap(i => i.guardrails || []).reduce((m, g) => g.targetDate > m ? g.targetDate : m, maxBar);
      return {{ items, satelliteOrder: satOrder, timelineStart: minD, timelineEnd: maxG > maxBar ? maxG : maxBar, cpDays: projDur }};
    }}

    function render() {{
      const sim = simulateSchedule();
      document.getElementById("hdrTitle").textContent = t("title");
      document.getElementById("tabMacro").textContent = t("macro");
      document.getElementById("tabCalendar").textContent = t("calendar");
      document.getElementById("tabDetailed").textContent = t("detailed");
      document.getElementById("tabSvg").textContent = t("svg");
      document.getElementById("lblGroupBy").textContent = t("groupBy");
      document.getElementById("grpSat").textContent = t("satellite");
      document.getElementById("grpObj").textContent = t("objective");
      document.getElementById("groupToggleWrap").style.display = state.view === "macro" ? "flex" : "none";

      const emptyCount = Object.keys(DATA.satellites).filter(sid => !sim.items.some(i => i.satellite === sid && i.dateSource !== "unscheduled")).length;
      document.getElementById("toggleEmptySats").textContent = `${{state.showEmptySats ? t("hideEmpty") : t("showEmpty")}} (${{emptyCount}})`;

      const cpItems = sim.items.filter(i => i.isCriticalPath);
      const unsched = sim.items.filter(i => i.dateSource === "unscheduled");
      const overruns = sim.items.filter(i => i.tightestGuardrail && i.tightestGuardrail.varianceDays > 0).length;
      const staleSats = Object.entries(DATA.satellites).filter(([, s]) => s.status === "cached");
      let html = `
        <div class="kpis">
          <div class="kpi"><div class="kpi-val">${{DATA.objectives.length}}</div><div class="kpi-lbl">${{t("kpiObj")}}</div></div>
          <div class="kpi"><div class="kpi-val cp">${{sim.cpDays}}d / ${{cpItems.length}}</div><div class="kpi-lbl">${{t("kpiCp")}}</div></div>
          <div class="kpi"><div class="kpi-val ${{overruns ? "err" : "ok"}}">${{overruns}}</div><div class="kpi-lbl">${{t("kpiOverrun")}}</div></div>
          <div class="kpi"><div class="kpi-val err">${{DATA.conflicts.length}}</div><div class="kpi-lbl">${{t("kpiConf")}}</div></div>
          <div class="kpi"><div class="kpi-val warn">${{staleSats.length}}</div><div class="kpi-lbl">${{t("kpiStale")}}</div></div>
        </div>
        <div class="banners">
          ${{DATA.conflicts.map(c => `<div class="banner ${{esc(c.severity.toLowerCase())}}"><div><span class="pill ${{esc(c.severity.toLowerCase())}}">${{esc(c.severity)}}</span> <strong>${{esc(c.userId)}}</strong> — ${{c.items.map(x => esc(x.key)).join(", ")}} <span class="muted">(${{esc(c.overlapStart)}} → ${{esc(c.overlapEnd)}}, ${{c.activeCount}}/${{c.wipLimit}} WIP)</span></div></div>`).join("")}}
          ${{staleSats.map(([id, s]) => `<div class="banner stale"><div><span class="pill cached">cached</span> <strong>${{esc(s.name)}} (${{esc(id)}})</strong>: ${{esc(s.staleWarning)}}</div></div>`).join("")}}
        </div>`;
      if (state.view === "macro") html += renderMacro(sim, unsched);
      else if (state.view === "calendar") html += renderCalendar(sim);
      else if (state.view === "detailed") html += renderDetailed(sim);
      else html += `<div class="board-card">${{DATA.svgPreview || "<div class='muted'>No SVG</div>"}}</div>`;
      document.getElementById("mainContent").innerHTML = html;
      hideTooltip();
      bindEvents(sim);
      if (state.view === "macro") drawArrows();
    }}

    function buildAxisTicks(startIso, endIso) {{
      const s = parseIso(startIso), e = parseIso(endIso);
      const totalDays = Math.max(1, Math.round((e - s) / 86400000));
      const step = Math.max(1, Math.ceil(totalDays / 7));
      const ticks = [];
      for (let d = 0; d <= totalDays; d += step) {{
        const cur = toIso(addDays(s, d));
        const p = dateToPct(cur, startIso, endIso);
        if (p >= 2 && p <= 96) ticks.push({{ pct: p, label: `${{cur.slice(8, 10)}}/${{cur.slice(5, 7)}}` }});
      }}
      return ticks;
    }}

    function renderCalendar(sim) {{
      const scheduled = sim.items.filter(i => i.dateSource !== "unscheduled" && i.startDate && i.endDate);
      const monthsSet = new Set();
      for (const it of scheduled) {{
        let cur = parseIso(it.startDate.slice(0, 7) + "-01");
        const endM = parseIso(it.endDate.slice(0, 7) + "-01");
        while (cur <= endM) {{
          monthsSet.add(toIso(cur).slice(0, 7));
          cur = new Date(Date.UTC(cur.getUTCFullYear(), cur.getUTCMonth() + 1, 1));
        }}
      }}
      for (const it of scheduled) {{
        for (const g of it.guardrails || []) monthsSet.add(String(g.targetDate).slice(0, 7));
      }}
      const months = [...monthsSet].sort();
      if (months.length && !months.includes(state.calMonth)) state.calMonth = months[0];
      const [yy, mm] = (state.calMonth || "2027-01").split("-").map(Number);
      const firstOfMonth = new Date(Date.UTC(yy, mm - 1, 1));
      const startDow = (firstOfMonth.getUTCDay() + 6) % 7; // Mon=0..Sun=6
      const gridStart = addDays(firstOfMonth, -startDow);
      const lastOfMonth = new Date(Date.UTC(yy, mm, 0));
      const endDow = (lastOfMonth.getUTCDay() + 6) % 7;
      const gridEnd = addDays(lastOfMonth, 6 - endDow);

      const guardrailsByDate = {{}};
      for (const it of scheduled) {{
        for (const g of it.guardrails || []) {{
          const list = guardrailsByDate[g.targetDate] = guardrailsByDate[g.targetDate] || [];
          const existing = list.find(x => x.label === g.label);
          if (!existing) list.push({{ label: g.label, isOverrun: g.varianceDays > 0 }});
          else if (g.varianceDays > 0) existing.isOverrun = true;
        }}
      }}

      const workdaysOnly = DATA.scheduling ? DATA.scheduling.workdaysOnly !== false : true;
      const refIso = String(DATA.referenceDate || "").slice(0, 10);
      const cells = [];
      for (let d = new Date(gridStart.getTime()); d <= gridEnd; d = addDays(d, 1)) {{
        const iso = toIso(d);
        const inMonth = d.getUTCMonth() === (mm - 1);
        const wd = d.getUTCDay();
        const isWeekend = wd === 0 || wd === 6;
        const dayItems = scheduled.filter(it => it.startDate <= iso && iso <= it.endDate && (!workdaysOnly || !isWeekend))
          .sort((a, b) => (a.queueOrder || 0) - (b.queueOrder || 0));
        const dayGuards = guardrailsByDate[iso] || [];
        cells.push(`
          <div class="cal-cell ${{inMonth ? "" : "out-month"}} ${{isWeekend ? "weekend" : ""}} ${{iso === refIso ? "today" : ""}}">
            <div class="cal-day-hdr"><span>${{d.getUTCDate()}}</span>${{iso === refIso ? '<span class="pill projected">Ref</span>' : ''}}</div>
            ${{dayGuards.map(g => `<div class="cal-guardrail ${{g.isOverrun ? "overrun" : ""}}">🎯 ${{esc(g.label)}}</div>`).join("")}}
            ${{dayItems.map(it => {{
              const isDashed = it.barStyle === "dashed" || it.dateSource === "draft" || it.dateSource === "estimated";
              const isBug = it.effortSource === "bug";
              return `<div class="cal-chip ${{isDashed ? "dashed" : ""}} ${{isBug ? "bug-bar" : ""}} ${{it.isCriticalPath ? "cp" : ""}}" data-key="${{esc(it.key)}}">${{esc(it.satellite)}}#${{esc(it.id)}} ${{esc(it.title)}}</div>`;
            }}).join("")}}
          </div>`);
      }}

      return `
        <div class="board-card">
          <div class="cal-toolbar">
            <div class="cal-months">
              <button class="btn" id="calPrevBtn">${{t("calPrev")}}</button>
              <strong style="font-size:15px;padding:0 6px;">${{esc(state.calMonth)}}</strong>
              <button class="btn" id="calNextBtn">${{t("calNext")}}</button>
              ${{months.map(m => `<button class="btn ${{m === state.calMonth ? "active" : ""}}" data-cal-month="${{esc(m)}}">${{esc(m)}}</button>`).join("")}}
            </div>
            <div class="muted" style="font-size:12px;">${{t("calHint")}}</div>
          </div>
          <div class="cal-grid">
            ${{t("dow").map(lbl => `<div class="cal-dow">${{esc(lbl)}}</div>`).join("")}}
            ${{cells.join("")}}
          </div>
        </div>`;
    }}

    function renderMacro(sim, unsched) {{
      const scheduled = sim.items.filter(i => i.dateSource !== "unscheduled");
      const distinctGuardrails = [];
      const seenG = new Set();
      for (const it of scheduled) {{
        for (const g of it.guardrails || []) {{
          const gk = `${{g.label}}|${{g.targetDate}}`;
          if (!seenG.has(gk)) {{
            seenG.add(gk);
            const isOverrun = scheduled.some(x => (x.guardrails || []).some(xg => xg.label === g.label && xg.targetDate === g.targetDate && xg.varianceDays > 0));
            distinctGuardrails.push({{ ...g, isOverrun }});
          }}
        }}
      }}

      const groups = state.groupBy === "satellite"
        ? sim.satelliteOrder.map(id => {{
            const sat = DATA.satellites[id] || {{ name: id, status: "live", velocitySpPerWeek: 8 }};
            const satItems = scheduled.filter(i => i.satellite === id).sort((a, b) => (a.queueOrder || 0) - (b.queueOrder || 0));
            return {{ id, title: sat.name, badge: `<span class="pill ${{esc(sat.status)}}">${{esc(sat.status)}}</span>`, sub: `${{sat.velocitySpPerWeek}} SP/wk • ${{satItems.length}} item(s)`, items: satItems }};
          }}).filter(g => state.showEmptySats || g.items.length > 0)
        : DATA.objectives.map(obj => ({{
            id: obj.id, title: `${{obj.id}}: ${{obj.title}}`, badge: `<span class="pill projected">w:${{obj.weight}}</span>`, sub: `Target ${{obj.targetDate || "—"}}`,
            items: scheduled.filter(i => i.objectiveId === obj.id).sort((a, b) => (a.queueOrder || 0) - (b.queueOrder || 0))
          }}));

      const queueItems = [...scheduled].sort((a, b) => (a.queueOrder || 0) - (b.queueOrder || 0));
      if (state.manualOrder.length === 0) state.manualOrder = queueItems.map(x => x.key);
      const origByKey = Object.fromEntries(DATA.items.map(x => [x.key, x]));
      const prioSwaps = queueItems.filter(it => (origByKey[it.key]?.priority || "prio:low") !== (it.priority || "prio:low"));
      const exportObjJson = JSON.stringify({{ schedulingOrder: queueItems.map(i => ({{ satellite: i.satellite, issueId: i.id }})) }}, null, 2);
      const exportGlab = prioSwaps.length
        ? prioSwaps.map(i => `glab issue update ${{i.id}} -R ${{(DATA.satellites[i.satellite]?.projectSlug) || ("shuharispec/" + i.satellite)}} --unlabel "${{origByKey[i.key]?.priority || "prio:low"}}" --label "${{i.priority}}"`).join("\\n")
        : "# No priority swaps staged in What-If";

      return `
        <div class="board-card">
          <div class="legend">
            <span><span class="legend-swatch swatch-solid"></span>${{t("legendSolid")}}</span>
            <span><span class="legend-swatch swatch-dashed"></span>${{t("legendDashed")}}</span>
            <span><span class="legend-swatch swatch-cp"></span>${{t("legendCp")}}</span>
            <span><span class="legend-swatch swatch-guardrail"></span>${{t("legendGuard")}}</span>
          </div>
          <div class="gantt-wrap" id="ganttWrap">
            <svg class="dep-overlay" id="depOverlay"></svg>
            <div class="gantt-header">
              <div>${{state.groupBy === "satellite" ? t("satellite") : t("objective")}}</div>
              <div class="gantt-axis">
                <span style="float:left;">${{sim.timelineStart}}</span>
                ${{buildAxisTicks(sim.timelineStart, sim.timelineEnd).map(tk => `<span class="axis-tick" style="left:${{tk.pct.toFixed(1)}}%;">${{esc(tk.label)}}</span>`).join("")}}
                <span style="float:right;">${{sim.timelineEnd}}</span>
              </div>
            </div>
            ${{groups.map(g => `
              <div class="swimlane">
                <div class="lane-meta"><div class="lane-title">${{esc(g.title)}} ${{g.badge}}</div><div class="lane-sub">${{esc(g.sub)}}</div></div>
                <div class="lane-track">
                  ${{distinctGuardrails.map(gr => `<div class="guardrail-line ${{gr.isOverrun ? "overrun" : ""}}" style="left:${{dateToPct(gr.targetDate, sim.timelineStart, sim.timelineEnd).toFixed(2)}}%;"><span class="guardrail-tag">${{esc(gr.label)}} (${{esc(gr.targetDate.slice(5))}})</span></div>`).join("")}}
                  ${{g.items.length ? g.items.map(item => {{
                    const left = dateToPct(item.startDate, sim.timelineStart, sim.timelineEnd);
                    const isPostDev = item.effortSource === "post_dev" || item.durationDays === 0;
                    const endPlusOne = toIso(addDays(parseIso(item.endDate), 1));
                    const right = dateToPct(endPlusOne, sim.timelineStart, sim.timelineEnd);
                    const widthStyle = isPostDev ? `width:auto;max-width:34%;` : `width:${{Math.max(7, right - left).toFixed(2)}}%;`;
                    const isDashed = !isPostDev && (item.barStyle === "dashed" || item.dateSource === "draft" || item.dateSource === "estimated");
                    const isBug = item.effortSource === "bug";
                    const tight = item.tightestGuardrail;
                    const gPill = tight ? `<span class="pill ${{tight.varianceDays > 0 ? "overrun" : "slack"}}">${{tight.varianceDays > 0 ? "+" : ""}}${{tight.varianceDays}}d</span>` : "";
                    const ePill = isPostDev ? `<span class="pill post_dev">0d • ${{esc(item.stage || "pós-Dev")}}</span>` : (isBug ? '<span class="pill bug">bug</span>' : (item.effortSource === "default_est" ? '<span class="pill estimated">~est</span>' : (item.effortSource === "draft" ? '<span class="pill draft">draft</span>' : '')));
                    return `<div class="bar-row"><div class="gantt-bar ${{isDashed ? "dashed" : ""}} ${{isBug ? "bug-bar" : ""}} ${{isPostDev ? "post-dev" : ""}} ${{item.isCriticalPath ? "cp" : ""}}" data-key="${{esc(item.key)}}" style="left:${{left.toFixed(2)}}%;${{widthStyle}}"><span class="bar-title">#${{esc(item.id)}} ${{esc(item.title)}}</span><span>${{ePill}} ${{gPill}} ${{item.isCriticalPath ? '<span class="pill cp">CP</span>' : ''}}</span></div></div>`;
                  }}).join("") : `<div class="muted" style="font-size:12px;padding:8px 12px;">No open issues in this satellite.</div>`}}
                </div>
              </div>`).join("")}}
          </div>
        </div>
        <div class="whatif-grid">
          <div class="board-card">
            <h3 style="margin:0 0 10px;font-size:14px;">${{t("whatIfTitle")}}</h3>
            <table>
              <thead><tr><th>Queue</th><th>Item</th><th>Stage</th><th>Priority</th><th>Window</th><th>Guardrail</th></tr></thead>
              <tbody>
                ${{queueItems.map((it, idx) => `
                  <tr>
                    <td>
                      <button class="btn" data-move="${{esc(it.key)}}" data-dir="-1" ${{idx === 0 ? "disabled" : ""}}>↑</button>
                      <button class="btn" data-move="${{esc(it.key)}}" data-dir="1" ${{idx === queueItems.length - 1 ? "disabled" : ""}}>↓</button>
                    </td>
                    <td><code>${{esc(it.key)}}</code><br/><span>${{esc(it.title)}}</span></td>
                    <td>${{esc(it.stage || "—")}}</td>
                    <td>
                      <select class="ctrl" data-prio="${{esc(it.key)}}">
                        <option value="prio:high" ${{(it.priority || "prio:low") === "prio:high" ? "selected" : ""}}>prio:high</option>
                        <option value="prio:medium" ${{(it.priority || "prio:low") === "prio:medium" ? "selected" : ""}}>prio:medium</option>
                        <option value="prio:low" ${{(it.priority || "prio:low") === "prio:low" ? "selected" : ""}}>prio:low</option>
                      </select>
                    </td>
                    <td>${{esc(it.startDate.slice(5))}} → ${{esc(it.endDate.slice(5))}} (${{it.durationDays}}d)</td>
                    <td>${{it.tightestGuardrail ? `${{esc(it.tightestGuardrail.label)}}: <span class="pill ${{it.tightestGuardrail.varianceDays > 0 ? "overrun" : "slack"}}">${{it.tightestGuardrail.varianceDays > 0 ? "+" : ""}}${{it.tightestGuardrail.varianceDays}}d</span>` : "—"}}</td>
                  </tr>`).join("")}}
              </tbody>
            </table>
          </div>
          <div class="board-card">
            <h3 style="margin:0 0 8px;font-size:14px;">${{t("exportTitle")}}</h3>
            <div class="muted" style="font-size:12px;margin-bottom:6px;">1. <code>docs/portfolio/objectives.json</code> (<code>schedulingOrder</code>):</div>
            <div class="cmd-box">${{esc(exportObjJson)}}</div>
            <div class="muted" style="font-size:12px;margin:10px 0 6px;">2. Staged <code>glab</code> Priority Commands:</div>
            <div class="cmd-box">${{esc(exportGlab)}}</div>
          </div>
        </div>
        ${{unsched.length ? `<div class="tray"><div class="tray-title">⚠ ${{t("unschedTitle")}}</div><div class="tray-grid">${{unsched.map(u => `<div class="tray-chip" data-key="${{esc(u.key)}}"><code>${{esc(u.key)}}</code><span>${{esc(u.title)}}</span><span class="pill unscheduled">${{esc(u.stage || "unscheduled")}}</span></div>`).join("")}}</div></div>` : ""}}`;
    }}

    function renderDetailed(sim) {{
      const filtered = sim.items.filter(i => {{
        if (state.objFilter && i.objectiveId !== state.objFilter) return false;
        if (state.satFilter && i.satellite !== state.satFilter) return false;
        if (state.srcFilter && i.effortSource !== state.srcFilter) return false;
        if (state.cpOnly && !i.isCriticalPath) return false;
        if (state.driftOnly && !i.driftDays && i.spRevised === null) return false;
        if (state.search && !(`${{i.key}} ${{i.title}} ${{(i.canonicalAssignees || []).join(" ")}}`).toLowerCase().includes(state.search.toLowerCase())) return false;
        return true;
      }}).sort((a, b) => (a.queueOrder || 99999) - (b.queueOrder || 99999));
      return `
        <div class="filters">
          <input id="fSearch" type="search" value="${{esc(state.search)}}" placeholder="${{t("searchPlaceholder")}}" />
          <select id="fObj"><option value="">${{t("allObjectives")}}</option>${{DATA.objectives.map(o => `<option value="${{esc(o.id)}}" ${{state.objFilter === o.id ? "selected" : ""}}>${{esc(o.id)}} (w:${{o.weight}})</option>`).join("")}}</select>
          <select id="fSat"><option value="">${{t("allSatellites")}}</option>${{Object.entries(DATA.satellites).map(([id, s]) => `<option value="${{esc(id)}}" ${{state.satFilter === id ? "selected" : ""}}>${{esc(s.name)}}</option>`).join("")}}</select>
          <select id="fSrc"><option value="">${{t("allSources")}}</option><option value="revised" ${{state.srcFilter==="revised"?"selected":""}}>revised</option><option value="baseline" ${{state.srcFilter==="baseline"?"selected":""}}>baseline</option><option value="draft" ${{state.srcFilter==="draft"?"selected":""}}>draft</option><option value="label" ${{state.srcFilter==="label"?"selected":""}}>label</option><option value="default_est" ${{state.srcFilter==="default_est"?"selected":""}}>~est</option><option value="bug" ${{state.srcFilter==="bug"?"selected":""}}>bug</option><option value="post_dev" ${{state.srcFilter==="post_dev"?"selected":""}}>0d (post-Dev)</option><option value="paused" ${{state.srcFilter==="paused"?"selected":""}}>paused</option></select>
          <label class="chk-label"><input type="checkbox" id="fCp" ${{state.cpOnly ? "checked" : ""}} /> ${{t("cpOnly")}}</label>
          <label class="chk-label"><input type="checkbox" id="fDrift" ${{state.driftOnly ? "checked" : ""}} /> ${{t("driftOnly")}}</label>
        </div>
        <table><thead><tr><th>Queue</th><th>Item</th><th>Objective</th><th>Stage / Priority</th><th>Window &amp; Effort</th><th>Guardrail</th><th>Slack / CP</th><th>Drift</th><th>Owners</th></tr></thead>
        <tbody>${{filtered.map(i => `
          <tr class="clickable" data-key="${{esc(i.key)}}">
            <td><strong>${{i.queueOrder || "—"}}</strong></td>
            <td><code>${{esc(i.key)}}</code><br/><span>${{esc(i.title)}}</span></td>
            <td>${{esc(i.objectiveId || "—")}}</td>
            <td>${{esc(i.stage || "—")}} <span class="pill ${{esc((i.priority||"prio:low").split(":")[1]||"low")}}">${{esc(i.priority||"—")}}</span></td>
            <td>${{i.startDate ? `${{esc(i.startDate)}} → ${{esc(i.endDate)}}` : "—"}} <span class="pill ${{esc(i.effortSource || "unscheduled")}}">${{esc(i.effortSource === "default_est" ? "~est" : (i.effortSource || "none"))}}</span></td>
            <td>${{i.tightestGuardrail ? `${{esc(i.tightestGuardrail.label)}} <span class="pill ${{i.tightestGuardrail.varianceDays > 0 ? "overrun" : "slack"}}">${{i.tightestGuardrail.varianceDays > 0 ? "+" : ""}}${{i.tightestGuardrail.varianceDays}}d</span>` : "—"}}</td>
            <td>${{i.slack !== null ? `${{i.slack}}d` : "—"}} ${{i.isCriticalPath ? '<span class="pill cp">CP</span>' : ''}}</td>
            <td>${{i.driftDays ? `${{i.driftDays > 0 ? "+" : ""}}${{i.driftDays}}d` : "0d"}}</td>
            <td>${{esc((i.canonicalAssignees||[]).join(", ") || "—")}}</td>
          </tr>`).join("")}}</tbody></table>
        ${{DATA.mutations.length ? `<div class="prio-panel"><div style="font-weight:700;margin-bottom:8px;">${{t("prioTitle")}}</div><div class="cmd-box">${{DATA.mutations.map(m => esc(m.commandText)).join("\\n")}}</div></div>` : ""}}`;
    }}

    function drawArrows() {{
      const wrap = document.getElementById("ganttWrap"), svg = document.getElementById("depOverlay");
      if (!wrap || !svg) return;
      const wRect = wrap.getBoundingClientRect();
      svg.setAttribute("viewBox", `0 0 ${{wRect.width}} ${{wRect.height}}`);
      let paths = '<defs><marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 1 L 10 5 L 0 9 z" fill="#38BDF8"/></marker><marker id="arrow-cp" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 1 L 10 5 L 0 9 z" fill="#F43F5E"/></marker></defs>';
      for (const dep of DATA.dependencies) {{
        const fromEl = wrap.querySelector(`[data-key="${{dep.from}}"]`), toEl = wrap.querySelector(`[data-key="${{dep.to}}"]`);
        if (!fromEl || !toEl) continue;
        const r1 = fromEl.getBoundingClientRect(), r2 = toEl.getBoundingClientRect();
        const x1 = r1.right - wRect.left, y1 = r1.top + r1.height / 2 - wRect.top, x2 = r2.left - wRect.left, y2 = r2.top + r2.height / 2 - wRect.top;
        const isCp = fromEl.classList.contains("cp") && toEl.classList.contains("cp"), cx = (x1 + x2) / 2;
        paths += `<path d="M ${{x1}} ${{y1}} C ${{cx}} ${{y1}}, ${{cx}} ${{y2}}, ${{x2}} ${{y2}}" fill="none" stroke="${{isCp ? "#F43F5E" : "#38BDF8"}}" stroke-width="${{isCp ? 2 : 1.3}}" stroke-opacity="0.75" marker-end="url(#${{isCp ? "arrow-cp" : "arrow"}})" />`;
      }}
      svg.innerHTML = paths;
    }}

    function openDrawer(key, sim) {{
      const item = (sim ? sim.items : DATA.items).find(i => i.key === key);
      if (!item) return;
      document.getElementById("drwKey").textContent = item.key;
      document.getElementById("drwTitle").textContent = item.title;
      document.getElementById("drwObj").textContent = `${{item.objectiveId || "—"}} • ${{item.stage || "—"}} • ${{item.priority || "—"}} • Effort: ${{item.effortSource || "none"}}`;
      document.getElementById("drwKvs").innerHTML = `
        <div class="kv"><div class="kv-k">Effort / Source</div><div class="kv-v">${{item.spEffective ?? "—"}} SP (${{esc(item.effortSource || "none")}})</div></div>
        <div class="kv"><div class="kv-k">Window</div><div class="kv-v">${{item.startDate ? `${{esc(item.startDate)}} → ${{esc(item.endDate)}}` : "Unscheduled"}}</div></div>
        <div class="kv"><div class="kv-k">CPM (ES/EF | LS/LF)</div><div class="kv-v">${{item.es !== null ? `${{item.es}}/${{item.ef}} | ${{item.ls}}/${{item.lf}}` : "—"}}</div></div>
        <div class="kv"><div class="kv-k">Tightest Guardrail</div><div class="kv-v">${{item.tightestGuardrail ? `${{esc(item.tightestGuardrail.label)}} (${{item.tightestGuardrail.varianceDays > 0 ? "+" : ""}}${{item.tightestGuardrail.varianceDays}}d)` : "None"}}</div></div>`;
      const related = DATA.dependencies.filter(d => d.from === key || d.to === key);
      document.getElementById("drwDeps").innerHTML = `<div style="font-weight:700;font-size:13px;margin-bottom:6px;">Dependencies</div>${{related.length ? related.map(d => `<div class="muted" style="font-size:12px;"><code>${{esc(d.from)}}</code> → <code>${{esc(d.to)}}</code></div>`).join("") : '<div class="muted" style="font-size:12px;">None</div>'}}`;
      document.getElementById("drawerBackdrop").classList.add("open");
    }}

    function showTooltip(key, sim, ev) {{
      const tip = document.getElementById("issueTooltip");
      const item = (sim ? sim.items : DATA.items).find(i => i.key === key);
      if (!tip || !item) return;
      const sat = DATA.satellites[item.satellite] || {{ name: item.satellite }};
      const effText = item.effortSource === "bug"
        ? `0 SP (bug • ${{item.durationDays}}d)`
        : (item.effortSource === "default_est" ? `~est (${{item.durationDays}}d)` : `${{item.spEffective ?? "—"}} SP (${{item.effortSource || "none"}} • ${{item.durationDays}}d)`);
      const tight = item.tightestGuardrail;
      const guardText = tight ? `${{tight.label}} (${{tight.targetDate}}): ${{tight.varianceDays > 0 ? "+" : ""}}${{tight.varianceDays}}d` : "—";
      tip.innerHTML = `
        <div class="tt-title"><code>${{esc(item.key)}}</code> — ${{esc(item.title)}}</div>
        <div class="tt-meta">${{esc(sat.name)}} • ${{esc(item.objectiveId || "No objective")}} • ${{esc(item.stage || "—")}} • ${{esc(item.priority || "—")}}</div>
        <div class="tt-row"><span>${{t("ttWindow")}}</span><strong>${{item.startDate ? `${{esc(item.startDate)}} → ${{esc(item.endDate)}}` : "Unscheduled"}}</strong></div>
        <div class="tt-row"><span>${{t("ttEffort")}}</span><strong>${{esc(effText)}}</strong></div>
        <div class="tt-row"><span>${{t("ttGuardrail")}}</span><strong>${{esc(guardText)}}</strong></div>
        <div class="tt-row"><span>${{t("ttOwners")}}</span><strong>${{esc((item.canonicalAssignees || []).join(", ") || "—")}}</strong></div>
        <div class="muted" style="font-size:10.5px;margin-top:6px;">${{t("ttHint")}}</div>`;
      tip.classList.add("visible");
      positionTooltip(ev);
    }}
    function positionTooltip(ev) {{
      const tip = document.getElementById("issueTooltip");
      if (!tip || !tip.classList.contains("visible")) return;
      const pad = 14;
      const rect = tip.getBoundingClientRect();
      let x = ev.clientX + pad;
      let y = ev.clientY + pad;
      if (x + rect.width > window.innerWidth - 8) x = Math.max(8, ev.clientX - rect.width - pad);
      if (y + rect.height > window.innerHeight - 8) y = Math.max(8, ev.clientY - rect.height - pad);
      tip.style.left = `${{x}}px`;
      tip.style.top = `${{y}}px`;
    }}
    function hideTooltip() {{
      const tip = document.getElementById("issueTooltip");
      if (tip) tip.classList.remove("visible");
    }}

    function bindEvents(sim) {{
      document.querySelectorAll("[data-key]").forEach(el => {{
        const key = el.getAttribute("data-key");
        el.addEventListener("click", () => openDrawer(key, sim));
        el.addEventListener("mouseenter", ev => showTooltip(key, sim, ev));
        el.addEventListener("mousemove", ev => positionTooltip(ev));
        el.addEventListener("mouseleave", hideTooltip);
      }});
      const calPrev = document.getElementById("calPrevBtn");
      if (calPrev) {{
        calPrev.addEventListener("click", () => {{
          const [y, m] = state.calMonth.split("-").map(Number);
          state.calMonth = toIso(new Date(Date.UTC(y, m - 2, 1))).slice(0, 7);
          render();
        }});
        document.getElementById("calNextBtn").addEventListener("click", () => {{
          const [y, m] = state.calMonth.split("-").map(Number);
          state.calMonth = toIso(new Date(Date.UTC(y, m, 1))).slice(0, 7);
          render();
        }});
        document.querySelectorAll("[data-cal-month]").forEach(btn => btn.addEventListener("click", () => {{
          state.calMonth = btn.getAttribute("data-cal-month");
          render();
        }}));
      }}
      document.querySelectorAll("[data-move]").forEach(btn => btn.addEventListener("click", () => {{
        const key = btn.getAttribute("data-move");
        const dir = Number(btn.getAttribute("data-dir"));
        if (state.manualOrder.length === 0) state.manualOrder = sim.items.filter(i => i.dateSource !== "unscheduled").sort((a, b) => (a.queueOrder || 0) - (b.queueOrder || 0)).map(i => i.key);
        const idx = state.manualOrder.indexOf(key);
        const swapIdx = idx + dir;
        if (idx >= 0 && swapIdx >= 0 && swapIdx < state.manualOrder.length) {{
          const copy = [...state.manualOrder];
          [copy[idx], copy[swapIdx]] = [copy[swapIdx], copy[idx]];
          state.manualOrder = copy;
          render();
        }}
      }}));
      document.querySelectorAll("[data-prio]").forEach(sel => sel.addEventListener("change", () => {{
        state.prioOverrides[sel.getAttribute("data-prio")] = sel.value;
        render();
      }}));
      const fSearch = document.getElementById("fSearch");
      if (fSearch) {{
        fSearch.addEventListener("input", e => {{ state.search = e.target.value; render(); }});
        document.getElementById("fObj").addEventListener("change", e => {{ state.objFilter = e.target.value; render(); }});
        document.getElementById("fSat").addEventListener("change", e => {{ state.satFilter = e.target.value; render(); }});
        document.getElementById("fSrc").addEventListener("change", e => {{ state.srcFilter = e.target.value; render(); }});
        document.getElementById("fCp").addEventListener("change", e => {{ state.cpOnly = e.target.checked; render(); }});
        document.getElementById("fDrift").addEventListener("change", e => {{ state.driftOnly = e.target.checked; render(); }});
      }}
    }}

    document.getElementById("schedModeSel").addEventListener("change", e => {{ state.mode = e.target.value; render(); }});
    document.getElementById("toggleEmptySats").addEventListener("click", () => {{ state.showEmptySats = !state.showEmptySats; render(); }});
    document.getElementById("resetWhatIf").addEventListener("click", () => {{
      state.manualOrder = (DATA.schedulingOrder || []).map(x => `${{x.satellite}}#${{x.issueId}}`);
      state.prioOverrides = {{}};
      state.mode = (DATA.scheduling && DATA.scheduling.mode) || "serial";
      document.getElementById("schedModeSel").value = state.mode;
      render();
    }});
    document.getElementById("langBtn").addEventListener("click", () => {{ state.lang = state.lang === "en" ? "pt-BR" : "en"; document.getElementById("langBtn").textContent = state.lang === "en" ? "PT-BR" : "EN"; render(); }});
    document.getElementById("themeBtn").addEventListener("click", () => {{ state.theme = state.theme === "dark" ? "light" : "dark"; document.documentElement.setAttribute("data-theme", state.theme); document.getElementById("themeBtn").textContent = state.theme === "dark" ? "Light" : "Dark"; }});
    document.querySelectorAll("[data-view]").forEach(btn => btn.addEventListener("click", () => {{ state.view = btn.getAttribute("data-view"); document.querySelectorAll("[data-view]").forEach(b => b.classList.remove("active")); btn.classList.add("active"); render(); }}));
    document.getElementById("grpSat").addEventListener("click", () => {{ state.groupBy = "satellite"; document.getElementById("grpSat").classList.add("active"); document.getElementById("grpObj").classList.remove("active"); render(); }});
    document.getElementById("grpObj").addEventListener("click", () => {{ state.groupBy = "objective"; document.getElementById("grpObj").classList.add("active"); document.getElementById("grpSat").classList.remove("active"); render(); }});
    document.getElementById("drwClose").addEventListener("click", () => document.getElementById("drawerBackdrop").classList.remove("open"));
    document.getElementById("drawerBackdrop").addEventListener("click", e => {{ if (e.target.id === "drawerBackdrop") document.getElementById("drawerBackdrop").classList.remove("open"); }});
    window.addEventListener("resize", () => {{ if (state.view === "macro") drawArrows(); }});
    render();
  </script>
</body>
</html>
"""
