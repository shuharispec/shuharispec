---
type: project
created: 2026-05-25
updated: 2026-07-12
---

# Project Conventions

## Git Workflow
- Always create a new dedicated branch for major code changes.
- Branch name format should follow: `feature/[task-slug]` or `fix/[bug-slug]`.

## Documentation Language & Project Localization
- All ShuhariSpec core documentation (architecture docs, ADRs, READMEs, canonical templates, rules, and skills) must be written in **English**.
- Individual projects may configure a working language override (e.g., `pt-BR`) in their project rules/conventions so project-level User Stories, Kanban issues, and specs are written in that language.

## Agnostic Kanban Core & Project-Level GitLab Binding
- ShuhariSpec's Kanban lifecycle and story standards (`.agents/rules/kanban-workflow.md`) and `/refin` skill are **tool-agnostic** (Functional US = Connextra + Delta + BDD Gherkin; Technical Story = Objective + Impact + DoD).
- **Living Feature Specs vs. Delta (`docs/features/`):** Current implemented behavior lives in `docs/features/` using an elastic 2-level hierarchy (`<domain>.md` for simple domains; `<domain>/_index.md` + `<capability>.md` for composite domains > ~250 lines or > 3 capabilities), with **no inline `Related Stories` footer table** (history tracked via `git log`). Upstream `Refin`/`Prototype` only writes deltas (Kanban issue + optional transient `docs/specs/issue-<id>.md`) and never mutates `docs/features/` on `main`. Delivery branches consolidate deltas during `/dev finish` via `/refin sync <id>` (`fix/*`/`hotfix/*` only update `docs/features/` when business behavior changes), mapping `/refin photo` to `local` (working tree), `dev` (`origin/dev`), `staging` (`origin/main`), `preprod` (`v*-rc.*`), and `prod` (`v*.*.*`).
- **DevOps Feature-Branch Promotion & Dual-Profile CI Sync:** `scripts/ci/sync_kanban.py` supports `KANBAN_PROFILE=app` (`dev` + `main = Staging`, keeping `feature/*` alive in QA so `Done` branches promote selectively to `main`; pre-release QA bugs branch off `feature/<id>` and close directly on retest; emergency Prod hotfixes branch off latest `vX.Y.Z` tag and back-merge to `main` and `dev`) and `KANBAN_PROFILE=toolkit` (single-branch `main` for `ShuhariSpec`).
- **Guided Stage Workflows (`start` / `check` / `finish`):** Stage commands (`/dev`, `/qa`, and Wave 2 commands) use hybrid autonomy (`start`/`check` automatic in chat; `finish` requires 1 explicit OK before remote Git/GitLab writes and posts a structured `[Role]` note on the issue and MR).
- **Project-level provider binding:** This repository configures **GitLab Free** as its Kanban provider via `.agents/rules/gitlab-kanban.md`.
- Track **skill training, rules, and kit updates** on `gitlab.com/shuharispec/shuharispec` (`89671012`) and **my-app app work** on `gitlab.com/example-org/my-app` (`89630503`).
- Both repos use the 17-stage Kanban flow (`.agents/rules/gitlab-kanban.md`) and Branch-Prefix Lifecycle (`refin/`, `proto/`, `feature/`, `fix/`, `chore/` + `.gitlab-ci.yml`).
- Whenever pulling a GitLab issue to work on it (e.g., from `RefinBacklog`), immediately move it to `Refin` (`--unlabel "RefinBacklog" --label "Refin"`).
- `gitlab_env.py` auto-detects the target GitLab project from `git remote origin`; generate standalone HTML KPI reports with `python .agents/skills/gitlab-issues/scripts/kanban_kpi.py`.

## Supported AI platforms (AG Kit)
- AG Kit **only supports Gemini CLI and Google Antigravity**.
- Do not claim compatibility with Claude Code, Cursor, Copilot, Windsurf, or other assistants unless the user explicitly expands scope.
- Copy on the website, docs, FAQ, README, and marketing should describe AG Kit as a toolkit for Gemini CLI / Antigravity-style agent setups.
