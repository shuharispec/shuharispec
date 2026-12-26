# Miro <-> GitLab Kanban Synchronization Protocol

> Governs `/miro sync-gitlab <miro-to-gitlab | gitlab-to-miro>`. Follows `.agents/rules/kanban-workflow.md` and `.agents/rules/gitlab-kanban.md`.

---

## Direction A: `miro-to-gitlab` (Discovery Board -> GitLab Issues)

1. **Extract & Structure:** Run the [board-to-refin.md](./board-to-refin.md) extraction flow on the target Miro board.
2. **Duplicate Check (Mandatory):** Query existing open GitLab issues before proposing any new issue:
   ```bash
   glab issue list --output json
   ```
   Flag any overlapping or duplicate items and propose updating them instead of creating duplicates.
3. **Format Stories:**
   - **Functional stories:** Canonical Connextra + Target Living Feature Spec + Delta (`Added / Modified / Removed`) + BDD Gherkin + Business Rules + Out of Scope + DoR/DoD.
   - **Technical stories:** Objective + Motivation/Impact + Scope + DoD.
   - Include a reference to the source Miro board URL/ID in `Context & References`.
   - Assign initial stage (`RefinBacklog` or `Refin`), `type:*`, `prio:*`, and Fibonacci `sp:*` (if already sized).
4. **Confirmation Gate (1 Explicit OK):** Present the exact list of issues to create/update (title, labels, target project) and wait for user approval before executing `glab issue create` / `glab issue update`.

---

## Direction B: `gitlab-to-miro` (GitLab Backlog -> Visual Board)

1. **Fetch Live State:** Query open issues via `glab issue list --output json` (filtered by label/stage if requested).
2. **Build Layout Preview:** Group issues using **Template 4 (Roadmap Mirror)** in [board-templates.md](./board-templates.md) and show the exact frames and card counts in chat.
3. **Confirmation Gate (1 Explicit OK):** Wait for explicit user approval before writing to Miro via MCP.
4. **Non-Destructive Updates:** When updating an existing Miro roadmap board, prefer updating or adding a dated/versioned frame rather than deleting user annotations or manual comments unless explicitly requested.

---

## Offline / Auth Fallback
- If `glab` cannot reach GitLab (TLS/network/token error), report the exact error and provide the ready-to-run `glab` commands rather than failing silently.
- If Miro MCP is unavailable or unauthenticated, stop and display the setup instructions from `SKILL.md`.
