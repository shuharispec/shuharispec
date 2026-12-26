# Team, Roles & Communication Plan Map — shuharispec

> Generated file — do not edit manually. Source: `.agents/team-map.json`.

## 1. Users & Roles

| User | Type | Roles | Public Handles | Preferred Channels |
| :--- | :--- | :--- | :--- | :--- |
| **Wladimir Lotufo Filho** (`wladimir-lotufo`) | `internal` | `PO`, `TechLead`, `Dev`, `QA`, `DevOps` | gitlab: `@wladimir_l_com` | GitLab Issues & Merge Requests, WhatsApp Direct / Alerts, Microsoft Teams |

## 2. Communication Tools & Channels

| Channel | Tool | Purpose | Public Ref / Adapter |
| :--- | :--- | :--- | :--- |
| **GitLab Issues & Merge Requests** (`gitlab`) | `gitlab` | 17-stage Kanban tracking, MRs (Refs #<id>), and [Role] handoff notes | `shuharispec/shuharispec` · `gitlab-issues` |
| **WhatsApp Direct / Alerts** (`whatsapp-alerts`) | `whatsapp` | Urgent blockers, release approvals, and quick async check-ins | `whatsapp` |
| **Microsoft Teams** (`teams-sync`) | `teams` | Daily ceremonies, refinement syncs, and Sprint Reviews | `teams` |
| **Discord Dev Channel** (`discord-dev`) | `discord` | Technical discussions, kit updates, and automated reports | `discord` |
| **Corporate Email** (`email-formal`) | `email` | Formal release notes, acceptance terms, and external stakeholder updates | `email` |

## 3. Communication Plan (Handoffs & Ceremonies)

| Trigger / Event | Type | Channel | Responsible Roles | Notified Roles | Cadence / SLA |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Refin -> ProtBacklog / DevBacklog** | `handoff` | GitLab Issues & Merge Requests | `PO`, `TechLead` | `UX`, `Dev` | On /refin finish |
| **Development -> QABacklog** | `handoff` | GitLab Issues & Merge Requests | `Dev` | `QA` | On /dev finish MR |
| **QA -> Done** | `handoff` | GitLab Issues & Merge Requests | `QA` | `PO`, `DevOps` | On /qa finish |
| **Blocked** | `alert` | WhatsApp Direct / Alerts | `SM`, `TechLead` | `PO`, `Dev`, `QA` | Immediate (< 15m) |
| **Daily Scrum** | `ceremony` | Microsoft Teams | `SM` | `PO`, `Dev`, `QA` | Daily 09:00 |
| **Release Prod (vX.Y.Z)** | `report` | Corporate Email | `DevOps`, `PO` | `Business`, `Dev`, `QA` | Per release tag |

## 4. Communication Topology

```mermaid
flowchart LR
    R_PO["PO"] -->|"Refin -> ProtBacklog / DevBacklog"| C_gitlab["GitLab Issues & Merge Requests"]
    R_TechLead["TechLead"] -->|"Refin -> ProtBacklog / DevBacklog"| C_gitlab["GitLab Issues & Merge Requests"]
    R_Dev["Dev"] -->|"Development -> QABacklog"| C_gitlab["GitLab Issues & Merge Requests"]
    R_QA["QA"] -->|"QA -> Done"| C_gitlab["GitLab Issues & Merge Requests"]
    R_SM["SM"] -->|"Blocked"| C_whatsapp_alerts["WhatsApp Direct / Alerts"]
    R_TechLead["TechLead"] -->|"Blocked"| C_whatsapp_alerts["WhatsApp Direct / Alerts"]
    R_SM["SM"] -->|"Daily Scrum"| C_teams_sync["Microsoft Teams"]
    R_DevOps["DevOps"] -->|"Release Prod (vX.Y.Z)"| C_email_formal["Corporate Email"]
    R_PO["PO"] -->|"Release Prod (vX.Y.Z)"| C_email_formal["Corporate Email"]
```
