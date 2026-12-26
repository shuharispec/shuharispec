# Feature: Continuous Improvement Queue & Helpdesk (`/kaizen`)

- **Domain:** `continuous-improvement`
- **Capability:** `overview`
- **Status:** `Active`
- **Last Synced Story:** `#57`

---

## 1. Purpose & Scope
Provides a lightweight, Git-versioned continuous improvement queue and helpdesk across ShuhariSpec and downstream repositories (such as downstream `app` projects). Captures post-session AI self-corrections and user-submitted bugs/improvements into a unified append-only JSONL queue, clusters occurrences sharing the same solution or root cause, ranks clusters by resolution priority, and promotes approved items into the appropriate project's Kanban backlog (`RefinBacklog`).

- **In Scope:**
  - Tool-agnostic continuous improvement governance in `.agents/rules/kanban-workflow.md` with JSONL + GitLab project bindings in `.agents/rules/gitlab-kanban.md` and `.agents/kaizen-config.json` (fallback: `.agents/retro-config.json`, `.agents/learn-config.json`).
  - Post-session transcript scanning (`kaizen_queue.py scan`) for Google Antigravity (`transcript.jsonl`) and Gemini CLI chat/telemetry logs with zero runtime overhead during active turns.
  - Chat and CLI user ticket intake (`/kaizen add` and `/kaizen report`) writing to `docs/metrics/kaizen-queue.jsonl` (with legacy read fallback to `docs/metrics/retro-queue.jsonl` and `docs/metrics/learn-queue.jsonl`).
  - Solution-based clustering, deterministic priority scoring, and multi-project routing (`/kaizen triage` + `kaizen_queue.py resolve --create-issue`).
  - `/dev finish` integration and downstream repo bootstrap via `bootstrap_repo.py`.
- **Out of Scope / Boundaries:**
  - Automated unattended modification of rules, skills, or application code without human review.
  - Standalone web servers or external helpdesk SaaS portals.
  - Cross-session persistent preferences (`memory-system`) and workflow extraction (`skillify`), which remain separate skills.

## 2. Actors & Permissions
| Actor / Role | Allowed Actions | Restrictions / Guardrails |
| :--- | :--- | :--- |
| **AI Agent (`Dev` / `PO`)** | Run `/kaizen scan` post-session, run `/kaizen triage` analysis, record user tickets via `/kaizen add` | Never logs inline during active coding turns; never promotes remote GitLab issues or modifies rules/skills without explicit user confirmation |
| **Team Member / User** | Submit improvements, bugs, or workflow friction via `/kaizen add` or `/kaizen report` | Entries append to `docs/metrics/kaizen-queue.jsonl` and await triage |
| **Maintainer / PO** | Review `/kaizen triage` clusters, adjust target project or priority, approve promotion (`RefinBacklog`), deferral, or dismissal | 1 explicit confirmation gate before creating remote Kanban issues |

## 3. Current Behavior (Consolidated BDD / Gherkin)

### Behavior 1: Post-session AI self-correction mining
- **Given** a completed Google Antigravity (`transcript.jsonl`) or Gemini CLI session containing a non-trivial error followed by a successful self-correction
- **When** `/kaizen scan` (or `/kaizen triage` / `/dev finish`) runs `kaizen_queue.py scan`
- **Then** the engine extracts the normalized error signal, recovery summary, fingerprint, and inferred `target_project` into `docs/metrics/kaizen-queue.jsonl` idempotently per `(session_id, fingerprint)`

### Behavior 2: User ticket submission ("Sistema de Chamados")
- **Given** a user encounters a bug, friction, or improvement idea in ShuhariSpec or a downstream project
- **When** they invoke `/kaizen add` or `/kaizen report`
- **Then** a structured `user_ticket` entry is appended to `docs/metrics/kaizen-queue.jsonl` with auto-inferred or explicit `target_project`

### Behavior 3: Solution-based triage and multi-project backlog promotion
- **Given** `docs/metrics/kaizen-queue.jsonl` contains pending or deferred AI self-corrections and user tickets
- **When** the maintainer runs `/kaizen triage` and confirms approved clusters
- **Then** occurrences sharing the same solution or root cause are grouped, ranked by priority (`prio:high`, `prio:medium`, `prio:low`), and promoted as GitLab issues in `RefinBacklog` on the target project board (`shuharispec/shuharispec` for kit/rules/skills/scripts vs. `example-org/my-app` or current repo for application work), with `resolution` records appended to the queue

## 4. Business Rules & Invariants
- **BR-01 (Zero Runtime Overhead):** AI self-correction capture is strictly post-session; agents must never interrupt active coding/refinement turns to log self-corrections inline.
- **BR-02 (Append-Only Auditability):** `docs/metrics/kaizen-queue.jsonl` is Git-versioned and append-only; `promoted`, `deferred`, and `dismissed` transitions append `resolution` records rather than deleting historical entries (with automatic read fallback to legacy `docs/metrics/retro-queue.jsonl` and `docs/metrics/learn-queue.jsonl`).
- **BR-03 (Idempotent Scanning & Recurrence Tracking):** Re-scanning the same `(session_id, fingerprint)` produces zero duplicates; identical root causes across different sessions increment cluster occurrence counts and priority score.
- **BR-04 (Multi-Project Backlog Isolation):** Artifacts under `.agents/`, `.githooks/`, `scripts/ci/sync_kanban.py`, or ShuhariSpec workflows/scripts route to `shuharispec/shuharispec`; application code, tests, and domain rules route to the active repository's backlog.
- **BR-05 (Human-in-the-Loop Promotion):** Promoting clusters to GitLab issues (`RefinBacklog`) always requires explicit human confirmation; `--dry-run` previews exact `glab issue create` commands without side effects.

## 5. Interfaces, Data & UI References
- **CLI Engine:** `kit/skills/kaizen/scripts/kaizen_queue.py` (`scan`, `scan-all`, `report`/`add`, `triage`, `resolve`, `list`)
- **Skill:** `kit/skills/kaizen/SKILL.md`
- **Core Data Store:** `docs/metrics/kaizen-queue.jsonl` (NDJSON `entry` and `resolution` records; read fallback: `docs/metrics/retro-queue.jsonl`, `docs/metrics/learn-queue.jsonl`)
- **Project Config:** `.agents/kaizen-config.json` (fallback: `.agents/retro-config.json`, `.agents/learn-config.json`)
- **Automated Tests:** `kit/skills/kaizen/scripts/test_kaizen_queue.py`
