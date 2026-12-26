---
type: project
created: 2026-07-18
updated: 2026-07-18
---

# Technical Decisions

- Component metadata uses SemVer and ShuhariSpec toolkit releases also use SemVer (`package.json`, `plugin.json`, and `kit/VERSION` kept synchronized via CI `check-manifests` and `/release` Version Sync Gate).
- `manifest.json` and `manifest.lock.json` must remain synchronized with component frontmatter.
- **Multi-Environment Distribution (Staging / PreProd / Production):** `main` publishes `staging`, `vX.Y.Z-rc.N` tags publish `preprod`, and `vX.Y.Z` tags publish `latest` (Production). GitLab Generic Package Registry (`.tgz` + SHA-256) hosts `staging`/`preprod` and `prod` mirror (keeping unscoped `"name": "shuharispec"` in `package.json`), GitLab Pages hosts `manifest.json`/`cohorts.json`, and `publish:prod` runs `npm publish` to npmjs.org conditionally when `NPM_TOKEN` is set.
- **Beta Cohorts & Pull-Based Auto-Update:** Remote `cohorts.json` maps SHA-256 hashes of normalized `git config user.email` (zero PII) to a channel (`staging`/`preprod`/`prod`). The CLI/hook checks `manifest.json` with a 12h TTL cache and offline-safe fallback, notifies when an update is available, and installs global tool plugins only after 1 user confirmation (`shuharispec update`), warning if a `--copy-kit` project needs refresh.
- **Local Multi-Env Sandbox Testing & Zero-Conflict `kit/` Split:** Distributable ShuhariSpec source lives in `kit/` (keeping `.agents/` in the ShuhariSpec repo strictly for project-owned files) so workspace `.agents/` never overrides/duplicates global plugins. `shuharispec use <staging|preprod|prod|local|auto>` switches the active environment (including `local` dogfooding from `kit/`) and `shuharispec test-env <env>` validates any channel in an isolated sandbox.
- **Multi-Tool Adapter Architecture:** Installer uses declarative `ToolAdapter` modules. Phase 1 supports Google Antigravity, Gemini CLI, and Claude Code (hybrid global `~/.claude/skills/shuharispec/` + project managed `CLAUDE.md` block, plus `meeting` in `PLUGIN_SKILLS`); Phase 2 reserves the adapter interface for VS Code (`.github/` / `.vsix`).
