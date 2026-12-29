# Transient Refinement Spec — Issue #14: Portfolio Roadmap v2

- **Issue:** `#14` (`feat(portfolio): roadmap v2 - executive summary, calendar zoom, team-map critical chain, objective milestones, and auto draft estimation`)
- **Stage:** `Refin`
- **Target Living Feature Specs:** `docs/features/portfolio-hub.md`, `docs/features/requirements-refinement.md`
- **Prototype Required:** `yes` (`docs/prototypes/issue-14/portfolio-roadmap.html`)
- **Prerequisite Merge:** `#13` (`fix/13-rcpsp-objective-priority`) must merge into `main` before cutting `feature/14-*` so `0d` post-Dev stages, paused objectives/satellites, Objective-first waiting queue, and PT-BR priorities are preserved as the base.

> **Transient Artifact:** Created during `Refin` to lock schemas, algorithms, and UI contracts without mutating `docs/features/` prematurely. Will be consolidated via `/refin sync 14` and removed on `feature/14-*`.

---

## 1. Data & Schema Contracts

### 1.1 `kit/schemas/portfolio-objectives.schema.json` (Backward-Compatible Extension)
Add optional `milestones[]` on each item in `objectives[]`:

```json
{
  "id": "OBJ-1",
  "title": "Q1 Ecosystem Core & Billing",
  "weight": 100,
  "status": "active",
  "targetDate": "2027-01-20",
  "milestones": [
    {
      "id": "M1",
      "title": "MVP Scheduler Live",
      "targetDate": "2027-01-12",
      "items": [
        { "satellite": "shuharispec", "issueId": 10 },
        { "satellite": "shuharispec", "issueId": 11 }
      ]
    },
    {
      "id": "M2",
      "title": "Billing Beta",
      "targetDate": "2027-01-20"
    }
  ],
  "items": [
    { "satellite": "shuharispec", "issueId": 10 },
    { "satellite": "shuharispec", "issueId": 11 },
    { "satellite": "my-app", "issueId": 42 }
  ]
}
```

- **Fallback Rule:** If `milestones` is omitted/empty and `targetDate` is set, synthesize a single milestone `{ id: obj.id, title: obj.title, targetDate: obj.targetDate, items: null }`.
- **Scope Rule:** When `milestone.items` is omitted/empty, the milestone covers **all items belonging to that Objective**. When `milestone.items` is provided, it covers only those listed items.

### 1.2 `kit/schemas/project-config.schema.json`
- Update `portfolio.scheduling.mode` default from `"serial"` to `"per-assignee"` (still accepting `"serial"` for explicit override).
- Update `portfolio.resourceLimits.defaultWipLimit` default to `1` for scheduling capacity leveling (`WIP = 1` per person).
- Add optional `portfolio.scheduling.atRiskSlackDays` (integer, default `2` workdays).

---

## 2. Scheduler & Simplified Critical Chain (`cpm_engine.py` + HTML JS Simulator)

### 2.1 Resource Resolution (`team-map.json` Inference)
For each schedulable item (`dateSource != "unscheduled"` and `durationDays > 0`):
1. If `issue.canonicalAssignees` is non-empty -> use explicit `canonicalAssignees` (`resourceSource = "assignee"`).
2. Else inspect `snapshot.satellites[sat].team` for active members whose `roles` include `"Dev"` (case-insensitive):
   - **1 active `Dev`:** assign `[dev.id]` (`resourceSource = "team-map"`). Cross-satellite issues owned by the same `dev.id` share the same `WIP=1` queue.
   - **>= 2 active `Dev`s:** when scheduling the item, choose the `Dev` whose earliest available continuous slot (`>= pred_ready`) is earliest (deterministic tie-break by `dev.id`), and record that single assigned `dev.id` (`resourceSource = "team-map-balanced"`).
3. Else (no `team-map.json` or no active `Dev`) -> assign `[f"sat:{sat}:dev"]` (`resourceSource = "satellite-fallback"`).

### 2.2 Queue Priority Order (Preserving `#13` Fixes)
1. `activeGroup`: `0` (in-progress `Development`/`Prototype`/`post-Dev`) before `1` (waiting: `Refin`, `*Backlog`, `Open`). `paused` objectives/satellites are excluded (`unscheduled` / `paused` tray).
2. Explicit `schedulingOrder` override (if present).
3. For `activeGroup == 0`: `-activeStageRank`, then `-objectiveWeight`.
4. For `activeGroup == 1`: `-objectiveWeight` (Objective priority strictly wins), then `-activeStageRank`.
5. `-priorityRank` (`prio:high`/`prio:alta` > `prio:medium`/`prio:media` > `prio:low`/`prio:baixa`).
6. Stable tie-break by node key (`satellite#id`).

### 2.3 Simplified Critical Chain (Logical + Resource Edges)
- While leveling in `per-assignee` (or `serial`) mode, whenever item `B` starts immediately after item `A` on the same resource `uid` (i.e., `A` was the immediately preceding task on `uid` blocking `B` from starting earlier), record a **resource dependency edge** `A -> B` (`kind: "resource"`, `resource: uid`).
- Combine logical edges (`blocks`/`depends_on`) + resource edges into the effective execution DAG for backward-pass slack calculation:
  - **Portfolio Critical Chain (`isCriticalPath`):** `slack == 0` relative to `project_duration`.
  - **Per-Objective Critical Chain (`isObjectiveCritical`):** for each Objective `O`, backward pass from `O`'s latest `ef` across `O`'s items + their upstream logical/resource blockers; items with `objectiveSlack == 0` are flagged as driving `O`'s delivery date & milestones.

### 2.4 Objective Milestone Evaluation (3 States)
For each Objective `O` and each milestone `M` of `O`:
- Collect contributing scheduled items `S(M)` (`M.items` if defined, else all items of `O`).
- `projectedEndDate` = max `endDate` across `S(M)` (or `null` if no scheduled items).
- `varianceDays` = calendar/workday diff `(projectedEndDate - M.targetDate)` (positive = overrun `+Nd`, negative/zero = ahead/on-time `-Nd`).
- `hasUnfrozenEstimates` = any item in `S(M)` has `effortSource in ("draft", "default_est")` (excluding `0d` `post_dev` and `bug`).
- **Status Classification:**
  - `"delayed"` (🔴 Atrasado): `projectedEndDate > M.targetDate` (`varianceDays > 0`).
  - `"at_risk"` (🟡 Em Risco): `varianceDays <= 0` AND (`slackWorkdays <= atRiskSlackDays` (default `2`) **OR** `hasUnfrozenEstimates`).
  - `"on_track"` (🟢 No Prazo): `varianceDays <= 0` AND `slackWorkdays > atRiskSlackDays` AND not `hasUnfrozenEstimates`.
- Objective overall health = worst status across its milestones (`delayed` > `at_risk` > `on_track`, or `"on_track"` if no milestones).

---

## 3. Automatic Draft Estimation Lifecycle (`/idea`, `/refin`, `/estimates`)

1. **Issue Creation (`/idea`, `/refin start`):** Instruct agents to automatically run `estimate_sp.py score --issue <id> ... --event draft` upon creating or starting refinement on any non-bug issue (recording initial `sp_draft` without applying a `sp:*` Kanban label).
2. **During Refinement (`/refin summary`, `/refin plan`, `/refin check`):** Whenever scope or requirements change before `/refin finish`, re-run `estimate_sp.py score --issue <id> ... --event draft --reason "<delta>"` to append an updated `draft` revision (preserved in append-only `docs/metrics/estimates.jsonl`; `local_adapter.py` automatically resolves the latest `spDraft`).
3. **Refinement Freeze (`/refin finish`):** Lock `sp_baseline` (`--event baseline`) and apply `sp:<N>` label on GitLab. Keep `--event revised` strictly for formal post-`Prototype` scope changes (`--reason` required).
4. **Manual GitLab Fallback:** Issues created directly in GitLab without `estimates.jsonl` entries continue to render dashed (`~est`, `defaultDays`) and mark impacted milestones as `At Risk`.

---

## 4. Dashboard UX Contract (`reports/portfolio-roadmap.html`)

### 4.1 Layout Hierarchy
1. **Header Bar:** Hub title, snapshot timestamp, quick actions (`Mode: per-assignee | serial`, `Hide/Show empty`, `Reset What-If`, `Lang: EN/PT-BR`, `Theme: Dark/Light`).
2. **Executive Summary Strip (by Business Objective):** Compact table/cards ordered by Objective priority (`weight` descending), showing per Objective:
   - Priority controls (`↑` / `↓`) — swaps Objective order/weights live.
   - Objective ID & Title + Health Pill (`🟢 On Track` / `🟡 At Risk` / `🔴 Delayed`).
   - Progress (`X done/post-Dev of Y items` + `SP remaining` + draft warning icon if unfrozen SP exists).
   - Next Milestone (`Title • Target Date • Projected Date • Variance -Nd/+Nd`).
   - Clicking an Objective filters/highlights its swimlane.
3. **Primary View Tabs (Simplified):**
   - **Timeline (Default):** Unified Calendar-header Gantt + Zoom toolbar (`Day | Week | Month | Fit`) + Swimlane toggle (**`By Objective` [default]** | **`By Project`**).
   - **Detailed View:** Filterable execution table + priority dry-run preview.
   - **Static SVG:** Deterministic vector preview.
   - *(Standalone monthly-grid Calendar View tab removed as redundant.)*

### 4.2 Unified Calendar Header, Zoom & Proportional Bars
- **Top Calendar Axis (2 tiers):**
  - Top tier: Month spans (`Jan 2027`, `Feb 2027`).
  - Bottom tier: Weeks (`W01`, `W02`) or Days (`Mon 04`, `Tue 05`) depending on Zoom level.
- **Zoom Presets:**
  - `Day`: `44px / day` (horizontal scroll enabled, day labels visible)
  - `Week`: `18px / day` (week boundaries + day ticks)
  - `Month`: `7px / day` (compact multi-month view)
  - `Fit` *(default)*: scales full timeline span cleanly into viewport width (`100%`).
- **Strict Effort Proportion:** Bar width is computed strictly from `(endDate + 1 - startDate) / totalSpan` (removing the old `Math.max(7, ...)` percentage distortion; only a tiny `6px` min pixel width for clickability on very zoomed-out `1d` items, with `0d` post-Dev rendered as compact diamond/pill markers).

### 4.3 Scoped Milestones, Yellow Dependencies & Critical Chain
- **Scoped Milestones:** In `By Objective` view, render an Objective's vertical milestone markers (`🎯 M1 (01-12)`) **exclusively inside that Objective's swimlane** (color-coded green / amber / red by milestone status). In `By Project` view, render only milestones relevant to items in that project (or toggleable).
- **Dependencies in Yellow:** Render all dependency SVG arrows in **yellow/amber (`#F59E0B`)** with arrowheads (`stroke-width: 1.8`).
- **Critical Chain Highlight:** Highlight bars on the Critical Chain with **coral-red border (`#F43F5E`) + `CP` badge** (keeping arrows unmistakably yellow).
- **Rich Hover Tooltip:** Issue key, title, project, objective, resource (`assignee` vs `team-map` inferred), effort & lock status (`8 SP frozen` vs `~8 SP draft` vs `~est`), window, dependencies, and milestone variance.
- **Auto-Reorganize & Export:** Clicking `↑ / ↓` on any Objective (or toggling mode/priority) recalculates the full schedule, Executive Summary, milestone health, and Critical Chain immediately in-browser, with **Copy / Download `objectives.json`** (weights + `schedulingOrder` updated; strictly read-only with 1 OK Gate for remote/repo writes).

---

## 5. Open Technical Details to Confirm Before `/refin finish 14`
1. **Milestone scope when `items[]` is omitted:** Default to evaluating against all items of that Objective, while keeping GitLab issue milestones inside tooltips/drawers only (avoids cluttering Objective swimlanes).
2. **Critical Chain highlighting scope:** Highlight **Per-Objective Critical Chain** (items driving each Objective's completion/milestones) in `By Objective` view, and **Portfolio Critical Chain** in `By Project` view.
3. **Zoom default:** Start on `Fit` (full horizon visible at a glance) with 1-click switch to `Day | Week | Month`.
4. **Sequencing with `#13`:** Merge `#13` into `main` before starting `/dev start 14` (prototyping `/proto start 14` can proceed immediately).
