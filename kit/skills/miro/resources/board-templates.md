# Miro Board Generation Templates

> Reusable layout templates for `/miro generate <template>`. Always preview the planned structure in chat and obtain **1 explicit user confirmation** before calling Miro MCP write tools.

---

## Template 1: Architecture / Process Flow (`diagram`)

Use Miro MCP's native **diagram generation** tool with Mermaid DSL derived from `docs/features/` or codebase inspection.

- **Supported diagram types:** `flowchart LR/TD`, `sequenceDiagram`, `stateDiagram-v2`, `erDiagram`.
- **Naming rule:** Prefix the frame/diagram title with the domain or issue ID (e.g., `Architecture: Order Checkout Flow (#42)`).
- **Preview checklist before writing:**
  1. Target board name/ID (existing or new).
  2. Mermaid source block shown in chat for user review.
  3. Target frame placement (new frame vs. existing frame).

---

## Template 2: User Story Mapping (`story-map`)

Best for breaking a multi-capability domain into Core-Out slices (`Producers -> Transactions -> Consolidated Views`).

| Row (Vertical Axis) | Miro Element | Content |
| :--- | :--- | :--- |
| **Row 1 — User Activities** | Frame headers / large cards | High-level goals (e.g., *Discovery*, *Checkout*, *Fulfillment*) |
| **Row 2 — Backbone Steps** | Blue sticky notes (left to right) | Sequential user tasks under each activity |
| **Row 3 — MVP Slice (Release 1)** | Yellow sticky notes / cards | Minimal end-to-end stories (`sp:1`–`sp:8`) |
| **Row 4 — Next Slices (Release 2+)** | Gray/green sticky notes | Enhancements and secondary capabilities |
| **Side Frame — Risks & Open Questions** | Pink sticky notes | Blockers, dependencies, and open decisions |

---

## Template 3: Living Feature Spec Map (`feature-map`)

Generates a visual overview from `docs/features/` so stakeholders can inspect the current functional photo of any environment (`/photo --env <env>`).

1. Create **1 Frame per Domain** (matching `docs/features/<domain>.md` or `docs/features/<domain>/_index.md`).
2. Inside each frame:
   - **Summary Card:** Domain name, status, and `Last Synced Story: #<id>`.
   - **Capability Cards:** One card per capability (`docs/features/<domain>/<capability>.md`) with key actors and primary BDD behaviors.
   - **Rule Notes:** Compact sticky notes for critical invariants (`BR-01`, `BR-02`, ...).
   - **Connectors:** Draw directional arrows for cross-domain dependencies.

---

## Template 4: GitLab Kanban Roadmap Mirror (`roadmap`)

Visualizes open GitLab issues (`glab issue list --output json`) on a Miro board for stakeholder reviews.

1. Group issues into frames by **Kanban Stage** (e.g., `Refin`, `DevBacklog`, `Development`, `QA`, `Done`) or by **Priority** (`prio:high`, `prio:medium`, `prio:low`).
2. Format each card/sticky note consistently:
   - **Title:** `#<iid> <issue title>`
   - **Metadata:** `[<stage>] [<type>] [<prio>] [<sp>]`
   - **Link:** Issue `web_url`
3. Highlight `Blocked` issues with a distinct color (red/pink) and note the blocking reason.
