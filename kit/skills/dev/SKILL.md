---
name: dev
version: 1.1.0
description: Guided Development stage workflow (start, check, finish) synchronized with Feature-Branch Promotion, Living Feature Specs, and Kanban handoffs.
when_to_use: "When starting, self-reviewing, or finishing a Development issue (/dev start, /dev check, /dev finish) using Feature-Branch Promotion, Living Feature Specs, and Kanban handoffs."
allowed-tools: read_file, write_file, edit_file, run_command
---

# /dev - Guided Development Workflow

$ARGUMENTS

---

## Purpose

Drives the **Development** stage (`DevBacklog` -> `Development` -> `QABacklog`) with a symmetric 3-step AI-assisted loop (`start` -> `check` -> `finish`), keeping code, Living Feature Specs (`docs/features/`), and DevOps/Kanban state synchronized.

**Governance:** Follows `<plugin-root>/rules/kanban-workflow.md` and `<plugin-root>/rules/gitlab-kanban.md`.
**Autonomy (Hybrid):** `start` and `check` execute automatically in chat; `finish` presents the oriented review + exact remote actions and waits for **1 explicit confirmation** before pushing, opening MRs, or posting remote notes.

---

## Sub-commands

```
/dev start <issue-id>   - Pull issue, create branch, and generate pre-analysis briefing + open questions
/dev check              - Run oriented self-review (Gherkin vs diff, mock hygiene, /verify, /refin sync check)
/dev finish <issue-id>  - Consolidate /refin sync, show finish checklist, and execute remote handoff after 1 OK
```

---

## 1. `/dev start <issue-id>` *(Automatic)*

1. **Gather Context:**
   - Read Kanban issue `#<id>` (`glab issue view <id>` or configured provider): Connextra narrative, Delta (`Added / Modified / Removed`), BDD Gherkin scenarios, Business Rules, and Out of Scope.
   - Read the target Living Feature Spec in `docs/features/` (current behavior before this change).
   - Read relevant `docs/architecture/` topics and `docs/architecture/adr/` records (`accepted` = firm constraint; `open`/`partial` = surface as explicit open questions without guessing).
   - Read transient `docs/specs/issue-<id>.md` and prototype artifacts (`docs/prototypes/issue-<id>/`, `DESIGN.md`, `COMPONENTS.md`) if present. If `#<id>` references `Parent Prototype: #<epic-id>`, also read the parent epic issue, its `[Proto]` handoff note (`Screen/Slot -> Child Issue` map), and `docs/specs/issue-<epic-id>.md`.
   - Scan codebase impact and check open Kanban issues touching the same domain to flag concurrent deltas.
2. **Role-Gated Stage Chaining & Branch Preparation (Feature-Branch Promotion):**
   - **Stage Chaining Check:** If `#<id>` is in an earlier stage (`Open`, `RefinBacklog`, `Refin`, `ProtBacklog`, `Prototype`), run `stage_chain.py --repo . --issue <id> --target-cmd "dev start" --json`. If denied or paused (`allowed: false`, e.g., missing role, absent `.agents/team-map.json`, or `needs-prototype: true` without prototype), halt and report `missingRoles`/`pauseStage`/`blockers`. If authorized, execute `/refin check` + `/estimates` (`sp_baseline`) automatically, use Smart Upstream Collapse (skip ephemeral `refin/*` MR), and bundle KPI anchor stamps (`Refin` -> `DevBacklog` -> `Development`) + `[Flow/Chain]` note into one consolidated `1 OK Gate`.
   - **Feature / Chore / Normal Prod Bug:** cut `feature/<id>-<slug>` (or `fix/` / `chore/`) from clean `main` (**never** from `dev`).
   - **Pre-Release QA Bug (`#50` blocking parent `#42`):** cut `fix/<id>-<slug>` from the parent `feature/<parent>-*` branch.
   - **Emergency Prod Hotfix:** cut `hotfix/<id>-<slug>` from the latest stable `vX.Y.Z` tag.
3. **Sync Board Stage:**
   - If the issue is in `DevBacklog`, swap labels atomically to `Development` (`glab issue update <id> --unlabel "DevBacklog" --label "Development"`).
4. **Present Briefing in Chat (No Repo Clutter):**
   - **Delta Summary & Acceptance Criteria**
   - **Current Living Photo (`docs/features/`)**
   - **Codebase Impact & Concurrent Issues**
   - **Decisions & Open Questions** (technical ambiguities, trade-offs, risks)
   - **Suggested Micro-Plan** (step-by-step execution order)
   - Pause so the developer can review, answer open questions, and refine before coding.

---

## 2. `/dev check` *(Automatic)*

Run an **oriented self-review** in chat before finishing:

1. **Functional Coverage (Issue vs. Diff):** Cross-check every Gherkin scenario and Business Rule in `#<id>` against `git diff main...HEAD` (or parent branch for pre-release bugs).
2. **Prototype Mock Hygiene & Progressive Slot Gating:** Verify no `MockStateService`, state-switcher controls, or hardcoded mock fallbacks remain in production feature screens. When implementing a child slice of an Epic-Level Prototype (`Parent Prototype: #<epic-id>`), confirm that slots/actions belonging to unimplemented sibling slices are **hidden or disabled** (never wired to mocks in `QA`).
3. **Executable Verification (`/verify`):** Run build, lint, typecheck, unit/integration tests, and report actual command output (never assume "it should work").
4. **Living Feature Spec Check & SP Freeze:**
   - For features: confirm `docs/features/` is ready for `/refin sync <id>` and transient `docs/specs/issue-<id>.md` will be removed.
   - For `fix/*` and `hotfix/*`: check whether business behavior/contracts changed (only sync `docs/features/` if yes). Confirm `type:bug` issues carry **no `sp:*` label** (`0 SP`).
   - Confirm SP was **not** inflated during `Development` (technical difficulty or AI retries never alter `sp_baseline`/`sp_revised`).
   - Confirm no inline `Related Stories` footer table was added (history lives in `git log`).
5. **Architectural Drift Check (`docs/architecture/`):**
   - Inspect `git diff main...HEAD --stat` for changes impacting stack, data/migrations, APIs, security/IAM, testing, infra/IaC, CI/CD, or observability.
   - If architectural impact is detected, flag which `docs/architecture/` topic(s) or `ADR-NNN` must be updated on the delivery branch before `/dev finish` (never include secret values).

---

## 3. `/dev finish <issue-id>` *(1 Single Confirmation Gate)*

1. Run `/dev check` if not already verified for the current diff.
2. Execute `/refin sync <issue-id>` on the delivery branch (conditionally for `fix/*` and `hotfix/*`), and sync any affected `docs/architecture/` topic files or `ADR-NNN` records (`status: accepted`) on the same delivery branch.
3. **Auto-Detect Delivery, Token & Learning Metrics (v3 Standard):**
   - Run `python <plugin-root>/skills/gitlab-issues/scripts/delivery_metrics.py detect-git --repo . --base main --head HEAD` to pre-fill **Screens**, **Tables**, and **Business Rules** (`docs/features/` topics) created/modified on the branch.
   - Extract active effort minutes, tokens (`input`, `output`, `cache_read`), and USD cost from the current session (`worklog.py import-transcript` for Antigravity or `worklog.py import-gemini-cli` for Gemini CLI) into **`.private/metrics/worklog.jsonl`** (gitignored in target/client repos; never commit realized effort into client Git repos).
   - Run `python <plugin-root>/skills/kaizen/scripts/kaizen_queue.py scan --transcript <path/to/transcript.jsonl> --file docs/metrics/kaizen-queue.jsonl` (or `--gemini-cli <path>`) to capture any post-session AI self-corrections into the continuous improvement queue (idempotent per session/fingerprint).
   - Include the detected numbers in the Finish checklist below so the developer confirms/adjusts them once before persisting `docs/metrics/delivery.jsonl` (`source: "confirmed"`, public in Git) and `.private/metrics/worklog.jsonl` (private/gitignored).
4. Present a concise **Finish & Remote Handoff Plan** in chat:
   - Verification summary (build/tests/lint/docs status).
   - Exact remote actions to execute:
     - Conventional Commit(s) referencing `#<id>` (e.g., `feat(#<id>): ...`).
     - `git push -u origin <branch>`.
     - Open MR with **`Refs #<id>`** (never `Closes #<id>`) and structured checklist:
       - `app` profile: target **`dev`** (keep `feature/<id>-*` alive after merge so `/release staging` can promote it selectively once QA approves).
       - Pre-release QA bug: target parent **`feature/<parent>-*`**, then re-integrate parent -> `dev` including `Refs #<id>` so `#<id>` returns to `QABacklog`.
       - `toolkit` profile (e.g., `ShuhariSpec`): target **`main`**.
     - Post concise **`[Dev]`** handoff note on the GitLab issue (key decisions, verification evidence, MR link). If `.agents/team-map.json` exists, run `python <plugin-root>/scripts/generate_team_map.py --handoff "Development -> QABacklog" --issue <id>` to populate public GitLab `@mentions` and show optional external channel drafts (`whatsapp`, `teams`, `discord`, `email`) at the `1 OK Gate` (never dispatch external skills without explicit approval and never paste `.team-contacts.local.json` into GitLab notes/MRs).
4. **Wait for 1 explicit user OK**, then execute the remote actions. If offline or `glab` is unauthenticated, output the exact commands for manual execution.
