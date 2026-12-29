# Feature: Hub & Satellite Multi-Project Portfolio Governance (`/portfolio`)

- **Domain:** `portfolio-hub`
- **Status:** Active
- **Last Synced Story:** `#14`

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

### 2.3 Queue-Based Capacity Scheduler (RCPSP), Team-Map Inference & Critical Chain (`#9`, `#11`, `#13`, `#14`)
- **`cpm_engine.py`:** Builds a cross-satellite DAG from `docs/portfolio/objectives.json` (`blocks` / `depends_on`, `milestones[]`, optional `schedulingOrder`) and the latest snapshot.
  - **Cycle Detection:** Fails fast with `CycleError` and the exact cycle path (`A#12 -> B#15 -> A#12`) without writing outputs.
  - **Queue-Based Capacity Leveling (RCPSP):** Schedules open items over `workdaysOnly: true` (Mon–Fri, or 7d/wk) using `mode: "per-assignee"` (`WIP = 1` default) or `"serial"`. Active WIP (`Development`/`Prototype`/`post-Dev`) drains first (`-activeStageRank`), while waiting items (`Refin`, `*Backlog`, `Open`) strictly prioritize Business Objective weight (`-objectiveWeight` > `-activeStageRank` > `-priorityRank` supporting EN & PT-BR `prio:alta`/`media`/`baixa`). Post-Dev stages (`QABacklog`, `QA`, `Done`, `Staging*`, `PreProd*`) schedule as `0d` markers; `paused` objectives/satellites are excluded to the unscheduled tray.
  - **Team-Map Resource Inference:** When an issue has no explicit GitLab assignee, resolves active `Dev` member(s) from the satellite's `.agents/team-map.json` (1 `Dev` -> queues on that person across satellites; `>= 2` `Dev`s -> assigns earliest free `Dev`; per-satellite fallback only if `team-map.json` is absent).
  - **Simplified Critical Chain:** Combines logical (`blocks`/`depends_on`) and same-resource sequencing edges to compute both Portfolio Critical Path (`isCriticalPath`) and Per-Objective Critical Chain (`isObjectiveCritical`).
  - **Effort Fallback Cascade:** `spEffective` (`spRevised > spBaseline > spDraft > sp:* label`) via `velocitySpPerWeek`, `defaultDays` (`3` workdays default, badged `~est` dashed) for unestimated non-bugs, and `bugSlotDays` (`1` workday operational slot) for `type:bug` (`0 SP`).
  - **Multi-Milestone Objectives & 3-State Risk Signaling:** Evaluates `objectives[].milestones[]` (or legacy `targetDate`) as `on_track` (slack `> atRiskSlackDays` [default `2`] workdays & frozen SP), `at_risk` (slack `0–2d` or any contributing item still `draft`/`~est`), or `delayed` (`+Nd` overrun).

### 2.4 Unified Roadmap Dashboard, *What-If* Simulator & Deterministic Exports (`#9`, `#11`, `#14`)
- **`/portfolio roadmap` (`roadmap_html.py`, `roadmap_svg.py`, `roadmap_md.py`):**
  - **Interactive HTML (`reports/portfolio-roadmap.html`):** Zero-dependency standalone **Executive Summary by Business Objective** (health status, progress, remaining SP, next milestone, live `↑`/`↓` priority controls) + **Unified Timeline View** (default **By Objective** swimlanes with toggle to **By Project**, two-tier top Calendar Header with `Fit | Day | Week | Month` Zoom, strictly effort-proportional bars, solid frozen vs. dashed `draft`/`~est` bars, `0d` post-Dev markers, scoped Objective milestones inside their own swimlane, yellow `#F59E0B` dependency arrows, Critical Chain border + `CP` badge, rich hover tooltips, Item Detail Drawer, and Copy/Download `objectives.json` export — read-only with 1 OK Gate), **Detailed View**, inline Static SVG tab, `en` / `pt-BR`, and Dark/Light themes.
  - **Deterministic SVG (`docs/portfolio/roadmap.svg`) & Markdown (`docs/portfolio/ROADMAP.md`):** Byte-identical across reruns on the same snapshot (locked to `capturedAt`), including Objective Executive Summary in Markdown.
  - Supports `--mock` and `--lang en|pt-BR`.
