# Feature: Requirements Refinement & Living Feature Specs (`/refin`)

- **Domain:** `requirements-refinement`
- **Capability:** `overview`
- **Status:** `Active`
- **Last Synced Story:** `#31`

---

## 1. Purpose & Scope
Provides ShuhariSpec's tool-agnostic requirements refinement engine (`/refin`) and Kanban governance rules (`.agents/rules/kanban-workflow.md`), separating **Current State ("Photo")** from **Change Requests ("Delta")** across Git-coupled environments (`Local` -> `Dev` -> `Staging` -> `PreProd` -> `Prod`).
- **In Scope:** Living Feature Spec conventions (`docs/features/`), INVEST + BDD Functional User Stories, Technical Stories, transient refinement specs (`docs/specs/issue-<id>.md`), delivery-branch consolidation (`/refin sync`), and environment photo inspection/diffing (`/refin photo`).
- **Out of Scope / Boundaries:** UI prototyping and visual design tokens (owned by `/pro` and `@design-spec`), E2E test execution (owned by `/test`), legacy codebase reverse-engineering discovery (planned V2), and CI/CD static doc web portals.

## 2. Actors & Permissions
| Actor / Role | Allowed Actions | Restrictions / Guardrails |
| :--- | :--- | :--- |
| **PO / Analyst (`/refin` upstream)** | Run `/refin summary`, `/refin plan`, `/refin story`; create Kanban issues and optional transient `docs/specs/issue-<id>.md` | Must NOT mutate `docs/features/` on `main` during `Refin` or `Prototype` |
| **Developer (Delivery branch)** | Implement code + tests and run `/refin sync <id>` on `feature/<id>-<slug>` or `fix/<id>-<slug>` | Must update `docs/features/` and remove transient `docs/specs/issue-<id>.md` before merging to `main` (`Dev`) |
| **QA / Release / Any Stakeholder** | Run `/refin photo --env <env>` or `/refin photo --diff <envA>..<envB>` | Read-only inspection via Git refs; never switches or dirties the active branch |

## 3. Current Behavior (Consolidated BDD / Gherkin)

### Behavior 1: Upstream refinement reads current photo and produces only a delta
- **Given** a repository with existing Living Feature Specs under `docs/features/`
- **When** `/refin summary`, `/refin plan`, or `/refin story` is executed for a new requirement
- **Then** the agent reads `docs/features/` (loading `_index.md` first for composite domains) and produces a Functional or Technical Story with explicit `Added / Modified / Removed` delta (plus optional transient `docs/specs/issue-<id>.md` for complex contracts) without modifying `docs/features/` on `main`.

### Behavior 2: Delivery branch consolidates the living photo atomically
- **Given** an issue `#<id>` has been implemented on a `feature/<id>-<slug>` or `fix/<id>-<slug>` branch
- **When** `/refin sync <id>` is executed before merging to `main`
- **Then** the agent verifies both the story and `git diff main...HEAD`, updates or creates the target `docs/features/` file(s), appends `#<id>` to `Related Stories`, and removes the transient `docs/specs/issue-<id>.md` so `Local`, `Dev`, `Staging`, `PreProd`, and `Prod` each carry their exact deployed photo.

### Behavior 3: Elastic 2-level domain promotion
- **Given** a single-file domain spec `docs/features/<domain>.md`
- **When** syncing a new delta causes it to exceed ~250 lines or > 3 independent capabilities
- **Then** `/refin sync` promotes the domain into `docs/features/<domain>/_index.md` plus individual `<capability>.md` files while preserving cross-references.

### Behavior 4: Cross-environment photo inspection and diff
- **Given** environment Git refs or SemVer/CalVer release tags exist in the repository
- **When** `/refin photo [--env <local|dev|staging|preprod|prod|ref>] [--diff <envA>..<envB>]` is invoked
- **Then** the agent reads `docs/features/` directly from the target Git ref(s) using `git ls-tree`, `git show`, or `git diff` without checking out branches and summarizes the current behavior or functional differences.

## 4. Business Rules & Invariants
- **BR-01 (State vs. Delta Separation):** User Stories on the Kanban board are incremental deltas; `docs/features/` is the sole canonical functional current state.
- **BR-02 (No Upstream Photo Mutation):** `Refin` and `Prototype` stages never edit `docs/features/` on `main`, preventing `Dev` from advertising unbuilt features.
- **BR-03 (Elastic 2-Level Hierarchy):** Compact domains stay as `docs/features/<domain>.md`; composite domains (> ~250 lines or > 3 capabilities) split into `docs/features/<domain>/_index.md` + `<capability>.md`.
- **BR-04 (English Core, Localizable Projects):** ShuhariSpec core rules, skills, and templates remain in English; individual projects may override working language (e.g., `pt-BR`) for generated stories and feature specs.
- **BR-05 (Atomic Rollback & Hotfix Fidelity):** Because `docs/features/` is committed alongside code, `git revert`, rollbacks, and hotfix branches keep every environment's functional photo aligned automatically.
- **BR-06 (Deterministic SP Sizing & Automatic Draft-to-Baseline Lock):** Non-bug stories automatically record an initial `event: "draft"` (`sp_draft`) estimate upon creation (`/idea`, `/refin start`) and revise `sp_draft` automatically as refinement context arrives (`/refin summary`, `/refin plan`, `/refin check`) without applying `sp:*` Kanban labels (excluded by default from `estimate_sp.py budget` and `/kpi` `TCO / SP Done`, unless `--include-drafts` is passed). At `/refin finish`, `sp_baseline` is locked in `docs/metrics/estimates.jsonl` via `/estimates` (`D1–D4 >= 0` -> infinite Fibonacci `sp:1..sp:89+`) and applied as `sp:<N>`. Post-`Prototype` revisions (`sp_revised`) require an existing `sp_baseline` and an approved scope-change `--reason`; SP is frozen in `Development`, and `type:bug` carries no `sp:*` label (`0 SP`). Platform artifacts already scored in a prerequisite `FT<Slug>` story count `0` in `D1`/`D3` for dependent `F<Slug>` stories.
- **BR-07 (Architecture Source of Truth):** `/refin start`, `/refin summary`, and `/refin plan` read `docs/architecture/` and `adr/` (`accepted` as constraints, `open`/`partial` as explicit Open Questions without guessing or blocking) and never mutate `01–11` topic files on `main`.

## 5. Interfaces, Data & UI References
- **Governance Rules:** `.agents/rules/kanban-workflow.md` (tool-agnostic core), `.agents/rules/gitlab-kanban.md` (GitLab Free adapter)
- **Skill Entry Point:** `.agents/skills/refin/SKILL.md` (`v2.0.0`)
- **Canonical Templates:**
  - `.agents/skills/refin/resources/feature-spec-living.md`
  - `.agents/skills/refin/resources/user-story-functional.md`
  - `.agents/skills/refin/resources/user-story-technical.md`
  - `.gitlab/issue_templates/Feature.md`
- **Transient Refinement Specs:** `docs/specs/README.md` (`docs/specs/issue-<id>.md`)

## 6. Related Stories (Change History)
| Story | Date / Release | Summary of Delta Applied |
| :--- | :--- | :--- |
| `#5` | `2026-12-09` | Introduced Living Feature Specs (`docs/features/`), elastic 2-level hierarchy (1C), Git-coupled environment sync (2A), `/refin sync`, and `/refin photo`. |
