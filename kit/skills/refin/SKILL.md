---
name: refin
version: 2.3.0
description: Guided Refinement stage skill (summary, start, plan, check, finish, sync, photo) for Living Feature Specs (docs/features/), Delta-based INVEST/BDD User Stories, meeting-backed summaries, and Kanban synchronization.
when_to_use: "When refining requirements (/refin start, /refin check, /refin finish), authoring INVEST/BDD stories (/refin plan, /refin summary), running /refin sync, or inspecting /refin photo."
allowed-tools: Read, Write, Edit, Grep, Glob, Bash
---

# /refin - Requirements Analyst, Refinement & Living Specs Engine

> **Core Governance:** Follows `<plugin-root>/rules/kanban-workflow.md` (tool-agnostic Kanban lifecycle, Living Feature Specs vs. Delta refinement, and environment-synchronized photos).
> **Language:** ShuhariSpec core is documented in **English**. If the active project configures a working language override (e.g., `pt-BR` in its project rules or `project-conventions.md`), localize generated User Stories, Gherkin scenarios, and feature specs into that language.

The `/refin` skill operates as an interactive Requirements Analyst & PO assistant. It cleanly separates:
1. **Current State ("Photo"):** Permanent **Living Feature Specs** under `docs/features/` using an **elastic 2-level hierarchy** (`docs/features/<domain>.md` for simple domains, or `docs/features/<domain>/_index.md` + `docs/features/<domain>/<capability>.md` once a domain exceeds ~250 lines or > 3 independent capabilities).
2. **Change Request ("Delta"):** Functional User Stories (Connextra + explicit `Added / Modified / Removed` delta + BDD Gherkin) or Technical Stories on the Kanban board, with optional transient `docs/specs/issue-<id>.md` for complex contracts.
3. **Environment Fidelity (Git-Coupled):** Upstream stages (`Refin`, `Prototype`) **never mutate `docs/features/` on `main`**. Instead, `docs/features/` is updated on the delivery branch (`feature/<id>-<slug>` or `fix/<id>-<slug>`) via `/refin sync <id>`, so **Local**, **Dev**, **Staging**, **PreProd**, and **Prod** each automatically carry their exact functional photo.

---

## Canonical Templates

| Artifact | Format | Canonical Template |
| :--- | :--- | :--- |
| **Living Feature Spec ("Photo")** | Elastic 2-level current behavior (`Purpose`, `Actors`, `Consolidated BDD`, `Business Rules`, `Interfaces/UI`; history via `git log`) | `<plugin-root>/skills/refin/resources/feature-spec-living.md` |
| **Functional / Business Story ("Delta")** | Connextra (`As a / I want / So that`) + `Target Living Feature Spec` + `Delta (Added / Modified / Removed)` + BDD Gherkin + Business Rules + Out of Scope + INVEST | `<plugin-root>/skills/refin/resources/user-story-functional.md` |
| **Technical Story / Chore** | `Objective` + `Motivation / Impact` + `Technical Scope & Constraints` + `DoD Checklist` | `<plugin-root>/skills/refin/resources/user-story-technical.md` |

---

## Available Commands

### 1. `/refin summary <meeting-md | vtt | input>`
**Goal:** Apply the **Refinement Lens** to a reviewed meeting record (`docs/meetings/*.md`), raw transcript (`.vtt`), or feature request and produce a structured refinement analysis grounded in `docs/glossary.md` and current Living Feature Specs (`docs/features/`).

**Actions:**
1. **Glossary & Meeting Source of Truth Intake:**
   - Read `docs/glossary.md` (fallback `docs/glossario.md`) if present to keep domain terminology consistent.
   - If the input is a **raw `.vtt` / meeting transcript**, delegate persistence first to **`/meeting ingest`** (`<plugin-root>/skills/meeting/SKILL.md`) so the raw file is archived only in gitignored `.private/transcripts/` and a clean `status: draft` record is written to `docs/meetings/YYYY-MM-DD-<slug>.md`.
   - If the input is a `docs/meetings/*.md` file (or topic), also inspect `docs/meetings/README.md` for related `status: approved` decisions (`DEC-*`) so refinement honors prior governance/scope agreements.
2. **Living Photo Discovery (`docs/features/` & `docs/architecture/`):**
   - Scan `docs/features/`. For composite domain folders, read `_index.md` first and load only the affected `<capability>.md` files to keep context lean.
   - Read `docs/architecture/architecture.md`, relevant `01–11` topic files, and `docs/architecture/adr/` (`accepted` = firm constraint; `open`/`partial` = surface under Open Questions without guessing or blocking).
   - Also inspect open Kanban items (to detect concurrent in-flight deltas on the same domain), transient `docs/specs/`, and architecture/UI docs (`DESIGN.md`, `telas.json`, Simplex) if present.
3. **Impact & Cross-Reference Scan:** Search the codebase and living feature specs for affected modules, APIs, UI screens, and active business rules. Identify logical conflicts with current behavior, gaps in meeting decisions, and edge cases.
4. **Structured Refinement Summary:** Output (and optionally link from the meeting record) a concise analysis following `resources/template_resumo_detalhado.md`:
   - **Problem, Business Context & Source Decisions (`DEC-*`)**
   - **Adopted Decisions & Scope**
   - **Impacted Living Feature Specs (`docs/features/...`), Modules & Open Work Items (`#<id>`)**
   - **Expected Delta (`Added / Modified / Removed`)**
   - **Open Questions, Edge Cases & Glossary Updates**
5. **Socratic Pause:** Present the summary and open questions to the user. Wait for confirmation before generating stories (`/refin plan`) or transient specs.

---

### 2. `/refin plan <summary-or-topic>`
**Goal:** Break down the refined scope into **Functional User Stories** and **Technical Stories** anchored to their target Living Feature Specs.

**Actions:**
1. **Decompose Scope (Core-Out & Epic-Level Prototyping):** Split work into small, independent items ordered **Core-Out** (Producers → Transactions → Consolidated Views):
   - User-facing / behavioral capabilities -> **Functional User Story** (`user-story-functional.md`).
   - Multi-capability UI domains sharing the same screen/modals -> **1 Epic-Level Prototype issue** (`Refin -> Prototype`, locking the complete layout + `Screen/Slot -> Child Issue` map) plus **thin Child Delivery stories** (`Parent Prototype: #<epic-id>`, `needs-prototype: false`, declaring active vs. gated slots for `Dev -> QA`).
   - Internal refactors, infra, tooling, or tech debt -> **Technical Story** (`user-story-technical.md`).
2. **Map Target Living Feature Specs & Delta:**
   - Assign each Functional Story its target path in `docs/features/` (existing `<domain>.md`, existing `<domain>/<capability>.md`, or a proposed new domain/capability).
   - Explicitly list **Delta on Current Behavior** (`Added`, `Modified`, `Removed`).
3. **INVEST & BDD Check:** Verify each Functional Story has:
   - Clear persona, action, and measurable business value (Connextra).
   - At least one happy-path and one edge/error-case Gherkin scenario (`Given / When / Then`).
   - Explicit **Business Rules** and **Out of Scope**.
4. **Strict Upstream Guardrail (DO NOT mutate `docs/features/`):**
   - **Board-ready Story:** Concise narrative + Target Feature Spec + Delta + core Gherkin scenarios + DoR/DoD.
   - **Transient Detailed Spec (only when complex):** Write full technical contracts, data models, and exhaustive edge cases to `docs/specs/issue-<id>.md` (or `docs/specs/<slug>.md` before an ID is assigned). Never edit `docs/features/` during `Refin` so `main` (`Dev`) never advertises unbuilt behavior.
5. **Confirm with User:** Present the story breakdown and ask for approval before publishing to the Kanban board.

---

### 3. `/refin story [<id-or-file>]`
**Goal:** Publish or update refined stories on the active project's Kanban board using the project-configured provider.

**Actions:**
1. **Detect Project Kanban Provider:** Check the active project's rules/skills (e.g., `<plugin-root>/rules/gitlab-kanban.md` + `gitlab-issues` for GitLab, or the configured Jira/GitHub/Azure DevOps adapter). If no provider is configured, output the formatted story Markdown and ask how the user wants to publish it.
2. **Check for Duplicates:** Query open board items before creating a new issue.
3. **Apply Language Override:** If the project specifies a working language (e.g., `pt-BR`), ensure the issue title, Connextra narrative, Delta labels, and Gherkin scenarios (`Dado que / Quando / Entao`) match that language.
4. **Publish & Transition:** Create or update the issue on the board, attach `Target Living Feature Spec`, `Parent Prototype: #<epic-id>` (for child delivery slices), and transient `docs/specs/issue-<id>.md` reference (if applicable), and transition the stage (`RefinBacklog` -> `Refin` -> `ProtBacklog` or `DevBacklog`) with a `[Refin]` handoff note.

---

### 4. `/refin sync <issue-id>` *(Delivery Branch Consolidation — DoD)*
**Goal:** Consolidate an implemented story's delta into the Living Feature Spec (`docs/features/`) **on the active delivery branch** (`feature/<id>-<slug>`, `fix/<id>-<slug>`, or `hotfix/<id>-<slug>`) during `/dev finish` (before merging into `dev` / QA).

**Preconditions:**
- Must be executed on a delivery branch (`feature/*`, `fix/*`, `chore/*`, `hotfix/*`) — **never** directly on `main` or `dev` for unbuilt upstream work.
- **Conditional Rule for Bugs & Hotfixes (`fix/*`, `hotfix/*`):** Only update `docs/features/` if the fix changes actual business behavior, rules, or contracts. Purely technical defect fixes where `docs/features/` already described the intended behavior require no doc change.

**Actions:**
1. **Gather Ground Truth (Story + Real Diff):**
   - Read the Kanban issue (`#<id>`) and transient `docs/specs/issue-<id>.md` (if present).
   - Inspect the actual branch changes (`git diff main...HEAD --stat` and relevant files) to verify what was **truly implemented** (catching last-minute adjustments made during coding).
2. **Locate or Create Target Living Feature Spec:**
   - Follow `resources/feature-spec-living.md` and the active project's working language.
   - **Elastic 2-Level Rule:**
     - Create `docs/features/<domain>.md` for a new simple domain.
     - If an existing `docs/features/<domain>.md` grows past ~250 lines or > 3 distinct capabilities, promote it to `docs/features/<domain>/_index.md` + `docs/features/<domain>/<capability>.md` and update cross-references.
3. **Apply the Delta (`Added / Modified / Removed`):**
   - Merge new rules, behaviors, BDD scenarios, contracts, and UI/screen links into the living spec.
   - Update or remove obsolete rules and scenarios (keep the document strictly representing **current state**, not historical diffs).
   - Update `Last Synced Story: #<id>` in the header metadata. Do **not** add a `Related Stories` footer table (change history lives in `git log -p docs/features/<path>`).
4. **Clean Up Transient Spec:**
   - Remove `docs/specs/issue-<id>.md` on the delivery branch (git history preserves it permanently) so no stale issue-spec competes with the living photo.
5. **Report Summary:** Show the updated `docs/features/` paths and confirm the branch is ready for MR / integration into `dev` (`deploy:dev` -> `QABacklog`).

---

### 5. `/refin photo [<domain-or-path>] [--env <local|dev|staging|preprod|prod|git-ref>] [--diff <envA>..<envB>] [--scope <features|arch|all>]`
**Goal:** Inspect the current functional (`docs/features/`) and/or platform architecture (`docs/architecture/`) photo of any environment (or compare changes between two environments) without switching Git branches. (`--arch` is shorthand for `--scope arch`; default scope is `features`.)

**Environment-to-Git Mapping (Defaults for `app` profile, overridable via project rules):**
- `local` -> Active working tree (`docs/features/` and/or `docs/architecture/`)
- `dev` -> `origin/dev` (fallback `dev`; for single-branch `toolkit` repos without `dev`, falls back to `origin/main`)
- `staging` -> `origin/main` (fallback `main`)
- `preprod` -> Latest `-rc.*` SemVer/CalVer tag (`git tag --list "*-rc.*" --sort=-v:refname`)
- `prod` -> Latest stable release tag (`git tag --sort=-v:refname` excluding `-rc.*`)
- Any explicit Git ref/branch/tag name is also accepted directly.

**Actions:**
1. **Single Environment View (`--env`):**
   - Resolve target paths from `--scope` (`features` -> `docs/features/`, `arch` -> `docs/architecture/`, `all` -> both).
   - For `local`, read directly from the workspace.
   - For any other environment, read from the resolved Git ref using `git ls-tree` and `git show <ref>:<path>` (never checkout or dirty the working tree).
   - Summarize active capabilities, rules, or architecture topic statuses (`open | partial | accepted | n/a`) and ADRs for the requested domain/topic.
2. **Cross-Environment Diff (`--diff <envA>..<envB>`):**
   - Run `git diff <refA>..<refB> -- <target-paths>` and present a concise summary of what is **Added**, **Modified**, and **Removed** between the two environments (e.g., what is live in `dev` vs. `prod`).

---

## Guided Stage Cycle (`start` -> `check` -> `finish`)

Drives the **Refinement** stage (`RefinBacklog` -> `Refin` -> `ProtBacklog` or `DevBacklog`) with hybrid autonomy: `start`, `plan`, `check`, `summary`, and `photo` run automatically in chat; `finish` and `story` present the summary + exact remote actions and wait for **1 explicit confirmation**.

### `/refin start <issue-id>` *(Automatic)*
1. Read Kanban issue `#<id>` (`glab issue view <id>`), scan `docs/features/` (current photo) and `docs/architecture/` + `docs/architecture/adr/` (`accepted` constraints and `open`/`partial` items), check `docs/glossary.md` + `docs/meetings/README.md` (`status: approved` decisions), and check open concurrent issues in the same domain (preventing `FT*` / `F*` scope overlap).
2. Cut branch `refin/<id>-<slug>` from clean `main` (if complex contracts/transient spec will be authored), move `RefinBacklog` -> `Refin` atomically, and automatically record/revise the preliminary `draft` estimate via `estimate_sp.py score --event draft` (without applying `sp:*` labels). Update the `draft` entry automatically whenever `/refin summary`, `/refin plan`, or `/refin check` refines scope before `/refin finish`.
3. Output in chat: **Problem & Business Context**, **Current Living Photo (`docs/features/`) & Impacted Modules**, **Expected Delta (`Added / Modified / Removed`)**, and **Open Questions & Edge Cases** (pause for PO/Tech Lead answers).

### `/refin check` *(Automatic)*
1. **Format Check:** Functional stories follow Connextra + Target Living Feature Spec + Delta (`Added / Modified / Removed`) + happy-path & edge-case Gherkin + Business Rules + Out of Scope; Technical stories follow Objective + Impact + Scope + DoD.
2. **INVEST & Deterministic Fibonacci Sizing (`/estimates`):** Independent, testable, and scored via `<plugin-root>/skills/estimates/scripts/estimate_sp.py score` (`D1–D4 >= 0` -> infinite Fibonacci `sp:1..sp:89+`; `type:bug` carries no `sp:*` label). Include the `D1..D4` calculation memory and anchor reference, locking `sp_baseline` (`--event baseline`) in `docs/metrics/estimates.jsonl` and applying the `sp:<N>` Kanban label during `/refin finish` (preserving any earlier `event: draft` entry for Cone of Uncertainty tracking).
3. **UI-First & Epic-Level Prototype Check:** Confirm `needs-prototype: true` for UI changes (routes to `ProtBacklog`). For multi-capability domains sharing screens/modals, prefer **1 Epic-Level Prototype issue** (`Screen/Slot -> Child Issue` map) plus **Child Delivery issues** (`Parent Prototype: #<epic-id>`, `needs-prototype: false`).
4. **Upstream Guardrail:** Confirm `git diff --name-only` contains **zero** edits under `docs/features/` and **zero** edits to `docs/architecture/01-*`..`11-*` (only `ADR-NNN` with `status: proposed` is permitted upstream).

### `/refin finish <issue-id>` *(1 Single Confirmation Gate)*
1. Run `/refin check` if not already verified.
2. Present the **Finish Plan**: final User Story update (`glab issue update <id>`), commit & push `refin/<id>-<slug>` (if transient `docs/specs/issue-<id>.md` was created) + MR targeting `main` (`Refs #<id>`), and concise **`[Refin]`** handoff note (using `generate_team_map.py --handoff "Refin -> ProtBacklog / DevBacklog" --issue <id>` if `.agents/team-map.json` exists).
3. Wait for **1 explicit user OK**, then execute remote actions.

---

## Recommended End-to-End Workflow
*(Short alias `/photo` delegates to `/refin photo`.)*
1. `/refin start <id>` (or `/refin summary <input>`) -> Read `docs/features/` (current photo) + analyze impact & edge cases; pause for confirmation.
2. `/refin plan <summary>` -> Break down into Functional (with Target Feature Spec + Delta) & Technical stories + optional transient `docs/specs/issue-<id>.md`.
3. `/refin check` + `/refin finish <id>` (or `/refin story`) -> Validate INVEST/BDD, lock `sp_baseline`, and publish/sync to the project's configured Kanban board.
4. *(During `/dev finish <id>` on `feature/<id>-<slug>`)* `/refin sync <id>` -> Consolidate implemented delta into `docs/features/` (conditional for `fix/*`/`hotfix/*`) and remove transient `docs/specs/issue-<id>.md` before integrating into `dev` (QA).
5. *(Anytime)* `/photo --env <env>` or `/photo --diff prod..staging` -> Inspect or compare the exact functional photo of any environment.
