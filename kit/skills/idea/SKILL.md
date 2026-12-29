---
name: idea
version: 1.0.0
description: Upstream discovery workflow for Business and PO (start, capture) grounded in Living Feature Specs before refinement.
when_to_use: "When capturing a raw product idea, brainstorm, or feature request into the Kanban Open/RefinBacklog stage (/idea)."
allowed-tools: read_file, write_file, edit_file, run_command
---

# /idea - Upstream Discovery Workflow

$ARGUMENTS

---

## Purpose

Drives the **Discovery** stage (`Open` -> `RefinBacklog`) for Business Stakeholders and Product Owners. Grounds new ideas in the current **Living Feature Specs** (`docs/features/`) before creating Kanban items.

**Governance:** Follows `<plugin-root>/rules/kanban-workflow.md` and `<plugin-root>/rules/gitlab-kanban.md`.
**Autonomy (Hybrid):** `start` runs automatically in chat; `capture` presents the drafted issue and waits for **1 explicit confirmation** before creating/updating on the Kanban board.

---

## Sub-commands

```
/idea start <topic-or-input>   - Explore problem space against docs/features/ and open board items
/idea capture [<topic>]        - Draft and publish an Open or RefinBacklog issue with [PO] handoff note (1 OK)
```

---

## 1. `/idea start <topic-or-input>` *(Automatic)*

1. **Read Current Photo (`docs/features/`):** Scan existing domains (reading `_index.md` first for composite domains) to understand what the application already does.
2. **Duplicate & Overlap Check:** Query open Kanban issues (`glab issue list --output json`) to flag overlapping or in-flight work.
3. **Structured Discovery Briefing (Chat):**
   - **Problem Statement & Target Persona**
   - **Impacted Living Domains & Open Issues**
   - **High-Level Options & Value Hypothesis**
   - **Open Questions** (Socratic questions to clarify value, scope, and priority before refinement)
4. **Upstream Guardrail:** Never modify `docs/features/` during discovery.

---

## 2. `/idea capture [<topic>]` *(1 Single Confirmation Gate)*

1. Draft a concise Kanban issue (`type:feature` or `type:chore` + `prio:high|medium|low`) targeting either:
   - `Open` (needs further brainstorm), or
   - `RefinBacklog` (ready for PO/Tech Lead refinement, with `[PO]` prioritization note).
2. Automatically record a preliminary `draft` `D1–D4` estimate via `estimate_sp.py score --issue <id> ... --event draft` upon issue creation so the item enters `/portfolio` forecasts immediately without locking `sp_baseline` or applying any `sp:*` Kanban label.
3. Present the drafted title, description, labels, and exact `glab issue create` command.
4. Wait for **1 explicit user OK**, then create the issue and report its URL and ID.
