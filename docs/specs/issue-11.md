# Transient Refinement Spec — Issue #11: Queue-Based Capacity Scheduler, Milestone Guardrails, Priority-Ordered Swimlanes & What-If Simulator

- **Issue:** `#11` (`feat(portfolio): queue-based capacity scheduler, milestone guardrails, priority-ordered swimlanes, and What-If simulator`)
- **Stage:** `Refin`
- **Profile:** `toolkit`
- **Target Living Feature Spec:** `docs/features/portfolio-hub.md` *(consolidated on delivery branch via `/refin sync 11` — never mutated during `Refin`)*
- **needs-prototype:** `true` *(routes `Refin -> ProtBacklog -> Prototype` via `docs/prototypes/issue-11/portfolio-roadmap.html` before `DevBacklog`)*
- **Dependencies:** Depends on `#10` (consumes `spDraft`, `spLabel`, `spEffective`, `spSource`, and `issueType` from portfolio snapshots)

---

## 1. Objective & Scope

Transform `/portfolio roadmap` from an unconstrained parallel calendar-day CPM chart into a **Queue-Based Capacity Scheduler (RCPSP)** over workdays that:
1. Schedules undated Kanban backlogs sequentially (`serial`, `WIP = 1` default for solo founders) or per canonical assignee (`per-assignee`) without overlap, respecting cross-satellite DAG dependencies (`blocks` / `depends_on`).
2. Treats `issue.dueDate`, `milestone.dueDate`, and `Objective.targetDate` strictly as **guardrails** (vertical markers computing `-Nd` slack or `+Nd` overrun), never forcing bars onto target dates or violating capacity/dependencies.
3. Orders Satellite swimlanes in Macro View by highest-priority / earliest active execution and hides empty satellites by default (with UI toggle).
4. Embeds a zero-dependency interactive ***What-If* Simulator** in `reports/portfolio-roadmap.html` allowing live queue reordering (`↑`/`↓`) and `prio:*` changes with exportable `objectives.json` patches and `glab` commands (preserving read-only Hub invariants and the 1 OK Gate).

---

## 2. Configuration & Schema Contracts

### 2.1 Hub Scheduling Config (`kit/schemas/project-config.schema.json`)
Add optional `portfolio.scheduling` object:
```json
{
  "portfolio": {
    "scheduling": {
      "mode": "serial",
      "workdaysOnly": true,
      "defaultDays": 3,
      "bugSlotDays": 1,
      "startDate": null
    }
  }
}
```
| Property | Type | Default | Semantics |
| :--- | :--- | :--- | :--- |
| `mode` | `"serial" \| "per-assignee"` | `"serial"` | `"serial"` enforces global `WIP = 1` across all satellites; `"per-assignee"` levels per canonical assignee respecting `resourceLimits` |
| `workdaysOnly` | `boolean` | `true` | `true` allocates Mon–Fri (5 workdays/week); `false` uses 7 calendar days/week |
| `defaultDays` | `integer >= 1` | `3` | Workdays allocated to non-bug issues missing SP or satellite velocity (marked `~est`, dashed bar) |
| `bugSlotDays` | `integer >= 1` | `1` | Short operational workday slot allocated to `type:bug` (`0 SP`, badged `bug`) |
| `startDate` | `string \| null` | `null` | Optional ISO start date override; defaults to `snapshot.capturedAt` date (snapped to next workday if weekend and `workdaysOnly: true`) |

### 2.2 Explicit Queue Order (`kit/schemas/portfolio-objectives.schema.json`)
Add optional top-level `schedulingOrder` array:
```json
{
  "schedulingOrder": [
    { "satellite": "shuharispec", "issueId": 10 },
    { "satellite": "shuharispec", "issueId": 11 }
  ]
}
```
- Preserves full backward compatibility when omitted.
- Generated/exported directly by the HTML *What-If* simulator so manual queue sequencing persists cleanly in the Hub's single planning file (`docs/portfolio/objectives.json`).

---

## 3. Queue-Based Capacity Scheduler Algorithm (RCPSP)

### 3.1 DAG Validation & Cycle Detection
- Build directed edges (`from -> to`, normalizing `depends_on`) across all snapshot items and dependency references.
- Fail fast with `CycleError` and exact cycle path (`A#1 -> B#2 -> A#1`) before writing any output.

### 3.2 Duration & Visual Classification
Using snapshot fields from `#10`:
1. **`issueType == "bug"`:**
   - `durationWorkdays = bugSlotDays` (default `1`)
   - `effortSource = "bug"`, `barStyle = "solid"`, `isEstimatedFallback = false`
2. **Effective SP (`spEffective > 0`) & Satellite Velocity (`velocitySpPerWeek > 0`):**
   - `daysPerWeek = 5 if workdaysOnly else 7`
   - `durationWorkdays = max(1, ceil((spEffective / velocitySpPerWeek) * daysPerWeek))`
   - `effortSource = spSource` (`"revised" | "baseline" | "draft" | "label"`)
   - `barStyle = "dashed"` when `spSource == "draft"`, else `"solid"`
3. **Fallback (non-bug missing SP or velocity):**
   - `durationWorkdays = defaultDays` (default `3`)
   - `effortSource = "default_est"`, `barStyle = "dashed"`, `isEstimatedFallback = true` (badged `~est`)

*(Only external dependency placeholders missing from the snapshot remain `unscheduled`; all open snapshot items receive a deterministic leveled window.)*

### 3.3 Deterministic Priority Queue Order
Active stage precedence table (descending proximity to `Done`):
- **In-Progress Tier (`activeGroup = 0`):**
  - `PreProdValidation` (80) > `StagingValidation` (70) > `QA` (60) > `Development` (50) > `Prototype` (40) > `Refin` (30)
- **Backlog Tier (`activeGroup = 1`):**
  - `PreProdBacklog` / `StagingBacklog` / `QABacklog` / `DevBacklog` / `ProtBacklog` / `RefinBacklog` (10) > `Open` / `None` (0)

Priority rank `prioRank`: `prio:high = 3`, `prio:medium = 2`, `prio:low = 1`, `None = 0`.

Sort key for ready items (all DAG predecessors completed):
1. `activeGroup` asc (in-progress items drain before pulling new backlog)
2. If `schedulingOrder` contains items in the same `activeGroup`: explicit `manualIndex` asc (`manualIndex` overrides objective/prio ordering so *What-If* `↑`/`↓` moves always take visible effect)
3. `activeStageRank` desc
4. `objectiveWeight` desc
5. `prioRank` desc
6. `key` asc (deterministic tie-breaker)

### 3.4 Capacity Leveling Engine (Workday Calendar)
- Workday index `w = 0, 1, 2, ...` maps bijectively to ISO dates skipping Saturday/Sunday when `workdaysOnly == true` (anchored at `startDate`).
- **List Scheduling Loop:**
  - Maintain `ready` set (unscheduled items with all predecessors already scheduled; `predReadyAt = max(pred.endIdx + 1)` or `0`).
  - **`serial` mode (`WIP = 1` global):** Single cursor `globalNextIdx = 0`. Pick highest-priority item in `ready`; assign `startIdx = max(globalNextIdx, predReadyAt)`, `endIdx = startIdx + durationWorkdays - 1`; update `globalNextIdx = endIdx + 1`.
  - **`per-assignee` mode:** Each canonical assignee `uid` has `wipLimit` slots (from `portfolio.resourceLimits.perUser[uid].wipLimit`, falling back to `defaultWipLimit`, default `1` when unspecified; unassigned items use pool `"__unassigned__"` with `wipLimit = 1`). Pick highest-priority ready item; find earliest workday `>= predReadyAt` where all assigned users have a free slot for `[t, t + durationWorkdays - 1]`; reserve slot.
- **CPM Compatibility:** Preserve `es`, `ef`, `ls`, `lf`, `slack`, and `isCriticalPath` computed on the leveled/DAG schedule so KPI cards, dependency arrows, and `/portfolio prioritize` remain consistent.

### 3.5 Guardrails (`issue.dueDate`, `milestone.dueDate`, `Objective.targetDate`)
For each scheduled item, evaluate all present target dates:
- `{ kind: "issue", label: "Due Date", targetDate: issue.dueDate }`
- `{ kind: "milestone", label: milestone.title, targetDate: milestone.dueDate }`
- `{ kind: "objective", label: objective.id, targetDate: objective.targetDate }`

For each guardrail:
- `varianceDays = (scheduledEndDate - targetDate).days`
  - `< 0` -> **Slack** (`-Nd`, green)
  - `== 0` -> **On Target** (`0d`, neutral/green)
  - `> 0` -> **Overrun** (`+Nd`, red)
- Record `guardrails: [...]` and `tightestGuardrail` (the guardrail with the earliest `targetDate` / worst overrun) on the item.

---

## 4. Dual-View Roadmap & Interactive *What-If* Simulator

### 4.1 Priority-Ordered Satellite Swimlanes (`roadmap_html.py`, `roadmap_svg.py`)
- In Satellite Macro View, sort satellite lanes by:
  1. Earliest `startDate` among the satellite's scheduled items asc
  2. Highest priority item (`activeStageRank`, `objectiveWeight`, `prioRank`) desc
  3. Satellite `id` asc
- Hide satellites with `0` open issues by default; provide a UI toggle (`Show empty satellites (N)` / `Mostrar satélites vazios (N)`).

### 4.2 Visual Distinction & Guardrail Markers
- **Solid bars:** `baseline`, `revised`, `sp:* label` (and compact `bug` bars with `bug` pill).
- **Dashed bars:** `draft` (badged `draft`) and fallback `defaultDays` (badged `~est`).
- **Vertical Guardrail Markers:** Render labeled vertical dashed lines on the Gantt timeline for distinct `milestone.dueDate` and `Objective.targetDate` targets, plus per-bar `-Nd` (green) / `+Nd` (red) variance badge when a guardrail applies.

### 4.3 Interactive *What-If* Simulator (`reports/portfolio-roadmap.html`)
- Zero external dependencies (pure client-side JS embedded in the standalone HTML).
- Interactive controls:
  - Queue sidebar/table or inline controls with `↑` / `↓` reorder buttons per item.
  - Inline `prio:*` dropdown (`prio:high`, `prio:medium`, `prio:low`).
  - Scheduling mode switcher (`serial` vs. `per-assignee`) + `Reset What-If` button.
- Live recalculation: every edit re-runs the JS RCPSP workday scheduler in-browser and immediately updates Gantt bar positions, satellite swimlane order, dependency arrows, KPI summary, and guardrail `-Nd`/`+Nd` indicators.
- **Read-Only Export Panel:**
  - `Copy objectives.json schedulingOrder` (exact JSON snippet ready for `docs/portfolio/objectives.json`).
  - `Copy glab Priority Commands` (exact `glab issue update <id> -R <project> --unlabel <old> --label <new>` commands for changed priorities).
  - Explicit notice: read-only simulation — satellite Kanban state is never mutated automatically (`/portfolio prioritize --apply` requires 1 OK Gate).

### 4.4 Deterministic Static Exports (`roadmap_svg.py`, `roadmap_md.py`)
- Byte-identical across reruns on the same snapshot (anchored solely to `capturedAt`).
- `roadmap.svg`: priority-ordered items/satellites, solid vs. dashed (`draft`/`~est`), vertical milestone/objective guardrail lines.
- `ROADMAP.md`: includes `Effort Source`, `Window`, `Guardrail (-Nd/+Nd)` columns, and scheduling config summary (`mode`, `workdaysOnly`, `defaultDays`, `bugSlotDays`).

---

## 5. Prototype Scope (`needs-prototype: true`)

Before entering `Development`, build and validate `docs/prototypes/issue-11/portfolio-roadmap.html` covering:
- Multi-satellite solo (`serial`) backlog with undated issues, `baseline` vs. `draft` vs. `~est` vs. `type:bug` bars.
- Priority-ordered Satellite swimlanes + empty-satellite visibility toggle.
- Vertical Milestone & Objective guardrail markers with `-Nd` slack (green) and `+Nd` overrun (red).
- Working interactive *What-If* controls (`↑`/`↓`, `prio:*`, mode toggle, reset, and `objectives.json` + `glab` export modal/panel).

---

## 6. Acceptance Criteria (BDD / Gherkin)

### Scenario 1: Undated backlog scheduled in priority order (Solo serial mode)
- **Given** open issues across multiple satellites without `dueDate` and `portfolio.scheduling.mode = "serial"`, `workdaysOnly = true`
- **When** `/portfolio roadmap` runs
- **Then** issues are allocated sequentially on Mon–Fri workdays without overlap, respecting cross-repo `blocks` dependencies and draining in-progress items before backlog items

### Scenario 2: Effort fallback (`~est`) and `type:bug` operational slot
- **Given** an unestimated non-bug issue and a `type:bug` (`0 SP`) issue with `defaultDays = 3` and `bugSlotDays = 1`
- **When** `/portfolio roadmap` runs
- **Then** the unestimated non-bug receives `3` workdays rendered as a dashed `~est` bar, and the bug receives `1` workday operational slot badged `bug`

### Scenario 3: Milestone, Objective, and Issue `dueDate` guardrails
- **Given** a scheduled item linked to a GitLab milestone (`dueDate`), Objective (`targetDate`), or issue `dueDate`
- **When** its leveled `endDate` finishes after the tightest target date
- **Then** the roadmap renders a vertical guardrail marker and flags the exact `+Nd` overrun in red (or `-Nd` slack in green when ahead) without forcing the bar onto the target date

### Scenario 4: Priority-ordered Satellite swimlanes and empty-satellite toggle
- **Given** satellites with mixed priority levels and at least one satellite with zero open issues
- **When** the Macro View renders grouped by Satellite
- **Then** the satellite with the earliest/highest-priority scheduled item appears at the top and empty satellites are hidden by default with an interactive toggle to reveal them

### Scenario 5: Live *What-If* re-sequencing and read-only export
- **Given** the generated standalone `reports/portfolio-roadmap.html`
- **When** the user moves an item up/down (`↑`/`↓`) or changes its `prio:*`
- **Then** the Gantt cascade, satellite lane order, and guardrail `-Nd`/`+Nd` indicators recalculate immediately in the browser and generate copyable `objectives.json` (`schedulingOrder`) and `glab` commands without mutating remote Kanban state

### Scenario 6: Deterministic static SVG and Markdown exports
- **Given** the same portfolio snapshot and `objectives.json`
- **When** `/portfolio roadmap` runs twice consecutively
- **Then** `docs/portfolio/roadmap.svg` and `docs/portfolio/ROADMAP.md` are byte-identical across runs

---

## 7. Test Matrix

| Test Suite | Coverage |
| :--- | :--- |
| `kit/scripts/tests/test_portfolio_slice_b.py` | Workday calendar arithmetic; `serial` (WIP=1) & `per-assignee` RCPSP leveling; DAG predecessor enforcement & cycle fail-fast; active-stage > manual-order > objective > prio ordering; `~est` & `bugSlotDays` fallbacks; guardrail `-Nd`/`+Nd` calculation; priority-ordered swimlanes & empty-satellite hiding; What-If JS markers/export hooks in HTML; byte-identical SVG & MD determinism |
