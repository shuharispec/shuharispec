# Functional User Story Template (Canonical — Agnostic)

> **Language:** English is the ShuhariSpec default. If the active project configures a different working language (e.g., `pt-BR` in its project rules), translate section headings and Gherkin keywords (`Dado que / Quando / Então`) accordingly while preserving this exact structure.

## User Story
**As a** `<persona / role>`,  
**I want** `<action / capability>`,  
**so that** `<business or user value>`.

## Context & References
- **Target Living Feature Spec:** `docs/features/<domain>.md` or `docs/features/<domain>/<capability>.md` *(or `New feature spec`)*
- **Related issues / specs:** `<links or IDs>`
- **Dependencies:** `<upstream/downstream items>`

## Delta on Current Behavior
- **Added:** `<new capability, rule, field, or scenario introduced by this story>`
- **Modified:** `<existing behavior, rule, or contract changed by this story (or None)>`
- **Removed:** `<deprecated/removed behavior or rule (or None)>`

## Acceptance Criteria (BDD / Gherkin)

### Scenario 1: `<happy path name>`
- **Given** `<initial context / precondition>`
- **When** `<user action or system event>`
- **Then** `<observable, testable outcome>`

### Scenario 2: `<validation / edge case name>`
- **Given** `<initial context / precondition>`
- **When** `<invalid action or boundary condition>`
- **Then** `<expected error handling or fallback>`

## Business Rules & Edge Cases
- `<Rule 1: permissions, limits, calculations, or state transitions>`
- `<Rule 2: ...>`

## Out of Scope
- `<Explicitly excluded item 1>`

## Definition of Ready (INVEST Check)
- [ ] **Independent & Small:** Deliverable in a single iteration without circular blockers
- [ ] **Valuable & Negotiable:** Clear user/business outcome; implementation details remain flexible
- [ ] **Testable:** At least one Gherkin scenario (happy path + edge/error case) is defined
- [ ] **Prototype / UX validated** (if UI-facing)
- [ ] **Detailed transient spec linked** (if complex, see `docs/specs/issue-<id>.md`)

## Definition of Done
- [ ] Implemented on a dedicated branch referencing the work item ID
- [ ] Unit / integration / E2E tests covering the Acceptance Criteria pass
- [ ] Living Feature Spec synced on the delivery branch (`docs/features/...` via `/refin sync <id>`) and transient `docs/specs/issue-<id>.md` archived/removed
- [ ] Code reviewed and linked to the work item
- [ ] QA validated against all Gherkin scenarios
