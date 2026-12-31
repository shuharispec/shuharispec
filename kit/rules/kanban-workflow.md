---
name: kanban-workflow
version: 1.3.0
priority: P0
trigger: always_on
description: Tool-agnostic Kanban lifecycle, story-type standards (Functional vs. Technical), Living Feature Specs vs. Delta refinement, and project-level provider/language overrides.
---

# Agnostic Kanban & Story Standard Rule

> Core ShuhariSpec governance rule. Defines **how** work is structured and tracked independently of any specific Kanban tool (GitLab, GitHub Projects, Jira, Azure DevOps, Linear, etc.).
>
> **Session Start & Memory:** Always read `.agents/memory/MEMORY.md` (if present in the workspace) at session start to load persistent project conventions, user preferences, and architectural decisions.

---

## 1. Story Types & Formats

Every work item created on a project's Kanban board must follow one of two canonical formats:

| Work Type | When to Use | Canonical Template |
| :--- | :--- | :--- |
| **Functional User Story (Business)** | User-facing features, business capabilities, or behavioral changes | `.agents/skills/refin/resources/user-story-functional.md` (**Connextra** `As a / I want / So that` + **BDD Gherkin** `Given / When / Then` + Business Rules + Out of Scope) |
| **Technical Story / Chore** | Refactoring, CI/CD, tooling, tech debt, or internal maintenance | `.agents/skills/refin/resources/user-story-technical.md` (`Objective` + `Motivation / Impact` + `Technical Scope` + `DoD Checklist`) |
| **Bug Fix** | Defects against expected behavior | Project bug template (reproduction steps, expected vs. actual, regression test) |

---

## 2. Living Feature Specs & Delta-Based Refinement (State vs. Delta)

Separate the **current state of the application ("Photo")** from **incremental change requests ("Delta")** so teams and AI agents never have to reconstruct production behavior from historical User Stories:

1. **Living Feature Spec (`docs/features/`) — Current State ("Photo"):**
   - Canonical, permanent documentation of what the application **currently does**, using an **elastic 2-level hierarchy**:
     - **Simple domain:** single file `docs/features/<domain>.md`
     - **Composite domain** (> ~250 lines or > 3 independent capabilities): `docs/features/<domain>/_index.md` + `docs/features/<domain>/<capability>.md`
   - Canonical template: `.agents/skills/refin/resources/feature-spec-living.md`.
2. **Kanban Issue (User Story) — Change Request ("Delta"):**
   - Holds the **Connextra narrative**, **Target Living Feature Spec**, explicit **Delta on Current Behavior (`Added / Modified / Removed`)**, **core Gherkin scenarios**, **Business Rules**, **Out of Scope**, and **DoR/DoD**.
3. **Transient Refinement Spec (`docs/specs/issue-<id>.md`) — Optional Complex Delta Scratchpad:**
   - Created during `Refin` **only for complex stories** to hold full API contracts, data models, and exhaustive edge cases without cluttering the Kanban card or mutating `docs/features/` prematurely.
   - Removed/cleaned up once its delta is consolidated into `docs/features/` during `Development`.
4. **Reviewed Meeting Records (`docs/meetings/`) & Domain Glossary (`docs/glossary.md`) — Decision Source of Truth:**
   - Structured meeting records (`docs/meetings/YYYY-MM-DD-<slug>.md`, generated via `/meeting ingest` using `docs/glossary.md` as domain reference) start as `status: draft` and become the project's official **Decision & Alignment Source of Truth** (`DEC-*` indexed in `docs/meetings/README.md`) once human-reviewed via `/meeting approve`.
   - Raw transcripts (`.vtt` / `.txt`) live **exclusively** in gitignored `.private/transcripts/` and are never committed to Git.
   - `/refin summary` consumes approved `docs/meetings/` records (or delegates raw `.vtt` ingestion to `/meeting`) to cross-check decisions against `docs/features/` and produce Deltas without ever conflating meeting decisions with already-built behavior.
5. **Living Platform Architecture & ADRs (`docs/architecture/`) — Platform Source of Truth:**
   - Modular, stack- and cloud-agnostic architecture documentation (`architecture.md` hub + `adr/README.md` + `adr/ADR-NNN-<slug>.md` + 11 topic files for `app`, or the lean 5-file subset `architecture.md`, `adr/`, `01-stack-and-conventions.md`, `06-quality-and-testing.md`, `09-cicd-and-engineering-tools.md` for `toolkit`/`hub`).
   - **Canonical Filenames + Localized Content:** Filenames remain canonical English for deterministic tooling; titles and prose follow `workingLanguage` (`en` or `pt-BR`).
   - **Non-Blocking Open-Points Contract:** Topic frontmatter uses `status: open | partial | accepted | n/a`. Skills treat `accepted` as a firm constraint and surface `open`/`partial` items as explicit questions without guessing or blocking delivery.
   - **Environment Parity & Upstream Guardrail:** `docs/architecture/` travels with code in Git (`Local -> Dev -> Staging -> PreProd -> Prod`). Upstream stages (`/meeting`, `/lean-inception`, `/refin`) may only create `ADR-NNN` with `status: proposed`; topic files `01–11` reflect observed/implemented state (`/setup` baseline or `/dev finish` on `feature/*`). Never read real `.env` files or write secrets into `docs/architecture/`.

---

## 3. Tool-Agnostic Kanban Stages

Projects may map these logical stages to their chosen Kanban provider (columns, labels, or states):

1. **Discovery / Upstream:** `Open` (Brainstorm) → `RefinBacklog` → `Refin` → `ProtBacklog` → `Prototype`
2. **Delivery / Downstream:** `DevBacklog` → `Development` → `QABacklog` → `QA` → `Done`
3. **Release Pipeline:** `StagingBacklog` → `StagingValidation` → `StagingValidated` → `PreProdBacklog` → `PreProdValidation` → `PreProdValidated` → `Closed`

**Core Invariants (Provider-Independent):**
- **Track All Planned Work in Kanban:** Whenever new activities, phases, or deliverables are planned (e.g., in `PLAN.md` or during `/plan`), you MUST immediately create the corresponding issues in the project's configured Kanban provider (e.g., GitLab via `glab`) — never leave planned work tracked only in local markdown.
- **User Story Format on Creation:** Every functional issue created in the Kanban provider MUST already be written in the canonical **User Story** format (Connextra + BDD Gherkin + Business Rules + Out of Scope).
- **Foundation-First Gate & Core-Out Sequencing:** Before starting business feature screens, complete the **Foundation Gate** (Design System/shell + Identity/RBAC model) so domain screens are not reworked by late token or role refactors. Sequence planned domain work **Core-Out** (*Producers / Base Entities → Transactional Flows → Consolidated Views & Dashboards*).
- **UI-First Before API (`Refin` → `Prototype` → `Development`):** For user-facing work, refine and prototype the UI with mocked data (`Refin` → `Prototype`) to validate fields, states, and contracts **before** building backend APIs in `Development`. Support two granularities:
  - *Single-Story Prototype:* Use for isolated screens with a single capability.
  - *Epic-Level Prototype + Thin-Slice Dev (Recommended for multi-capability domains):* Run `Refin` → `Prototype` once at the **domain/epic level** to lock the full screen layout, modals, and future action slots; then deliver via smaller child issues (`Parent Prototype: #<epic-id>`) directly through `DevBacklog` → `Development` → `QA` without re-prototyping the same screen.
- **Strip Prototype Mocks Before `QABacklog` (Progressive Slot Gating):** Before finishing `Development` and promoting a feature screen to `Dev` / `QABacklog`, remove all prototype-only scaffolding (`MockStateService`, state-switcher controls, and hardcoded mock fallbacks) from the feature screen so it relies exclusively on real APIs (keep `MockStateService` only in the Design System Showcase). When an Epic-Level Prototype includes slots/actions belonging to unimplemented sibling child slices, **hide or disable** those future slots in production/QA until their owning child issue wires the real API.
- **Environment Separation & Feature-Branch Promotion (`Local` → `Dev` → `Staging` → `PreProd` → `Prod`):**
  - Developers implement and test in **`Local`** (`Development`) on a `feature/<id>-<slug>` (or `fix/`/`chore/`) branch cut from the clean baseline (`main`).
  - Moving an application issue from `Development` to `QABacklog` coincides with integrating the branch into the shared **`dev`** integration branch + `deploy:dev` — **keeping `feature/<id>-<slug>` alive** so QA validates in `Dev` (`QABacklog` → `QA` → `Done`).
  - **Selective Promotion to `Staging` (`main`):** Only approved `Done` branches are selectively merged into **`main`** (`deploy:staging` → `StagingBacklog`) and deleted afterward, so a failed feature in `Dev` (`#42`) never blocks an approved feature (`#43`) from reaching `Staging`. Sync `main → dev` after upstream/staging/hotfix merges.
  - **Merge & Release Ancestry Gate (NEVER SKIP):** Never treat an MR merge command returning `0` as merged when auto-merge/MWPS is scheduled; always confirm the MR reached `merged` state (zero conflicts, zero open MRs for the issue). Before cutting `vX.Y.Z-rc.N` or `vX.Y.Z` — or closing any issue as released — verify via Git ancestry (`git merge-base --is-ancestor` / `trace_issue.py --verify-merged`) that each issue's **delivery commit** (excluding `chore(release):` bump commits) is actually an ancestor of `origin/main` (or the hotfix tag).
  - **Release Tags & Version Sync Gate:** `PreProd` is promoted via SemVer release-candidate tags (`vX.Y.Z-rc.N` → `PreProdBacklog`), and `Prod` via final SemVer tags (`vX.Y.Z` → `Closed`). Before pushing any release tag, verify/bump repository version manifests (`package.json`, `plugin.json`, etc.) to `X.Y.Z` on `main` (or `hotfix/*`), and confirm the tag's CI pipeline finishes green before marking `PreProdBacklog` or `Closed`. *(Toolkit/non-deployed repos without a `Dev` server use the single-branch `toolkit` profile validating via CI on MR instead.)*
- **Environment-Bound Automated Testing (`Local` → `Dev` → `Staging` → `PreProd`):**
  - Automated E2E and smoke suites **MUST** target the live environment corresponding to the active workflow stage — never validate `QA`, `Staging`, or `PreProd` solely against a local workspace dev server:
    - **`Development` (`Local`):** Run unit, build, and local E2E tests against the local workspace.
    - **`QA` (`Dev`):** Verify `Dev` is deployed with the latest integration commit and run E2E/smoke tests against the **`Dev`** environment URL (e.g., `PLAYWRIGHT_BASE_URL=<dev-url>` + live `Dev` API check).
    - **`StagingValidation` (`Staging`):** Verify `Staging` is deployed from `main` and run E2E/smoke tests against the **`Staging`** environment URL.
    - **`PreProdValidation` (`PreProd`):** Verify `PreProd` is deployed from `vX.Y.Z-rc.N` and run E2E/smoke tests against the **`PreProd`** environment URL.
- **Four Explicit Bug & Hotfix Paths:**
  1. **QA Pre-Release Bug (`Dev`):** Parent feature stays in `QA` with `Blocked`. A linked `type:bug` opens in `Development`; `fix/<bug>` branches off and merges back into `feature/<id>-*`, then re-integrates into `dev`. On approved retest, the pre-release bug closes directly (`Closed`, absorbed by the parent feature; excluded from release notes) and the parent clears `Blocked` → `Done`.
  2. **Staging / PreProd Bug:** Parent feature stays in `StagingValidation` / `PreProdValidation` with `Blocked`; `fix/<bug>` branches off `main` (*fix-forward*, or `git revert` if the feature must be held back; cuts `vX.Y.Z-rc.(N+1)` if already in `PreProd`).
  3. **Normal Production Bug:** Independent `type:bug` branching off `main`, traversing the full lifecycle (`Development` → `Dev/QA` → `Done` → `Staging` → `PreProd` → `Closed`) and included in release notes.
  4. **Emergency Production Hotfix:** `hotfix/<id>-<slug>` branches off the latest stable `vX.Y.Z` tag, follows the express patch track (`vX.Y.(Z+1)-rc.1` → `vX.Y.(Z+1)` → `Closed`), and **must back-merge into `main` and `dev`**.
- **Environment-Synchronized Living Photo (`Local` → `Dev` → `Staging` → `PreProd` → `Prod`):**
  - **Upstream (`Refin` / `Prototype`) NEVER mutates `docs/features/` on `main`:** Upstream work only creates or refines the Delta (Kanban issue + optional transient `docs/specs/issue-<id>.md`).
  - **Couple `docs/features/` updates to the delivery branch (`Development`):** During `/dev finish <id>` (before merging to `dev`/QA), update `docs/features/` via `/refin sync <id>` on the **same `feature/<id>-<slug>` branch** and remove the transient `docs/specs/issue-<id>.md`. For `fix/*` and `hotfix/*`, update `docs/features/` **only** when business behavior or contracts change.
  - **No Inline Change-History Footer:** Track `docs/features/` history via Git (`git log -p docs/features/<path>`) rather than an inline `Related Stories` table to prevent merge conflicts across parallel feature branches.
  - **Atomic Environment Fidelity:** Because `docs/features/` travels with code in Git, **Local** (`feature/*`), **Dev** (`origin/dev`), **Staging** (`origin/main`), **PreProd** (`vX.Y.Z-rc.N`), and **Prod** (`vX.Y.Z`) each automatically reflect their exact deployed photo — including selective promotion, hotfixes, and rollbacks.
- **Guided AI Command Cycle (`start` → `check` → `finish`):** Stage commands follow a symmetric 3-step loop with hybrid autonomy: `start` and `check` run automatically in chat (briefing, pre-analysis, open questions, oriented review), while `finish` presents the verification summary + exact remote actions and requests **one explicit confirmation** before remote Git/Kanban writes (persisting a concise `[Role]` handoff note on the issue and MR).
- **Role-Gated Direct Stage Chaining (`Chain-Safe`):** When a practitioner invokes a downstream stage command (`/proto start`, `/proto build`, `/dev start`, `/qa start`, `/release staging|validate|rc|prod`) on an item in an earlier stage, run `stage_chain.py` against `.agents/team-map.json` (fail-closed if missing):
  - **Role Ownership Gate:** Allowed only when the acting user holds at least one required role for every intermediate stage (`Open`/`RefinBacklog`: `Business`/`PO`; `Refin`: `PO`/`TechLead`; `ProtBacklog`/`Prototype`: `UX`, omitted when `needs-prototype: false`; `DevBacklog`/`Development`: `Dev`; `QABacklog`/`QA`/`Done`: `QA`; `StagingValidation`/`PreProdValidation`: `PO`/`Business`; `StagingBacklog`/`PreProdBacklog`/`Closed`: `DevOps`).
  - **Smart Upstream Collapse & Downstream Integrity:** Upstream chaining (`<= Refin` -> `Prototype`/`Development`) skips ephemeral `refin/*` MRs and cuts `proto/<id>-*` or `feature/<id>-*` directly from clean `main`; downstream retains 100% Feature-Branch Promotion rules bundled into **one** consolidated `1 OK Gate`.
  - **Non-Skippable Guardrails:** Never bypass `/estimates` (`sp_baseline`) across `Refin`, `/verify` + `/refin sync` leaving `Development`, environment-bound tests leaving `QA`/`Staging`/`PreProd`, KPI anchor label stamping (`Refin`, `Done`), `[Flow/Chain]` audit notes, or the 5-Phase Safety Check before `Prod`. If an intermediate deliverable is missing (e.g., no implementation commits or unbuilt `needs-prototype: true`), pause cleanly at that stage. Forward-only (`qa reject` and `release validate` handle backward paths).
- **Single Active Stage:** A work item must never occupy two workflow stages simultaneously.
- **Check Before Creating:** Always search existing open items in the project's Kanban provider before creating a new one.
- **Role Handoff Notes:** Record concise handoff notes (`[PO]`, `[Refin]`, `[Proto]`, `[Dev]`, `[QA]`, `[Release]`) on stage transitions.
- **Fibonacci Sizing & Active Effort Worklog:**
  - Every refined non-bug story MUST be scored with the **`/estimates`** open linear rubric (`D1–D4 >= 0`, proportional to artifacts, rules, risks, and tests) and mapped deterministically to the infinite Fibonacci sequence (`sp:1`, `sp:2`, `sp:3`, `sp:5`, `sp:8`, `sp:13`, `sp:21`, `sp:34`, `sp:55`, `sp:89+`).
  - **Automatic Draft & Lifecycle Lock:** Every non-bug issue created via `/idea` or `/refin start` automatically records an initial `draft` estimate (`estimate_sp.py score --event draft`, no `sp:*` Kanban label) and revises it as new refinement context arrives (`/refin summary`, `/refin plan`, `/refin check`). At `/refin finish`, `sp_baseline` is locked in `docs/metrics/estimates.jsonl` and applied as `sp:<N>`; `sp_revised` may be recorded post-`Prototype` only for approved scope changes (preserving `sp_baseline`). SP is **frozen** once in `Development`.
  - **Bugs (`0 SP`) & Lean Inception Isolation:** `type:bug` issues carry **no `sp:*` label** (`0 SP`; rework cost adds to numerator). Lean Inception sessions are tagged `phase: "inception"` in `docs/metrics/worklog.jsonl`, separate from delivery `TCO / SP Done`.
  - Stage workflows (`start` → `finish`) log active effort in `docs/metrics/worklog.jsonl` using the 5 canonical roles (`PO/Refin`, `UX/Proto`, `Dev`, `QA`, `Release/DevOps`) with an automatic **15-minute idle-gap cutoff** (separating true active effort from calendar Lead Time).
- **Continuous Improvement Queue & Helpdesk (`/kaizen`):**
  - AI self-corrections are captured **post-session** (zero runtime overhead during active turns) from local agent transcripts, and user-submitted improvements/bugs enter the same structured queue via `/kaizen add` or `/kaizen report`.
  - `/kaizen triage` analyzes pending occurrences, groups items sharing the **same solution / root cause**, ranks clusters by resolution priority, and (after explicit human approval) promotes items to `RefinBacklog` on the appropriate project backlog (kit/rules/skills vs. application product). Never auto-modify rules or skills without human review.

---

## 4. Project-Level Configuration (Provider & Language)

ShuhariSpec core is **tool-agnostic** and **English-first**. Individual projects configure their concrete bindings in project-level rules/memory:

1. **Kanban Provider Binding (Project-Level):**
   - Configured via a project rule (for example, `.agents/rules/gitlab-kanban.md` when using GitLab Free + `glab`, or an equivalent rule/skill for Jira, GitHub, or Azure DevOps).
   - Skills such as `/refin` must delegate board reads/writes to the project's configured Kanban provider rather than hardcoding a vendor CLI.
2. **Working Language Override (Project-Level):**
   - ShuhariSpec documentation, skills, and canonical templates remain in **English**.
   - A project may declare a working language override (e.g., `Working Language: pt-BR` in its project rules or `.agents/memory/project-conventions.md`) so that **project-generated** User Stories, Kanban issues, and specs are written in Portuguese (`Como / Quero / Para que` + `Dado que / Quando / Então`) while keeping ShuhariSpec's core intact.
