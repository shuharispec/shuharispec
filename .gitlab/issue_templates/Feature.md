## User Story
**As a** `<persona / role>`,  
**I want** `<action / capability>`,  
**so that** `<business or user value>`.

## Context & References
- **Target Living Feature Spec:** `docs/features/<domain>/<capability>.md` *(or `New feature spec`)*
- **Related issues / specs:**
- **Dependencies / constraints:**

## Delta on Current Behavior
- **Added:**
- **Modified:**
- **Removed:**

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
- 

## Out of Scope
- 

## Definition of Ready (INVEST)
- [ ] Independent & small enough for one iteration
- [ ] Clear business value and testable Gherkin scenarios
- [ ] Prototype / UX validated (if UI-facing)
- [ ] Detailed transient spec linked in `docs/specs/issue-<id>.md` (if complex)

## Definition of Done
- [ ] Code implemented on dedicated branch (`feature/<id>-<slug>`)
- [ ] Unit / integration / E2E tests covering Acceptance Criteria pass
- [ ] Living Feature Spec updated on the same delivery branch (`docs/features/...` via `/refin sync <id>`) and transient `docs/specs/issue-<id>.md` removed
- [ ] MR reviewed and linked (`Refs #<id>`)
- [ ] QA validated in `Dev` (`QA` -> `Done`)
- [ ] Staging & PreProd validated

/label ~"RefinBacklog" ~"type:feature" ~"prio:medium"
