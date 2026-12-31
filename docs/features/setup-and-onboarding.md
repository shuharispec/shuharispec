# Feature: ShuhariSpec Setup & Project Onboarding

- **Domain:** `setup-and-onboarding`
- **Status:** Active
- **Last Synced Story:** #26

---

## 1. Purpose & Actors
Provides a deterministic, non-destructive setup and Gap Analysis workflow (`shuharispec doctor`, `shuharispec init --target`, and `/setup`) to configure ShuhariSpec in both new and legacy repositories without hardcoding project tools.

- **Actors:** Maintainer, Developer, AI Agent (`orchestrator` / `project-planner`).

---

## 2. Consolidated Behaviors & Contracts

### 2.1 Tool-Agnostic Project Configuration (`.agents/project-config.json`)
- Conforms to `.agents/schemas/project-config.schema.json`.
- Captures `projectName`, `projectType` (`new` | `legacy`), `profile` (`app` | `toolkit`), `workingLanguage`, `kitMode` (`workspace` | `plugin` | `local`), `kanban` (`provider`, `project`), `git` (`host`, `branches.integration`, `branches.staging`), `ci` (`provider`), and `testing` (`runner`, `e2e`).
- Rules and adapters (e.g. `.agents/rules/gitlab-kanban.md`) consult `.agents/project-config.json` instead of hardcoded project tables.

### 2.2 CLI Commands (`bin/cli.js`) & `kit/` Source Layout
- Distributable ShuhariSpec layers (`skills/`, `rules/`, `hooks/`, `scripts/`, `schemas/`, `templates/`) live under `kit/` rather than `.agents/` in the ShuhariSpec repository itself, preventing workspace `.agents/` precedence conflicts when maintainers switch environments via `shuharispec use`. All stage and process commands are packaged as first-class `kit/skills/<name>/SKILL.md` skills (legacy `kit/workflows/` removed; `doctor` remains non-breaking on legacy repos containing `.agents/workflows/`).
- `shuharispec doctor [--target <dir>] [--tool ...] [--deep] [--json]`: Performs read-only Gap Analysis across Git state, detected stacks/CI, project-owned `.agents/` files (`project-config.json`, `team-map.json`, `memory/MEMORY.md`), `.gitignore` protection for `.agents/team-contacts.local.json`, `docs/` (including `docs/architecture/` frontmatter status and secret-pattern scan), and active tool adapters. Passing `--deep` adds a deterministic `deepInventory` (`manifests`, `apiRoutes`, `dataSchemas`, `iacAndContainers`, `testConfigs`, `ciFiles`, `envVarNames`) with strict secret redaction (never reads real `.env` or private key files).
- `shuharispec init [--target <dir>] [--tool antigravity|gemini|claude|all] [--role standalone|hub|satellite] [--with-arch --lang en|pt-BR --profile app|toolkit] [--copy-kit | --plugin] [--force]`: By default (`project-only` mode), **does not replicate** ShuhariSpec `skills/`, `workflows/`, `rules/`, or `agent/` into the target repo (consumed via global plugins); creates starter `.agents/memory/` files (skip-if-exists), `docs/features/README.md`, `docs/metrics/worklog.jsonl`, optional `docs/architecture/` (`--with-arch`), `docs/portfolio/` scaffolding (when `--role hub`), and tool-specific project blocks (e.g., managed `CLAUDE.md` markers for Claude Code). Passing `--copy-kit` opts in to copying full kit layers locally.
- `shuharispec use <staging|preprod|prod|local|auto> [--tool ...]`: Switches the active local channel override (`local` installs directly from workspace `kit/`; `auto` clears the override so remote `cohorts.json` governs).
- `shuharispec test-env <staging|preprod|prod|local> [--tool ...] [--keep] [--dir <path>]`: Provisions an isolated sandbox in `os.tmpdir()` (`SHUHARISPEC_HOME`), installs the selected environment build, runs `init` + `doctor --json`, and cleans up automatically unless `--keep` is set.
- `shuharispec update [--env <staging|preprod|prod>] [--tool ...] [--check] [--yes] [--no-cache]`: Checks remote `cohorts.json` + `manifest.json` (12h TTL cache, 3s offline-safe timeout), notifies on available updates, verifies tarball SHA-256, and updates global tool plugins after 1 explicit confirmation (warning if a `--copy-kit` repo needs refresh).
- `shuharispec cohort hash <email>`: Outputs normalized lowercase SHA-256 email digest for zero-PII `release/cohorts.json` entries.
- **Rollback Safety:** Never creates backup directories inside the target repository. Relies on Git when clean; backs up dirty or non-Git targets to `os.tmpdir()/shuharispec-backups/<timestamp>/` only when `--force` overwrites existing files.

### 2.3 Declarative Multi-Tool Adapters (`bin/adapters/`)
- **Phase 1 Adapters:** `AntigravityAdapter` and `GeminiCliAdapter` (`~/.gemini/config/plugins/shuharispec/` + `.agents/`), and `ClaudeCodeAdapter` (`~/.claude/skills/shuharispec/` + idempotent `<!-- SHUHARISPEC:START/END -->` block in `CLAUDE.md`). Global plugin installs sync in-place (`pruneUnselectedEntries`) to avoid Windows root `EPERM` errors, and `doctor` / `publish-plugin` warn if legacy `mentorkit` plugin directories exist.
- **Self-Contained Plugin Runtime (`installPluginRuntime`):** Both global plugin layouts ship `bin/` (excluding `*.test.js`, with ESM `bin/package.json`), `templates/`, `schemas/`, `scripts/generate_team_map.py`, and `rules/` (`kanban-workflow.md`, `gitlab-kanban.md`). `bin/cli.js` resolves `KIT_DIR` and `plugin.json` version directly from the plugin root so `/setup` (`doctor` / `init`) and skill scripts run deterministically on clean machines without a local `shuharispec` clone.
- **Extensible Interface:** Adapters implement `detect`, `installGlobal`, `installProject`, `doctor`, and `uninstallGlobal`, with `selectSkillNames` exposing a `filterSkills` hook point (and Phase 2 readiness for VS Code).
- `PLUGIN_SKILLS` includes all 18 distributable core ShuhariSpec skills (`dev`, `estimates`, `flow`, `gitlab-issues`, `idea`, `kaizen`, `kpi`, `lean-inception`, `meeting`, `miro`, `photo`, `portfolio`, `proto`, `qa`, `refin`, `release`, `setup`, `team`), ensuring full parity across Antigravity, Gemini CLI, and Claude Code plugins without requiring a `workflows/` directory (legacy `/pro-build` removed, `/pro` unified into `/proto`, `/suggest` + `/ticket` consolidated under `/kaizen add`, and `/flow trace <id>` added for Git ancestry tracing across environments). All 18 `SKILL.md` files use plugin-safe path resolution (`<plugin-root>/...`, `<skill-root>/...`) instead of hardcoded `.agents/skills/` or `.agents/scripts/`.
- **Opt-In Optional Skills (`kit/optional-skills/`):** Personal/communication skills (`discord`, `email`, `teams`, `whatsapp`, sanitized with `*.example.json` templates and zero PII) are **excluded by default** and installed only when explicitly requested via `--with <list>` or `--with-optional` on `shuharispec use` / `shuharispec publish-plugin`.

### 2.4 Multi-Environment CI/CD Distribution (`.gitlab-ci.yml` & `scripts/ci/release.py`)
- **Channels:** Merge to `main` publishes `staging` (`<base>-staging.<YYYYMMDD>.<sha>`); tag `vX.Y.Z-rc.N` publishes `preprod`; tag `vX.Y.Z` publishes `prod` (`latest`).
- **Validation Gate:** `test:unit` (Node + Python tests, `scripts/ci/check_plugin_paths.py --root .` ensuring every `kit/skills/*/SKILL.md` path resolves in the packaged plugin with zero hardcoded `.agents/skills/` or `.agents/scripts/` references, and `release.py check-manifests` ensuring `package.json`, `plugin.json`, and `kit/VERSION` share the same SemVer) and `pack:smoke` (`npm pack` + clean global install + `shuharispec list/init/doctor`) block publishing if any runtime file or manifest version drifts. Tag jobs (`publish:preprod`, `publish:prod`) enforce `release.py validate-tag --root .`, and `/release` enforces a pre-tag Version Sync Gate and post-tag CI Green Gate.
- **Hosting:** GitLab Generic Package Registry stores `.tgz` tarballs with SHA-256 verification; `publish:prod` creates a GitLab Release and runs `npm publish --access public` conditionally when `NPM_TOKEN` is configured; GitLab Pages publishes `manifest.json` and zero-PII `cohorts.json`.

### 2.5 Guided `/setup` Workflow & Modular Adapters
- Executes `doctor --deep --json` → interviews user for tool choices and project `role` (`standalone` | `hub` | `satellite`, proposing a local-first Hub bootstrap with `git`/`glab repo create` commands behind `1 OK Gate` when managing multi-repo ecosystems) → presents Gap Analysis for approval → runs `init --target [--role <role>] [--with-arch]`, writes `.agents/project-config.json`, executes 2-phase deep architecture reverse-engineering (`docs/architecture/` + `.agents/memory/`, `diff-first` idempotency, preserving `accepted` sections and leaving `docs/features/` on-demand via `/refin photo`), and optionally initializes `.agents/team-map.json` via `/team init` or imports team members via `/team import-user`.
- **Modular Opt-In Adapters (driven by `project-config.json`):**
  - When `kanban.provider == "gitlab"`, `doctor`, `bootstrap_repo.py --audit`, and `bootstrap_board.py --target <dir> --audit` inspect `.gitlab/issue_templates/`, parameterized `.gitlab/kanban-sync.yml` (reading `profile` and `git.branches.integration`), `.githooks/commit-msg`, and remote GitLab labels/columns read-only before opt-in provisioning.
  - Non-GitLab projects (`kanban.provider != "gitlab"`) skip all GitLab adapter checks and provisioning with zero errors or warnings.
