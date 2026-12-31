---
name: miro
version: 1.0.0
description: MCP-first Miro whiteboard integration using the official Miro MCP server (https://mcp.miro.com/) for reading/extracting discovery boards into /refin User Stories, generating Mermaid diagrams and visual templates from docs/features/ or GitLab issues, and syncing with GitLab Kanban.
when_to_use: "When connecting to Miro via MCP, reading or extracting Miro boards/frames/sticky notes into /refin specifications, generating diagrams, User Story Maps, or roadmap boards in Miro from docs/features/ or GitLab issues, or syncing Miro brainstorms with GitLab Kanban."
allowed-tools: Read, Write, Edit, Grep, Glob, Bash
---

# /miro — MCP-First Miro Integration & Visual Refinement Engine

> **Architecture:** **MCP-First** via the official Miro Remote MCP Server (`https://mcp.miro.com/`, Streamable HTTP + OAuth 2.1). No Python REST API client or static `.env` token is required in the MVP.
> **Supported Platforms:** **Google Antigravity** and **Gemini CLI** only (per `.agents/memory/project-conventions.md`).
> **Governance:** Follows `<plugin-root>/rules/kanban-workflow.md`, `<plugin-root>/rules/gitlab-kanban.md`, and `<plugin-root>/skills/refin/SKILL.md`.

---

## 1. Setup & Connection Verification

Before executing any Miro operation, check whether Miro MCP tools are available in the active session.

### 1.1 Google Antigravity Setup
Add the official Miro MCP server to your global Antigravity MCP config at `~/.gemini/config/mcp_config.json`:

```json
{
  "mcpServers": {
    "miro": {
      "url": "https://mcp.miro.com/"
    }
  }
}
```

1. Save `~/.gemini/config/mcp_config.json`.
2. In Antigravity, open **Additional Options (...) > MCP Servers** (or reload MCP servers) and sign in to Miro via the interactive **OAuth 2.1** browser prompt.
3. Select the Miro **team** you want to authorize for the agent.

### 1.2 Gemini CLI Setup
Add the official Miro MCP server to `~/.gemini/settings.json` (global) or `.gemini/settings.json` (workspace):

```json
{
  "mcpServers": {
    "miro": {
      "httpUrl": "https://mcp.miro.com/"
    }
  }
}
```

1. Restart Gemini CLI or run `/mcp` to trigger the interactive **OAuth 2.1** browser authorization flow.
2. Confirm Miro tools appear under active MCP tools.

### 1.3 Missing / Unauthenticated MCP Guardrail
If Miro MCP tools are **not** present or return an authentication error:
- **STOP immediately.** Never fabricate board contents or silently fall back to guesswork.
- Show the user the exact Antigravity (`~/.gemini/config/mcp_config.json`) or Gemini CLI (`~/.gemini/settings.json`) snippet above and instruct them to complete OAuth 2.1 sign-in, then re-run the request.

---

## 2. Available Commands & Playbooks

### 2.1 `/miro check` *(Read-Only — Automatic)*
**Goal:** Verify Miro MCP connectivity and list accessible boards.
1. Confirm Miro MCP tools are active.
2. Search/list accessible Miro boards and return a concise table (Board Name, Board ID/URL, Last Modified if available).

### 2.2 `/miro read <board-name-or-url>` *(Read-Only — Automatic)*
**Goal:** Inspect a Miro board and extract its structured contents.
1. Locate the target board via Miro MCP search or URL/ID.
2. Read frames, sticky notes, cards, shapes, text items, connectors, documents, tables, and comment threads.
3. Preserve spatial/frame grouping (`Frame -> Child Items -> Connectors -> Comments`) and present a clean Markdown or JSON summary.

### 2.3 `/miro extract <board-name-or-url> [--to-refin]` *(Read-Only — Automatic)*
**Goal:** Turn a Miro discovery/brainstorm board into structured `/refin` input.
1. Read the target board using `/miro read`.
2. Follow [board-to-refin.md](./resources/board-to-refin.md) to classify frames, sticky notes, clusters, and comments into:
   - **Problem & Business Context**
   - **Adopted Decisions & Scope**
   - **Candidate Functional & Technical Stories** (`F<Slug>` Business Stories and `FT<Slug>` Wave 0 Technical Features mapped to `docs/architecture/` `01–11` topics; Connextra + Target `docs/features/` + `Added / Modified / Removed` Delta + BDD Gherkin)
   - **Open Questions & Edge Cases**
3. **Upstream Guardrail:** Output deltas only (chat summary, draft stories, or optional transient `docs/specs/issue-<id>.md`). **Never** mutate `docs/features/` or `docs/architecture/01-*`..`11-*` on `main`.

### 2.4 `/miro generate <template> [--from <source>]` *(1 Confirmation Gate)*
**Goal:** Populate a new or existing Miro board from ShuhariSpec living specs (`docs/features/`), architecture docs, or GitLab issues.
1. Load the requested template from [board-templates.md](./resources/board-templates.md):
   - `diagram` — Mermaid/DSL architecture, sequence, or process flow diagram.
   - `story-map` — User Story Mapping (Activities -> Backbone Steps -> Release Slices).
   - `feature-map` — Visual domain map generated from `docs/features/`.
   - `roadmap` — Kanban/Sprint roadmap mirrored from GitLab issues.
2. Read the local source (`docs/features/...`, `docs/architecture/...`, `PLAN.md`, or `glab issue list --output json`).
3. Present the **planned board structure** (target board, frames, elements/Mermaid code) and wait for **1 explicit user confirmation** before invoking write/create Miro MCP tools.

### 2.5 `/miro sync-gitlab <miro-to-gitlab | gitlab-to-miro>` *(1 Confirmation Gate)*
**Goal:** Keep Miro visual planning and GitLab Kanban aligned.
- Follow [gitlab-sync.md](./resources/gitlab-sync.md):
  - **`miro-to-gitlab`:** Extract candidate stories from a Miro board, check existing open GitLab issues (`glab issue list --output json`) to prevent duplicates, format each story in canonical Connextra + BDD Gherkin, and wait for **1 explicit confirmation** before creating/updating issues via `glab`.
  - **`gitlab-to-miro`:** Query open GitLab issues, group them by Kanban stage or priority/domain, preview the Miro board layout, and wait for **1 explicit confirmation** before populating Miro.

---

## 3. Non-Negotiable Rules & Guardrails

1. **MCP-First Only (MVP):** Use official Miro MCP tools exclusively. Do not scaffold custom REST API v2 scripts or request `MIRO_ACCESS_TOKEN` in `.env`.
2. **Permission & Secret Hygiene:** Respect the user's OAuth 2.1 team/board boundaries. Never print or commit OAuth tokens, headers, or credentials.
3. **Hybrid Autonomy (Confirmation Gate):**
   - **Automatic (Read-Only):** `/miro check`, `/miro read`, `/miro extract`.
   - **Requires 1 Explicit OK (Remote Writes):** Creating boards, bulk-creating/editing/deleting Miro elements, or creating/updating GitLab issues.
4. **Upstream Living Spec Guardrail:** Extraction into `/refin` must never edit `docs/features/` on `main`; living specs are updated only on delivery branches via `/refin sync <id>`.
5. **Platform Scope:** Keep all setup instructions scoped strictly to **Google Antigravity** and **Gemini CLI**.

---

## 4. Resources

| Resource | Purpose |
| :--- | :--- |
| [board-to-refin.md](./resources/board-to-refin.md) | Mapping Miro frames, sticky notes, connectors, and comments to `/refin` summaries and INVEST/BDD User Stories |
| [board-templates.md](./resources/board-templates.md) | Templates for Mermaid diagrams, User Story Mapping, Living Feature Spec maps, and Roadmap boards |
| [gitlab-sync.md](./resources/gitlab-sync.md) | Bi-directional Miro <-> GitLab Kanban synchronization protocol with duplicate checks and confirmation gates |
