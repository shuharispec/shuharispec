---
title: "[Meeting Title]"
date: YYYY-MM-DD
duration: "00h00m"
type: governance # governance | inception | refinement | architecture | review | weekly
status: draft # draft -> approved (Source of Truth only after human review)
approved_at: null
channel: "Microsoft Teams"
participants:
  - Name (Role)
glossary_ref: docs/glossary.md
raw_transcript: ".private/transcripts/YYYY-MM-DD-slug.vtt" # gitignored local archive
related_issues: []
---

# [Meeting Title] — YYYY-MM-DD

> **Status:** `draft` *(Review and edit this record freely. Once validated, run `/meeting approve` to promote its decisions into the project Source of Truth.)*

---

## 1. Executive Summary
[3–5 concise sentences capturing the meeting's purpose, main outcomes, and strategic direction.]

---

## 2. Decisions Adopted (Source of Truth)
| ID | Decision | Rationale / Context | Owner | Impacted Area |
| :--- | :--- | :--- | :--- | :--- |
| `DEC-YYYYMMDD-01` | [Clear, unambiguous decision statement] | [Why this was chosen and what alternative was discarded] | [Name] | [Governance / Repo / Architecture / Scope] |

---

## 3. Topics Discussed
### 3.1 [Topic Name]
- **Context:** [Problem or subject brought to the table]
- **Discussion & Alternatives Considered:** [Key arguments, trade-offs, and rejected options]
- **Alignment Reached:** [Concrete conclusion or link to `DEC-*`]

---

## 4. Action Items (Next Steps)
- [ ] **[Action description]** — **Owner:** [Name] | **Due:** [YYYY-MM-DD or TBD] | **Ref:** `DEC-YYYYMMDD-01`

---

## 5. Open Questions & Parking Lot
- [ ] **[Open question or pending validation]** — **Needs input from:** [Role/Person]

---

## 6. Impact on Project Artifacts
| Artifact | Proposed Update | Status |
| :--- | :--- | :--- |
| `docs/glossary.md` | [New terms / definitions to register] | Pending |
| `docs/features/...` | *(Reminder: never mutate directly here — route behavioral changes through `/refin summary` → Kanban → `/dev finish`)* | N/A / Route to `/refin` |
| `.agents/team-map.json` | [Role or communication channel updates] | Pending / Done |
| Kanban Board | [Candidate stories or chores to create via `/refin`] | Pending |

---

## 7. Glossary Terms Referenced / Proposed
- **[Term]:** [Definition aligned with `docs/glossary.md` or proposed addition]
