# Living Feature Spec Template (Canonical — Current State / "Photo")

> **Purpose:** Represents the **current implemented behavior** (Source of Truth) of a business domain or capability in the active Git environment (`Local` -> `Dev` -> `Staging` -> `PreProd` -> `Prod`).
> **Golden Rule:** Never write upcoming changes here during `Refin` or `Prototype`. Update this file **on the delivery branch** (`feature/<id>-<slug>` or `fix/<id>-<slug>`) via `/refin sync <id>` so code and functional photo move atomically across environments.
> **Language:** English is the ShuhariSpec default. Projects with a working language override (e.g., `pt-BR`) localize headings and Gherkin keywords (`Dado que / Quando / Entao`).

---

## Elastic 2-Level Directory Convention (`docs/features/`)

| Domain Size | Layout | When to Use |
| :--- | :--- | :--- |
| **Simple Domain** | `docs/features/<domain>.md` | Default for new or compact domains (<= ~250 lines and <= 3 capabilities). |
| **Composite Domain** | `docs/features/<domain>/_index.md` + `docs/features/<domain>/<capability>.md` | Promote a domain to a folder once it exceeds ~250 lines or holds > 3 independent capabilities. |

---

## Template A — Capability / Single-File Feature Spec

```markdown
# Feature: <Domain or Capability Name>

- **Domain:** `<domain-slug>`
- **Capability:** `<capability-slug | overview>`
- **Status:** `Active`
- **Last Synced Story:** `#<issue-id>`

---

## 1. Purpose & Scope
Concise description of what this capability currently provides in production/this environment.
- **In Scope:** `<core responsibilities>`
- **Out of Scope / Boundaries:** `<explicit boundaries owned by other domains>`

## 2. Actors & Permissions
| Actor / Role | Allowed Actions | Restrictions / Guardrails |
| :--- | :--- | :--- |
| `<role>` | `<actions>` | `<permissions, limits, conditions>` |

## 3. Current Behavior (Consolidated BDD / Gherkin)

### Behavior 1: `<primary behavior name>`
- **Given** `<precondition>`
- **When** `<action or trigger>`
- **Then** `<observable current outcome>`

### Behavior 2: `<edge case / validation / error handling>`
- **Given** `<precondition>`
- **When** `<boundary or error condition>`
- **Then** `<observable current outcome>`

## 4. Business Rules & Invariants
- **BR-01:** `<active rule, validation, calculation, or state transition>`
- **BR-02:** `<active rule>`

## 5. Interfaces, Data & UI References
- **API / Contracts:** `<endpoints, payloads, events, or OpenAPI reference>`
- **Core Entities / State:** `<domain models, key fields, lifecycle states>`
- **UI / Navigation References:** `<screens in telas.json / Simplex / DESIGN.md / COMPONENTS.md, if applicable>`
```

> **Change History Policy:** Do **not** append an inline `Related Stories` table at the bottom of living feature specs. Track historical changes via Git (`git log -p docs/features/<path>`) to prevent merge conflicts when parallel feature branches edit the same capability.

---

## Template B — Composite Domain Index (`docs/features/<domain>/_index.md`)

Use when a domain grows into a folder (`docs/features/<domain>/`) so humans and AI agents can read the domain overview first and load only the affected capability files.

```markdown
# Domain: <Domain Name>

- **Domain:** `<domain-slug>`
- **Status:** `Active`
- **Last Synced Story:** `#<issue-id>`

## 1. Domain Overview
High-level responsibility of this domain and how it connects to neighboring domains.

## 2. Shared Actors, Entities & Cross-Cutting Rules
- **Actors:** `<shared personas/roles>`
- **Shared Entities:** `<core entities used across capabilities>`
- **Cross-Cutting Rules:** `<rules that apply to every capability in this domain>`

## 3. Capabilities Map
| Capability | Spec File | Summary |
| :--- | :--- | :--- |
| `<Capability 1>` | [`<capability-1>.md`](./<capability-1>.md) | `<1-line summary>` |
| `<Capability 2>` | [`<capability-2>.md`](./<capability-2>.md) | `<1-line summary>` |
```
