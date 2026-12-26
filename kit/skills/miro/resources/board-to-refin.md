# Miro Board to `/refin` Extraction Playbook

> Use this playbook when executing `/miro extract <board> [--to-refin]` to convert raw Miro discovery/brainstorm boards into structured `/refin` inputs without mutating `docs/features/`.

---

## 1. Reading Strategy (Preserve Structure)

When reading a Miro board via MCP:
1. **Frames first:** List all frames to establish domain/section boundaries (e.g., *Context*, *User Journey*, *MVP*, *Out of Scope*, *Open Questions*).
2. **Items inside frames:** Extract sticky notes, cards, shapes, text boxes, documents, and tables grouped by their parent frame.
3. **Relationships:** Capture connectors (`source -> label -> target`) to preserve process flows, dependencies, and state transitions.
4. **Comments & decisions:** Read comment threads (noting open vs. resolved comments) — unresolved comments become **Open Questions** in `/refin`.
5. **Color/tag semantics (if visible):** Note sticky-note color patterns (e.g., yellow = user need, pink = risk/blocker, green = decision, blue = technical note) and confirm assumptions with the user if ambiguous.

---

## 2. Canonical Mapping (`Miro -> /refin`)

| Miro Element | `/refin` Target Section |
| :--- | :--- |
| Overview / Problem frame, title notes | **Problem & Business Context** |
| Resolved comments, green/marked decision stickies | **Adopted Decisions & Scope** |
| Feature/capability frames or User Story Map slices | **Candidate Functional User Stories** (Connextra + BDD Gherkin) |
| Infra/tech-debt/integration stickies | **Candidate Technical Stories / Chores** |
| Connectors between frames/steps | **Workflow / Gherkin `Given / When / Then` transitions** |
| Red/pink stickies, question marks, unresolved comments | **Open Questions & Edge Cases** |
| "Later" / "V2" / "Parking Lot" frames | **Out of Scope** |

---

## 3. Output Format (Ready for `/refin summary` & `/refin plan`)

```markdown
## Miro Board Extraction Summary
- **Source Board:** `<board-name>` (`<board-url-or-id>`)
- **Frames Analyzed:** `<list of frames>`

### 1. Problem & Business Context
<concise synthesis grounded in board items>

### 2. Adopted Decisions & Scope
- <decision 1>

### 3. Impacted Living Feature Specs (`docs/features/`)
- `<existing docs/features/<domain>.md or New feature spec>`

### 4. Candidate Stories (Delta Drafts)
1. **[Functional]** `<title>` — Target: `docs/features/<domain>.md`
   - **Added / Modified / Removed:** `<concise delta>`
   - **Core Gherkin:** `Given ... / When ... / Then ...`
2. **[Technical]** `<title>` — Objective & DoD

### 5. Out of Scope (Parking Lot / V2)
- <item>

### 6. Open Questions & Ambiguities
- <question from unresolved comments or unclear clusters>
```

---

## 4. Guardrails
- **Socratic Pause:** Always present the extracted summary and open questions to the user before creating GitLab issues or transient specs.
- **No Living Spec Mutation:** Never edit `docs/features/` during extraction or `Refin`. Living specs are updated only on delivery branches via `/refin sync <id>`.
