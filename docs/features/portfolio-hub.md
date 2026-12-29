# Feature: Hub & Satellite Multi-Project Portfolio Governance (`/portfolio`)

- **Domain:** `portfolio-hub`
- **Status:** Active
- **Last Synced Story:** `#11`

---

## 1. Purpose & Actors
Provides multi-repository portfolio governance using a **Hub & Satellite** architecture while preserving full satellite autonomy over `D1–D4` / Fibonacci SP estimates (`/estimates`) and delivery target dates.

- **Actors:** Portfolio Owner / Delivery Lead, Satellite Maintainer, AI Agent (`orchestrator`).

---

## 2. Consolidated Behaviors & Contracts

### 2.1 Hub & Satellite Configuration (`project-config.schema.json`)
- Top-level `role` (`"standalone" | "hub" | "satellite"`, defaults to `"standalone"` when omitted for full backward compatibility).
- `hub`: `{ id, localPath, kanban }` used by satellite repositories.
- `portfolio`: `{ satellites[], resourceLimits: { defaultWipLimit, perUser }, scheduling: { mode, workdaysOnly, defaultDays, bugSlotDays, startDate } }` used by Hub repositories.
- `objectives.json`: supports optional `schedulingOrder: [{ satellite, issueId }]` exported by the *What-If* simulator.
- Schemas: `kit/schemas/project-config.schema.json`, `kit/schemas/portfolio-objectives.schema.json`, `kit/schemas/portfolio-snapshot.schema.json`.

### 2.2 `/portfolio` CLI (`init`, `link`, `sync`)
- **Zero Kit Replication:** Hub repositories consume `/portfolio` via the ShuhariSpec plugin or workspace (`kitMode`) without copying skill scripts into the Hub repo.
- **`/portfolio init`:** Scaffolds `docs/portfolio/objectives.json`, `docs/portfolio/snapshots/.gitkeep`, and `docs/portfolio/README.md`, and sets `role: "hub"` in `.agents/project-config.json`.
- **`/portfolio link`:** Idempotently registers or updates a satellite in `portfolio.satellites[]` (`id`, `name`, `localPath`, `kanban`, `velocitySpPerWeek`).
- **`/portfolio sync`:** Read-only on-demand pull merging local satellite data (`docs/metrics/estimates.jsonl` for `spDraft`, `spBaseline`, `spRevised`, public `.agents/team-map.json` only — never `.agents/team-contacts.local.json`) with remote Kanban issues (`gitlab` adapter via `glab api`, parsing `sp:<N>` and `type:*` labels).
  - Resolves effective effort per issue using strict precedence: `type:bug` forced to `0 SP` (`spSource: "bug"`), otherwise `spRevised > spBaseline > spDraft > sp:* label > none`, tracking `spDraft` and `spEffective` in drift diffs.
  - Writes immutable timestamped snapshots (`docs/portfolio/snapshots/YYYY-MM-DDTHH-MM-SSZ.json`) and computes baseline-vs-current drift (`spDraft`, `spBaseline`, `spRevised`, `spEffective`, `stage`, `priority`, `dueDate` + `deltaDays`).
  - **Offline / Unreachable Fallback:** Falls back to the satellite's latest cached snapshot entry with `status: "cached"` and a `staleWarning` instead of aborting.
  - Supports `--mock` fixture mode and `--offline` mode.

### 2.3 Queue-Based Capacity Scheduler (RCPSP), Guardrails & Prioritization (`#9`, `#11`)
- **`cpm_engine.py`:** Builds a cross-satellite DAG from `docs/portfolio/objectives.json` (`blocks` / `depends_on`, optional `schedulingOrder`) and the latest snapshot.
  - **Cycle Detection:** Fails fast with `CycleError` and the exact cycle path (`A#12 -> B#15 -> A#12`) without writing outputs.
  - **Queue-Based Capacity Leveling (RCPSP):** Schedules open items over `workdaysOnly: true` (Mon–Fri, or 7d/wk) in priority queue order (`active stage > manual schedulingOrder > stage rank > Objective weight > prio:* > key`) using `mode: "serial"` (`WIP = 1` global default for solo) or `"per-assignee"` (`resourceLimits`).
  - **Effort Fallback Cascade:** `spEffective` (`spRevised > spBaseline > spDraft > sp:* label`) via `velocitySpPerWeek`, `defaultDays` (`3` workdays default, badged `~est` dashed) for unestimated non-bugs, and `bugSlotDays` (`1` workday operational slot) for `type:bug` (`0 SP`).
  - **Target Guardrails:** Treats `issue.dueDate`, `milestone.dueDate`, and `Objective.targetDate` as non-forcing guardrails, computing slack (`-Nd` green) or overrun (`+Nd` red) against the leveled `endDate`.
  - Computes `es`, `ef`, `ls`, `lf`, `slack`, and `isCriticalPath` without ever mutating satellite SP or dates.
- **`resource_conflicts.py`:** Flags overlapping cross-satellite assignments per canonical `.agents/team-map.json` `id` (zero PII):
  - `HIGH`: ≥ 2 overlapping Critical Path items across distinct satellites.
  - `MEDIUM`: overlapping active items exceeding `wipLimit` (default `2`, overridable via `portfolio.resourceLimits.perUser.<id>.wipLimit`).
- **`/portfolio prioritize` (`prioritize.py`):** Ranks open items by Objective weight × Critical Path boost; dry-run prints exact cross-repo `glab` `prio:*` swap commands and `[Hub]` notes; `--apply --yes` executes only after **1 OK Gate**.

### 2.4 Dual-View Roadmap, *What-If* Simulator & Deterministic Exports (`#9`, `#11`)
- **`/portfolio roadmap` (`roadmap_html.py`, `roadmap_svg.py`, `roadmap_md.py`):**
  - **Interactive HTML (`reports/portfolio-roadmap.html`):** Zero-dependency standalone **Macro View** (priority-ordered Satellite swimlanes with empty-satellite toggle, Objective swimlanes, date axis ticks, solid committed vs. dashed `draft`/`~est` bars, vertical Milestone/Objective/Due guardrail lines with `-Nd`/`+Nd`, Critical Path highlight, SVG dependency arrows, Item Detail Drawer) + **Calendar View** (monthly grid synchronized with live *What-If* state and guardrail date badges) + **Rich Issue Tooltips** on hover (full title, window, effort source, guardrail variance, owners) + **Interactive *What-If* Queue Simulator** (`↑`/`↓` reorder, inline `prio:*` selector, `serial`/`per-assignee` mode toggle, live JS recalculation, and copyable `objectives.json` `schedulingOrder` + `glab` command exports — read-only with 1 OK Gate), **Detailed View** (multi-filter drill-down + Priority Dry-Run preview), inline Static SVG tab, `en` / `pt-BR`, and Dark/Light themes.
  - **Deterministic SVG (`docs/portfolio/roadmap.svg`) & Markdown (`docs/portfolio/ROADMAP.md`):** Byte-identical across reruns on the same snapshot (no wall-clock timestamps; locked to `capturedAt`).
  - Supports `--mock` and `--lang en|pt-BR`.
