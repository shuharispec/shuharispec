---
name: gitlab-kanban
version: 1.0.0
priority: P1
trigger: always_on
description: Project-level GitLab Free Kanban adapter (17 stages, glab CLI, CI sync, and /kaizen JSONL queue).
---

# GitLab Kanban Tracking & Team Process Rule (Project-Level Provider Adapter)

> **Project-level Kanban adapter** implementing the tool-agnostic lifecycle and story standards defined in `.agents/rules/kanban-workflow.md`.
> Configures **GitLab Free** (`glab` CLI + CI sync + issue templates) for repositories that use GitLab as their Kanban board (e.g., `ShuhariSpec` or downstream `app` repositories).
>
> - **Functional / Business Issues:** Use `.gitlab/issue_templates/Feature.md` (Connextra + BDD Gherkin + Business Rules + Out of Scope).
> - **Technical Stories / Chores:** Use `.gitlab/issue_templates/Chore.md` (`Objective` + `Motivation / Impact` + `Checklist`).

---

## 0. Project-Scoped Board Routing (via `.agents/project-config.json` & Git Remote)

Always track work on the board of the repository being modified:

1. **Primary source:** Read `.agents/project-config.json` (`kanban.provider`, `kanban.project`, `git.branches`, `profile`).
2. **Fallback:** `gitlab_env.py` automatically detects the target project from `git remote get-url origin` in the active repo (`--project` overrides if needed). `.env` provides shared `GITLAB_HOST` and `GITLAB_TOKEN`.
3. **Default KPI Report:** `reports/<projectName>-kpi.html` (or `reports/kanban-kpi.html`).

---

## 1. Kanban Flow (17 Stages — GitLab Free)

Every work item moves sequentially through these mutually exclusive stages:

| Group | Queue (`*Backlog`) | Active Stage | Handoff / Ready |
| :--- | :--- | :--- | :--- |
| **Upstream (Discovery)** | `Open` (Brainstorm), `RefinBacklog`, `ProtBacklog` | `Refin`, `Prototype` | — |
| **Downstream (Delivery)** | `DevBacklog`, `QABacklog` | `Development`, `QA` | `Done` |
| **Release Pipeline** | `StagingBacklog`, `PreProdBacklog` | `StagingValidation`, `PreProdValidation` | `StagingValidated`, `PreProdValidated`, `Closed` |

### Auxiliary Labels (Non-Column, Keep Across Transitions)
- **Type (required on every issue):** `type:feature`, `type:bug`, `type:chore`, `type:docs`
- **Priority (required on every issue):** `prio:high`, `prio:medium`, `prio:low`
- **Fibonacci Estimate (required by `/refin check` for non-bugs):** `sp:1`, `sp:2`, `sp:3`, `sp:5`, `sp:8`, `sp:13`, `sp:21`, `sp:34`, `sp:55` *(or higher Fibonacci `sp:89+` for unbounded epics, computed via `/estimates` open linear D1–D4 rubric; `type:bug` carries no `sp:*` label = `0 SP`)*
- **Impediment (toggle):** `Blocked` (add when waiting on an external blocker; remove when unblocked)

---

## 2. Mandatory Enforcement Protocol

1. **Before Planning or Coding:**
   - Check existing open issues (`glab issue list --output json`) to avoid duplicates.
   - Ensure the task has a GitLab Issue with a `type:*` and `prio:*` label before starting work.
2. **Mutually Exclusive Transitions (GitLab Free):**
   - GitLab Free does not auto-remove previous stage labels via CLI. Always swap labels atomically:
     ```bash
     glab issue update <id> --unlabel "<current-stage>" --label "<next-stage>"
     ```
   - Never leave two stage labels on the same issue simultaneously (corrupts Cycle Time & Flow Efficiency KPIs).
   - **KPI Anchor Stamping on Stage Chaining:** When `stage_chain.py` authorizes jumping across `Refin` or `Done`, sequentially stamp those anchor labels (`Refin` / `Done`) before landing on the target stage and post one `[Flow/Chain]` audit note so `/kpi` Lead Time (`Refin -> Done`) remains accurate.
3. **Real-Team Role Handoffs (Issue Notes):**
   - Post a concise structured note on key transitions using the role prefix:
     - `[PO]` Brainstorm / prioritization (`Open` -> `RefinBacklog`)
     - `[Refin]` Acceptance criteria & scope locked (`Refin` -> `ProtBacklog` or `DevBacklog`)
     - `[Proto]` Prototype / design validated (`Prototype` -> `DevBacklog`)
     - `[Dev]` Branch created (`feature/<id>-<slug>`), tested in `Local`, MR opened with `Refs #<id>` (never `Closes #<id>`, so GitLab does not auto-close on merge) and merged to `dev` (`app` profile, triggering `deploy:dev`) or opened against `main` (`toolkit` profile), moved to `QABacklog`
     - `[QA]` Verified in `Dev` environment (`QA` -> `Done`)
     - `[Release]` Environment validation passed (`Done` -> `StagingBacklog` -> `StagingValidation` -> `StagingValidated` -> `PreProdValidation` -> `PreProdValidated` -> `Closed`)
4. **Credentials & Offline Fallback:**
   - GitLab credentials (`GITLAB_HOST`, `GITLAB_TOKEN`, `GITLAB_PROJECT_ID`) live in the gitignored `.env` file and are loaded automatically by `bootstrap_board.py` and `kanban_kpi.py`. Never commit or print `GITLAB_TOKEN`.
   - If `glab` cannot reach GitLab or lacks a token, do not fail silently: note the exact `glab` transition commands in the response so the user can sync once online/authenticated.
5. **Sequential Merge & Post-Merge Verification (No Silent Auto-Merge):**
   - Never fire parallel `glab mr merge` calls against `main` without re-checking mergeability between merges.
   - After every `glab mr merge <iid>`, verify `glab mr view <iid> --output json` reports `state == "merged"` (not `opened` with scheduled auto-merge or `detailed_merge_status == "conflict"`). Never transition an issue to `StagingBacklog`, tag a release, or close it while an associated MR remains `opened`.

---

## 3. Git-Driven Branch-Prefix Lifecycle (Dual-Profile: `app` vs. `toolkit`)

Skills synchronize with the GitLab Kanban board automatically via **branch prefixes, MRs, merges, and SemVer tags** (`scripts/ci/sync_kanban.py` in `.gitlab-ci.yml`). Configure `KANBAN_PROFILE` in `.gitlab-ci.yml`:

### 3.1 Application Profile (`KANBAN_PROFILE=app` — Default for Deployed Apps, e.g. `my-app`)

Uses **2 eternal branches (`dev` = `Dev` QA integration, `main` = `Staging`)** + **Feature-Branch Promotion** (`feature/*` stays alive during QA so `Done` items promote selectively to `main`):

| Phase / Event | Git Branch / Event | Artifact / Branch Lifecycle | Automated Kanban Transition |
| :--- | :--- | :--- | :--- |
| **Refinement (`/refin`)** | Push `refin/<id>-<slug>` | Transient delta `docs/specs/issue-<id>.md` (never mutates `docs/features/`) | `RefinBacklog` → `Refin` |
| **Refinement Done** | Merge `refin/<id>-<slug>` → `main` *(+ sync `dev`)* | Transient delta merged (`needs-prototype: true` optional); branch deleted | `Refin` → `ProtBacklog` or `DevBacklog` |
| **Prototyping (`/proto`, `/pro`)** | Push `proto/<id>-<slug>` | `docs/prototypes/issue-<id>/` | `ProtBacklog` → `Prototype` |
| **Prototype Done** | Merge `proto/<id>-<slug>` → `main` *(+ sync `dev`)* | Prototype merged; branch deleted | `Prototype` → `DevBacklog` |
| **Development (`/dev`)** | Branch from `main`, push `feature\|fix\|chore\|hotfix/<id>-<slug>` | `src/` + `tests/` + `docs/features/` synced via `/refin sync <id>` (verified in `Local` + CI) | `DevBacklog` → `Development` |
| **Ready for QA (`deploy:dev`)** | Merge `feature\|fix\|chore/<id>-*` → **`dev`** *(after MR/Code Review)* | Code + `docs/features/` deployed to `Dev`; **keep `feature/*` branch alive** | `Development` → `QABacklog` |
| **QA Pre-Release Bug (`#50` on `#42`)** | `fix/50` from `feature/42` → merge into `feature/42` → merge into `dev` | `#42` stays `QA` + `Blocked`; `#50` returns to `QABacklog` (`Refs #50`) and closes directly (`Closed`) on retest | `Development` → `QABacklog` → `QA` → `Closed` |
| **QA Approved (`/qa finish`)** | Manual/command transition in `Dev` | `feature/<id>-*` kept alive awaiting selective staging promotion | `QA` → `Done` |
| **Selective Release to Staging (`deploy:staging`)** | Merge `feature\|fix\|chore/<id>-*` → **`main`** *(only `Done` branches)* | Promoted cleanly to `Staging` without unapproved `dev` work; **delete branch** + sync `main → dev` | `Done` → `StagingBacklog` |
| **Emergency Prod Hotfix** | `hotfix/<id>-*` from latest `vX.Y.Z` tag → patch tags `vX.Y.(Z+1)-rc.1` → `vX.Y.(Z+1)` | Express release + **mandatory back-merge to `main` and `dev`**; delete branch | `Development` → `PreProdBacklog` → `Closed` |
| **Release to PreProd** | Push tag `vX.Y.Z-rc.N` | Release Candidate (`deploy:preprod`) | `StagingValidated` → `PreProdBacklog` |
| **Release to Prod** | Push tag `vX.Y.Z` | Production SemVer release (`deploy:prod`) | `PreProdValidated` → `Closed` |

- Always follow **Conventional Commits** referencing the issue ID (e.g., `docs(#4): define Phase 1 REST API contract`, `feat(#5): scaffold .NET 8 solution`).
- Never use `Closes #<id>` in MR descriptions so GitLab does not auto-close issues before `Prod`; always use `Refs #<id>`.
- Small bugs/chores may skip `refin/` and `proto/` and start directly on `fix/<id>-<slug>` or `chore/<id>-<slug>`.

### 3.2 Toolkit Profile (`KANBAN_PROFILE=toolkit` — ShuhariSpec Single-Branch Fast-Track)

Because `ShuhariSpec` is an AI toolkit repository (skills, rules, agents, scripts) without a `Dev`/`Staging` server, `.gitlab-ci.yml` sets `KANBAN_PROFILE: "toolkit"` (single eternal branch `main`):
- Push `feature|fix|chore/<id>-*` → `Development`
- Ready MR (without `Draft:`/`WIP:`) → `QABacklog`
- Merge `feature|fix|chore/<id>-*` → `main` → `StagingBacklog` *(small rules/chores may close directly)*
- Tags `vX.Y.Z-rc.N` → `PreProdBacklog` | `vX.Y.Z` → `Closed`

| Work Type | Recommended Stage Path | Release Mapping |
| :--- | :--- | :--- |
| **New Skill / Major Rule** | `RefinBacklog` → `Refin` (`refin/<id>-*`) → `DevBacklog` → `Development` (`feature/<id>-*`) → `QABacklog` (MR) → `QA` → `Done` → `StagingBacklog` (merge) | Batched into next toolkit release tag (`vX.Y.Z-rc.N` → `vX.Y.Z`) |
| **Small Rule / Chore / Fix** | `DevBacklog` → `Development` (`fix\|chore/<id>-*`) → `QABacklog` (MR) → `QA` → `Done` → `Closed` | May close immediately after merge to `main` if no release tag is needed |
| **Toolkit Release Milestone** | `StagingBacklog` → `StagingValidation` (verified in downstream repo) → `StagingValidated` → `PreProdBacklog` (`vX.Y.Z-rc.N`) → `PreProdValidated` → `Closed` (`vX.Y.Z`) | Full release pipeline via SemVer/CalVer tags |

- Store transient refinement delta specs under `docs/specs/issue-<id>.md`, living current-state feature specs under `docs/features/` (synced on delivery branches via `/refin sync <id>`), and complex implementation plans under `docs/plans/`.
- Only use `ProtBacklog` → `Prototype` when the issue involves interactive UI/HTML artifacts (e.g., dashboard templates or visual components).

---

## 4. KPI Dashboard Command (On-Demand Only)

KPI dashboards are updated **strictly on demand**—never automatically via CI pipelines, git hooks, or cron schedules.

- **Slash Command (Recommended):** Run `/kpi` in chat to refresh `ShuhariSpec` (or any configured target repository) reports (update-only; pass `--open` to launch in browser, or specify `shuharispec` / `my-app` / `--mock`).
- **Direct CLI:**
```bash
python .agents/skills/gitlab-issues/scripts/kanban_kpi.py --project shuharispec/shuharispec --output reports/shuharispec-kpi.html --summary
python .agents/skills/gitlab-issues/scripts/kanban_kpi.py --project example-org/my-app --output reports/my-app-kpi.html --summary
```

---

## 5. Continuous Improvement Queue & Helpdesk (`/kaizen`)

Projects using GitLab configure the **Git-versioned append-only JSONL adapter** at `docs/metrics/kaizen-queue.jsonl` (with legacy read fallback to `docs/metrics/retro-queue.jsonl` and `docs/metrics/learn-queue.jsonl`; configured via optional `.agents/kaizen-config.json`):

- **Post-Session AI Capture:** Run `/kaizen scan` (or automatically at `/kaizen triage` and `/dev finish`) to mine local Antigravity `transcript.jsonl` / Gemini CLI logs without runtime overhead.
- **User Intake ("Sistema de Chamados"):** Run `/kaizen add` or `/kaizen report` to append improvements, bugs, or friction items to `docs/metrics/kaizen-queue.jsonl`.
- **Multi-Project Backlog Routing:** During `/kaizen triage`, clusters touching `.agents/`, rules, skills, or toolkit scripts route to **`shuharispec/shuharispec`** (`RefinBacklog`); application/product clusters route to **`example-org/my-app`** (or the active repository's GitLab project).
