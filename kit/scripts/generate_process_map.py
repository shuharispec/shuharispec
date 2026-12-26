#!/usr/bin/env python3
"""Generate ShuhariSpec Process Quick-Reference outputs from docs/guides/process-map.json.

Produces two synchronized artifacts from a single source of truth (app profile):
  1. docs/guides/process-quick-reference.md  (Mermaid diagrams + cheat-sheet tables)
  2. docs/guides/process-map.html            (Standalone interactive 3-lane map + Git Metro SVG)
"""
from __future__ import annotations

import argparse
import html
import json
import sys
import webbrowser
from pathlib import Path
from typing import Any

SPEC_REL = Path("docs/guides/process-map.json")
MD_REL = Path("docs/guides/process-quick-reference.md")
HTML_REL = Path("docs/guides/process-map.html")

EXPECTED_KANBAN_STAGES = [
    "Open",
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
    "Closed",
]

TRIGGER_META = {
    "auto_local": {"icon": "⚡", "badge": "AUTO LOCAL", "css": "trig-auto"},
    "ci_auto": {"icon": "🤖", "badge": "CI AUTO", "css": "trig-ci"},
    "ok_gate": {"icon": "✋", "badge": "1 OK GATE", "css": "trig-ok"},
}

ARTIFACT_KIND_META = {
    "external": {"tag": "IN", "css": "art-slate"},
    "board": {"tag": "BOARD", "css": "art-slate"},
    "chat": {"tag": "CHAT", "css": "art-sky"},
    "issue": {"tag": "ISSUE", "css": "art-sky"},
    "note": {"tag": "NOTE", "css": "art-emerald"},
    "photo_ro": {"tag": "PHOTO RO", "css": "art-amber"},
    "photo_rw": {"tag": "PHOTO SYNC", "css": "art-emerald"},
    "spec": {"tag": "DELTA SPEC", "css": "art-teal"},
    "design": {"tag": "DESIGN", "css": "art-teal"},
    "prototype": {"tag": "PROTOTYPE", "css": "art-teal"},
    "code": {"tag": "CODE", "css": "art-blue"},
    "mr": {"tag": "MR", "css": "art-blue"},
    "env": {"tag": "ENV", "css": "art-emerald"},
    "test": {"tag": "QA", "css": "art-amber"},
    "bug": {"tag": "BUG", "css": "art-red"},
    "tag": {"tag": "TAG", "css": "art-emerald"},
    "release": {"tag": "RELEASE", "css": "art-emerald"},
}


def default_repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def load_spec(spec_path: Path) -> dict[str, Any]:
    data = json.loads(spec_path.read_text("utf-8"))
    validate_spec(data)
    return data


def validate_spec(spec: dict[str, Any]) -> None:
    required = {"title", "subtitle", "profile", "automationLegend", "goldenRules", "roles", "stages", "bugPaths"}
    missing = sorted(required - set(spec))
    if missing:
        raise ValueError(f"process-map.json missing required keys: {', '.join(missing)}")
    if spec["profile"] != "app":
        raise ValueError(f"Unsupported profile {spec['profile']!r}; expected 'app'")
    seen_stages: list[str] = []
    for stage in spec["stages"]:
        for item in stage.get("kanbanStages", []):
            seen_stages.append(item["name"])
    if seen_stages != EXPECTED_KANBAN_STAGES:
        raise ValueError(
            f"Kanban stages mismatch: expected {len(EXPECTED_KANBAN_STAGES)} canonical stages in order, got {seen_stages}"
        )


def _md_escape(text: str) -> str:
    return text.replace("|", "\\|")


def _mmd_label(text: str) -> str:
    cleaned = text.replace('"', "'").replace("<", "").replace(">", "")
    return cleaned.replace("\n", "\\n")


def _trigger_chip_md(trigger: str) -> str:
    meta = TRIGGER_META[trigger]
    return f"{meta['icon']} `{meta['badge']}`"


def render_markdown(spec: dict[str, Any]) -> str:
    lines: list[str] = [
        f"# {spec['title']} (`{spec['profile']}` Profile)",
        "",
        f"> **{spec['subtitle']}**",
        ">",
        "> **Generated file — do not edit manually.** Source of truth: [`docs/guides/process-map.json`](process-map.json).  ",
        "> Regenerate via `python .agents/scripts/generate_process_map.py` · Interactive view: [`process-map.html`](process-map.html) · By-role guide: [`role-command-quick-reference.md`](role-command-quick-reference.md).",
        "",
        "---",
        "",
        "## 1. Automation Markers & Golden Rules",
        "",
        "| Marker | Meaning | When It Fires |",
        "| :--- | :--- | :--- |",
    ]

    for item in spec["automationLegend"]:
        lines.append(f"| {item['icon']} **`{item['badge']}`** | **{item['label']}** | {item['description']} |")

    lines.extend(["", "### Core Invariants (`app` Profile)", ""])
    for rule in spec["goldenRules"]:
        lines.append(f"- **{rule['title']}:** {rule['detail']}")

    lines.extend(
        [
            "",
            "---",
            "",
            "## 2. Process Stages, Commands & Artifacts (Input -> Output)",
            "",
            "```mermaid",
            "flowchart LR",
        ]
    )

    zone_groups: dict[str, list[dict[str, Any]]] = {}
    for stage in spec["stages"]:
        zone_groups.setdefault(stage["zone"], []).append(stage)

    for zone_idx, (zone, stages) in enumerate(zone_groups.items(), 1):
        lines.append(f'    subgraph Z{zone_idx}["{_mmd_label(zone)}"]')
        lines.append("        direction LR")
        for stage in stages:
            kanban = " -> ".join(k["name"] for k in stage["kanbanStages"])
            essentials = ", ".join(c["cmd"].split()[0] + (" " + c["cmd"].split()[1] if len(c["cmd"].split()) > 1 else "") for c in stage["essentialCommands"][:3])
            in_main = stage["inputs"][0]["name"]
            out_main = stage["outputs"][0]["name"]
            label = _mmd_label(
                f"{stage['number']}. {stage['name']}\n[{kanban}]\nCmd: {essentials}\nIN: {in_main}\nOUT: {out_main}"
            )
            lines.append(f'        S{stage["number"]}["{label}"]')
        lines.append("    end")

    for idx in range(1, len(spec["stages"])):
        lines.append(f"    S{idx} --> S{idx + 1}")

    lines.extend(
        [
            "```",
            "",
            "---",
            "",
            "## 3. Git Branch Topology & Auto Commit / Merge / CI Points (`app` Profile)",
            "",
            "```mermaid",
            "flowchart LR",
            '    subgraph MAIN["main (Staging & Release Tags)"]',
            '        M0["Clean main baseline"]',
            '        M1["Merge refin/* -> main (CI: ProtBacklog/DevBacklog)"]',
            '        M2["Merge proto/* -> main (CI: DevBacklog)"]',
            '        M3["Selective Merge Done feature/* -> main (1 OK + CI: StagingBacklog)"]',
            '        M4["Tag vX.Y.Z-rc.N (1 OK + CI: PreProdBacklog)"]',
            '        M5["Tag vX.Y.Z (1 OK + CI: Closed)"]',
            "        M0 --> M1 --> M2 --> M3 --> M4 --> M5",
            "    end",
            '    subgraph UP["Upstream Branches (Deleted on Merge)"]',
            '        U1["refin/id-slug (Auto cut + CI push + 1 OK MR)"]',
            '        U2["proto/id-slug (Auto cut + CI push + 1 OK MR)"]',
            "    end",
            '    subgraph FEAT["Delivery Branch (Kept Alive in QA)"]',
            '        F1["feature/id-slug (Auto cut from main)"]',
            '        F2["/refin sync + Commit + MR -> dev (1 OK, Refs #id)"]',
            '        F3["QA Approved: feature/id-slug stays alive for Staging"]',
            "        F1 --> F2 --> F3",
            "    end",
            '    subgraph DEV["dev (QA Integration Environment)"]',
            '        D1["Merge feature/* -> dev (CI deploy:dev -> QABacklog)"]',
            '        D2["QA Validation in Dev (/qa start -> check -> finish)"]',
            '        D3["Sync main -> dev after Staging promotion"]',
            "        D1 --> D2 --> D3",
            "    end",
            "    M0 -.-> U1",
            "    U1 --> M1",
            "    M1 -.-> U2",
            "    U2 --> M2",
            "    M2 -.-> F1",
            "    F2 --> D1",
            "    D2 -.-> F3",
            "    F3 --> M3",
            "    M3 -.-> D3",
            "```",
            "",
            "---",
            "",
            "## 4. Stage-by-Stage Quick-Reference Matrix",
            "",
            "| # | Stage & Kanban States | Essential Commands | Complementary Commands | Input -> Output Artifacts | Branch & Auto Commit / Merge Points |",
            "| :-: | :--- | :--- | :--- | :--- | :--- |",
        ]
    )

    for stage in spec["stages"]:
        kanban_str = " → ".join(f"`{k['name']}`" for k in stage["kanbanStages"])
        roles_str = ", ".join(stage["roles"])
        stage_cell = f"**{stage['name']}**<br>{kanban_str}<br>_{roles_str}_"

        ess_parts = [f"`{_md_escape(c['cmd'])}` ({_trigger_chip_md(c['autonomy'])})" for c in stage["essentialCommands"]]
        ess_cell = "<br>".join(ess_parts)

        comp_cell = "<br>".join(f"`{_md_escape(c['cmd'])}`" for c in stage["complementaryCommands"])

        in_list = "; ".join(i["name"] for i in stage["inputs"])
        out_list = "; ".join(o["name"] for o in stage["outputs"])
        io_cell = f"**IN:** {_md_escape(in_list)}<br>**OUT:** {_md_escape(out_list)}"

        git = stage["git"]
        ev_parts = [f"{TRIGGER_META[e['trigger']]['icon']} {_md_escape(e['action'])} → {_md_escape(e['effect'])}" for e in git["events"]]
        git_cell = (
            f"**Branch:** `{git['branch']}` (`{git['fromRef']}` → `{git['targetRef']}`)<br>"
            + "<br>".join(ev_parts)
        )

        lines.append(f"| {stage['number']} | {stage_cell} | {ess_cell} | {comp_cell} | {io_cell} | {git_cell} |")

    lines.extend(
        [
            "",
            "---",
            "",
            "## 5. The 4 Bug & Hotfix Paths (`app` Profile)",
            "",
            "| # | Path | Trigger | Branch Origin | Branch & Merge Flow | Kanban Outcome |",
            "| :-: | :--- | :--- | :--- | :--- | :--- |",
        ]
    )

    for bug in spec["bugPaths"]:
        lines.append(
            f"| {bug['number']} | **{bug['name']}** | `{_md_escape(bug['triggerCommand'])}` | `{_md_escape(bug['branchFrom'])}` | "
            f"`{_md_escape(bug['branchName'])}` · {_md_escape(bug['mergeTarget'])} | {_md_escape(bug['kanbanOutcome'])} |"
        )

    lines.append("")
    return "\n".join(lines)


def _render_git_metro_svg() -> str:
    # 6 aligned stage columns across 0..1200 + 40px right breathing room (viewBox 1240x285)
    return """<svg class="metro-svg" viewBox="0 0 1240 285" role="img" aria-label="Git branch topology and automatic commit, merge, CI, and 1-OK gate points for the app profile">
  <defs>
    <marker id="arr-emerald" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="var(--emerald)" />
    </marker>
    <marker id="arr-sky" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="var(--sky)" />
    </marker>
    <marker id="arr-teal" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="var(--teal)" />
    </marker>
    <marker id="arr-blue" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="var(--blue)" />
    </marker>
    <marker id="arr-amber" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="var(--amber)" />
    </marker>
  </defs>

  <!-- Subtle column guides matching the 6 stages -->
  <g class="metro-guides" stroke="var(--border)" stroke-width="1" stroke-dasharray="3 4">
    <line x1="200" y1="10" x2="200" y2="275" />
    <line x1="400" y1="10" x2="400" y2="275" />
    <line x1="600" y1="10" x2="600" y2="275" />
    <line x1="800" y1="10" x2="800" y2="275" />
    <line x1="1000" y1="10" x2="1000" y2="275" />
  </g>

  <!-- Track Labels (Left Rail) -->
  <g font-size="11" font-weight="700" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace">
    <rect x="8" y="41" width="124" height="22" rx="6" fill="var(--rail-emerald-bg)" stroke="var(--emerald)" stroke-opacity="0.5" />
    <text x="15" y="56" fill="var(--emerald)">main (Staging)</text>

    <rect x="8" y="103" width="124" height="22" rx="6" fill="var(--rail-sky-bg)" stroke="var(--sky)" stroke-opacity="0.5" />
    <text x="15" y="118" fill="var(--sky)">refin/* · proto/*</text>

    <rect x="8" y="165" width="124" height="22" rx="6" fill="var(--rail-blue-bg)" stroke="var(--blue)" stroke-opacity="0.5" />
    <text x="15" y="180" fill="var(--blue)">feature/* (alive)</text>

    <rect x="8" y="227" width="124" height="22" rx="6" fill="var(--rail-amber-bg)" stroke="var(--amber)" stroke-opacity="0.5" />
    <text x="15" y="242" fill="var(--amber)">dev (QA Env)</text>
  </g>

  <!-- Base horizontal rails -->
  <line x1="140" y1="52" x2="1216" y2="52" stroke="var(--emerald)" stroke-width="3.5" stroke-linecap="round" />
  <line x1="140" y1="238" x2="1216" y2="238" stroke="var(--amber)" stroke-width="3" stroke-linecap="round" stroke-opacity="0.88" />

  <!-- Stage 1: Discovery (Board only) -->
  <g>
    <circle cx="168" cy="52" r="6" fill="var(--surface)" stroke="var(--emerald)" stroke-width="2.5" />
    <text x="168" y="32" text-anchor="middle" font-size="10" font-weight="600" fill="var(--muted)">Board only</text>
  </g>

  <!-- Stage 2: refin/<id>-* cut from main -> merge to main -->
  <path d="M 218 52 C 234 52, 234 114, 250 114 L 334 114 C 352 114, 352 52, 370 52" fill="none" stroke="var(--sky)" stroke-width="2.8" marker-end="url(#arr-sky)" />
  <circle cx="250" cy="114" r="6.5" fill="var(--sky)" stroke="var(--code-bg)" stroke-width="2" />
  <circle cx="332" cy="114" r="6.5" fill="var(--sky)" stroke="var(--code-bg)" stroke-width="2" />
  <circle cx="374" cy="52" r="6.5" fill="var(--emerald)" stroke="var(--code-bg)" stroke-width="2" />
  <text x="292" y="98" text-anchor="middle" font-size="10.5" font-weight="700" fill="var(--sky)">refin/&lt;id&gt;-*</text>
  <text x="250" y="135" text-anchor="middle" font-size="10" font-weight="600" fill="var(--muted)">⚡ cut</text>
  <text x="332" y="135" text-anchor="middle" font-size="10" font-weight="700" fill="var(--amber)">✋ MR</text>
  <text x="374" y="32" text-anchor="middle" font-size="10" font-weight="700" fill="var(--emerald)">🤖 merge</text>

  <!-- Stage 3: proto/<id>-* cut from main -> merge to main -->
  <path d="M 418 52 C 434 52, 434 114, 450 114 L 534 114 C 552 114, 552 52, 570 52" fill="none" stroke="var(--teal)" stroke-width="2.8" marker-end="url(#arr-teal)" />
  <circle cx="450" cy="114" r="6.5" fill="var(--teal)" stroke="var(--code-bg)" stroke-width="2" />
  <circle cx="532" cy="114" r="6.5" fill="var(--teal)" stroke="var(--code-bg)" stroke-width="2" />
  <circle cx="574" cy="52" r="6.5" fill="var(--emerald)" stroke="var(--code-bg)" stroke-width="2" />
  <text x="492" y="98" text-anchor="middle" font-size="10.5" font-weight="700" fill="var(--teal)">proto/&lt;id&gt;-*</text>
  <text x="450" y="135" text-anchor="middle" font-size="10" font-weight="600" fill="var(--muted)">⚡ cut</text>
  <text x="532" y="135" text-anchor="middle" font-size="10" font-weight="700" fill="var(--amber)">✋ MR</text>
  <text x="574" y="32" text-anchor="middle" font-size="10" font-weight="700" fill="var(--emerald)">🤖 merge</text>

  <!-- Stage 4 & 5: feature/<id>-* cut from clean main, merges to dev (KEPT ALIVE!), then selectively merges to main in Stage 6 -->
  <path d="M 608 52 C 624 52, 624 176, 644 176 L 976 176 C 998 176, 998 52, 1018 52" fill="none" stroke="var(--blue)" stroke-width="3.2" marker-end="url(#arr-blue)" />
  <!-- Merge feature/* -> dev at end of Stage 4 -->
  <path d="M 764 176 C 784 176, 784 238, 800 238" fill="none" stroke="var(--amber)" stroke-width="2.6" marker-end="url(#arr-amber)" />

  <circle cx="648" cy="176" r="7" fill="var(--blue)" stroke="var(--code-bg)" stroke-width="2" />
  <circle cx="734" cy="176" r="7" fill="var(--blue)" stroke="var(--code-bg)" stroke-width="2" />
  <circle cx="804" cy="238" r="7" fill="var(--amber)" stroke="var(--code-bg)" stroke-width="2" />
  <circle cx="932" cy="238" r="7" fill="var(--amber)" stroke="var(--code-bg)" stroke-width="2" />
  <circle cx="920" cy="176" r="6.5" fill="var(--blue)" stroke="var(--code-bg)" stroke-width="2" />

  <text x="724" y="158" text-anchor="middle" font-size="10.5" font-weight="700" fill="var(--blue)">feature/&lt;id&gt;-* (from main)</text>
  <text x="648" y="200" text-anchor="middle" font-size="10" font-weight="600" fill="var(--muted)">⚡ cut</text>
  <text x="722" y="200" text-anchor="middle" font-size="10" font-weight="700" fill="var(--amber)">✋ /refin sync + MR</text>
  <text x="788" y="264" text-anchor="middle" font-size="10" font-weight="700" fill="var(--amber)">🤖 deploy:dev → QABacklog</text>
  <text x="905" y="158" text-anchor="middle" font-size="10.5" font-weight="700" fill="var(--blue)">Kept ALIVE during QA</text>
  <text x="936" y="264" text-anchor="middle" font-size="10" font-weight="700" fill="var(--emerald)">✋ /qa finish → Done</text>

  <!-- Stage 6: Selective Merge -> main, sync main -> dev, Tags rc & prod -->
  <circle cx="1022" cy="52" r="7.5" fill="var(--emerald)" stroke="var(--code-bg)" stroke-width="2" />
  <path d="M 1022 61 C 1022 142, 1044 156, 1044 228" fill="none" stroke="var(--emerald)" stroke-width="2" stroke-dasharray="4 3" marker-end="url(#arr-emerald)" />
  <text x="1024" y="22" text-anchor="middle" font-size="10" font-weight="700" fill="var(--emerald)">✋🤖 Staging</text>
  <text x="1024" y="35" text-anchor="middle" font-size="9.5" font-weight="600" fill="var(--muted)">(delete branch)</text>
  <text x="1076" y="264" text-anchor="middle" font-size="10" font-weight="700" fill="var(--emerald)">sync main → dev</text>

  <!-- RC Tag Diamond -->
  <polygon points="1110,42 1120,52 1110,62 1100,52" fill="var(--sky)" stroke="var(--code-bg)" stroke-width="2" />
  <text x="1110" y="82" text-anchor="middle" font-size="10" font-weight="700" fill="var(--sky)">vX.Y.Z-rc.N</text>
  <text x="1110" y="96" text-anchor="middle" font-size="9.5" font-weight="600" fill="var(--muted)">✋🤖 PreProd</text>

  <!-- Prod Tag Diamond -->
  <polygon points="1192,42 1202,52 1192,62 1182,52" fill="var(--emerald)" stroke="var(--code-bg)" stroke-width="2" />
  <text x="1192" y="22" text-anchor="middle" font-size="10" font-weight="700" fill="var(--emerald)">vX.Y.Z</text>
  <text x="1192" y="35" text-anchor="middle" font-size="9.5" font-weight="700" fill="var(--emerald)">✋🤖 Prod</text>
  <text x="1192" y="82" text-anchor="middle" font-size="9.5" font-weight="700" fill="var(--emerald)">Closed</text>
</svg>"""


def render_html(spec: dict[str, Any]) -> str:
    esc = html.escape

    legend_html = "".join(
        f'<div class="legend-item"><span class="trig-badge {TRIGGER_META[item["id"]]["css"]}">'
        f'{item["icon"]} {esc(item["badge"])}</span><span class="legend-desc">{esc(item["description"])}</span></div>'
        for item in spec["automationLegend"]
    )

    rules_html = "".join(
        f'<div class="rule-card"><strong>{esc(r["title"])}</strong><span>{esc(r["detail"])}</span></div>'
        for r in spec["goldenRules"]
    )

    role_buttons = '<button class="role-btn active" data-role="ALL" type="button">All Roles</button>' + "".join(
        f'<button class="role-btn" data-role="{esc(role)}" type="button">{esc(role)}</button>'
        for role in spec["roles"]
    )

    stage_cols_lane1: list[str] = []
    stage_cols_lane2: list[str] = []
    stage_cols_lane3: list[str] = []

    for stage in spec["stages"]:
        roles_attr = ",".join(stage["roles"])
        accent = esc(stage["accent"])
        kanban_pills = "".join(
            f'<span class="k-pill k-{esc(k["kind"])}">{esc(k["name"])}</span>'
            for k in stage["kanbanStages"]
        )
        role_tags = "".join(f'<span class="role-chip">{esc(r)}</span>' for r in stage["roles"])

        ess_items = "".join(
            f'<button type="button" class="cmd-card cmd-essential" data-copy="{esc(c["cmd"])}" title="Click to copy command">'
            f'<div class="cmd-top"><code>{esc(c["cmd"])}</code>'
            f'<span class="trig-mini {TRIGGER_META[c["autonomy"]]["css"]}">{TRIGGER_META[c["autonomy"]]["icon"]} {esc(TRIGGER_META[c["autonomy"]]["badge"])}</span></div>'
            f'<div class="cmd-desc">{esc(c["summary"])}</div></button>'
            for c in stage["essentialCommands"]
        )

        comp_items = "".join(
            f'<button type="button" class="cmd-pill" data-copy="{esc(c["cmd"])}" title="{esc(c["summary"])}">'
            f'<code>{esc(c["cmd"])}</code></button>'
            for c in stage["complementaryCommands"]
        )

        stage_cols_lane1.append(
            f'<article class="stage-col accent-{accent}" data-roles="{esc(roles_attr)}">'
            f'<div class="stage-head">'
            f'<div class="stage-title-row"><span class="stage-num">{stage["number"]}</span>'
            f'<h3>{esc(stage["name"])}</h3><span class="zone-tag">{esc(stage["zone"])}</span></div>'
            f'<div class="kanban-strip">{kanban_pills}</div>'
            f'<div class="role-strip">{role_tags}</div>'
            f'</div>'
            f'<div class="cmd-group"><div class="group-label">Essential Commands</div>{ess_items}</div>'
            f'<div class="cmd-group comp-group"><div class="group-label">Complementary Commands</div>'
            f'<div class="comp-pills">{comp_items}</div></div>'
            f'</article>'
        )

        in_items = "".join(
            f'<div class="art-item"><span class="art-tag {ARTIFACT_KIND_META[i["kind"]]["css"]}">'
            f'{esc(ARTIFACT_KIND_META[i["kind"]]["tag"])}</span><span>{esc(i["name"])}</span></div>'
            for i in stage["inputs"]
        )
        out_items = "".join(
            f'<div class="art-item"><span class="art-tag {ARTIFACT_KIND_META[o["kind"]]["css"]}">'
            f'{esc(ARTIFACT_KIND_META[o["kind"]]["tag"])}</span><span>{esc(o["name"])}</span></div>'
            for o in stage["outputs"]
        )

        stage_cols_lane2.append(
            f'<article class="io-col accent-{accent}" data-roles="{esc(roles_attr)}">'
            f'<div class="io-box"><div class="group-label">Inputs</div>{in_items}</div>'
            f'<div class="io-arrow" aria-hidden="true">↓</div>'
            f'<div class="io-box io-out"><div class="group-label">Outputs</div>{out_items}</div>'
            f'</article>'
        )

        git = stage["git"]
        ev_items = "".join(
            f'<li class="git-ev"><span class="trig-mini {TRIGGER_META[e["trigger"]]["css"]}">'
            f'{TRIGGER_META[e["trigger"]]["icon"]} {esc(TRIGGER_META[e["trigger"]]["badge"])}</span>'
            f'<div class="ev-text"><strong>{esc(e["action"])}</strong><span>{esc(e["effect"])}</span></div></li>'
            for e in git["events"]
        )

        stage_cols_lane3.append(
            f'<article class="git-col accent-{accent}" data-roles="{esc(roles_attr)}">'
            f'<div class="git-meta">'
            f'<div class="git-branch"><code>{esc(git["branch"])}</code></div>'
            f'<div class="git-refs"><span><strong>From:</strong> {esc(git["fromRef"])}</span>'
            f'<span><strong>To:</strong> {esc(git["targetRef"])}</span></div>'
            f'<p class="git-life">{esc(git["lifecycle"])}</p>'
            f'</div>'
            f'<ul class="git-events">{ev_items}</ul>'
            f'</article>'
        )

    bug_cards = "".join(
        f'<article class="bug-card bug-{esc(b["accent"])}">'
        f'<div class="bug-head"><span class="bug-num">#{b["number"]}</span><h4>{esc(b["name"])}</h4></div>'
        f'<button type="button" class="cmd-pill bug-cmd" data-copy="{esc(b["triggerCommand"])}" title="Click to copy trigger">'
        f'<code>{esc(b["triggerCommand"])}</code></button>'
        f'<div class="bug-row"><strong>Cut from:</strong> <code>{esc(b["branchFrom"])}</code></div>'
        f'<div class="bug-row"><strong>Branch:</strong> <code>{esc(b["branchName"])}</code></div>'
        f'<div class="bug-row"><strong>Merge:</strong> {esc(b["mergeTarget"])}</div>'
        f'<div class="bug-row"><strong>Kanban:</strong> {esc(b["kanbanOutcome"])}</div>'
        f'</article>'
        for b in spec["bugPaths"]
    )

    return f"""<!DOCTYPE html>
<html lang="en" data-theme="dark">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{esc(spec["title"])} ({esc(spec["profile"])} profile)</title>
  <style>
    :root, [data-theme="dark"] {{
      --bg: #0B1120;
      --surface: #111827;
      --surface-2: #162033;
      --surface-3: #1B2840;
      --border: #1E293B;
      --border-strong: #334155;
      --text: #F8FAFC;
      --muted: #94A3B8;
      --sky: #38BDF8;
      --teal: #14B8A6;
      --blue: #3B82F6;
      --amber: #F59E0B;
      --orange: #EA580C;
      --emerald: #10B981;
      --red: #EF4444;
      --rail-emerald-bg: rgba(16, 185, 129, 0.14);
      --rail-sky-bg: rgba(56, 189, 248, 0.14);
      --rail-blue-bg: rgba(59, 130, 246, 0.16);
      --rail-amber-bg: rgba(245, 158, 11, 0.14);
      --code-bg: #0F172A;
      --shadow: 0 10px 26px rgba(2, 6, 23, 0.45);
    }}
    [data-theme="light"] {{
      --bg: #F1F5F9;
      --surface: #FFFFFF;
      --surface-2: #F8FAFC;
      --surface-3: #E2E8F0;
      --border: #CBD5E1;
      --border-strong: #94A3B8;
      --text: #0F172A;
      --muted: #475569;
      --sky: #0369A1;
      --teal: #0F766E;
      --blue: #1D4ED8;
      --amber: #B45309;
      --orange: #C2410C;
      --emerald: #047857;
      --red: #B91C1C;
      --rail-emerald-bg: rgba(4, 120, 87, 0.1);
      --rail-sky-bg: rgba(3, 105, 161, 0.1);
      --rail-blue-bg: rgba(29, 78, 216, 0.1);
      --rail-amber-bg: rgba(180, 83, 9, 0.1);
      --code-bg: #F8FAFC;
      --shadow: 0 6px 18px rgba(15, 23, 42, 0.08);
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.45;
      padding: 20px 20px 56px;
    }}
    .wrap {{ max-width: 1680px; margin: 0 auto; }}
    header {{
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      flex-wrap: wrap;
      gap: 14px;
      padding-bottom: 16px;
      border-bottom: 1px solid var(--border);
      margin-bottom: 16px;
    }}
    h1 {{ margin: 0; font-size: 22px; font-weight: 750; letter-spacing: -0.02em; }}
    .subtitle {{ color: var(--muted); font-size: 13px; margin-top: 4px; }}
    .top-actions {{ display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }}
    .profile-pill {{
      background: rgba(16, 185, 129, 0.16);
      color: var(--emerald);
      border: 1px solid rgba(16, 185, 129, 0.4);
      padding: 5px 10px;
      border-radius: 999px;
      font-size: 11px;
      font-weight: 700;
      letter-spacing: 0.04em;
      text-transform: uppercase;
    }}
    .btn {{
      background: var(--surface);
      color: var(--text);
      border: 1px solid var(--border-strong);
      border-radius: 8px;
      padding: 6px 11px;
      font-size: 12px;
      font-weight: 600;
      cursor: pointer;
      text-decoration: none;
      transition: border-color 0.15s ease, background 0.15s ease;
    }}
    .btn:hover {{ border-color: var(--sky); background: var(--surface-2); }}

    .toolbar {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 12px;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 12px 14px;
      margin-bottom: 14px;
    }}
    .legend-bar {{ display: flex; flex-wrap: wrap; gap: 14px; align-items: center; }}
    .legend-item {{ display: flex; align-items: center; gap: 6px; font-size: 12px; }}
    .legend-desc {{ color: var(--muted); font-size: 11.5px; max-width: 260px; }}
    .role-bar {{ display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }}
    .role-btn {{
      background: var(--surface-2);
      color: var(--muted);
      border: 1px solid var(--border);
      border-radius: 999px;
      padding: 4px 10px;
      font-size: 11.5px;
      font-weight: 600;
      cursor: pointer;
    }}
    .role-btn:hover {{ color: var(--text); border-color: var(--sky); }}
    .role-btn.active {{
      background: var(--blue);
      color: #FFFFFF;
      border-color: var(--blue);
    }}

    .rules-strip {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
      gap: 10px;
      margin-bottom: 18px;
    }}
    .rule-card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-left: 3px solid var(--sky);
      border-radius: 10px;
      padding: 9px 12px;
      font-size: 11.5px;
      display: flex;
      flex-direction: column;
      gap: 2px;
    }}
    .rule-card strong {{ font-size: 12px; color: var(--text); }}
    .rule-card span {{ color: var(--muted); }}

    .board-scroll {{ overflow-x: auto; padding-bottom: 8px; }}
    .board-inner {{ min-width: 1240px; display: flex; flex-direction: column; gap: 16px; }}

    .lane-section {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 14px;
      box-shadow: var(--shadow);
    }}
    .lane-header {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-bottom: 12px;
      padding-bottom: 8px;
      border-bottom: 1px solid var(--border);
    }}
    .lane-title {{
      font-size: 12px;
      font-weight: 750;
      letter-spacing: 0.06em;
      text-transform: uppercase;
      color: var(--sky);
    }}
    .lane-hint {{ font-size: 11.5px; color: var(--muted); }}

    .six-grid {{
      display: grid;
      grid-template-columns: repeat(6, minmax(190px, 1fr));
      gap: 10px;
      align-items: stretch;
    }}

    .stage-col, .io-col, .git-col {{
      background: var(--surface-2);
      border: 1px solid var(--border);
      border-radius: 11px;
      padding: 10px;
      display: flex;
      flex-direction: column;
      gap: 9px;
      transition: opacity 0.18s ease, transform 0.18s ease, border-color 0.18s ease;
    }}
    .dimmed {{ opacity: 0.26; }}
    .accent-sky {{ border-top: 3px solid var(--sky); }}
    .accent-teal {{ border-top: 3px solid var(--teal); }}
    .accent-blue {{ border-top: 3px solid var(--blue); }}
    .accent-amber {{ border-top: 3px solid var(--amber); }}
    .accent-emerald {{ border-top: 3px solid var(--emerald); }}

    .stage-title-row {{ display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }}
    .stage-num {{
      width: 21px;
      height: 21px;
      border-radius: 6px;
      background: var(--surface-3);
      color: var(--text);
      font-size: 11px;
      font-weight: 800;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
    }}
    .stage-title-row h3 {{ margin: 0; font-size: 13.5px; font-weight: 700; flex: 1; }}
    .zone-tag {{
      font-size: 9.5px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      color: var(--muted);
      background: var(--surface);
      border: 1px solid var(--border);
      padding: 2px 6px;
      border-radius: 999px;
    }}

    .kanban-strip {{ display: flex; flex-wrap: wrap; gap: 4px; margin-top: 6px; }}
    .k-pill {{
      font-size: 10px;
      font-weight: 600;
      padding: 2px 6px;
      border-radius: 5px;
      border: 1px solid var(--border);
    }}
    .k-queue {{ background: rgba(148, 163, 184, 0.12); color: var(--muted); }}
    .k-active {{ background: rgba(56, 189, 248, 0.16); color: var(--sky); border-color: rgba(56, 189, 248, 0.35); }}
    .k-handoff {{ background: rgba(245, 158, 11, 0.15); color: var(--amber); border-color: rgba(245, 158, 11, 0.35); }}
    .k-done {{ background: rgba(16, 185, 129, 0.18); color: var(--emerald); border-color: rgba(16, 185, 129, 0.4); }}

    .role-strip {{ display: flex; flex-wrap: wrap; gap: 4px; margin-top: 5px; }}
    .role-chip {{
      font-size: 10px;
      color: var(--muted);
      background: var(--code-bg);
      padding: 1px 6px;
      border-radius: 4px;
    }}

    .group-label {{
      font-size: 10px;
      font-weight: 750;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      color: var(--muted);
      margin-bottom: 5px;
    }}
    .cmd-group {{ display: flex; flex-direction: column; gap: 5px; }}
    .cmd-card {{
      width: 100%;
      text-align: left;
      background: var(--code-bg);
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 6px 8px;
      cursor: pointer;
      transition: border-color 0.15s ease, transform 0.1s ease;
    }}
    .cmd-card:hover {{ border-color: var(--sky); transform: translateY(-1px); }}
    .cmd-top {{ display: flex; justify-content: space-between; align-items: center; gap: 4px; flex-wrap: wrap; }}
    .cmd-card code {{
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      font-size: 11px;
      font-weight: 700;
      color: var(--sky);
    }}
    .cmd-desc {{ font-size: 10.5px; color: var(--muted); margin-top: 3px; line-height: 1.35; }}

    .comp-pills {{ display: flex; flex-wrap: wrap; gap: 4px; }}
    .cmd-pill {{
      background: var(--surface);
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 3px 7px;
      cursor: pointer;
      font-size: 10.5px;
    }}
    .cmd-pill:hover {{ border-color: var(--teal); }}
    .cmd-pill code {{
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      font-size: 10.5px;
      color: var(--text);
    }}
    .hide-comp .comp-group {{ display: none; }}

    .trig-badge, .trig-mini {{
      display: inline-flex;
      align-items: center;
      gap: 3px;
      font-weight: 750;
      border-radius: 999px;
      white-space: nowrap;
    }}
    .trig-badge {{ padding: 2px 8px; font-size: 10.5px; }}
    .trig-mini {{ padding: 1px 6px; font-size: 9px; letter-spacing: 0.02em; }}
    .trig-auto {{ background: rgba(56, 189, 248, 0.15); color: var(--sky); border: 1px solid rgba(56, 189, 248, 0.35); }}
    .trig-ci {{ background: rgba(16, 185, 129, 0.16); color: var(--emerald); border: 1px solid rgba(16, 185, 129, 0.38); }}
    .trig-ok {{ background: rgba(245, 158, 11, 0.16); color: var(--amber); border: 1px solid rgba(245, 158, 11, 0.4); }}

    .io-box {{ display: flex; flex-direction: column; gap: 5px; }}
    .io-arrow {{ text-align: center; font-size: 14px; font-weight: 800; color: var(--muted); line-height: 1; }}
    .art-item {{
      display: flex;
      align-items: flex-start;
      gap: 6px;
      font-size: 11px;
      background: var(--code-bg);
      border: 1px solid var(--border);
      border-radius: 7px;
      padding: 5px 7px;
    }}
    .art-tag {{
      font-size: 8.5px;
      font-weight: 800;
      padding: 2px 5px;
      border-radius: 4px;
      white-space: nowrap;
      flex-shrink: 0;
      margin-top: 1px;
    }}
    .art-slate {{ background: rgba(148, 163, 184, 0.16); color: var(--muted); }}
    .art-sky {{ background: rgba(56, 189, 248, 0.16); color: var(--sky); }}
    .art-teal {{ background: rgba(20, 184, 166, 0.16); color: var(--teal); }}
    .art-blue {{ background: rgba(59, 130, 246, 0.18); color: var(--blue); }}
    .art-amber {{ background: rgba(245, 158, 11, 0.18); color: var(--amber); }}
    .art-emerald {{ background: rgba(16, 185, 129, 0.18); color: var(--emerald); }}
    .art-red {{ background: rgba(239, 68, 68, 0.18); color: var(--red); }}

    .metro-box {{
      background: var(--code-bg);
      border: 1px solid var(--border);
      border-radius: 11px;
      padding: 8px 6px;
      margin-bottom: 10px;
    }}
    .metro-svg {{ width: 100%; height: auto; display: block; }}

    .git-branch code {{
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      font-size: 11.5px;
      font-weight: 750;
      color: var(--emerald);
    }}
    .git-refs {{
      display: flex;
      flex-direction: column;
      gap: 2px;
      font-size: 10.5px;
      color: var(--muted);
      margin-top: 4px;
    }}
    .git-life {{
      margin: 6px 0 0;
      font-size: 10.5px;
      color: var(--muted);
      background: var(--code-bg);
      border-left: 2px solid var(--border-strong);
      padding: 5px 7px;
      border-radius: 4px;
    }}
    .git-events {{
      list-style: none;
      margin: 0;
      padding: 0;
      display: flex;
      flex-direction: column;
      gap: 6px;
    }}
    .git-ev {{
      background: var(--code-bg);
      border: 1px solid var(--border);
      border-radius: 7px;
      padding: 6px 7px;
      display: flex;
      flex-direction: column;
      gap: 4px;
    }}
    .ev-text {{ display: flex; flex-direction: column; gap: 2px; font-size: 10.5px; }}
    .ev-text strong {{ color: var(--text); font-weight: 650; }}
    .ev-text span {{ color: var(--muted); }}

    details.bug-panel {{
      margin-top: 18px;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 14px 16px;
      box-shadow: var(--shadow);
    }}
    details.bug-panel summary {{
      cursor: pointer;
      font-size: 13.5px;
      font-weight: 750;
      color: var(--text);
      list-style: none;
      display: flex;
      justify-content: space-between;
      align-items: center;
    }}
    details.bug-panel summary::-webkit-details-marker {{ display: none; }}
    .bug-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(290px, 1fr));
      gap: 12px;
      margin-top: 14px;
    }}
    .bug-card {{
      background: var(--surface-2);
      border: 1px solid var(--border);
      border-radius: 11px;
      padding: 12px;
      display: flex;
      flex-direction: column;
      gap: 7px;
      font-size: 11.5px;
    }}
    .bug-amber {{ border-top: 3px solid var(--amber); }}
    .bug-orange {{ border-top: 3px solid var(--orange); }}
    .bug-blue {{ border-top: 3px solid var(--blue); }}
    .bug-red {{ border-top: 3px solid var(--red); }}
    .bug-head {{ display: flex; align-items: center; gap: 8px; }}
    .bug-num {{
      font-size: 11px;
      font-weight: 800;
      padding: 2px 7px;
      border-radius: 6px;
      background: var(--surface-3);
    }}
    .bug-head h4 {{ margin: 0; font-size: 13px; }}
    .bug-cmd {{ align-self: flex-start; }}
    .bug-row {{ color: var(--muted); }}
    .bug-row strong {{ color: var(--text); }}
    .bug-row code {{
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      font-size: 11px;
      color: var(--sky);
    }}

    footer {{
      margin-top: 20px;
      text-align: center;
      font-size: 11.5px;
      color: var(--muted);
    }}
    footer code {{ font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }}

    #toast {{
      position: fixed;
      bottom: 20px;
      right: 20px;
      background: var(--emerald);
      color: #052E16;
      font-weight: 700;
      font-size: 12.5px;
      padding: 9px 14px;
      border-radius: 9px;
      box-shadow: var(--shadow);
      opacity: 0;
      pointer-events: none;
      transform: translateY(8px);
      transition: opacity 0.18s ease, transform 0.18s ease;
    }}
    #toast.show {{ opacity: 1; transform: translateY(0); }}

    @media print {{
      body {{ padding: 8px; }}
      .top-actions, .role-bar {{ display: none; }}
      .board-inner {{ min-width: 0; }}
    }}
  </style>
</head>
<body>
  <div class="wrap" id="app">
    <header>
      <div>
        <h1>{esc(spec["title"])}</h1>
        <div class="subtitle">{esc(spec["subtitle"])}</div>
      </div>
      <div class="top-actions">
        <span class="profile-pill">Profile: {esc(spec["profile"])}</span>
        <a class="btn" href="process-quick-reference.md">Markdown / Mermaid</a>
        <a class="btn" href="role-command-quick-reference.md">Role Cheat Sheet</a>
        <button class="btn" id="toggle-comp" type="button">Hide Complementary</button>
        <button class="btn" id="toggle-theme" type="button">Light Mode</button>
      </div>
    </header>

    <section class="toolbar" aria-label="Legend and role filter">
      <div class="legend-bar">{legend_html}</div>
      <div class="role-bar" role="group" aria-label="Filter stages by role">{role_buttons}</div>
    </section>

    <section class="rules-strip" aria-label="Core invariants">{rules_html}</section>

    <main class="board-scroll">
      <div class="board-inner">
        <section class="lane-section">
          <div class="lane-header">
            <span class="lane-title">Lane 1 · Process Stages, Kanban States &amp; Commands</span>
            <span class="lane-hint">Click any command pill to copy to clipboard</span>
          </div>
          <div class="six-grid">{"".join(stage_cols_lane1)}</div>
        </section>

        <section class="lane-section">
          <div class="lane-header">
            <span class="lane-title">Lane 2 · Artifacts Flow (Input → Output)</span>
            <span class="lane-hint">Upstream stages keep docs/features/ read-only (PHOTO RO); Delivery syncs it via /refin sync</span>
          </div>
          <div class="six-grid">{"".join(stage_cols_lane2)}</div>
        </section>

        <section class="lane-section">
          <div class="lane-header">
            <span class="lane-title">Lane 3 · Git Branches &amp; Auto Commit / Merge / CI Points (app Profile)</span>
            <span class="lane-hint">feature/* cuts from clean main, stays alive in Dev/QA, and promotes selectively to main</span>
          </div>
          <div class="metro-box">{_render_git_metro_svg()}</div>
          <div class="six-grid">{"".join(stage_cols_lane3)}</div>
        </section>
      </div>
    </main>

    <details class="bug-panel" open>
      <summary>
        <span>The 4 Bug &amp; Hotfix Paths (app Profile Exceptions)</span>
        <span class="lane-hint">Click to collapse / expand</span>
      </summary>
      <div class="bug-grid">{bug_cards}</div>
    </details>

    <footer>
      Generated deterministically from <code>{esc(spec["sourcePath"])}</code> via <code>python .agents/scripts/generate_process_map.py</code>.
    </footer>
  </div>

  <div id="toast" role="status" aria-live="polite"></div>

  <script>
    (function () {{
      const root = document.documentElement;
      const app = document.getElementById("app");
      const toast = document.getElementById("toast");
      let toastTimer = null;

      function showToast(msg) {{
        toast.textContent = msg;
        toast.classList.add("show");
        clearTimeout(toastTimer);
        toastTimer = setTimeout(() => toast.classList.remove("show"), 1600);
      }}

      document.querySelectorAll("[data-copy]").forEach((btn) => {{
        btn.addEventListener("click", () => {{
          const text = btn.getAttribute("data-copy") || "";
          if (navigator.clipboard && navigator.clipboard.writeText) {{
            navigator.clipboard.writeText(text).then(() => showToast("Copied: " + text));
          }} else {{
            showToast("Command: " + text);
          }}
        }});
      }});

      const roleBtns = document.querySelectorAll(".role-btn");
      const cols = document.querySelectorAll("[data-roles]");
      roleBtns.forEach((btn) => {{
        btn.addEventListener("click", () => {{
          const role = btn.getAttribute("data-role");
          roleBtns.forEach((b) => b.classList.toggle("active", b === btn));
          cols.forEach((col) => {{
            if (role === "ALL") {{
              col.classList.remove("dimmed");
            }} else {{
              const list = (col.getAttribute("data-roles") || "").split(",");
              col.classList.toggle("dimmed", !list.includes(role));
            }}
          }});
        }});
      }});

      const compBtn = document.getElementById("toggle-comp");
      compBtn.addEventListener("click", () => {{
        const hidden = app.classList.toggle("hide-comp");
        compBtn.textContent = hidden ? "Show Complementary" : "Hide Complementary";
      }});

      const themeBtn = document.getElementById("toggle-theme");
      themeBtn.addEventListener("click", () => {{
        const next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
        root.setAttribute("data-theme", next);
        themeBtn.textContent = next === "dark" ? "Light Mode" : "Dark Mode";
      }});
    }})();
  </script>
</body>
</html>
"""


def expected_outputs(repo_root: Path) -> dict[Path, str]:
    spec = load_spec(repo_root / SPEC_REL)
    return {
        repo_root / MD_REL: render_markdown(spec),
        repo_root / HTML_REL: render_html(spec),
    }


def check_drift(repo_root: Path) -> list[tuple[Path, str]]:
    spec_path = repo_root / SPEC_REL
    if not spec_path.is_file():
        return []
    issues: list[tuple[Path, str]] = []
    for target, expected in expected_outputs(repo_root).items():
        if not target.is_file():
            issues.append((target.relative_to(repo_root), "Missing generated process map; run .agents/scripts/generate_process_map.py"))
        elif target.read_text("utf-8") != expected:
            issues.append((target.relative_to(repo_root), "Stale process map (differs from process-map.json); run .agents/scripts/generate_process_map.py"))
    return issues


def write_outputs(repo_root: Path) -> list[Path]:
    written: list[Path] = []
    for target, content in expected_outputs(repo_root).items():
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, "utf-8", newline="\n")
        written.append(target)
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate ShuhariSpec Process Quick-Reference Markdown and HTML")
    parser.add_argument("--repo-root", type=Path, default=None, help="Repository root containing docs/guides/process-map.json")
    parser.add_argument("--check", action="store_true", help="Exit non-zero if generated files are missing or stale")
    parser.add_argument("--open", action="store_true", dest="open_html", help="Open generated HTML map in default browser")
    args = parser.parse_args(argv)

    repo_root = args.repo_root.resolve() if args.repo_root else default_repo_root()
    spec_path = repo_root / SPEC_REL
    if not spec_path.is_file():
        print(f"[FAIL] Spec file not found: {spec_path}", file=sys.stderr)
        return 1

    if args.check:
        drift = check_drift(repo_root)
        if drift:
            for rel_path, message in drift:
                print(f"[DRIFT] {rel_path.as_posix()}: {message}", file=sys.stderr)
            return 1
        print("[OK] Process quick-reference Markdown and HTML are up to date.")
        return 0

    written = write_outputs(repo_root)
    for path in written:
        print(f"[OK] Generated {path.relative_to(repo_root).as_posix()}")

    if args.open_html:
        webbrowser.open((repo_root / HTML_REL).resolve().as_uri())

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
