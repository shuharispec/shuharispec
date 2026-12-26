# Changelog

All notable changes to **MentorKit** are documented in this file.
Component metadata uses **SemVer**, while toolkit releases use **CalVer** (`YYYY.M.D`).

## Unreleased

### Added
- **Living Feature Specs & `/refin` v2.2:** Elastic 2-level `docs/features/` specs, `/meeting` transcript ingestion (`docs/meetings/` + `docs/glossary.md`), and Git-coupled `/refin sync` & `/refin photo`.
- **Rational Story Point Engine (`/estimates`):** Deterministic `D1–D4` open linear rubric mapped to infinite Fibonacci (`sp:1` to `sp:89+`), `sp_baseline`/`sp_revised` lifecycle lock in `docs/metrics/estimates.jsonl`, and SVG timeline rendering.
- **v3 Delivery & AI Cost KPI Dashboard (`/kpi`):** Standalone HTML KPI dashboard tracking `Refin -> Done` Lead Time (minutes), SP/Screens/Tables/Rules throughput, active effort (`worklog.jsonl`), and token/cost telemetry.
- **Continuous Improvement Queue (`/retro`, `/suggest`, `/ticket`):** Post-session AI self-correction mining, user helpdesk queue (`docs/metrics/retro-queue.jsonl`), solution-based clustering, and multi-project Kanban promotion.
- **Team & Communication Plan (`/team`):** Hybrid PII-safe `.agents/team-map.json` + gitignored `.agents/team-contacts.local.json`, Markdown/HTML guide generator, and `[Role]` handoff `@mentions`.
- **Guided Setup & Onboarding (`/setup`, `mentorkit doctor`, `mentorkit init`):** Non-destructive Gap Analysis and modular GitLab/Kanban adapters driven by `.agents/project-config.json`.
- **Miro & Lean Inception (`/miro`, `/lean-inception`):** MCP-first Miro whiteboard extraction, diagramming, and 9-activity Lean Inception facilitation.
- **Open Source Readiness:** Apache-2.0 `LICENSE`, `NOTICE`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SECURITY.md`, `.env.example`, MR template, and sanitized Git history.

### Changed
- Decoupled MentorKit from AntigravityKit (`#25`) into a standalone 10-skill, 17-workflow, 3-rule toolkit for Google Antigravity and Gemini CLI.

*(For earlier historical AG Kit entries, see [`.agents/CHANGELOG.md`](.agents/CHANGELOG.md).)*
