---
name: kaizen
version: 1.1.0
description: Continuous improvement queue and helpdesk (/kaizen) for post-session AI self-correction mining, user bug/suggestion intake, solution-based clustering, priority ranking, and multi-project Kanban promotion.
when_to_use: "When scanning session transcripts for AI self-corrections (/kaizen scan), submitting improvement suggestions or bugs (/kaizen add or /kaizen report), or triaging and promoting queued improvements into project backlogs (/kaizen triage)."
allowed-tools: Read, Write, Edit, Grep, Glob, Bash
---

# /kaizen — Continuous Improvement Queue & Helpdesk Engine

> **Governance:** Follows `<plugin-root>/rules/kanban-workflow.md` (tool-agnostic continuous improvement lifecycle) and `<plugin-root>/rules/gitlab-kanban.md` (GitLab + JSONL project binding).
> **Zero Runtime Overhead:** AI self-corrections are **never** logged inline during active turns. They are mined **post-session** from local Google Antigravity (`transcript.jsonl`) and Gemini CLI logs.
> **Human-in-the-Loop Guardrail:** `/kaizen` never auto-modifies rules, skills, or code without human review. Triage always requires **1 explicit confirmation** before creating remote Kanban issues.

---

## Architecture (Tool-Agnostic Core + JSONL Adapter)

| Layer | Responsibility | Default Binding (`ShuhariSpec` & downstream projects) |
| :--- | :--- | :--- |
| **Queue Store** | Append-only intake log shared across sessions/team | Git-versioned `docs/metrics/kaizen-queue.jsonl` (fallback read: `docs/metrics/retro-queue.jsonl`, `docs/metrics/learn-queue.jsonl`) |
| **AI Capture** | Post-session error -> self-correction extraction | `kaizen_queue.py scan` (Antigravity `transcript.jsonl` + Gemini CLI logs) |
| **User Intake ("Sistema de Chamados")** | Structured improvement, bug, and friction reporting | `/kaizen add` or `/kaizen report` (`source: "user_ticket"`) |
| **Multi-Project Router** | Routes kit issues to `ShuhariSpec` and app issues to the active repo | `target_project` auto-inferred (`.agents/` -> `shuharispec/shuharispec`; app code -> current repo via `gitlab_env.py`) |
| **Triage & Promotion** | Groups by shared solution / root cause, ranks by priority, promotes to `RefinBacklog` | `/kaizen triage` -> `kaizen_queue.py triage` + `resolve --create-issue` |

---

## Guided Workflow Sub-commands

```text
/kaizen scan [<transcript-path>]   - Mine post-session Antigravity or Gemini CLI logs into docs/metrics/kaizen-queue.jsonl
/kaizen add <description>          - Submit an improvement suggestion, bug, or friction (alias: /kaizen report)
/kaizen triage                     - Scan latest sessions (scan-all), group by shared solution, rank by priority, and propose promotions (1 OK gate)
/kaizen list [--status <state>]    - Inspect queue entries (pending, deferred, promoted, dismissed, all)
```

---

## CLI Engine (`<plugin-root>/skills/kaizen/scripts/kaizen_queue.py`)

### 1. Post-Session Transcript Scan (`/kaizen scan`)
Mines an Antigravity `transcript.jsonl` or Gemini CLI log for error -> recovery pairs (idempotent per `(session_id, fingerprint)`):

```bash
# Antigravity transcript
python <plugin-root>/skills/kaizen/scripts/kaizen_queue.py scan --transcript <path/to/transcript.jsonl> --file docs/metrics/kaizen-queue.jsonl

# Gemini CLI chat/telemetry log
python <plugin-root>/skills/kaizen/scripts/kaizen_queue.py scan --gemini-cli <path/to/chat.json> --file docs/metrics/kaizen-queue.jsonl

# Batch incremental scan across recent Antigravity threads (defaults to current repo; pass --all-repos for all workspaces)
python <plugin-root>/skills/kaizen/scripts/kaizen_queue.py scan-all --brain-dir "<user-home>\.gemini\antigravity\brain" --since <YYYY-MM-DD> --dry-run
python <plugin-root>/skills/kaizen/scripts/kaizen_queue.py scan-all --brain-dir "<user-home>\.gemini\antigravity\brain" --repo shuharispec/shuharispec --since <YYYY-MM-DD> --dry-run
python <plugin-root>/skills/kaizen/scripts/kaizen_queue.py scan-all --brain-dir "<user-home>\.gemini\antigravity\brain" --all-repos --since <YYYY-MM-DD> --dry-run
```

### 2. User Improvement / Bug Intake (`/kaizen add`, `/kaizen report`)
Records a user-submitted improvement suggestion, bug, or friction item directly into the queue:

```bash
python <plugin-root>/skills/kaizen/scripts/kaizen_queue.py add \
  --kind improvement \
  --severity medium \
  --title "Add conflict check to shuharispec doctor" \
  --details "Warn when AntigravityKit overlaps with Antigravity built-ins" \
  --solution "Check installed plugins/skills during doctor" \
  --reporter "wladimir"
```

### 3. Triage & Solution-Based Prioritization (`/kaizen triage`)
Clusters pending/deferred items by shared solution / root cause, scores priority (`prio:high`, `prio:medium`, `prio:low`), and partitions by `target_project`:

```bash
python <plugin-root>/skills/kaizen/scripts/kaizen_queue.py triage --file docs/metrics/kaizen-queue.jsonl
python <plugin-root>/skills/kaizen/scripts/kaizen_queue.py triage --file docs/metrics/kaizen-queue.jsonl --json
```

### 4. Resolve & Promote to Kanban (`RefinBacklog`)

```bash
python <plugin-root>/skills/kaizen/scripts/kaizen_queue.py resolve \
  --entry-ids lrn-20261213-a1b2c3 \
  --status promoted \
  --target-project shuharispec/shuharispec \
  --priority prio:high \
  --issue-type type:chore \
  --solution-group "Standardize glab sandbox retry and .env loading" \
  --create-issue
```

---

## Project Configuration (Optional `.agents/kaizen-config.json`)

Projects using ShuhariSpec can optionally declare `.agents/kaizen-config.json` (or legacy `.agents/retro-config.json` / `.agents/learn-config.json`):

```json
{
  "adapter": "jsonl",
  "queue_path": "docs/metrics/kaizen-queue.jsonl",
  "project": "example-org/my-app",
  "shuharispec_project": "shuharispec/shuharispec"
}
```
