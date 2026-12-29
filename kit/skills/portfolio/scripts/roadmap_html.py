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
    """Render standalone interactive Dual-View Portfolio Roadmap HTML with Executive Summary, Calendar Zoom & What-If."""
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
            "team": sdata.get("team") or [],
        }

    limits = ((project_config or {}).get("portfolio") or {}).get("resourceLimits") or {}
    payload = {
        "capturedAt": cpm_result.get("capturedAt", ""),
        "referenceDate": cpm_result.get("referenceDate", min_d.isoformat()),
        "hub": cpm_result.get("hub", "portfolio-hub"),
        "scheduling": cpm_result.get("scheduling") or {
            "mode": "per-assignee",
            "workdaysOnly": True,
            "defaultDays": 3,
            "bugSlotDays": 1,
            "atRiskSlackDays": 2,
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
        "objectivesSummary": cpm_result.get("objectivesSummary", []),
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
    .exec-section {{ margin-bottom: 14px; }}
    .exec-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(310px, 1fr)); gap: 10px; }}
    .exec-card {{ background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 12px 14px; box-shadow: var(--shadow); display: flex; flex-direction: column; gap: 6px; }}
    .exec-card.delayed {{ border-color: rgba(239, 68, 68, 0.45); }}
    .exec-card.at_risk {{ border-color: rgba(245, 158, 11, 0.45); }}
    .exec-top {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 8px; }}
    .exec-meta {{ display: flex; justify-content: space-between; align-items: center; gap: 8px; font-size: 12px; color: var(--muted); flex-wrap: wrap; }}
    .kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(175px, 1fr)); gap: 10px; margin-bottom: 14px; }}
    .kpi {{ background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 11px 14px; box-shadow: var(--shadow); }}
    .kpi-val {{ font-size: 20px; font-weight: 750; color: var(--sky); }}
    .kpi-val.cp {{ color: var(--cp); }}
    .kpi-val.warn {{ color: var(--amber); }}
    .kpi-val.err {{ color: var(--red); }}
    .kpi-val.ok {{ color: var(--emerald); }}
    .kpi-lbl {{ font-size: 11.5px; color: var(--muted); margin-top: 2px; }}
    .banners {{ display: flex; flex-direction: column; gap: 8px; margin-bottom: 14px; }}
    .banner {{ display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; padding: 10px 14px; border-radius: 10px; font-size: 13px; border: 1px solid; }}
    .banner.high {{ background: rgba(239, 68, 68, 0.12); border-color: rgba(239, 68, 68, 0.45); }}
    .banner.medium {{ background: rgba(245, 158, 11, 0.12); border-color: rgba(245, 158, 11, 0.45); }}
    .banner.stale {{ background: rgba(56, 189, 248, 0.10); border-color: rgba(56, 189, 248, 0.35); }}
    .pill {{ display: inline-flex; align-items: center; gap: 4px; font-size: 11px; font-weight: 700; padding: 2px 7px; border-radius: 999px; border: 1px solid; white-space: nowrap; }}
    .pill.cp {{ background: var(--cp-bg); color: var(--cp); border-color: rgba(244, 63, 94, 0.45); }}
    .pill.on_track, .pill.live, .pill.slack {{ background: rgba(16, 185, 129, 0.14); color: var(--emerald); border-color: rgba(16, 185, 129, 0.4); }}
    .pill.at_risk, .pill.cached, .pill.draft, .pill.estimated {{ background: rgba(245, 158, 11, 0.14); color: var(--amber); border-color: rgba(245, 158, 11, 0.4); }}
    .pill.delayed, .pill.bug, .pill.overrun, .pill.high {{ background: rgba(239, 68, 68, 0.16); color: var(--red); border-color: rgba(239, 68, 68, 0.45); }}
    .pill.projected {{ background: rgba(56, 189, 248, 0.12); color: var(--sky); border-color: rgba(56, 189, 248, 0.35); }}
    .pill.post_dev {{ background: rgba(20, 184, 166, 0.14); color: var(--teal); border-color: rgba(20, 184, 166, 0.4); }}
    .pill.paused, .pill.unscheduled, .pill.low {{ background: rgba(148, 163, 184, 0.14); color: var(--muted); border-color: var(--border-strong); }}
    .pill.medium {{ background: rgba(245, 158, 11, 0.16); color: var(--amber); border-color: rgba(245, 158, 11, 0.45); }}
    .board-card {{ background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 14px; box-shadow: var(--shadow); overflow-x: auto; margin-bottom: 14px; }}
    .legend {{ display: flex; flex-wrap: wrap; gap: 14px; align-items: center; margin-bottom: 12px; font-size: 12px; color: var(--muted); }}
    .legend-swatch {{ display: inline-block; width: 22px; height: 10px; border-radius: 4px; vertical-align: middle; margin-right: 5px; }}
    .swatch-solid {{ background: var(--sky); }}
    .swatch-dashed {{ background: repeating-linear-gradient(45deg, var(--amber), var(--amber) 4px, transparent 4px, transparent 8px); border: 1px dashed var(--amber); }}
    .swatch-cp {{ background: var(--cp-bg); border: 2px solid var(--cp); }}
    .swatch-dep {{ background: var(--amber); height: 3px; border-radius: 2px; }}
    .swatch-guardrail {{ border-left: 2px dashed var(--amber); height: 14px; width: 4px; }}
    .gantt-wrap {{ position: relative; min-width: 920px; }}
    .gantt-header {{ display: grid; grid-template-columns: 260px 1fr; border-bottom: 1px solid var(--border-strong); padding-bottom: 6px; margin-bottom: 12px; font-size: 11px; color: var(--muted); font-weight: 700; }}
    .cal-axis-box {{ display: flex; flex-direction: column; gap: 2px; }}
    .cal-months-row {{ position: relative; height: 18px; border-bottom: 1px solid var(--border); }}
    .cal-month-seg {{ position: absolute; top: 0; height: 18px; border-left: 1px solid var(--border-strong); padding-left: 5px; font-size: 10.5px; color: var(--text); text-transform: uppercase; overflow: hidden; white-space: nowrap; }}
    .cal-ticks-row {{ position: relative; height: 18px; }}
    .axis-tick {{ position: absolute; top: 1px; border-left: 1px solid var(--border); padding-left: 3px; font-size: 10px; color: var(--muted); white-space: nowrap; }}
    .swimlane {{ display: grid; grid-template-columns: 260px 1fr; border-bottom: 1px solid var(--border); padding: 12px 0; min-height: 76px; }}
    .swimlane:last-child {{ border-bottom: none; }}
    .lane-meta {{ padding-right: 12px; display: flex; flex-direction: column; justify-content: center; gap: 4px; }}
    .lane-title {{ font-weight: 700; font-size: 13.5px; display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }}
    .lane-sub {{ font-size: 11.5px; color: var(--muted); }}
    .lane-track {{ position: relative; background: repeating-linear-gradient(90deg, transparent, transparent calc(12.5% - 1px), var(--border) calc(12.5% - 1px), var(--border) 12.5%); border-radius: 8px; padding: 10px 0 6px; display: flex; flex-direction: column; gap: 8px; min-height: 46px; }}
    .bar-row {{ position: relative; height: 34px; }}
    .gantt-bar {{ position: absolute; top: 0; height: 34px; min-width: 8px; border-radius: 8px; padding: 0 8px; display: flex; align-items: center; justify-content: space-between; gap: 6px; font-size: 12px; font-weight: 600; cursor: pointer; overflow: hidden; white-space: nowrap; border: 1.5px solid var(--sky); background: rgba(56, 189, 248, 0.16); color: var(--text); z-index: 2; }}
    .gantt-bar.dashed {{ border-style: dashed; border-color: var(--amber); background: repeating-linear-gradient(-45deg, rgba(245, 158, 11, 0.12), rgba(245, 158, 11, 0.12) 6px, rgba(15, 23, 42, 0.15) 6px, rgba(15, 23, 42, 0.15) 12px); }}
    .gantt-bar.bug-bar {{ border-color: var(--red); background: rgba(239, 68, 68, 0.14); }}
    .gantt-bar.post-dev {{ border-color: var(--teal); background: rgba(20, 184, 166, 0.14); border-style: dotted; min-width: 88px; width: auto; max-width: 28%; }}
    .gantt-bar.cp {{ border-color: var(--cp); border-width: 2px; box-shadow: 0 0 0 1px rgba(244, 63, 94, 0.35); }}
    .bar-title {{ overflow: hidden; text-overflow: ellipsis; }}
    .guardrail-line {{ position: absolute; top: 0; bottom: 0; border-left: 2px dashed var(--emerald); z-index: 1; pointer-events: none; }}
    .guardrail-line.at_risk {{ border-left-color: var(--amber); }}
    .guardrail-line.delayed, .guardrail-line.overrun {{ border-left-color: var(--red); }}
    .guardrail-tag {{ position: absolute; top: -15px; transform: translateX(-50%); background: var(--surface-2); border: 1px solid var(--border-strong); border-radius: 6px; padding: 1px 6px; font-size: 10px; font-weight: 700; white-space: nowrap; }}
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
    .cmd-box {{ background: var(--surface-2); border: 1px solid var(--border-strong); border-radius: 8px; padding: 10px 12px; font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 11.5px; overflow-x: auto; white-space: pre-wrap; color: var(--sky); max-height: 240px; }}
    .drawer-backdrop {{ position: fixed; inset: 0; background: rgba(2, 6, 23, 0.55); z-index: 40; display: none; justify-content: flex-end; }}
    .drawer-backdrop.open {{ display: flex; }}
    .drawer {{ width: min(440px, 100vw); height: 100%; background: var(--surface); border-left: 1px solid var(--border-strong); padding: 20px; overflow-y: auto; }}
    .kv-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin: 14px 0; }}
    .kv {{ background: var(--surface-2); border: 1px solid var(--border); border-radius: 8px; padding: 8px 10px; }}
    .kv-k {{ font-size: 11px; color: var(--muted); text-transform: uppercase; }}
    .kv-v {{ font-size: 13px; font-weight: 700; margin-top: 2px; }}
    .muted {{ color: var(--muted); }}
    .issue-tooltip {{ position: fixed; z-index: 60; pointer-events: none; display: none; width: min(360px, 92vw); background: var(--surface); border: 1px solid var(--sky); border-radius: 10px; padding: 10px 12px; box-shadow: var(--shadow); font-size: 12px; color: var(--text); }}
    .issue-tooltip.visible {{ display: block; }}
    .tt-title {{ font-weight: 700; font-size: 12.5px; margin-bottom: 4px; line-height: 1.3; }}
    .tt-meta {{ color: var(--muted); font-size: 11px; margin-bottom: 6px; }}
    .tt-row {{ display: flex; justify-content: space-between; gap: 8px; font-size: 11.5px; padding: 2px 0; border-top: 1px solid var(--border); }}
    .tt-row strong {{ font-weight: 600; text-align: right; }}
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <div>
        <h1 id="hdrTitle">Portfolio Governance Roadmap</h1>
        <div class="subtitle">Hub: {hub_esc} • Snapshot: {cap_esc} • Team-Map Critical Chain • Read-only over satellite SP &amp; dates</div>
      </div>
      <div class="top-actions">
        <select class="ctrl" id="schedModeSel" title="Scheduling Mode">
          <option value="per-assignee">per-assignee (WIP=1)</option>
          <option value="serial">serial (Global WIP=1)</option>
        </select>
        <button class="btn" id="toggleDoneItems">Show completed (0)</button>
        <button class="btn" id="toggleEmptySats">Show empty satellites (0)</button>
        <button class="btn" id="resetWhatIf">Reset What-If</button>
        <button class="btn" id="langBtn">{'EN' if payload['defaultLang'] == 'pt-BR' else 'PT-BR'}</button>
        <button class="btn" id="themeBtn">Light</button>
      </div>
    </header>
    <div class="tabs">
      <button class="btn active" data-view="macro" id="tabMacro">Timeline</button>
      <button class="btn" data-view="detailed" id="tabDetailed">Detailed View</button>
      <button class="btn" data-view="svg" id="tabSvg">Static SVG</button>
      <div class="tabs-spacer"></div>
      <div id="zoomWrap" style="display:flex;align-items:center;gap:4px;">
        <span class="muted" style="font-size:12px;" id="lblZoom">Zoom:</span>
        <button class="btn active" data-zoom="fit" id="zoomFit">Fit</button>
        <button class="btn" data-zoom="day" id="zoomDay">Day</button>
        <button class="btn" data-zoom="week" id="zoomWeek">Week</button>
        <button class="btn" data-zoom="month" id="zoomMonth">Month</button>
      </div>
      <div id="groupToggleWrap" style="display:flex;align-items:center;gap:6px;margin-left:10px;">
        <span class="muted" style="font-size:12px;" id="lblGroupBy">View:</span>
        <button class="btn active" id="grpObj">By Objective</button>
        <button class="btn" id="grpSat">By Project</button>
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
    const POST_DEV_STAGES = new Set(["PreProdValidation","StagingValidation","Done","QA","PreProdBacklog","StagingBacklog","QABacklog"]);
    const DONE_RELEASE_STAGES = new Set(["Done","StagingBacklog","StagingValidation","StagingValidated","PreProdBacklog","PreProdValidation","PreProdValidated","Closed"]);
    const STAGE_RANK = {{
      PreProdValidation: [0, 80], StagingValidation: [0, 70], Done: [0, 65], QA: [0, 60],
      PreProdBacklog: [0, 58], StagingBacklog: [0, 56], QABacklog: [0, 54],
      Development: [0, 50], Prototype: [0, 40], Refin: [1, 20],
      DevBacklog: [1, 10], ProtBacklog: [1, 10], RefinBacklog: [1, 10], Open: [1, 0]
    }};
    const PRIO_RANK = {{ "prio:high": 3, "prio:alta": 3, "prio:medium": 2, "prio:media": 2, "prio:low": 1, "prio:baixa": 1 }};
    const I18N = {{
      en: {{
        title: "Portfolio Governance Roadmap", macro: "Timeline (Objectives & Projects)", detailed: "Detailed View", svg: "Static SVG",
        zoom: "Zoom:", zoomFit: "Fit", zoomDay: "Day", zoomWeek: "Week", zoomMonth: "Month",
        groupBy: "View:", satellite: "By Project", objective: "By Objective",
        execTitle: "Executive Summary by Business Objective",
        on_track: "On Track", at_risk: "At Risk", delayed: "Delayed", paused: "Paused",
        kpiObj: "Business Objectives", kpiCp: "Critical Chain (Workdays / Items)", kpiConf: "Resource Conflicts",
        kpiOverrun: "Delayed Milestones", kpiStale: "Cached Satellites",
        legendSolid: "Frozen SP (baseline/revised)", legendDashed: "Draft / ~est (At Risk)", legendCp: "Critical Chain (Border + CP)", legendDep: "Dependencies (Yellow)", legendGuard: "Objective Milestone",
        unschedTitle: "Paused / Unscheduled Items",
        whatIfTitle: "Interactive Execution Queue",
        exportTitle: "Export Updated objectives.json (1 OK Gate for repo writes)",
        copyBtn: "Copy objectives.json", downloadBtn: "Download objectives.json", copied: "Copied!",
        showEmpty: "Show empty projects", hideEmpty: "Hide empty projects",
        showDone: "Show completed", hideDone: "Hide completed",
        prioTitle: "Strategic Prioritization Dry-Run (1 OK Gate required for --apply)",
        searchPlaceholder: "Search issue, project, resource...", allObjectives: "All Objectives",
        allSatellites: "All Projects", allSources: "All Effort Sources", cpOnly: "Critical Chain Only", driftOnly: "Drift Only",
        ttWindow: "Window", ttEffort: "Effort", ttResource: "Resource", ttGuardrail: "Milestone", ttHint: "Click to open details"
      }},
      "pt-BR": {{
        title: "Roadmap de Governança de Portfólio", macro: "Timeline (Objetivos & Projetos)", detailed: "Visão Detalhada", svg: "SVG Estático",
        zoom: "Zoom:", zoomFit: "Ajustar", zoomDay: "Dia", zoomWeek: "Semana", zoomMonth: "Mês",
        groupBy: "Visão:", satellite: "Por Projeto", objective: "Por Objetivo",
        execTitle: "Resumo Executivo por Objetivo de Negócio",
        on_track: "No Prazo", at_risk: "Em Risco", delayed: "Atrasado", paused: "Pausado",
        kpiObj: "Objetivos de Negócio", kpiCp: "Caminho Crítico (Dias Úteis / Itens)", kpiConf: "Conflitos de Recurso",
        kpiOverrun: "Milestones Atrasados", kpiStale: "Satélites em Cache",
        legendSolid: "SP Congelado (baseline/revised)", legendDashed: "Prévia / ~est (Em Risco)", legendCp: "Caminho Crítico (Borda + CP)", legendDep: "Dependências (Amarelo)", legendGuard: "Milestone do Objetivo",
        unschedTitle: "Itens Pausados / Sem Snapshot",
        whatIfTitle: "Fila Interativa de Execução",
        exportTitle: "Exportar objectives.json Atualizado (1 OK Gate para gravar no repo)",
        copyBtn: "Copiar objectives.json", downloadBtn: "Baixar objectives.json", copied: "Copiado!",
        showEmpty: "Mostrar projetos vazios", hideEmpty: "Ocultar projetos vazios",
        showDone: "Mostrar concluídas", hideDone: "Ocultar concluídas",
        prioTitle: "Simulação de Priorização Estratégica (1 OK Gate para --apply)",
        searchPlaceholder: "Buscar issue, projeto, recurso...", allObjectives: "Todos os Objetivos",
        allSatellites: "Todos os Projetos", allSources: "Todas as Fontes", cpOnly: "Somente Caminho Crítico", driftOnly: "Somente Com Desvio",
        ttWindow: "Janela", ttEffort: "Esforço", ttResource: "Recurso", ttGuardrail: "Milestone", ttHint: "Clique para abrir detalhes"
      }}
    }};

    const state = {{
      view: "macro", groupBy: "objective", zoom: "fit", lang: DATA.defaultLang, theme: "dark",
      mode: (DATA.scheduling && DATA.scheduling.mode) || "per-assignee",
      showEmptySats: false,
      showDoneItems: false,
      objOrder: [...(DATA.objectives || [])].sort((a, b) => (b.weight || 0) - (a.weight || 0)).map(o => o.id),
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
      const out = []; let cur = parseIso(startIso);
      while (out.length < count) {{
        const wd = cur.getUTCDay();
        if (!workdaysOnly || (wd !== 0 && wd !== 6)) out.push(toIso(cur));
        cur = addDays(cur, 1);
      }}
      return out;
    }}
    function workdaysBetween(aIso, bIso, workdaysOnly) {{
      const a = parseIso(aIso), b = parseIso(bIso);
      if (a.getTime() === b.getTime()) return 0;
      const step = b > a ? 1 : -1;
      let cur = new Date(a.getTime()), count = 0;
      while (cur.getTime() !== b.getTime()) {{
        cur = addDays(cur, step);
        const wd = cur.getUTCDay();
        if (!workdaysOnly || (wd !== 0 && wd !== 6)) count += step;
      }}
      return count;
    }}
    function dateToPct(iso, startIso, endIso) {{
      const s = parseIso(startIso).getTime(), e = parseIso(endIso).getTime(), d = parseIso(iso).getTime();
      if (e <= s) return 0;
      return Math.max(0, Math.min(100, ((d - s) / (e - s)) * 100));
    }}

    function resolvePool(satId, raw) {{
      if (raw.resourcePool && raw.resourcePool.length) return [raw.resourcePool, raw.resourceSource || "team-map"];
      if (raw.canonicalAssignees && raw.canonicalAssignees.length) return [raw.canonicalAssignees, "assignee"];
      const team = (DATA.satellites[satId] && DATA.satellites[satId].team) || [];
      const devs = team.filter(m => m && m.id && m.active !== false && (m.roles || []).some(r => String(r).toLowerCase() === "dev")).map(m => String(m.id)).sort();
      if (devs.length === 1) return [devs, "team-map"];
      if (devs.length >= 2) return [devs, "team-map-balanced"];
      return [[`sat:${{satId}}:dev`], "satellite-fallback"];
    }}

    function simulateSchedule() {{
      const origOrder = [...(DATA.objectives || [])].sort((a, b) => (b.weight || 0) - (a.weight || 0)).map(o => o.id);
      const objChanged = JSON.stringify(state.objOrder) !== JSON.stringify(origOrder);
      const hasEdits = objChanged || state.manualOrder.length > 0 || Object.keys(state.prioOverrides).length > 0 || state.mode !== ((DATA.scheduling && DATA.scheduling.mode) || "per-assignee");
      if (!hasEdits && DATA.objectivesSummary && DATA.objectivesSummary.length) {{
        return {{
          items: DATA.items,
          objectivesSummary: DATA.objectivesSummary,
          satelliteOrder: DATA.satelliteOrder || Object.keys(DATA.satellites),
          timelineStart: DATA.timelineStart,
          timelineEnd: DATA.timelineEnd,
          cpDays: DATA.criticalPathDurationDays
        }};
      }}

      const workdaysOnly = DATA.scheduling ? DATA.scheduling.workdaysOnly !== false : true;
      const atRiskDays = Number((DATA.scheduling && DATA.scheduling.atRiskSlackDays) ?? 2);
      const cal = buildCalendar(DATA.referenceDate || DATA.timelineStart, 260, workdaysOnly);
      const dynamicWeight = {{}};
      state.objOrder.forEach((id, idx) => {{ dynamicWeight[id] = (state.objOrder.length - idx) * 100; }});
      const objById = {{}};
      for (const o of DATA.objectives || []) {{
        objById[o.id] = {{ ...o, weight: objChanged ? (dynamicWeight[o.id] ?? o.weight) : o.weight }};
      }}

      const byKey = {{}}, preds = {{}}, chainAdj = {{}}, chainPreds = {{}};
      for (const raw of DATA.items) {{
        if (raw.dateSource === "unscheduled" || raw.isPaused) {{ byKey[raw.key] = {{ ...raw }}; continue; }}
        const effPrio = state.prioOverrides[raw.key] || raw.priority || "prio:low";
        const isPostDev = POST_DEV_STAGES.has(String(raw.stage || ""));
        const [ag, sr] = STAGE_RANK[raw.stage] || [1, 0];
        const [pool, rsrc] = resolvePool(raw.satellite, raw);
        const effWeight = raw.objectiveId && objById[raw.objectiveId] ? Number(objById[raw.objectiveId].weight || 0) : 0;
        byKey[raw.key] = {{
          ...raw,
          priority: effPrio,
          objectiveWeight: effWeight,
          activeGroup: ag,
          activeStageRank: sr,
          priorityRank: PRIO_RANK[String(effPrio).toLowerCase()] || 0,
          durationDays: isPostDev ? 0 : Math.max(1, Number(raw.durationDays || 1)),
          resourcePool: pool,
          resourceSource: rsrc
        }};
        preds[raw.key] = []; chainAdj[raw.key] = []; chainPreds[raw.key] = [];
      }}
      for (const dep of DATA.dependencies || []) {{
        if (byKey[dep.from] && byKey[dep.to] && preds[dep.to]) {{
          preds[dep.to].push(dep.from);
          chainAdj[dep.from].push(dep.to);
          chainPreds[dep.to].push(dep.from);
        }}
      }}

      const orderIdx = Object.fromEntries(state.manualOrder.map((k, idx) => [k, idx]));
      const remaining = new Set(Object.keys(preds));
      let serialCursor = 0, serialLast = null;
      const userUsage = {{}}, lastOnRes = {{}}, seq = [];
      const defaultWip = Number((DATA.resourceLimits && DATA.resourceLimits.defaultWipLimit) || 1);
      const perUser = (DATA.resourceLimits && DATA.resourceLimits.perUser) || {{}};

      const earliestFor = (uid, startFrom, dur) => {{
        const wip = Number(((perUser[uid] || {{}}).wipLimit) || defaultWip);
        const wins = userUsage[uid] || [];
        let s = startFrom;
        while (true) {{
          let clash = false;
          for (let slot = s; slot < s + dur; slot++) {{
            if (wins.filter(([ws, we]) => ws <= slot && slot <= we).length >= wip) {{ clash = true; break; }}
          }}
          if (!clash) return s;
          s++;
        }}
      }};

      while (remaining.size > 0) {{
        const ready = [...remaining].filter(k => (preds[k] || []).every(p => !remaining.has(p)));
        ready.sort((ka, kb) => {{
          const a = byKey[ka], b = byKey[kb];
          if (a.activeGroup !== b.activeGroup) return a.activeGroup - b.activeGroup;
          const ha = ka in orderIdx ? 0 : 1, hb = kb in orderIdx ? 0 : 1;
          if (ha !== hb) return ha - hb;
          if (ha === 0 && orderIdx[ka] !== orderIdx[kb]) return orderIdx[ka] - orderIdx[kb];
          const pa = a.activeGroup === 0 ? -a.activeStageRank : -(a.objectiveWeight || 0);
          const pb = b.activeGroup === 0 ? -b.activeStageRank : -(b.objectiveWeight || 0);
          if (pa !== pb) return pa - pb;
          const sa = a.activeGroup === 0 ? -(a.objectiveWeight || 0) : -a.activeStageRank;
          const sb = b.activeGroup === 0 ? -(b.objectiveWeight || 0) : -b.activeStageRank;
          if (sa !== sb) return sa - sb;
          if (a.priorityRank !== b.priorityRank) return b.priorityRank - a.priorityRank;
          return ka.localeCompare(kb);
        }});
        const pick = ready[0], n = byKey[pick], isZero = n.durationDays === 0, dur = Math.max(1, n.durationDays);
        const predReady = Math.max(0, ...(preds[pick] || []).map(p => Number(byKey[p].ef || 0)));
        let sIdx = predReady, eIdx = predReady;
        if (isZero) {{
          sIdx = predReady; eIdx = predReady;
        }} else if (state.mode === "serial") {{
          sIdx = Math.max(serialCursor, predReady);
          eIdx = sIdx + dur - 1;
          if (sIdx > predReady && serialLast && !chainAdj[serialLast].includes(pick)) {{
            chainAdj[serialLast].push(pick); chainPreds[pick].push(serialLast);
          }}
          serialCursor = eIdx + 1; serialLast = pick;
        }} else {{
          let owners = n.resourcePool;
          if (n.resourceSource === "team-map-balanced" && owners.length >= 2) {{
            const best = [...owners].sort((u1, u2) => earliestFor(u1, predReady, dur) - earliestFor(u2, predReady, dur) || u1.localeCompare(u2))[0];
            owners = [best];
            n.canonicalAssignees = [best];
          }} else {{
            n.canonicalAssignees = [...owners];
          }}
          sIdx = Math.max(...owners.map(u => earliestFor(u, predReady, dur)));
          eIdx = sIdx + dur - 1;
          for (const uid of owners) {{
            const prevK = lastOnRes[uid];
            if (prevK && sIdx >= byKey[prevK].ef && sIdx > predReady && !chainAdj[prevK].includes(pick)) {{
              chainAdj[prevK].push(pick); chainPreds[pick].push(prevK);
            }}
            userUsage[uid] = userUsage[uid] || [];
            userUsage[uid].push([sIdx, eIdx]);
            lastOnRes[uid] = pick;
          }}
        }}
        n.es = sIdx;
        n.ef = isZero ? sIdx : (eIdx + 1);
        n.startDate = cal[Math.min(sIdx, cal.length - 1)];
        n.endDate = cal[Math.min(eIdx, cal.length - 1)];
        n.queueOrder = seq.length + 1;
        seq.push(pick); remaining.delete(pick);
      }}

      const projDur = Math.max(0, ...seq.map(k => byKey[k].ef));
      for (let idx = seq.length - 1; idx >= 0; idx--) {{
        const u = seq[idx], n = byKey[u];
        const lfs = (chainAdj[u] || []).map(v => byKey[v].ls).filter(v => v !== undefined);
        n.lf = lfs.length ? Math.min(...lfs) : projDur;
        n.ls = n.lf - n.durationDays;
        n.slack = n.ls - n.es;
        n.isCriticalPath = projDur > 0 && n.slack === 0 && n.durationDays > 0;
        n.isObjectiveCritical = false;
      }}

      const items = Object.values(byKey);
      const objectivesSummary = state.objOrder.map(oid => objById[oid]).filter(Boolean).map(obj => {{
        const objItems = items.filter(i => i.objectiveId === obj.id);
        const objSched = objItems.filter(i => i.dateSource !== "unscheduled" && i.endDate);
        const objEfMax = Math.max(0, ...objSched.map(i => i.ef || 0));
        if (objEfMax > 0) {{
          const rel = new Set(), stk = objSched.map(i => i.key);
          while (stk.length) {{
            const cur = stk.pop();
            if (rel.has(cur) || !byKey[cur]) continue;
            rel.add(cur);
            (chainPreds[cur] || []).forEach(p => stk.push(p));
          }}
          const ols = {{}};
          for (let idx = seq.length - 1; idx >= 0; idx--) {{
            const u = seq[idx]; if (!rel.has(u)) continue;
            const succs = (chainAdj[u] || []).filter(v => v in ols).map(v => ols[v]);
            const lfU = succs.length ? Math.min(...succs) : objEfMax;
            ols[u] = lfU - byKey[u].durationDays;
            if (byKey[u].objectiveId === obj.id) {{
              byKey[u].objectiveSlack = ols[u] - byKey[u].es;
              byKey[u].isObjectiveCritical = byKey[u].objectiveSlack === 0 && byKey[u].durationDays > 0;
            }}
          }}
        }}
        const rawMs = (obj.milestones && obj.milestones.length) ? obj.milestones : (obj.targetDate ? [{{ id: obj.id, title: obj.title, targetDate: obj.targetDate }}] : []);
        const msEvals = rawMs.map((m, idxM) => {{
          const mItems = (m.items && m.items.length)
            ? objItems.filter(it => m.items.some(r => `${{r.satellite}}#${{r.issueId}}` === it.key))
            : objItems;
          const mSched = mItems.filter(i => i.dateSource !== "unscheduled" && i.endDate);
          const projEnd = mSched.length ? mSched.reduce((mx, i) => i.endDate > mx ? i.endDate : mx, mSched[0].endDate) : null;
          const mUnfrozen = mItems.some(i => (i.effortSource === "draft" || i.effortSource === "default_est") && i.durationDays > 0);
          let vCal = 0, sWd = 0, mStatus = mUnfrozen ? "at_risk" : "on_track";
          if (projEnd && m.targetDate) {{
            vCal = Math.round((parseIso(projEnd) - parseIso(m.targetDate)) / 86400000);
            sWd = workdaysBetween(projEnd, m.targetDate, workdaysOnly);
            mStatus = vCal > 0 ? "delayed" : ((sWd <= atRiskDays || mUnfrozen) ? "at_risk" : "on_track");
          }}
          return {{ id: m.id || `${{obj.id}}-M${{idxM+1}}`, title: m.title || obj.id, targetDate: m.targetDate, projectedDate: projEnd, varianceDays: vCal, slackWorkdays: sWd, hasUnfrozenEstimates: mUnfrozen, status: mStatus }};
        }});
        const hasUnfrozen = objItems.some(i => (i.effortSource === "draft" || i.effortSource === "default_est") && i.durationDays > 0);
        const objStatus = String(obj.status || "active").toLowerCase();
        const health = objStatus === "paused" ? "paused" : (msEvals.some(m => m.status === "delayed") ? "delayed" : ((msEvals.some(m => m.status === "at_risk") || hasUnfrozen) ? "at_risk" : "on_track"));
        const doneItems = objItems.filter(i => POST_DEV_STAGES.has(String(i.stage || ""))).length;
        const remainingSp = objItems.filter(i => !POST_DEV_STAGES.has(String(i.stage || "")) && i.effortSource !== "bug").reduce((s, i) => s + Number(i.spEffective || 0), 0);
        return {{
          id: obj.id, title: obj.title, weight: obj.weight, status: objStatus, health,
          totalItems: objItems.length, doneItems, remainingSp, hasUnfrozenEstimates: hasUnfrozen,
          projectedEndDate: objSched.length ? objSched.reduce((mx, i) => i.endDate > mx ? i.endDate : mx, objSched[0].endDate) : null,
          milestones: msEvals
        }};
      }});

      const schedItems = items.filter(i => i.dateSource !== "unscheduled");
      const satOrder = Object.keys(DATA.satellites).sort((a, b) => {{
        const ia = schedItems.filter(x => x.satellite === a), ib = schedItems.filter(x => x.satellite === b);
        const sa = ia.length ? ia.reduce((m, x) => x.startDate < m ? x.startDate : m, ia[0].startDate) : "9999-12-31";
        const sb = ib.length ? ib.reduce((m, x) => x.startDate < m ? x.startDate : m, ib[0].startDate) : "9999-12-31";
        return sa.localeCompare(sb) || a.localeCompare(b);
      }});
      const minD = schedItems.length ? schedItems.reduce((m, i) => i.startDate < m ? i.startDate : m, schedItems[0].startDate) : DATA.timelineStart;
      const maxBar = schedItems.length ? toIso(addDays(parseIso(schedItems.reduce((m, i) => i.endDate > m ? i.endDate : m, schedItems[0].endDate)), 1)) : DATA.timelineEnd;
      const maxG = objectivesSummary.flatMap(o => o.milestones || []).reduce((m, g) => g.targetDate > m ? g.targetDate : m, maxBar);
      return {{ items, objectivesSummary, satelliteOrder: satOrder, timelineStart: minD, timelineEnd: maxG > maxBar ? maxG : maxBar, cpDays: projDur }};
    }}

    function buildCalendarHeader(startIso, endIso) {{
      const s = parseIso(startIso), e = parseIso(endIso);
      const months = [];
      let mCur = new Date(Date.UTC(s.getUTCFullYear(), s.getUTCMonth(), 1));
      while (mCur < e) {{
        const nextM = new Date(Date.UTC(mCur.getUTCFullYear(), mCur.getUTCMonth() + 1, 1));
        const segStart = mCur < s ? s : mCur;
        const segEnd = nextM > e ? e : nextM;
        const left = dateToPct(toIso(segStart), startIso, endIso);
        const right = dateToPct(toIso(segEnd), startIso, endIso);
        if (right > left) {{
          months.push({{ left, width: right - left, label: toIso(mCur).slice(0, 7) }});
        }}
        mCur = nextM;
      }}
      const totalDays = Math.max(1, Math.round((e - s) / 86400000));
      const step = state.zoom === "day" ? 1 : (state.zoom === "week" ? 3 : Math.max(1, Math.ceil(totalDays / 8)));
      const ticks = [];
      for (let d = 0; d < totalDays; d += step) {{
        const cur = toIso(addDays(s, d));
        const left = dateToPct(cur, startIso, endIso);
        if (left <= 97) ticks.push({{ left, label: `${{cur.slice(8, 10)}}/${{cur.slice(5, 7)}}` }});
      }}
      return `
        <div class="cal-axis-box">
          <div class="cal-months-row">${{months.map(m => `<div class="cal-month-seg" style="left:${{m.left.toFixed(2)}}%;width:${{m.width.toFixed(2)}}%;">${{esc(m.label)}}</div>`).join("")}}</div>
          <div class="cal-ticks-row">${{ticks.map(tk => `<span class="axis-tick" style="left:${{tk.left.toFixed(2)}}%;">${{esc(tk.label)}}</span>`).join("")}}</div>
        </div>`;
    }}

    function render() {{
      const sim = simulateSchedule();
      document.getElementById("hdrTitle").textContent = t("title");
      document.getElementById("tabMacro").textContent = t("macro");
      document.getElementById("tabDetailed").textContent = t("detailed");
      document.getElementById("tabSvg").textContent = t("svg");
      document.getElementById("lblZoom").textContent = t("zoom");
      document.getElementById("zoomFit").textContent = t("zoomFit");
      document.getElementById("zoomDay").textContent = t("zoomDay");
      document.getElementById("zoomWeek").textContent = t("zoomWeek");
      document.getElementById("zoomMonth").textContent = t("zoomMonth");
      document.getElementById("lblGroupBy").textContent = t("groupBy");
      document.getElementById("grpSat").textContent = t("satellite");
      document.getElementById("grpObj").textContent = t("objective");
      document.getElementById("zoomWrap").style.display = state.view === "macro" ? "flex" : "none";
      document.getElementById("groupToggleWrap").style.display = state.view === "macro" ? "flex" : "none";

      const doneCount = sim.items.filter(i => i.dateSource !== "unscheduled" && DONE_RELEASE_STAGES.has(String(i.stage || ""))).length;
      document.getElementById("toggleDoneItems").textContent = `${{state.showDoneItems ? t("hideDone") : t("showDone")}} (${{doneCount}})`;
      const visibleSched = sim.items.filter(i => i.dateSource !== "unscheduled" && (state.showDoneItems || !DONE_RELEASE_STAGES.has(String(i.stage || ""))));
      const emptyCount = Object.keys(DATA.satellites).filter(sid => !visibleSched.some(i => i.satellite === sid)).length;
      document.getElementById("toggleEmptySats").textContent = `${{state.showEmptySats ? t("hideEmpty") : t("showEmpty")}} (${{emptyCount}})`;

      const cpItems = sim.items.filter(i => i.isCriticalPath);
      const unsched = sim.items.filter(i => i.dateSource === "unscheduled");
      const delayedMs = (sim.objectivesSummary || []).flatMap(o => o.milestones || []).filter(m => m.status === "delayed").length;
      const staleSats = Object.entries(DATA.satellites).filter(([, s]) => s.status === "cached");

      let html = `
        <div class="kpis">
          <div class="kpi"><div class="kpi-val">${{DATA.objectives.length}}</div><div class="kpi-lbl">${{t("kpiObj")}}</div></div>
          <div class="kpi"><div class="kpi-val cp">${{sim.cpDays}}d / ${{cpItems.length}}</div><div class="kpi-lbl">${{t("kpiCp")}}</div></div>
          <div class="kpi"><div class="kpi-val ${{delayedMs ? "err" : "ok"}}">${{delayedMs}}</div><div class="kpi-lbl">${{t("kpiOverrun")}}</div></div>
          <div class="kpi"><div class="kpi-val err">${{DATA.conflicts.length}}</div><div class="kpi-lbl">${{t("kpiConf")}}</div></div>
          <div class="kpi"><div class="kpi-val warn">${{staleSats.length}}</div><div class="kpi-lbl">${{t("kpiStale")}}</div></div>
        </div>
        <div class="exec-section">
          <div class="exec-grid">
            ${{(sim.objectivesSummary || []).map((o, idx, arr) => {{
              const nextMs = (o.milestones || [])[0];
              const msLine = nextMs ? `🎯 ${{esc(nextMs.title)}} (${{esc(nextMs.targetDate)}}) → ${{esc(nextMs.projectedDate || "—")}} <span class="pill ${{nextMs.varianceDays > 0 ? "delayed" : "on_track"}}">${{nextMs.varianceDays > 0 ? "+" : ""}}${{nextMs.varianceDays}}d</span>` : "—";
              return `
                <div class="exec-card ${{esc(o.health)}}">
                  <div class="exec-top">
                    <div><strong>${{esc(o.id)}}: ${{esc(o.title)}}</strong></div>
                    <div style="display:flex;gap:4px;align-items:center;">
                      <span class="pill ${{esc(o.health)}}">${{esc(t(o.health))}}</span>
                      <button class="btn" data-obj-move="${{esc(o.id)}}" data-dir="-1" ${{idx === 0 ? "disabled" : ""}}>↑</button>
                      <button class="btn" data-obj-move="${{esc(o.id)}}" data-dir="1" ${{idx === arr.length - 1 ? "disabled" : ""}}>↓</button>
                    </div>
                  </div>
                  <div class="exec-meta">
                    <span>${{o.doneItems}}/${{o.totalItems}} done • ${{o.remainingSp}} SP left ${{o.hasUnfrozenEstimates ? '• <span class="pill at_risk">draft</span>' : ''}}</span>
                    <span>${{msLine}}</span>
                  </div>
                </div>`;
            }}).join("")}}
          </div>
        </div>
        <div class="banners">
          ${{DATA.conflicts.map(c => `<div class="banner ${{esc(c.severity.toLowerCase())}}"><div><span class="pill ${{esc(c.severity.toLowerCase())}}">${{esc(c.severity)}}</span> <strong>${{esc(c.userId)}}</strong> — ${{c.items.map(x => esc(x.key)).join(", ")}} <span class="muted">(${{esc(c.overlapStart)}} → ${{esc(c.overlapEnd)}}, ${{c.activeCount}}/${{c.wipLimit}} WIP)</span></div></div>`).join("")}}
          ${{staleSats.map(([id, s]) => `<div class="banner stale"><div><span class="pill cached">cached</span> <strong>${{esc(s.name)}} (${{esc(id)}})</strong>: ${{esc(s.staleWarning)}}</div></div>`).join("")}}
        </div>`;

      if (state.view === "macro") html += renderMacro(sim, unsched);
      else if (state.view === "detailed") html += renderDetailed(sim);
      else html += `<div class="board-card">${{DATA.svgPreview || "<div class='muted'>No SVG</div>"}}</div>`;

      document.getElementById("mainContent").innerHTML = html;
      hideTooltip();
      bindEvents(sim);
      if (state.view === "macro") drawArrows();
    }}

    function renderMacro(sim, unsched) {{
      const scheduled = sim.items.filter(i => i.dateSource !== "unscheduled" && (state.showDoneItems || !DONE_RELEASE_STAGES.has(String(i.stage || ""))));
      const totalDays = Math.max(1, Math.round((parseIso(sim.timelineEnd) - parseIso(sim.timelineStart)) / 86400000));
      const pxPerDay = {{ fit: 0, day: 44, week: 18, month: 7 }}[state.zoom] || 0;
      const ganttStyle = pxPerDay > 0 ? `width:${{Math.max(920, 260 + totalDays * pxPerDay)}}px;` : `width:100%;`;

      const groups = state.groupBy === "objective"
        ? (sim.objectivesSummary || []).map(o => ({{
            id: o.id,
            title: `${{o.id}}: ${{o.title}}`,
            badge: `<span class="pill ${{esc(o.health)}}">${{esc(t(o.health))}}</span>`,
            sub: `${{o.doneItems}}/${{o.totalItems}} • ${{o.remainingSp}} SP`,
            milestones: o.milestones || [],
            items: scheduled.filter(i => i.objectiveId === o.id).sort((a, b) => (a.queueOrder || 0) - (b.queueOrder || 0))
          }})).filter(g => g.items.length > 0)
        : sim.satelliteOrder.map(id => {{
            const sat = DATA.satellites[id] || {{ name: id, status: "live", velocitySpPerWeek: 8 }};
            const satItems = scheduled.filter(i => i.satellite === id).sort((a, b) => (a.queueOrder || 0) - (b.queueOrder || 0));
            return {{ id, title: sat.name, badge: `<span class="pill ${{esc(sat.status)}}">${{esc(sat.status)}}</span>`, sub: `${{sat.velocitySpPerWeek}} SP/wk • ${{satItems.length}} item(s)`, milestones: [], items: satItems }};
          }}).filter(g => state.showEmptySats || g.items.length > 0);

      const exportPayload = JSON.stringify({{
        ...({{ schemaVersion: 1 }}),
        objectives: state.objOrder.map((oid, idx) => {{
          const orig = (DATA.objectives || []).find(o => o.id === oid);
          return orig ? {{ ...orig, weight: (state.objOrder.length - idx) * 100 }} : null;
        }}).filter(Boolean),
        dependencies: (DATA.dependencies || []).map(d => ({{ from: {{ satellite: d.from.split("#")[0], issueId: Number(d.from.split("#")[1]) || d.from.split("#")[1] }}, to: {{ satellite: d.to.split("#")[0], issueId: Number(d.to.split("#")[1]) || d.to.split("#")[1] }}, type: d.type || "blocks", note: d.note || "" }}))
      }}, null, 2);

      return `
        <div class="board-card">
          <div class="legend">
            <span><span class="legend-swatch swatch-solid"></span>${{t("legendSolid")}}</span>
            <span><span class="legend-swatch swatch-dashed"></span>${{t("legendDashed")}}</span>
            <span><span class="legend-swatch swatch-cp"></span>${{t("legendCp")}}</span>
            <span><span class="legend-swatch swatch-dep"></span>${{t("legendDep")}}</span>
            <span><span class="legend-swatch swatch-guardrail"></span>${{t("legendGuard")}}</span>
          </div>
          <div class="gantt-wrap" id="ganttWrap" style="${{ganttStyle}}">
            <svg class="dep-overlay" id="depOverlay"></svg>
            <div class="gantt-header">
              <div>${{state.groupBy === "objective" ? t("objective") : t("satellite")}}</div>
              ${{buildCalendarHeader(sim.timelineStart, sim.timelineEnd)}}
            </div>
            ${{groups.map(g => `
              <div class="swimlane">
                <div class="lane-meta"><div class="lane-title">${{esc(g.title)}} ${{g.badge}}</div><div class="lane-sub">${{esc(g.sub)}}</div></div>
                <div class="lane-track">
                  ${{(g.milestones || []).map(m => `<div class="guardrail-line ${{esc(m.status)}}" style="left:${{dateToPct(m.targetDate, sim.timelineStart, sim.timelineEnd).toFixed(2)}}%;"><span class="guardrail-tag">🎯 ${{esc(m.title)}} (${{esc(m.targetDate.slice(5))}})</span></div>`).join("")}}
                  ${{g.items.length ? g.items.map(item => {{
                    const isPostDev = item.dateSource === "post_dev" || Number(item.durationDays || 0) === 0;
                    const left = dateToPct(item.startDate, sim.timelineStart, sim.timelineEnd);
                    const endPlusOne = toIso(addDays(parseIso(item.endDate), 1));
                    const right = dateToPct(endPlusOne, sim.timelineStart, sim.timelineEnd);
                    const widthStyle = isPostDev ? "" : `width:${{Math.max(0.6, right - left).toFixed(2)}}%;`;
                    const isDashed = !isPostDev && (item.barStyle === "dashed" || item.dateSource === "draft" || item.dateSource === "estimated");
                    const isBug = item.effortSource === "bug";
                    const isCp = state.groupBy === "objective" ? Boolean(item.isObjectiveCritical) : Boolean(item.isCriticalPath);
                    const ePill = isPostDev ? `<span class="pill post_dev">0d • ${{esc(item.stage || "post-Dev")}}</span>` : (isBug ? '<span class="pill bug">bug</span>' : (item.effortSource === "default_est" ? '<span class="pill estimated">~est</span>' : (item.effortSource === "draft" ? '<span class="pill draft">draft</span>' : '')));
                    return `<div class="bar-row"><div class="gantt-bar ${{isDashed ? "dashed" : ""}} ${{isBug ? "bug-bar" : ""}} ${{isPostDev ? "post-dev" : ""}} ${{isCp ? "cp" : ""}}" data-key="${{esc(item.key)}}" style="left:${{left.toFixed(2)}}%;${{widthStyle}}"><span class="bar-title">#${{esc(item.id)}} ${{esc(item.title)}}</span><span>${{ePill}} ${{isCp ? '<span class="pill cp">CP</span>' : ''}}</span></div></div>`;
                  }}).join("") : `<div class="muted" style="font-size:12px;padding:8px 12px;">No scheduled items in this lane.</div>`}}
                </div>
              </div>`).join("")}}
          </div>
        </div>
        <div class="whatif-grid">
          <div class="board-card">
            <h3 style="margin:0 0 10px;font-size:14px;">${{t("whatIfTitle")}}</h3>
            <table>
              <thead><tr><th>#</th><th>Item</th><th>Objective</th><th>Resource</th><th>Window</th><th>Effort</th></tr></thead>
              <tbody>
                ${{scheduled.sort((a, b) => (a.queueOrder || 0) - (b.queueOrder || 0)).map(it => `
                  <tr class="clickable" data-key="${{esc(it.key)}}">
                    <td><strong>${{it.queueOrder || "—"}}</strong></td>
                    <td><code>${{esc(it.key)}}</code><br/><span>${{esc(it.title)}}</span></td>
                    <td>${{esc(it.objectiveId || "—")}}</td>
                    <td>${{esc((it.canonicalAssignees || []).join(", ") || "—")}} <span class="muted" style="font-size:10.5px;">(${{esc(it.resourceSource || "—")}})</span></td>
                    <td>${{esc(it.startDate.slice(5))}} → ${{esc(it.endDate.slice(5))}} (${{it.durationDays}}d)</td>
                    <td>${{it.spEffective ?? "—"}} SP <span class="pill ${{esc(it.effortSource || "unscheduled")}}">${{esc(it.effortSource === "default_est" ? "~est" : (it.effortSource || "none"))}}</span></td>
                  </tr>`).join("")}}
              </tbody>
            </table>
          </div>
          <div class="board-card">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:8px;flex-wrap:wrap;">
              <h3 style="margin:0;font-size:14px;">${{t("exportTitle")}}</h3>
              <div style="display:flex;gap:6px;">
                <button class="btn" id="copyObjBtn">${{t("copyBtn")}}</button>
                <button class="btn" id="dlObjBtn">${{t("downloadBtn")}}</button>
              </div>
            </div>
            <div class="cmd-box" id="exportObjBox">${{esc(exportPayload)}}</div>
          </div>
        </div>
        ${{unsched.length ? `<div class="tray"><div class="tray-title">⚠ ${{t("unschedTitle")}}</div><div class="tray-grid">${{unsched.map(u => `<div class="tray-chip" data-key="${{esc(u.key)}}"><code>${{esc(u.key)}}</code><span>${{esc(u.title)}}</span><span class="pill paused">${{esc(u.effortSource || u.stage || "unscheduled")}}</span></div>`).join("")}}</div></div>` : ""}}`;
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
        <table><thead><tr><th>Queue</th><th>Item</th><th>Objective</th><th>Stage / Priority</th><th>Window &amp; Effort</th><th>Resource</th><th>Slack / CP</th><th>Drift</th></tr></thead>
        <tbody>${{filtered.map(i => `
          <tr class="clickable" data-key="${{esc(i.key)}}">
            <td><strong>${{i.queueOrder || "—"}}</strong></td>
            <td><code>${{esc(i.key)}}</code><br/><span>${{esc(i.title)}}</span></td>
            <td>${{esc(i.objectiveId || "—")}}</td>
            <td>${{esc(i.stage || "—")}} <span class="pill ${{esc((i.priority||"prio:low").split(":")[1]||"low")}}">${{esc(i.priority||"—")}}</span></td>
            <td>${{i.startDate ? `${{esc(i.startDate)}} → ${{esc(i.endDate)}}` : "—"}} <span class="pill ${{esc(i.effortSource || "unscheduled")}}">${{esc(i.effortSource === "default_est" ? "~est" : (i.effortSource || "none"))}}</span></td>
            <td>${{esc((i.canonicalAssignees||[]).join(", ") || "—")}} <span class="muted" style="font-size:10.5px;">(${{esc(i.resourceSource || "—")}})</span></td>
            <td>${{i.slack !== null ? `${{i.slack}}d` : "—"}} ${{i.isCriticalPath ? '<span class="pill cp">CP</span>' : ''}}</td>
            <td>${{i.driftDays ? `${{i.driftDays > 0 ? "+" : ""}}${{i.driftDays}}d` : "0d"}}</td>
          </tr>`).join("")}}</tbody></table>
        ${{DATA.mutations.length ? `<div class="prio-panel"><div style="font-weight:700;margin-bottom:8px;">${{t("prioTitle")}}</div><div class="cmd-box">${{DATA.mutations.map(m => esc(m.commandText)).join("\\n")}}</div></div>` : ""}}`;
    }}

    function drawArrows() {{
      const wrap = document.getElementById("ganttWrap"), svg = document.getElementById("depOverlay");
      if (!wrap || !svg) return;
      const wRect = wrap.getBoundingClientRect();
      svg.setAttribute("viewBox", `0 0 ${{wRect.width}} ${{wRect.height}}`);
      let paths = '<defs><marker id="arrow-dep" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 1 L 10 5 L 0 9 z" fill="#F59E0B"/></marker></defs>';
      for (const dep of DATA.dependencies) {{
        const fromEl = wrap.querySelector(`[data-key="${{dep.from}}"]`), toEl = wrap.querySelector(`[data-key="${{dep.to}}"]`);
        if (!fromEl || !toEl) continue;
        const r1 = fromEl.getBoundingClientRect(), r2 = toEl.getBoundingClientRect();
        const x1 = r1.right - wRect.left, y1 = r1.top + r1.height / 2 - wRect.top, x2 = r2.left - wRect.left, y2 = r2.top + r2.height / 2 - wRect.top;
        const cx = (x1 + x2) / 2;
        paths += `<path d="M ${{x1}} ${{y1}} C ${{cx}} ${{y1}}, ${{cx}} ${{y2}}, ${{x2}} ${{y2}}" fill="none" stroke="#F59E0B" stroke-width="1.8" stroke-opacity="0.9" marker-end="url(#arrow-dep)" />`;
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
        <div class="kv"><div class="kv-k">Resource</div><div class="kv-v">${{esc((item.canonicalAssignees || []).join(", ") || "—")}} (${{esc(item.resourceSource || "—")}})</div></div>
        <div class="kv"><div class="kv-k">Critical Chain</div><div class="kv-v">Slack: ${{item.slack ?? "—"}}d ${{item.isCriticalPath ? "• Portfolio CP" : ""}} ${{item.isObjectiveCritical ? "• Objective CP" : ""}}</div></div>`;
      const related = DATA.dependencies.filter(d => d.from === key || d.to === key);
      document.getElementById("drwDeps").innerHTML = `<div style="font-weight:700;font-size:13px;margin-bottom:6px;">Dependencies</div>${{related.length ? related.map(d => `<div class="muted" style="font-size:12px;"><code>${{esc(d.from)}}</code> → <code>${{esc(d.to)}}</code></div>`).join("") : '<div class="muted" style="font-size:12px;">None</div>'}}`;
      document.getElementById("drawerBackdrop").classList.add("open");
    }}

    function showTooltip(key, sim, ev) {{
      const tip = document.getElementById("issueTooltip");
      const item = (sim ? sim.items : DATA.items).find(i => i.key === key);
      if (!tip || !item) return;
      const sat = DATA.satellites[item.satellite] || {{ name: item.satellite }};
      const effText = item.effortSource === "post_dev"
        ? `0d (${{item.stage || "post-Dev"}})`
        : (item.effortSource === "bug" ? `0 SP (bug • ${{item.durationDays}}d)` : (item.effortSource === "default_est" ? `~est (${{item.durationDays}}d)` : `${{item.spEffective ?? "—"}} SP (${{item.effortSource || "none"}} • ${{item.durationDays}}d)`));
      const tight = item.tightestGuardrail;
      const guardText = tight ? `${{tight.label}} (${{tight.targetDate}}): ${{tight.varianceDays > 0 ? "+" : ""}}${{tight.varianceDays}}d` : "—";
      tip.innerHTML = `
        <div class="tt-title"><code>${{esc(item.key)}}</code> — ${{esc(item.title)}}</div>
        <div class="tt-meta">${{esc(sat.name)}} • ${{esc(item.objectiveId || "No objective")}} • ${{esc(item.stage || "—")}} • ${{esc(item.priority || "—")}}</div>
        <div class="tt-row"><span>${{t("ttWindow")}}</span><strong>${{item.startDate ? `${{esc(item.startDate)}} → ${{esc(item.endDate)}}` : "Unscheduled"}}</strong></div>
        <div class="tt-row"><span>${{t("ttEffort")}}</span><strong>${{esc(effText)}}</strong></div>
        <div class="tt-row"><span>${{t("ttResource")}}</span><strong>${{esc((item.canonicalAssignees || []).join(", ") || "—")}} (${{esc(item.resourceSource || "—")}})</strong></div>
        <div class="tt-row"><span>${{t("ttGuardrail")}}</span><strong>${{esc(guardText)}}</strong></div>
        <div class="muted" style="font-size:10.5px;margin-top:6px;">${{t("ttHint")}}</div>`;
      tip.classList.add("visible");
      positionTooltip(ev);
    }}
    function positionTooltip(ev) {{
      const tip = document.getElementById("issueTooltip");
      if (!tip || !tip.classList.contains("visible")) return;
      const pad = 14, rect = tip.getBoundingClientRect();
      let x = ev.clientX + pad, y = ev.clientY + pad;
      if (x + rect.width > window.innerWidth - 8) x = Math.max(8, ev.clientX - rect.width - pad);
      if (y + rect.height > window.innerHeight - 8) y = Math.max(8, ev.clientY - rect.height - pad);
      tip.style.left = `${{x}}px`; tip.style.top = `${{y}}px`;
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
      document.querySelectorAll("[data-obj-move]").forEach(btn => btn.addEventListener("click", () => {{
        const oid = btn.getAttribute("data-obj-move");
        const dir = Number(btn.getAttribute("data-dir"));
        const idx = state.objOrder.indexOf(oid), swap = idx + dir;
        if (idx >= 0 && swap >= 0 && swap < state.objOrder.length) {{
          const copy = [...state.objOrder];
          [copy[idx], copy[swap]] = [copy[swap], copy[idx]];
          state.objOrder = copy;
          render();
        }}
      }}));
      const copyBtn = document.getElementById("copyObjBtn");
      if (copyBtn) copyBtn.addEventListener("click", () => {{
        const txt = document.getElementById("exportObjBox").textContent;
        if (navigator.clipboard) navigator.clipboard.writeText(txt);
        copyBtn.textContent = t("copied");
        setTimeout(() => {{ copyBtn.textContent = t("copyBtn"); }}, 1500);
      }});
      const dlBtn = document.getElementById("dlObjBtn");
      if (dlBtn) dlBtn.addEventListener("click", () => {{
        const txt = document.getElementById("exportObjBox").textContent;
        const blob = new Blob([txt + "\\n"], {{ type: "application/json" }});
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob); a.download = "objectives.json"; a.click();
      }});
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
    document.getElementById("toggleDoneItems").addEventListener("click", () => {{ state.showDoneItems = !state.showDoneItems; render(); }});
    document.getElementById("toggleEmptySats").addEventListener("click", () => {{ state.showEmptySats = !state.showEmptySats; render(); }});
    document.getElementById("resetWhatIf").addEventListener("click", () => {{
      state.objOrder = [...(DATA.objectives || [])].sort((a, b) => (b.weight || 0) - (a.weight || 0)).map(o => o.id);
      state.manualOrder = (DATA.schedulingOrder || []).map(x => `${{x.satellite}}#${{x.issueId}}`);
      state.prioOverrides = {{}};
      state.mode = (DATA.scheduling && DATA.scheduling.mode) || "per-assignee";
      document.getElementById("schedModeSel").value = state.mode;
      render();
    }});
    document.getElementById("langBtn").addEventListener("click", () => {{ state.lang = state.lang === "en" ? "pt-BR" : "en"; document.getElementById("langBtn").textContent = state.lang === "en" ? "PT-BR" : "EN"; render(); }});
    document.getElementById("themeBtn").addEventListener("click", () => {{ state.theme = state.theme === "dark" ? "light" : "dark"; document.documentElement.setAttribute("data-theme", state.theme); document.getElementById("themeBtn").textContent = state.theme === "dark" ? "Light" : "Dark"; }});
    document.querySelectorAll("[data-view]").forEach(btn => btn.addEventListener("click", () => {{ state.view = btn.getAttribute("data-view"); document.querySelectorAll("[data-view]").forEach(b => b.classList.remove("active")); btn.classList.add("active"); render(); }}));
    document.querySelectorAll("[data-zoom]").forEach(btn => btn.addEventListener("click", () => {{ state.zoom = btn.getAttribute("data-zoom"); document.querySelectorAll("[data-zoom]").forEach(b => b.classList.remove("active")); btn.classList.add("active"); render(); }}));
    document.getElementById("grpObj").addEventListener("click", () => {{ state.groupBy = "objective"; document.getElementById("grpObj").classList.add("active"); document.getElementById("grpSat").classList.remove("active"); render(); }});
    document.getElementById("grpSat").addEventListener("click", () => {{ state.groupBy = "satellite"; document.getElementById("grpSat").classList.add("active"); document.getElementById("grpObj").classList.remove("active"); render(); }});
    document.getElementById("drwClose").addEventListener("click", () => document.getElementById("drawerBackdrop").classList.remove("open"));
    document.getElementById("drawerBackdrop").addEventListener("click", e => {{ if (e.target.id === "drawerBackdrop") document.getElementById("drawerBackdrop").classList.remove("open"); }});
    window.addEventListener("resize", () => {{ if (state.view === "macro") drawArrows(); }});
    render();
  </script>
</body>
</html>
"""
