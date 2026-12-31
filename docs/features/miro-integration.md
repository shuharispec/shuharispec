# Feature: Miro Integration (MCP-First)

- **Domain:** `miro-integration`
- **Capability:** `overview`
- **Status:** `Active`
- **Last Synced Story:** `#31`

---

## 1. Purpose & Scope
Provides an MCP-first `/miro` skill for **Google Antigravity** and **Gemini CLI** powered by the official Miro Remote MCP Server (`https://mcp.miro.com/`, Streamable HTTP + OAuth 2.1). Enables teams and AI agents to inspect and extract Miro discovery boards into `/refin` specifications, generate Mermaid diagrams and structured visual templates from `docs/features/` or GitLab issues, and synchronize visual planning with GitLab Kanban.

- **In Scope:**
  - Setup and connectivity verification for the official Miro MCP server (`https://mcp.miro.com/`) on Google Antigravity (`~/.gemini/config/mcp_config.json`) and Gemini CLI (`~/.gemini/settings.json`).
  - Read-only board inspection (`/miro check`, `/miro read`) and structured extraction into `/refin` delta inputs (`/miro extract`).
  - Template-driven Miro board population (`/miro generate`: Mermaid diagrams, User Story Mapping, Living Feature Spec maps, and GitLab Kanban roadmaps).
  - Guided bi-directional Miro <-> GitLab Kanban sync (`/miro sync-gitlab`) with duplicate detection and explicit confirmation gates.
- **Out of Scope / Boundaries:**
  - Custom Python REST API v2 client (`MIRO_ACCESS_TOKEN` in `.env`) for headless/CI automation.
  - Browser automation (CDP/Playwright) against Miro Web UI.
  - Real-time webhook listeners, background polling, or Enterprise Admin/Audit Log APIs.
  - Setup instructions for AI tools outside Google Antigravity and Gemini CLI.

## 2. Actors & Permissions
| Actor / Role | Allowed Actions | Restrictions / Guardrails |
| :--- | :--- | :--- |
| **Product Manager / Developer / AI Agent** | Verify MCP connection, read/extract accessible Miro boards, preview board layouts and GitLab sync plans | Read-only operations run automatically; OAuth 2.1 session limits access strictly to the user's authorized Miro team and boards. |
| **Product Manager / Developer (Confirmation Gate)** | Approve bulk Miro board creation/writes and GitLab issue creation/updates | Remote writes to Miro or GitLab (`glab`) require **1 explicit user confirmation** showing exact actions beforehand. |

## 3. Current Behavior (Consolidated BDD / Gherkin)

### Behavior 1: Configure and verify official Miro MCP connection
- **Given** a developer using Google Antigravity or Gemini CLI without Miro MCP configured
- **When** they configure `https://mcp.miro.com/` using the `/miro` skill setup guide and complete OAuth 2.1 sign-in
- **Then** the agent detects the Miro MCP tools, lists accessible boards, and confirms readiness without requiring a `.env` REST token.

### Behavior 2: Extract a Miro discovery board into `/refin` input
- **Given** an authenticated Miro MCP session and a Miro board containing frames, sticky notes, cards, connectors, and comments
- **When** `/miro extract` is executed
- **Then** the agent reads board elements preserving frame hierarchy and relationships and outputs structured Markdown/JSON ready for `/refin summary` or `/refin plan` without mutating `docs/features/` on `main`.

### Behavior 3: Populate a Miro board from living specs or GitLab issues
- **Given** an authenticated Miro MCP session and a local source (`docs/features/<domain>.md`, `PLAN.md`, or `glab issue list --output json`)
- **When** `/miro generate` or `/miro sync-gitlab gitlab-to-miro` is invoked
- **Then** the agent previews the planned board structure (frames, cards, or Mermaid DSL) and creates/populates elements on the target Miro board via MCP only after explicit user confirmation.

### Behavior 4: Guardrails on missing MCP connection or remote writes
- **Given** Miro MCP tools are unavailable/unauthenticated, or a user requests bulk Miro writes or GitLab issue creation
- **When** `/miro` is invoked
- **Then** if MCP is unavailable, the agent stops immediately and displays the exact Antigravity/Gemini CLI setup snippet without fabricating board data; for remote writes, the agent enforces a 1-OK confirmation gate and checks for duplicate GitLab issues before creating new ones.

## 4. Business Rules & Invariants
- **BR-01 (MCP-First):** All Miro operations use the official Miro Remote MCP Server (`https://mcp.miro.com/`) via OAuth 2.1; no static REST token or custom HTTP client is required.
- **BR-02 (Permission & Secret Hygiene):** Agents operate strictly within the authenticated user's Miro OAuth 2.1 team/board permissions and never print or commit tokens or credentials.
- **BR-03 (Confirmation Gate):** Read-only inspection (`/miro check`, `/miro read`, `/miro extract`) runs automatically; creating boards, bulk-editing Miro items, or creating/updating GitLab issues requires **1 explicit user confirmation**.
- **BR-04 (Upstream Living Spec Guardrail):** Extracting Miro boards into `/refin` (`F<Slug>` and `FT<Slug>` Wave 0 Technical Features mapped to `docs/architecture/` `01–11` topics) produces only deltas (draft stories / transient specs) and never mutates `docs/features/` or `docs/architecture/01-*`..`11-*` on `main`.
- **BR-05 (Platform Scope):** Setup guides target **Google Antigravity** and **Gemini CLI** exclusively.

## 5. Interfaces, Data & UI References
- **Skill Entrypoint:** `.agents/skills/miro/SKILL.md`
- **Resources & Playbooks:**
  - `.agents/skills/miro/resources/board-to-refin.md`
  - `.agents/skills/miro/resources/board-templates.md`
  - `.agents/skills/miro/resources/gitlab-sync.md`
- **External MCP Endpoint:** `https://mcp.miro.com/` (Streamable HTTP, OAuth 2.1)
- **Kanban Integration:** Delegates GitLab reads/writes to `glab` per `.agents/skills/gitlab-issues/SKILL.md` and `.agents/rules/gitlab-kanban.md`.
