# Memory Index

## Project
- [project] Always create a new dedicated branch for major code changes → project-conventions.md
- [project] Track all planning, dev, QA, and release work on the GitLab Free Kanban board (17 stages) → project-conventions.md
- [project] Automatically move an issue to `Refin` whenever pulling it to work on → project-conventions.md
- [project] Living Feature Specs live in `docs/features/` (elastic 2-level hierarchy, no inline `Related Stories` footer; history via `git log`) and are synced during `/dev finish` via `/refin sync` → project-conventions.md
- [project] DevOps uses Feature-Branch Promotion (`dev` = QA integration keeping `feature/*` alive, `main` = Staging selective merges, `v*-rc.N` = PreProd, `v*.*.*` = Prod) with dual-profile `sync_kanban.py` (`app` vs `toolkit`) and hybrid `/dev` + `/qa` (`start`/`check`/`finish`) workflows → project-conventions.md
- [project] Write all project documentation preferably in English → project-conventions.md
- [project] AG Kit only supports Gemini CLI and Google Antigravity (not other AI coding tools) → project-conventions.md
- [project] Component metadata and ShuhariSpec releases use synchronized SemVer (`package.json`, `plugin.json`, `kit/VERSION`) → tech-decisions.md
- [project] Multi-environment distribution uses Staging (`main`), PreProd (`v*-rc.N`), and Production (`v*.*.*`) with GitLab Registry/Pages, remote `cohorts.json` beta targeting, notify+confirm auto-update, isolated `test-env` sandboxes, and Phase 1 adapters for Antigravity, Gemini CLI, and Claude Code (VS Code in Phase 2) → tech-decisions.md
