---
topic: architecture-hub
status: open
lastVerified: "{{DATE}}"
openQuestions: []
---

# Platform Architecture — {{PROJECT_NAME}}

> **Living Source of Truth:** Reflects the observed/deployed platform architecture of `{{PROJECT_NAME}}`. Undefined decisions remain marked `open` until confirmed.

---

## 1. System Context & Container Overview (C4)

```mermaid
flowchart LR
  User["Users / Actors"] --> App["{{PROJECT_NAME}} Application"]
  App --> Data["Data Store (TBD)"]
```

- **Architecture Style:** *(TBD — e.g., Modular Monolith, Microservices, Serverless, CLI/Toolkit)*
- **Primary Runtime:** *(TBD)*

---

## 2. Core Architectural Principles

1. *(TBD — e.g., Multi-tenancy isolation, API-first contracts, Zero-trust IAM, Environment parity)*

---

## 3. Topic Status Dashboard

| # | Topic File | Status | Last Verified | Notes |
| :---: | :--- | :---: | :---: | :--- |
| 01 | [01-stack-and-conventions.md](./01-stack-and-conventions.md) | `open` | {{DATE}} | Stack, runtime, repo conventions |
| 02 | [02-multitenancy-and-data.md](./02-multitenancy-and-data.md) | `open` | {{DATE}} | Data model, tenancy, migrations |
| 03 | [03-api-and-integrations.md](./03-api-and-integrations.md) | `open` | {{DATE}} | REST/GraphQL/RPC, webhooks, external APIs |
| 04 | [04-frontend-and-design-system.md](./04-frontend-and-design-system.md) | `open` | {{DATE}} | UI framework, state, Design System |
| 05 | [05-security-iam-and-compliance.md](./05-security-iam-and-compliance.md) | `open` | {{DATE}} | AuthN/AuthZ, RBAC, secrets, LGPD/GDPR |
| 06 | [06-quality-and-testing.md](./06-quality-and-testing.md) | `open` | {{DATE}} | Unit, integration, E2E, coverage gates |
| 07 | [07-cloud-and-infrastructure.md](./07-cloud-and-infrastructure.md) | `open` | {{DATE}} | Cloud provider, compute, storage, IaC |
| 08 | [08-environments-and-deploy.md](./08-environments-and-deploy.md) | `open` | {{DATE}} | Local/Dev/Staging/PreProd/Prod topology |
| 09 | [09-cicd-and-engineering-tools.md](./09-cicd-and-engineering-tools.md) | `open` | {{DATE}} | Pipelines, linters, hooks, package registry |
| 10 | [10-observability-and-operations.md](./10-observability-and-operations.md) | `open` | {{DATE}} | Logs, metrics, traces, alerts, RPO/RTO |
| 11 | [11-finops-and-licensing.md](./11-finops-and-licensing.md) | `open` | {{DATE}} | Budgets, quotas, licensing, cost controls |

---

## 4. Open Questions / TBD

| ID | Topic | Question / Undefined Point | Owner | Target Stage |
| :--- | :--- | :--- | :--- | :--- |
| `ARCH-Q1` | *(Topic)* | *(Describe undefined decision)* | *(Role)* | *(Refin / Dev)* |

---

## 5. Architecture Decision Records (ADRs)

- See [adr/README.md](./adr/README.md) for the immutable ADR log (`proposed`, `accepted`, `deprecated`, `superseded`).
