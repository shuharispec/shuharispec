#!/usr/bin/env python3
"""Standalone zero-dependency Dual-View HTML roadmap generator for /portfolio roadmap."""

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
) -> str:
    """Render standalone interactive Dual-View Portfolio Roadmap HTML."""
    items = cpm_result.get("items", [])
    scheduled = [i for i in items if i.get("dateSource") != "unscheduled" and i.get("startDate") and i.get("endDate")]
    if scheduled:
        min_d = min(date.fromisoformat(i["startDate"][:10]) for i in scheduled)
        max_d = max(date.fromisoformat(i["endDate"][:10]) for i in scheduled)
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
    for sid, sdata in (snapshot_data.get("satellites") or {}).items():
        satellites_meta[sid] = {
            "name": sdata.get("name") or sid,
            "status": sdata.get("status", "live"),
            "staleWarning": sdata.get("staleWarning"),
            "velocitySpPerWeek": sdata.get("velocitySpPerWeek") or "—",
        }

    payload = {
        "capturedAt": cpm_result.get("capturedAt", ""),
        "hub": cpm_result.get("hub", "portfolio-hub"),
        "timelineStart": min_d.isoformat(),
        "timelineEnd": max_d.isoformat(),
        "criticalPathDurationDays": cpm_result.get("criticalPathDurationDays", 0),
        "objectives": objectives_data.get("objectives", []),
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
    .btn {{ background: var(--surface); color: var(--text); border: 1px solid var(--border-strong); border-radius: 8px; padding: 6px 11px; font-size: 12px; font-weight: 600; cursor: pointer; }}
    .btn:hover {{ border-color: var(--sky); background: var(--surface-2); }}
    .btn.active {{ background: rgba(56, 189, 248, 0.16); border-color: var(--sky); color: var(--sky); }}
    .tabs {{ display: flex; gap: 6px; flex-wrap: wrap; align-items: center; background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 8px 12px; margin-bottom: 14px; }}
    .tabs-spacer {{ flex: 1; }}
    .kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(175px, 1fr)); gap: 12px; margin-bottom: 14px; }}
    .kpi {{ background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 13px 15px; box-shadow: var(--shadow); }}
    .kpi-val {{ font-size: 24px; font-weight: 750; color: var(--sky); }}
    .kpi-val.cp {{ color: var(--cp); }}
    .kpi-val.warn {{ color: var(--amber); }}
    .kpi-val.err {{ color: var(--red); }}
    .kpi-lbl {{ font-size: 12px; color: var(--muted); margin-top: 2px; }}
    .banners {{ display: flex; flex-direction: column; gap: 8px; margin-bottom: 14px; }}
    .banner {{ display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; padding: 11px 14px; border-radius: 10px; font-size: 13px; border: 1px solid; }}
    .banner.high {{ background: rgba(239, 68, 68, 0.12); border-color: rgba(239, 68, 68, 0.45); }}
    .banner.medium {{ background: rgba(245, 158, 11, 0.12); border-color: rgba(245, 158, 11, 0.45); }}
    .banner.stale {{ background: rgba(56, 189, 248, 0.10); border-color: rgba(56, 189, 248, 0.35); }}
    .pill {{ display: inline-flex; align-items: center; gap: 4px; font-size: 11px; font-weight: 700; padding: 2px 8px; border-radius: 999px; border: 1px solid; white-space: nowrap; }}
    .pill.cp {{ background: var(--cp-bg); color: var(--cp); border-color: rgba(244, 63, 94, 0.45); }}
    .pill.live {{ background: rgba(16, 185, 129, 0.14); color: var(--emerald); border-color: rgba(16, 185, 129, 0.35); }}
    .pill.cached {{ background: rgba(245, 158, 11, 0.14); color: var(--amber); border-color: rgba(245, 158, 11, 0.4); }}
    .pill.projected {{ background: rgba(56, 189, 248, 0.12); color: var(--sky); border-color: rgba(56, 189, 248, 0.35); }}
    .pill.dated {{ background: rgba(16, 185, 129, 0.12); color: var(--emerald); border-color: rgba(16, 185, 129, 0.3); }}
    .pill.unscheduled {{ background: rgba(148, 163, 184, 0.14); color: var(--muted); border-color: var(--border-strong); }}
    .pill.high {{ background: rgba(239, 68, 68, 0.16); color: var(--red); border-color: rgba(239, 68, 68, 0.45); }}
    .pill.medium {{ background: rgba(245, 158, 11, 0.16); color: var(--amber); border-color: rgba(245, 158, 11, 0.45); }}
    .pill.low {{ background: rgba(148, 163, 184, 0.14); color: var(--muted); border-color: var(--border-strong); }}
    .board-card {{ background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 14px; box-shadow: var(--shadow); overflow-x: auto; }}
    .legend {{ display: flex; flex-wrap: wrap; gap: 14px; align-items: center; margin-bottom: 12px; font-size: 12px; color: var(--muted); }}
    .legend-swatch {{ display: inline-block; width: 22px; height: 10px; border-radius: 4px; vertical-align: middle; margin-right: 5px; }}
    .swatch-dated {{ background: var(--sky); }}
    .swatch-projected {{ background: repeating-linear-gradient(45deg, var(--sky), var(--sky) 4px, transparent 4px, transparent 8px); border: 1px dashed var(--sky); }}
    .swatch-cp {{ background: var(--cp-bg); border: 2px solid var(--cp); }}
    .gantt-wrap {{ position: relative; min-width: 960px; }}
    .gantt-header {{ display: grid; grid-template-columns: 240px 1fr; border-bottom: 1px solid var(--border-strong); padding-bottom: 8px; margin-bottom: 8px; font-size: 11px; color: var(--muted); font-weight: 700; text-transform: uppercase; }}
    .swimlane {{ display: grid; grid-template-columns: 240px 1fr; border-bottom: 1px solid var(--border); padding: 10px 0; min-height: 80px; }}
    .swimlane:last-child {{ border-bottom: none; }}
    .lane-meta {{ padding-right: 12px; display: flex; flex-direction: column; justify-content: center; gap: 4px; }}
    .lane-title {{ font-weight: 700; font-size: 14px; display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }}
    .lane-sub {{ font-size: 11.5px; color: var(--muted); }}
    .lane-track {{ position: relative; background: repeating-linear-gradient(90deg, transparent, transparent calc(12.5% - 1px), var(--border) calc(12.5% - 1px), var(--border) 12.5%); border-radius: 8px; padding: 6px 0; display: flex; flex-direction: column; gap: 8px; }}
    .bar-row {{ position: relative; height: 34px; }}
    .gantt-bar {{ position: absolute; top: 0; height: 34px; border-radius: 8px; padding: 0 10px; display: flex; align-items: center; justify-content: space-between; gap: 6px; font-size: 12px; font-weight: 600; cursor: pointer; overflow: hidden; white-space: nowrap; border: 1.5px solid var(--sky); background: rgba(56, 189, 248, 0.16); color: var(--text); z-index: 2; }}
    .gantt-bar.projected {{ border-style: dashed; background: repeating-linear-gradient(-45deg, rgba(56, 189, 248, 0.12), rgba(56, 189, 248, 0.12) 6px, rgba(15, 23, 42, 0.15) 6px, rgba(15, 23, 42, 0.15) 12px); }}
    .gantt-bar.cp {{ border-color: var(--cp); box-shadow: 0 0 0 1px rgba(244, 63, 94, 0.35); }}
    .bar-title {{ overflow: hidden; text-overflow: ellipsis; }}
    svg.dep-overlay {{ position: absolute; inset: 0; width: 100%; height: 100%; pointer-events: none; z-index: 3; }}
    .tray {{ margin-top: 14px; background: var(--surface); border: 1px dashed var(--border-strong); border-radius: 12px; padding: 12px 14px; }}
    .tray-title {{ font-size: 13px; font-weight: 700; color: var(--amber); margin-bottom: 8px; }}
    .tray-grid {{ display: flex; flex-wrap: wrap; gap: 8px; }}
    .tray-chip {{ background: var(--surface-2); border: 1px solid var(--border-strong); border-radius: 8px; padding: 6px 10px; font-size: 12px; cursor: pointer; display: flex; align-items: center; gap: 8px; }}
    .filters {{ display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 14px; background: var(--surface); padding: 12px; border-radius: 12px; border: 1px solid var(--border); }}
    .filters input, .filters select {{ background: var(--surface-2); color: var(--text); border: 1px solid var(--border-strong); border-radius: 8px; padding: 7px 10px; font-size: 12.5px; }}
    .filters input {{ flex: 1 1 220px; }}
    .chk-label {{ display: inline-flex; align-items: center; gap: 6px; font-size: 12.5px; cursor: pointer; }}
    table {{ width: 100%; border-collapse: collapse; background: var(--surface); border-radius: 12px; overflow: hidden; border: 1px solid var(--border); box-shadow: var(--shadow); }}
    th, td {{ text-align: left; padding: 10px 12px; border-bottom: 1px solid var(--border); font-size: 12.5px; vertical-align: middle; }}
    th {{ background: var(--surface-2); color: var(--muted); font-size: 11px; text-transform: uppercase; }}
    tr.clickable:hover {{ background: var(--surface-2); cursor: pointer; }}
    code {{ font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 11.5px; }}
    .prio-panel {{ margin-top: 16px; background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 14px; }}
    .cmd-box {{ background: var(--surface-2); border: 1px solid var(--border-strong); border-radius: 8px; padding: 10px 12px; font-family: monospace; font-size: 12px; overflow-x: auto; white-space: pre; color: var(--sky); }}
    .drawer-backdrop {{ position: fixed; inset: 0; background: rgba(2, 6, 23, 0.55); z-index: 40; display: none; justify-content: flex-end; }}
    .drawer-backdrop.open {{ display: flex; }}
    .drawer {{ width: min(440px, 100vw); height: 100%; background: var(--surface); border-left: 1px solid var(--border-strong); padding: 20px; overflow-y: auto; }}
    .kv-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin: 14px 0; }}
    .kv {{ background: var(--surface-2); border: 1px solid var(--border); border-radius: 8px; padding: 8px 10px; }}
    .kv-k {{ font-size: 11px; color: var(--muted); text-transform: uppercase; }}
    .kv-v {{ font-size: 13px; font-weight: 700; margin-top: 2px; }}
    .muted {{ color: var(--muted); }}
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <div>
        <h1 id="hdrTitle">Portfolio Governance Roadmap</h1>
        <div class="subtitle">Hub: {hub_esc} • Snapshot: {cap_esc} • Read-only over satellite SP &amp; dates</div>
      </div>
      <div class="top-actions">
        <button class="btn" id="langBtn">{'EN' if payload['defaultLang'] == 'pt-BR' else 'PT-BR'}</button>
        <button class="btn" id="themeBtn">Light</button>
      </div>
    </header>
    <div class="tabs">
      <button class="btn active" data-view="macro" id="tabMacro">Macro View</button>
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
    const I18N = {{
      en: {{
        title: "Portfolio Governance Roadmap", macro: "Macro View (Swimlanes)", detailed: "Detailed View (Drill-Down)", svg: "Static SVG",
        groupBy: "Group by:", satellite: "Satellite", objective: "Objective",
        kpiObj: "Business Objectives", kpiCp: "Critical Path (Days / Items)", kpiConf: "Resource Conflicts",
        kpiUnsched: "Unscheduled Items", kpiStale: "Stale Satellites (Cached)",
        legendDated: "Official Date (dueDate / milestone)", legendProj: "Projected (SP / velocity, dashed)", legendCp: "Critical Path (Slack = 0)",
        unschedTitle: "Unscheduled Items (excluded from date-based Critical Path)",
        prioTitle: "Strategic Prioritization Dry-Run (1 OK Gate required for --apply)",
        searchPlaceholder: "Search issue, satellite, owner...", allObjectives: "All Objectives",
        allSatellites: "All Satellites", allSources: "All Date Sources", cpOnly: "Critical Path Only", driftOnly: "Drift Only"
      }},
      "pt-BR": {{
        title: "Roadmap de Governança de Portfólio", macro: "Visão Macro (Swimlanes)", detailed: "Visão Detalhada (Drill-Down)", svg: "SVG Estático",
        groupBy: "Agrupar por:", satellite: "Satélite", objective: "Objetivo",
        kpiObj: "Objetivos de Negócio", kpiCp: "Caminho Crítico (Dias / Itens)", kpiConf: "Conflitos de Recurso",
        kpiUnsched: "Itens Sem Prazo", kpiStale: "Satélites em Cache",
        legendDated: "Data Oficial (dueDate / milestone)", legendProj: "Projetado (SP / velocity, tracejado)", legendCp: "Caminho Crítico (Folga = 0)",
        unschedTitle: "Itens Sem Prazo (excluídos do Caminho Crítico por data)",
        prioTitle: "Simulação de Priorização Estratégica (1 OK Gate para --apply)",
        searchPlaceholder: "Buscar issue, satélite, responsável...", allObjectives: "Todos os Objetivos",
        allSatellites: "Todos os Satélites", allSources: "Todas as Fontes", cpOnly: "Somente Caminho Crítico", driftOnly: "Somente Com Desvio"
      }}
    }};
    const state = {{ view: "macro", groupBy: "satellite", lang: DATA.defaultLang, theme: "dark", search: "", objFilter: "", satFilter: "", srcFilter: "", cpOnly: false, driftOnly: false }};
    function t(k) {{ return (I18N[state.lang] || I18N.en)[k] || k; }}
    function esc(s) {{ return String(s ?? "").replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;"); }}
    function dateToPct(iso, startIso, endIso) {{
      const s = new Date(startIso + "T00:00:00Z").getTime(), e = new Date(endIso + "T00:00:00Z").getTime(), d = new Date(iso + "T00:00:00Z").getTime();
      if (e <= s) return 0;
      return Math.max(0, Math.min(100, ((d - s) / (e - s)) * 100));
    }}
    function render() {{
      document.getElementById("hdrTitle").textContent = t("title");
      document.getElementById("tabMacro").textContent = t("macro");
      document.getElementById("tabDetailed").textContent = t("detailed");
      document.getElementById("tabSvg").textContent = t("svg");
      document.getElementById("lblGroupBy").textContent = t("groupBy");
      document.getElementById("grpSat").textContent = t("satellite");
      document.getElementById("grpObj").textContent = t("objective");
      document.getElementById("groupToggleWrap").style.display = state.view === "macro" ? "flex" : "none";

      const cpItems = DATA.items.filter(i => i.isCriticalPath);
      const unsched = DATA.items.filter(i => i.dateSource === "unscheduled");
      const staleSats = Object.entries(DATA.satellites).filter(([, s]) => s.status === "cached");
      let html = `
        <div class="kpis">
          <div class="kpi"><div class="kpi-val">${{DATA.objectives.length}}</div><div class="kpi-lbl">${{t("kpiObj")}}</div></div>
          <div class="kpi"><div class="kpi-val cp">${{DATA.criticalPathDurationDays}}d / ${{cpItems.length}}</div><div class="kpi-lbl">${{t("kpiCp")}}</div></div>
          <div class="kpi"><div class="kpi-val err">${{DATA.conflicts.length}}</div><div class="kpi-lbl">${{t("kpiConf")}}</div></div>
          <div class="kpi"><div class="kpi-val warn">${{unsched.length}}</div><div class="kpi-lbl">${{t("kpiUnsched")}}</div></div>
          <div class="kpi"><div class="kpi-val warn">${{staleSats.length}}</div><div class="kpi-lbl">${{t("kpiStale")}}</div></div>
        </div>
        <div class="banners">
          ${{DATA.conflicts.map(c => `<div class="banner ${{esc(c.severity.toLowerCase())}}"><div><span class="pill ${{esc(c.severity.toLowerCase())}}">${{esc(c.severity)}}</span> <strong>${{esc(c.userId)}}</strong> — ${{c.items.map(x => esc(x.key)).join(", ")}} <span class="muted">(${{esc(c.overlapStart)}} → ${{esc(c.overlapEnd)}}, ${{c.activeCount}}/${{c.wipLimit}} WIP)</span></div></div>`).join("")}}
          ${{staleSats.map(([id, s]) => `<div class="banner stale"><div><span class="pill cached">cached</span> <strong>${{esc(s.name)}} (${{esc(id)}})</strong>: ${{esc(s.staleWarning)}}</div></div>`).join("")}}
        </div>`;
      if (state.view === "macro") html += renderMacro(unsched);
      else if (state.view === "detailed") html += renderDetailed();
      else html += `<div class="board-card">${{DATA.svgPreview || "<div class='muted'>No SVG</div>"}}</div>`;
      document.getElementById("mainContent").innerHTML = html;
      bindEvents();
      if (state.view === "macro") drawArrows();
    }}
    function renderMacro(unsched) {{
      const scheduled = DATA.items.filter(i => i.dateSource !== "unscheduled");
      const groups = state.groupBy === "satellite"
        ? Object.entries(DATA.satellites).map(([id, sat]) => ({{ id, title: sat.name, badge: `<span class="pill ${{esc(sat.status)}}">${{esc(sat.status)}}</span>`, sub: `${{sat.velocitySpPerWeek}} SP/wk`, items: scheduled.filter(i => i.satellite === id) }}))
        : DATA.objectives.map(obj => ({{ id: obj.id, title: `${{obj.id}}: ${{obj.title}}`, badge: `<span class="pill projected">w:${{obj.weight}}</span>`, sub: `Target ${{obj.targetDate || "—"}}`, items: scheduled.filter(i => i.objectiveId === obj.id) }}));
      return `
        <div class="board-card">
          <div class="legend">
            <span><span class="legend-swatch swatch-dated"></span>${{t("legendDated")}}</span>
            <span><span class="legend-swatch swatch-projected"></span>${{t("legendProj")}}</span>
            <span><span class="legend-swatch swatch-cp"></span>${{t("legendCp")}}</span>
          </div>
          <div class="gantt-wrap" id="ganttWrap">
            <svg class="dep-overlay" id="depOverlay"></svg>
            <div class="gantt-header"><div>${{state.groupBy === "satellite" ? t("satellite") : t("objective")}}</div><div>${{DATA.timelineStart}} → ${{DATA.timelineEnd}}</div></div>
            ${{groups.map(g => `
              <div class="swimlane">
                <div class="lane-meta"><div class="lane-title">${{esc(g.title)}} ${{g.badge}}</div><div class="lane-sub">${{esc(g.sub)}}</div></div>
                <div class="lane-track">
                  ${{g.items.map(item => {{
                    const left = dateToPct(item.startDate, DATA.timelineStart, DATA.timelineEnd);
                    const right = dateToPct(item.endDate, DATA.timelineStart, DATA.timelineEnd);
                    const width = Math.max(8, right - left);
                    return `<div class="bar-row"><div class="gantt-bar ${{item.dateSource === "projected" ? "projected" : ""}} ${{item.isCriticalPath ? "cp" : ""}}" data-key="${{esc(item.key)}}" style="left:${{left.toFixed(2)}}%;width:${{width.toFixed(2)}}%;"><span class="bar-title">#${{esc(item.id)}} ${{esc(item.title)}}</span><span>${{item.isCriticalPath ? '<span class="pill cp">CP</span>' : ''}} ${{item.dateSource === "projected" ? '<span class="pill projected">proj</span>' : ''}}</span></div></div>`;
                  }}).join("")}}
                </div>
              </div>`).join("")}}
          </div>
        </div>
        ${{unsched.length ? `<div class="tray"><div class="tray-title">⚠ ${{t("unschedTitle")}}</div><div class="tray-grid">${{unsched.map(u => `<div class="tray-chip" data-key="${{esc(u.key)}}"><code>${{esc(u.key)}}</code><span>${{esc(u.title)}}</span><span class="pill unscheduled">${{esc(u.stage || "unscheduled")}}</span></div>`).join("")}}</div></div>` : ""}}`;
    }}
    function renderDetailed() {{
      const filtered = DATA.items.filter(i => {{
        if (state.objFilter && i.objectiveId !== state.objFilter) return false;
        if (state.satFilter && i.satellite !== state.satFilter) return false;
        if (state.srcFilter && i.dateSource !== state.srcFilter) return false;
        if (state.cpOnly && !i.isCriticalPath) return false;
        if (state.driftOnly && !i.driftDays && i.spRevised === null) return false;
        if (state.search && !(`${{i.key}} ${{i.title}} ${{(i.canonicalAssignees || []).join(" ")}}`).toLowerCase().includes(state.search.toLowerCase())) return false;
        return true;
      }}).sort((a, b) => (b.rankScore || 0) - (a.rankScore || 0));
      return `
        <div class="filters">
          <input id="fSearch" type="search" value="${{esc(state.search)}}" placeholder="${{t("searchPlaceholder")}}" />
          <select id="fObj"><option value="">${{t("allObjectives")}}</option>${{DATA.objectives.map(o => `<option value="${{esc(o.id)}}" ${{state.objFilter === o.id ? "selected" : ""}}>${{esc(o.id)}} (w:${{o.weight}})</option>`).join("")}}</select>
          <select id="fSat"><option value="">${{t("allSatellites")}}</option>${{Object.entries(DATA.satellites).map(([id, s]) => `<option value="${{esc(id)}}" ${{state.satFilter === id ? "selected" : ""}}>${{esc(s.name)}}</option>`).join("")}}</select>
          <select id="fSrc"><option value="">${{t("allSources")}}</option><option value="dated" ${{state.srcFilter==="dated"?"selected":""}}>dated</option><option value="projected" ${{state.srcFilter==="projected"?"selected":""}}>projected</option><option value="unscheduled" ${{state.srcFilter==="unscheduled"?"selected":""}}>unscheduled</option></select>
          <label class="chk-label"><input type="checkbox" id="fCp" ${{state.cpOnly ? "checked" : ""}} /> ${{t("cpOnly")}}</label>
          <label class="chk-label"><input type="checkbox" id="fDrift" ${{state.driftOnly ? "checked" : ""}} /> ${{t("driftOnly")}}</label>
        </div>
        <table><thead><tr><th>Rank</th><th>Item</th><th>Objective</th><th>Stage / Priority</th><th>Window &amp; Source</th><th>Slack / CP</th><th>SP</th><th>Drift</th><th>Owners</th></tr></thead>
        <tbody>${{filtered.map(i => `<tr class="clickable" data-key="${{esc(i.key)}}"><td><strong>${{i.rankScore}}</strong></td><td><code>${{esc(i.key)}}</code><br/><span>${{esc(i.title)}}</span></td><td>${{esc(i.objectiveId || "—")}}</td><td>${{esc(i.stage || "—")}} <span class="pill ${{esc((i.priority||"prio:low").split(":")[1]||"low")}}">${{esc(i.priority||"—")}}</span></td><td>${{i.startDate ? `${{esc(i.startDate)}} → ${{esc(i.endDate)}}` : "—"}} <span class="pill ${{esc(i.dateSource)}}">${{esc(i.dateSource)}}</span></td><td>${{i.slack !== null ? `${{i.slack}}d` : "—"}} ${{i.isCriticalPath ? '<span class="pill cp">CP</span>' : ''}}</td><td>${{i.spRevised !== null ? `${{i.spBaseline}} → <strong>${{i.spRevised}}</strong>` : (i.spBaseline ?? "—")}}</td><td>${{i.driftDays ? `${{i.driftDays > 0 ? "+" : ""}}${{i.driftDays}}d` : "0d"}}</td><td>${{esc((i.canonicalAssignees||[]).join(", ") || "—")}}</td></tr>`).join("")}}</tbody></table>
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
    function openDrawer(key) {{
      const item = DATA.items.find(i => i.key === key);
      if (!item) return;
      document.getElementById("drwKey").textContent = item.key;
      document.getElementById("drwTitle").textContent = item.title;
      document.getElementById("drwObj").textContent = `${{item.objectiveId || "—"}} • ${{item.stage || "—"}} • ${{item.priority || "—"}}`;
      document.getElementById("drwKvs").innerHTML = `
        <div class="kv"><div class="kv-k">Date Source</div><div class="kv-v">${{esc(item.dateSource)}}</div></div>
        <div class="kv"><div class="kv-k">Window</div><div class="kv-v">${{item.startDate ? `${{esc(item.startDate)}} → ${{esc(item.endDate)}}` : "Unscheduled"}}</div></div>
        <div class="kv"><div class="kv-k">CPM (ES/EF | LS/LF)</div><div class="kv-v">${{item.es !== null ? `${{item.es}}/${{item.ef}} | ${{item.ls}}/${{item.lf}}` : "—"}}</div></div>
        <div class="kv"><div class="kv-k">Slack / Critical</div><div class="kv-v">${{item.slack !== null ? `${{item.slack}}d (${{item.isCriticalPath ? "YES" : "NO"}})` : "Excluded"}}</div></div>`;
      const related = DATA.dependencies.filter(d => d.from === key || d.to === key);
      document.getElementById("drwDeps").innerHTML = `<div style="font-weight:700;font-size:13px;margin-bottom:6px;">Dependencies</div>${{related.length ? related.map(d => `<div class="muted" style="font-size:12px;"><code>${{esc(d.from)}}</code> → <code>${{esc(d.to)}}</code></div>`).join("") : '<div class="muted" style="font-size:12px;">None</div>'}}`;
      document.getElementById("drawerBackdrop").classList.add("open");
    }}
    function bindEvents() {{
      document.querySelectorAll("[data-key]").forEach(el => el.addEventListener("click", () => openDrawer(el.getAttribute("data-key"))));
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
