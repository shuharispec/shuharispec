# Feature: Canonical Platform Architecture Documentation Standard

- **Domain:** `architecture-standard`
- **Status:** Active
- **Last Synced Story:** #26

---

## 1. Purpose & Actors
Provides a modular, stack- and cloud-agnostic **Living Platform Architecture** standard (`docs/architecture/`) and Architecture Decision Record log (`docs/architecture/adr/`), bootstrapped via `/setup` and kept synchronized with code and environments across the delivery lifecycle.

- **Actors:** Tech Lead, Architect, DevOps, Developer, AI Agent.

---

## 2. Consolidated Behaviors & Contracts

### 2.1 Modular Blueprint & Localization (`kit/templates/architecture/`)
- **Canonical English Filenames:** Tooling relies on deterministic English filenames (`architecture.md`, `adr/README.md`, `adr/ADR-NNN-template.md`, and `01-stack-and-conventions.md` through `11-finops-and-licensing.md`).
- **Localized Content:** Titles and prose are localized into the project's `workingLanguage` (`en` or `pt-BR`).
- **Profile-Aware Scope:**
  - `app` profile expects the full 11 modular topics (with `n/a` opt-out for non-applicable topics).
  - `toolkit` and `hub` profiles default to the lean 5-file subset (`architecture.md`, `adr/README.md`, `01-stack-and-conventions.md`, `06-quality-and-testing.md`, `09-cicd-and-engineering-tools.md`) without failing `doctor`.

### 2.2 Non-Blocking Open-Points Frontmatter Contract
- Every topic file carries YAML frontmatter: `topic`, `status` (`open | partial | accepted | n/a`), `lastVerified`, and `openQuestions`.
- `architecture.md` consolidates the topic status dashboard and `Open Questions / TBD` table.
- Skills treat `accepted` as a firm architectural constraint and surface `open` or `partial` items as explicit questions without guessing or blocking delivery.

### 2.3 Environment Parity & Upstream Guardrail (`kanban-workflow.md`)
- `docs/architecture/` travels with code in Git (`Local -> Dev -> Staging -> PreProd -> Prod`).
- Upstream stages (`/meeting`, `/lean-inception`, `/refin`) may only create `ADR-NNN` with `status: proposed`; topic files `01–11` reflect observed/implemented state (`/setup` baseline or `/dev finish` on `feature/*`).
- `/dev start` loads `accepted` constraints and `open` questions; `/dev check` flags architectural drift; `/dev finish` syncs `docs/architecture/` and ADRs on the delivery branch.
- `/photo --scope <features|arch|all>` (or `--arch`) inspects and diffs `docs/architecture/` across environments (`--env`, `--diff`) without switching branches.
