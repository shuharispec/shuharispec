---
name: proto
version: 2.2.0
description: Unified UI Prototyping & Design System skill (init, start, build, open, check, finish, plus optional simplex & navegacao modules) synchronized with DESIGN.md, prototype-rules.md, COMPONENTS.md, MockStateService, and proto/<id>-* Kanban handoffs.
when_to_use: "When scaffolding a Design System (/proto init), starting/building/reviewing/finishing UI prototypes (/proto start, /proto build, /proto open, /proto check, /proto finish), or using optional Simplex DSL and Navigation Graph modules."
allowed-tools: read_file, write_file, edit_file, run_command
---

# /proto — Unified UI Prototyping & Design System Skill

$ARGUMENTS

---

## Purpose

Drives both the **Prototype** Kanban stage (`ProtBacklog` -> `Prototype` -> `DevBacklog`) and the **project-agnostic UI Prototyping & Design System Engine**, reading `prototype-rules.md`, `DESIGN.md`, and `COMPONENTS.md` to build consistent UI screens, Living Showcases, and 4-state mocked prototypes before backend API development.

**Governance:** Follows `<plugin-root>/rules/kanban-workflow.md` and `<plugin-root>/rules/gitlab-kanban.md`.
**Upstream Guardrail:** Validate fields, states, and contracts with mocked data before backend API development — never mutate `docs/features/` during `Prototype`.
**Autonomy (Hybrid):** `init`, `start`, `build`, `open`, `check`, `simplex`, and `navegacao` execute automatically; `finish` presents the pre-flight checklist + exact remote actions and waits for **1 explicit confirmation**.

---

## Sub-commands

```text
/proto init                    - Bootstrap prototype-rules.md and COMPONENTS.md from resources/ templates (and verify DESIGN.md)
/proto start <issue-id>        - Pull issue into Prototype, cut proto/<id>-*, and present UI briefing, Slice Slot Map & 4-state matrix
/proto build <target>          - Build or update prototype screens/components from a prompt, issue, or Simplex spec using DESIGN.md + COMPONENTS.md + MockStateService
/proto open                    - Run preview_command declared in prototype-rules.md (e.g., npm start) to preview the app/showcase locally
/proto check                   - Run Pre-Flight Checklist, 4-state coverage, build verification, and post-prototype SP check
/proto finish <issue-id>       - Commit/push proto/<id>-*, open MR to main (+ sync dev), and post [Proto] handoff after 1 OK
/proto simplex <ScreenName>    - (Optional module) Extract/update a Simplex DSL spec in simplex_dir using resources/template_simplex.md
/proto navegacao               - (Optional module) Render directed navigation graph from navigation_map with cycle detection
```

---

## 1. Project Configuration (CRITICAL FIRST STEP)

Operate as a generic engine. Do NOT assume framework conventions, styling utilities, directory paths, or component names until you read the target project's configuration files:

1. **Locate and read `prototype-rules.md`** at the target project (or frontend) root. If missing, offer to bootstrap it from [resources/template_prototype_rules.md](./resources/template_prototype_rules.md) via `/proto init`.
2. **Read `DESIGN.md`** (path declared in `prototype-rules.md`, default: `<repo-root>/DESIGN.md`). `DESIGN.md` is the single source of truth for visual tokens (colors, typography, spacing, radii, elevation, Do's/Don'ts). If absent, create it first via `@design-spec` before writing UI code.
3. **Read `COMPONENTS.md`** (path declared in `prototype-rules.md`). Single source of truth for reusable UI primitives, exact props/inputs/outputs, variants, and accessibility contracts.
4. **Cross-Reference `docs/architecture/04-frontend-and-design-system.md` (if present):** Read `accepted` frontend/Design System constraints and surface `open`/`partial` items as open questions without blocking prototyping.

---

## 2. Prototyping Engine Rules (`/proto build`)

### 2.1 Component Library & Anti-Raw-HTML Rule
- **Shared Primitives First:** Always reuse or extend components from `components_dir` declared in `prototype-rules.md` (e.g., `src/app/shared/ui/`).
- **Anti-Raw-HTML Rule:** Whenever `COMPONENTS.md` defines a primitive (e.g., `ui-button`, `ui-input`, `ui-select`, `ui-badge`, `ui-alert`, `ui-card`), use it instead of raw HTML elements (`<button>`, `<input>`, `<select>`) with ad-hoc utility classes.
- **Inter-Component Audit:** Before binding any shared component, inspect its `.ts`/`.tsx` signature to verify exact `input()` / `output()` / prop names and types.
- **Update Living Showcase (MANDATORY):** Whenever you create or expand a UI primitive, document it in `COMPONENTS.md` and render it in the Living Showcase route (e.g., `/design-system`).

### 2.2 State Management & Data Mocking
- **Global `MockStateService`:** Maintain a reactive state service (Angular `signal()` for Angular 17+, or equivalent store declared in `prototype-rules.md`) supporting at least 4 states: `filled`, `empty`, `loading`, and `error`.
- **Live State Switcher:** Expose a compact `<select>` or segmented control bound to `MockStateService` in the Showcase (and optionally in dev-mode prototype headers).
- **Isolated Mock Data:** Keep static datasets in dedicated `*.mock.ts` / `*-data.ts` files alongside the feature or showcase — never bloat screen components with giant inline arrays.
- **Realistic Filtering:** Combine form/search inputs with in-memory filtering so interactive prototypes feel real.

### 2.3 Modern Framework & Styling Rules
- **Respect `prototype-rules.md` stack:** Never invent CSS grids or introduce unapproved UI libraries.
  - For **Angular 17+ / 19+**: use Standalone components, built-in control flow (`@if`, `@for`, `@switch`), and Signal APIs (`signal()`, `computed()`, `input()`, `output()`). Do NOT emit legacy `*ngIf` / `*ngFor` unless `prototype-rules.md` explicitly declares a legacy Angular version.
  - For **Tailwind CSS**: consume semantic tokens mapped from `DESIGN.md` in `tailwind.config.js` / CSS custom properties.
- **Accessibility Baseline:** Preserve semantic landmarks, `aria-label` / `aria-describedby` / `role="alert"`, keyboard focus rings, and WCAG AA contrast (>= 4.5:1 for normal text).

---

## 3. Optional Modules (Enabled Only via `prototype-rules.md`)

The following modules are **opt-in** and activate only when their keys are configured in `prototype-rules.md`:

- **Virtual Components (`virtual_components_dir`):** Read boilerplate templates from `virtual_components_dir`, merge placeholders mentally, and emit clean target code without referencing the template folder at runtime.
- **Simplex DSL (`simplex_dir` & `simplex_workflow`):**
  - UI specs live in `{simplex_dir}/{ScreenName}.md` (and independent modals as `{Prefix}-Modal-{Name}.md`, referenced via `(Action | acao: abre componente [ModalName])`).
  - `/proto simplex <ScreenName>`: Extracts requirements (from Issues/HUs/Wiki configured in `prototype-rules.md`) into `{simplex_dir}/{ScreenName}.md` following [resources/template_simplex.md](./resources/template_simplex.md).
  - `/proto build <ScreenOrSpec>`: Translates the Simplex file, Issue, or prompt into code following `COMPONENTS.md`, `DESIGN.md`, and any custom `build_workflow` declared in `prototype-rules.md`.
- **Navigation Graph (`navigation_map`):**
  - Maintain screen nodes (`ID`, `Nome`, `IsRoot`, `Navegacoes`) with exact UI interaction labels (`Click ...`, `Select ...`).
  - `/proto navegacao`: Render a Directed Graph from `"IsRoot": true` nodes using `📁` (modules), `📄` (screens), and `🔗` (actions) with **Cycle Detection** (emit `├── 🔄 Return to [Screen] (Cycle)` instead of recursing infinitely).

---

## 4. Guided Stage Workflow (`start` -> `check` -> `finish`)

### 4.1 `/proto start <issue-id>` *(Automatic)*
1. Read Kanban issue `#<id>` (`glab issue view <id>`), transient `docs/specs/issue-<id>.md` (if present), `prototype-rules.md`, `DESIGN.md`, and `COMPONENTS.md`.
2. **Role-Gated Stage Chaining Check:** If `#<id>` is in an earlier stage (`Open`, `RefinBacklog`, `Refin`), run `stage_chain.py --repo . --issue <id> --target-cmd "proto start" --json`. If denied (`allowed: false`), halt and report `missingRoles`/`blockers`. If authorized, run `/refin check` + `/estimates` (`sp_baseline`) automatically, collapse ephemeral `refin/*` MRs (`Smart Upstream Collapse`), and bundle KPI anchor stamps (`Refin` -> `ProtBacklog` -> `Prototype`) + `[Flow/Chain]` note into one consolidated `1 OK Gate` alongside cutting `proto/<id>-<slug>` from clean `main`.
3. Cut branch `proto/<id>-<slug>` from clean `main` and move `ProtBacklog` -> `Prototype` atomically.
3. Present in chat:
   - **UI Scope & User Flows** (screens, drawers, modals, navigation paths)
   - **Slice Slot Map** *(when `#<id>` is an Epic-Level Prototype)*: table mapping each screen/tab/action/modal slot to its owning Child Delivery issue so Dev knows which slots to activate vs. gate per slice
   - **Reusable Primitives Audit** (existing `COMPONENTS.md` primitives vs. any new primitive needed)
   - **4-State Matrix** (`filled`, `empty`, `loading`, `error` via `MockStateService`)
   - **Open UX/Contract Questions** (pause for Business/PO/UX alignment before building).

### 4.2 `/proto check` *(Automatic — Pre-Flight Checklist)*
Verify all Pre-Flight criteria:
1. `prototype-rules.md`, `DESIGN.md`, `COMPONENTS.md`, and `accepted` constraints in `docs/architecture/04-frontend-and-design-system.md` respected (token fidelity, Anti-Raw-HTML rule).
2. Any new/updated UI primitive documented in `COMPONENTS.md` and rendered in the Living Showcase route.
3. All 4 states (`filled`, `empty`, `loading`, `error`) toggle cleanly via `MockStateService` with isolated `*.mock.ts` datasets.
4. If `#<id>` is an Epic-Level Prototype, confirm every planned child delivery slice is mapped in the `Screen/Slot -> Child Issue` table so no screen needs re-prototyping later.
5. Typecheck, unit tests, and build pass with zero errors.
6. `docs/features/` and `docs/architecture/01-*`..`11-*` were **not** modified.
7. **Post-Prototype SP Check (`/estimates`):** If the validated prototype introduced an approved scope change, run `estimate_sp.py revise --issue <id> ... --reason "<scope delta>"` to record `sp_revised` (preserving `sp_baseline`) and update the `sp:*` label; otherwise keep `sp_baseline` unchanged.

### 4.3 `/proto finish <issue-id>` *(1 Single Confirmation Gate)*
1. Run `/proto check` if not yet verified.
2. Present the **Finish Plan**:
   - Conventional Commit (`feat(#<id>): add validated UI prototype`) & `git push -u origin proto/<id>-<slug>`.
   - Open MR targeting `main` (`Refs #<id>`) to transition `Prototype` -> `DevBacklog` (+ sync `main -> dev` after merge).
   - Post concise **`[Proto]`** handoff note on `#<id>` (validated screens, state coverage, API contract notes for Dev, reminder to strip `MockStateService` and apply Progressive Slot Gating before `QABacklog`). For an **Epic-Level Prototype**, include the `Screen/Slot -> Child Issue` map and unblock/route child delivery issues directly to `DevBacklog`. If `.agents/team-map.json` exists, run `python <plugin-root>/scripts/generate_team_map.py --handoff "Prototype -> DevBacklog" --issue <id>` for public `@mentions` and optional external drafts at the `1 OK Gate`.
3. Wait for **1 explicit user OK**, then execute remote actions.
