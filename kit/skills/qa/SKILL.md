---
name: qa
version: 1.0.0
description: Guided QA validation workflow in Dev (start, check, finish, reject) with BDD test scripts, pre-release bug handling, and Kanban handoffs.
when_to_use: "When validating a feature in the Dev environment (/qa start, /qa check, /qa finish), executing live E2E/smoke tests, opening pre-release QA bugs, or approving QA -> Done."
allowed-tools: read_file, write_file, edit_file, run_command
---

# /qa - Guided Quality Assurance Workflow

$ARGUMENTS

---

## Purpose

Drives the **QA** stage (`QABacklog` -> `QA` -> `Done`, or `Closed` for pre-release QA bugs) in the shared **`Dev`** environment (`origin/dev` under the `app` profile, or MR/branch under `toolkit`), keeping validation evidence, bug linkage, and Kanban state synchronized.

**Governance:** Follows `<plugin-root>/rules/kanban-workflow.md` and `<plugin-root>/rules/gitlab-kanban.md`.
**Autonomy (Hybrid):** `start` and `check` execute automatically in chat; `finish` and `reject` present the validation summary + exact remote GitLab actions and wait for **1 explicit confirmation**.

---

## Sub-commands

```
/qa start <issue-id>            - Pull issue into QA and generate BDD test script from Dev photo
/qa check                       - Run automated/E2E tests and review evidence against acceptance criteria
/qa finish <issue-id>           - Approve in Dev (Done for features, or direct Closed for pre-release bugs) after 1 OK
/qa reject <issue-id> [summary] - Open linked type:bug in Development and mark parent Blocked after 1 OK
```

---

## 1. `/qa start <issue-id>` *(Automatic)*

1. **Gather Ground Truth:**
   - Read Kanban issue `#<id>` (`glab issue view <id>`): Delta, Gherkin scenarios, Business Rules, Out of Scope, and `[Dev]` handoff note.
   - Inspect the `Dev` Living Feature Photo via `/refin photo --env dev` (`origin/dev:docs/features/...`, or `origin/main` in `toolkit` profile) and `docs/architecture/06-quality-and-testing.md` + `08-environments-and-deploy.md` (if `open` or absent, emit a non-blocking informational warning and use `.agents/project-config.json` defaults) without switching branches.
   - Check if `#<id>` is a **pre-release QA bug** blocking a parent feature.
2. **Role-Gated Stage Chaining & Board Sync:**
   - If `#<id>` is in an earlier stage (`<= Development`), run `stage_chain.py --repo . --issue <id> --target-cmd "qa start" --json`. If denied or paused (`allowed: false`, e.g., missing `QA` role or no `feature/<id>-*` commits yet), halt with zero remote writes. If authorized, run `/dev check` (`/verify` + mock hygiene) and `/refin sync <id>` first (halting immediately if `/verify` fails), then bundle `/dev finish` (commit, push, MR -> `dev`/`main`) + KPI anchor stamps + `[Flow/Chain]` note + `QABacklog -> QA` into one consolidated `1 OK Gate`.
   - Otherwise, atomically move `QABacklog` -> `QA` (`glab issue update <id> --unlabel "QABacklog" --label "QA"`).
3. **Present QA Test Script in Chat:**
   - **Happy-Path Scenarios** (mapped 1-to-1 to issue Gherkin).
   - **Edge Cases & Error Handling** (empty, boundary, unauthorized, failure states).
   - **Regression Checks** (derived from `docs/features/` in `Dev`).
   - **Automation Candidates** (unit/Playwright E2E tests to run or generate via `/test`).
   - **Open Questions** (if any acceptance criterion is ambiguous).

---

## 2. `/qa check` *(Automatic)*

1. **Verify `Dev` Deployment & Run Environment-Bound Tests:**
   - Confirm the **`Dev`** environment is running the latest `dev` commit (deploy/rebuild `Dev` first if stale, e.g., `env_up.py dev --build` or wait for `deploy:dev`).
   - Execute automated E2E and API smoke suites **targeting the `Dev`** environment URL (e.g., `PLAYWRIGHT_BASE_URL=<dev-url> npx playwright test` + live `Dev` API health/endpoint checks) aligned with `docs/architecture/06-quality-and-testing.md` and `08-environments-and-deploy.md` (falling back non-blockingly to `.agents/project-config.json` if `open` or missing) — never mark `QA` passed using only a local workspace dev server.
2. Cross-check all test results and manual observations against every Gherkin scenario and Business Rule in the issue.
3. Summarize pass/fail matrix in chat so QA can decide between `/qa finish <id>` or `/qa reject <id>`.

---

## 3. `/qa finish <issue-id>` *(1 Single Confirmation Gate)*

Present the validation summary and exact remote actions, wait for **1 explicit OK**, then execute:

- **Case A — Feature / Chore / Normal Production Bug:**
  - Move `QA` -> `Done` (`glab issue update <id> --unlabel "QA" --label "Done"`).
  - Post concise **`[QA]`** handoff note (verified in `Dev`, test evidence summary, note that `feature/<id>-*` remains alive for selective promotion via `/release staging <id>`). If `.agents/team-map.json` exists, run `python <plugin-root>/scripts/generate_team_map.py --handoff "QA -> Done" --issue <id>` to include public GitLab `@mentions` and show optional external channel drafts at the `1 OK Gate` (no unapproved dispatch; no PII in GitLab notes).
- **Case B — Pre-Release QA Bug (`#50` blocking parent feature `#42`):**
  - Close `#<id>` directly (`glab issue update <id> --unlabel "QA"` + `glab issue close <id>`) with note: `[QA] Retest passed in Dev — absorbed by #<parent> (pre-release defect, excluded from release notes).`
  - Remove `Blocked` label from parent `#<parent>` (`glab issue update <parent> --unlabel "Blocked"`).
  - Ask if `#<parent>` is now also approved to move to `Done` (if yes, transition `#<parent>` `QA` -> `Done`).

---

## 4. `/qa reject <issue-id> [<summary>]` *(1 Single Confirmation Gate)*

When a defect is found while testing `#<id>` in `Dev`:

1. Draft a concise `type:bug` issue containing:
   - Reproduction steps, Expected vs. Actual behavior, Environment (`Dev`), and parent reference (`Blocks #<id>` / `Branch off feature/<id>-*`).
   - Labels: `Development,type:bug,prio:high` (or appropriate priority).
2. Prepare parent updates:
   - Keep parent `#<id>` in `QA` and add `Blocked` (`glab issue update <id> --label "Blocked"`).
   - Post `[QA]` rejection note on `#<id>` linking the new bug issue.
3. Show the draft bug and exact `glab` actions, wait for **1 explicit OK**, then execute.
