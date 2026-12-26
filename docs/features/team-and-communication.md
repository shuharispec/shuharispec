# Feature: Team, Roles & Communication Plan Map

- **Domain:** `team-and-communication`
- **Capability:** `overview`
- **Status:** `Active`
- **Last Synced Story:** `#31`

---

## 1. Purpose & Scope
Provides each project with a self-contained, single-source-of-truth map linking **Users × Roles × Communication Tools & Plan** (`.agents/team-map.json`), paired with a gitignored local contacts overlay (`.agents/team-contacts.local.json`), PII guardrails, cross-project user import, generated Markdown/HTML guides, and stage workflow handoff resolution.

- **In Scope:** Project-level user/role/channel/communication-plan modeling, hybrid read-time merge of local sensitive contacts, PII and `.gitignore` validation, cross-project user import, single-source Markdown/HTML guide generation, and stage workflow handoff resolution (`@mentions` + `1 OK Gate` external notification drafts across `/refin`, `/proto`, `/dev`, `/qa`, `/release`, `/flow`).
- **Out of Scope / Boundaries:** Automatic background CI/CD message dispatch without human `1 OK Gate` approval and external directory sync (AD/LDAP).

## 2. Actors & Permissions
| Actor / Role | Allowed Actions | Restrictions / Guardrails |
| :--- | :--- | :--- |
| **Delivery Lead / PO / Tech Lead** | Initialize, edit, import users, validate, and render `.agents/team-map.json` | Must never place phone numbers, personal emails, or webhook URLs in `.agents/team-map.json` |
| **Developer / QA / AI Agent** | Query resolved team/channel/plan views via `/team show` | Read-time merge must never write `.agents/team-contacts.local.json` values back into Git-tracked files or generated guides |

## 3. Current Behavior (Consolidated BDD / Gherkin)

### Behavior 1: Multi-Role & Multi-Project User Map + MD/HTML Generation
- **Given** a project with `.agents/team-map.json` containing internal/external users (including 1 user with multiple roles), a channels catalog, and a communication plan matrix
- **When** `python .agents/scripts/generate_team_map.py --render` (or `/team render`) runs
- **Then** `docs/guides/team-communication-map.md` (tables + Mermaid) and `docs/guides/team-communication-map.html` (standalone interactive filters) are generated in the project's `workingLanguage` without exposing any sensitive fields from `.agents/team-contacts.local.json`

### Behavior 2: Cross-Project User Import
- **Given** a user registered in another repository's `.agents/team-map.json`
- **When** `generate_team_map.py --import-user <source> --id <user-id> --roles <roles>` runs
- **Then** the user's canonical `id`, display name, `kind`, and public `handles` are imported into the target `.agents/team-map.json` with project-specific `roles[]` without altering the source repository

### Behavior 3: PII Guardrail & `.gitignore` Enforcement
- **Given** a phone number, webhook URL, or sensitive key (`phone`, `whatsappNumber`, `personalEmail`, `webhookUrl`, `token`, `secret`) in `.agents/team-map.json`, or `.gitignore` missing `.agents/team-contacts.local.json`
- **When** `--validate` or `--render` runs
- **Then** validation fails with an actionable error instructing the user to move sensitive data to `.agents/team-contacts.local.json` and ensure `.gitignore` coverage

### Behavior 4: Hybrid Merge at Read Time
- **Given** `.agents/team-map.json` and `.agents/team-contacts.local.json` both exist
- **When** `--show` (or `load_team_map(..., include_local=True)`) queries recipients
- **Then** public roles/channels and local sensitive contacts are merged in memory without writing PII to any Git-tracked file

### Behavior 5: Stage Workflow Handoff Resolution (`1 OK Gate`) & Graceful Fallback
- **Given** a stage workflow (`/refin`, `/proto`, `/dev`, `/qa`, `/release`, `/flow`) executes its `finish` / handoff step
- **When** `generate_team_map.py --handoff <trigger> --issue <id>` runs
- **Then** if `.agents/team-map.json` exists, public GitLab `@mentions` are resolved for `[Role]` notes (never leaking `.team-contacts.local.json` PII) and external channel drafts (`whatsapp`, `teams`, `discord`, `email`) are presented with `requiresConfirmation: true` at the `1 OK Gate`; if `.agents/team-map.json` is absent, the workflow falls back gracefully with zero errors

## 4. Business Rules & Invariants
- **BR-01:** Every user must hold at least one role (`roles[]` non-empty) and use a lowercase slug `id` that can be shared across projects.
- **BR-02:** External stakeholders (`kind: "external"`) do not require a GitLab handle (`handles.gitlab`).
- **BR-03:** `.agents/team-contacts.local.json` must remain gitignored; `docs/guides/team-communication-map.*` must only ever render from public `.agents/team-map.json`.
- **BR-04:** `communicationPlan[].channelId` must reference an existing entry in `channels[]` and specify non-empty `responsibleRoles`.
- **BR-05:** External channel notifications NEVER execute automatically; they require explicit user approval at the `1 OK Gate`, and private local contacts must never be pasted into GitLab issue notes or MR descriptions.

## 5. Interfaces, Data & UI References
- **Schemas:** `.agents/schemas/team-map.schema.json`, `.agents/schemas/team-contacts.schema.json`
- **Engine & CLI:** `.agents/scripts/generate_team_map.py` (`--init`, `--validate`, `--import-user`, `--render`, `--show`, `--handoff`)
- **Skill & Workflows:** `.agents/skills/team/SKILL.md`, `.agents/workflows/team.md` (`/team`), and handoff integrations in `.agents/workflows/{refin,proto,dev,qa,release,flow}.md`
- **Generated Guides:** `docs/guides/team-communication-map.md`, `docs/guides/team-communication-map.html`
