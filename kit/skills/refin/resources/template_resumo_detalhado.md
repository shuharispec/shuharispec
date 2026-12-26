# Refinement Summary: [Topic / Meeting Title] — [YYYY-MM-DD]

- **Source Meeting Record:** [`docs/meetings/YYYY-MM-DD-<slug>.md`](../../meetings/YYYY-MM-DD-slug.md) *(status: `draft` | `approved`)*
- **Glossary Reference:** [`docs/glossary.md`](../../glossary.md)
- **Related Decisions:** `DEC-YYYYMMDD-01`, `DEC-YYYYMMDD-02`
- **Themes:** [Main business / technical topics covered]

---

## 1. Governance, Process & Cross-Cutting Decisions
> *Summary of non-feature alignments (governance, tooling, roles, environments, compliance) impacting delivery.*

### [Topic Name]
- **Decision (`DEC-*`):** [Adopted rule or direction]
- **Artifact Impact:** [`.agents/team-map.json`, `docs/compliance/`, `.agents/memory/`, etc.]

---

## 2. Functional & Technical Refinement Analysis
> *Grouped by business capability / problem, crossing meeting decisions against the current Living Feature Photo (`docs/features/`) and open Kanban work items (`#<id>`).*

### 2.1 [Capability / Problem Context]
1. **Context (Problem & Discarded Options):**
   [Why this topic was discussed, scenarios explored, and alternatives rejected.]
2. **Adopted Solution / Target Behavior:**
   [Agreed business rule or technical behavior to be converted into stories.]
3. **Impacted Living Feature Specs (`docs/features/`) & Open Kanban Items:**
   - **Target Living Feature Spec:** `docs/features/<domain>.md` *(or `<domain>/<capability>.md` — reminder: never mutate during Refin)*
   - **Expected Delta:**
     - `Added:` [New rules, flows, contracts, or UI slots]
     - `Modified:` [Changes to existing behavior]
     - `Removed:` [Deprecated rules or behaviors]
   - **Impacted Work Items / Screens:**
     - `#<id>` — [Issue title]: [Required adjustment or link to Epic Prototype]
4. **Open Questions (From Meeting):**
   - [ ] [Unresolved question raised by participants]
5. **AI Systemic Analysis (Cross-Reference & Edge Cases):**
   - **Cross-Domain Impacts:** [Potential ripple effects on other `docs/features/` specs, compliance rules, or open `#<id>` issues]
   - **Edge Cases / Gaps:** [Unhandled error states, permissions, regulatory rules, or contract ambiguities]

---

## 3. Refinement Backlog (Pending for Next Sessions)
> *Living checklist carrying forward unresolved items from prior meetings. Mark resolved items `[x]` and open new deferred items `[ ]`.*

- [x] **[Resolved Topic]:** [Summary of resolution + `DEC-*`]
- [ ] **[Deferred Topic]:** [What remains open for the next refinement] — *Target Spec / Issue:* `docs/features/<domain>.md` / `#<id>`
