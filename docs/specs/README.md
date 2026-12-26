# Refinement Specifications (Transient Deltas)

Transient refinement specifications for complex issues live in this directory following the Git-Driven Branch-Prefix Lifecycle (`.agents/rules/kanban-workflow.md` and `.agents/rules/gitlab-kanban.md`):

- **Branch:** `refin/<issue-id>-<slug>`
- **Spec File:** `docs/specs/issue-<issue-id>.md`
- **Optional Prototyping Flag:** Include `needs-prototype: true` in the spec if the issue requires UI/HTML prototyping (`ProtBacklog` -> `Prototype`) before `DevBacklog`.

## Relationship to Living Feature Specs (`docs/features/`)

- **`docs/specs/issue-<id>.md` is a transient Delta scratchpad** used during `Refin` and `Prototype` to lock detailed API contracts, data models, and edge cases **without mutating `docs/features/` on `main` prematurely**.
- During `Development` (on `feature/<id>-<slug>` or `fix/<id>-<slug>`), run `/refin sync <id>` to consolidate the implemented behavior into `docs/features/` and remove the transient `docs/specs/issue-<id>.md` file (Git history preserves it permanently).
