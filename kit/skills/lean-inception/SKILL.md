---
name: lean-inception
version: 1.0.0
description: Facilitates and automates Lean Inception workshops (Paulo Caroli 9-activity method) on Miro via /miro MCP with Stage 0 briefing/playbook, Miro Free Project Hub layout, sticky stacks, high-visibility teleport beacon, and Option C Zero-Spoiler Just-in-Time AI blind-spot injection.
when_to_use: "When planning, setting up, facilitating, or running a Lean Inception workshop on Miro, generating a secret local AI hints bank from project/compliance docs, injecting blind-spot suggestions live per activity (Option C), or converting Lean Inception outputs (Sequencer + MVP Canvas) into /refin User Stories."
allowed-tools: Read, Write, Edit, Grep, Glob, Bash
---

# /lean-inception — Facilitated Lean Inception & Zero-Spoiler AI Engine

> **Integration:** Builds on **`/miro`** (official Miro MCP server) and feeds directly into **`/refin`** and the project's Kanban workflow (`<plugin-root>/rules/kanban-workflow.md`).
> **Language Policy:** Skill instructions remain in English; generated Miro boards, briefings, and hints adapt to the target project's working language (e.g., `pt-BR` or `en`).

---

## 1. Core Design Principles

1. **Zero-Spoiler AI Co-Facilitation (Option C — Default):**
   - Never pre-fill the team's Miro activity frames with AI sticky notes before the team diverges on its own (prevents anchoring bias).
   - Store AI hypotheses in a local **Secret AI Hints Bank** (`docs/discovery/lean-inception-ai-hints.md`) outside Miro, mapped to each frame's `data-miro-id`.
   - After the team finishes an activity, read what they wrote via `/miro read`, filter out already-covered ideas, and inject **only blind spots / complementary items** in `violet` stickies prefixed with `[AI]` / `[IA]`.
2. **Miro Free Compatibility (Project Hub Pattern):**
   - Consolidate **Zone 1 (Lean Inception)** + **Zone 2 (Architecture, Flows & Compliance)** + **Zone 3 (User Story Map & Backlog `/refin`)** into a single clean master board (`<project> — Lean Inception & Project Hub`) so teams on Miro Free preserve their 3-board editable quota.
   - Prefer creating a **fresh clean board** via `board_create` over duplicating templates with locked (`data-locked="true"`) frames, since Miro MCP cannot rename or delete locked widgets.
3. **Self-Documenting Stage 0 & Teleport Beacon:**
   - Include **Stage 0 (`Intro, Briefing & Facilitation Playbook`)** at the left entry of the board with a neutral project briefing, 4-step facilitation loop, golden rules, timeboxes, and clickable deep-links (`?moveToWidget=<frame_id>`) to all 9 activities.
   - Place a high-visibility grouped **"WE ARE HERE" beacon** outside locked frames so the facilitator can drag it across stages while participants use its **fixed deep-link URL** (or Miro's *Follow* / *Bring everyone to me*) to teleport straight to the active stage.
4. **Hybrid Autonomy (1 Confirmation Gate):**
   - **Automatic (Read-Only):** Inspecting project/compliance docs, calculating schedules, reading Miro frames.
   - **Requires 1 Explicit OK:** Creating/updating Miro boards, injecting AI stickies into Miro, or creating Kanban issues.

---

## 2. Available Commands & Playbooks

### 2.1 `/lean-inception setup <project> [--lang pt-BR|en] [--free-hub]` *(1 Confirmation Gate)*
**Goal:** Provision a clean, ready-to-facilitate Lean Inception board on Miro.
1. Inspect local project context (e.g., `docs/compliance/`, `docs/brand/`, legacy discovery docs) if available.
2. Follow [miro-board-blueprint.md](./resources/miro-board-blueprint.md) to preview the board layout:
   - **Stage 0:** Brand header (if registered in `docs/brand/`), neutral Briefing (`15 min`), Facilitation Loop & Rules (`10 min`), and 3×3 grid of pocket playbooks with clickable deep-links to Activities 1–9.
   - **Sticky Stacks:** Pre-colored dispensers (`yellow` Team Ideas, `green/orange/red` Activity 7 confidence, `pink` Doubts/Parking Lot; reserve `violet` for AI).
   - **Timeline + Support:** Day 1–5 Timeline, Agenda & Kickoff, Parking Lot, Neutral Domain Glossary.
   - **9 Caroli Activities:** Product Vision, Is/Is Not/Does/Does Not Do, Product Goals, Personas, User Journeys, Feature Brainstorming (standardizing Technical Features `FT<Slug>` in *Wave 0 — Foundation Gate* alongside Business Features `F<Slug>`), Technical/Business/UX Review (`E`/`$`/`❤️`), Sequencer, and MVP Canvas.
   - **Optional Hub Zones (`--free-hub`, default on):** Zone 2 (Architecture & Compliance aligned with `docs/architecture/` `01–11` topic map) and Zone 3 (Story Map & `/refin` Backlog).
   - **Teleport Beacon:** High-contrast grouped callout + flag stamp outside locked frames.
3. Present the preview and wait for **1 explicit confirmation** before calling Miro MCP write tools.
4. After creation, instruct the user to apply a 10-second `Ctrl + A` → `Ctrl + Shift + L` Lock in Miro (leaving only the beacon and sticky stacks unlocked).

### 2.2 `/lean-inception hints <project> [--sources <paths>]`
**Goal:** Build the local **Secret AI Hints Bank** (`docs/discovery/lean-inception-ai-hints.md`) outside Miro.
1. Cross-reference regulatory/compliance docs, legacy specs, and domain context.
2. Map all 9 Miro frame `data-miro-id` values and deep-links at the top of the file.
3. Draft structured hypotheses and critical blind spots for each of the 9 activities without writing any sticky notes to Miro.

### 2.3 `/lean-inception inject <activity-1..9> [--board <url>]` *(1 Confirmation Gate)*
**Goal:** Execute **Option C (Just-in-Time Anti-Spoiler Injection)** live during or between workshop sessions.
1. Read the target activity frame in Miro using `canvas_read_as_svg` (via its `data-miro-id` from `docs/discovery/lean-inception-ai-hints.md`).
2. Compare existing team stickies against the secret hints bank for that activity.
3. Discard items already covered by the team; preview only the **net-new blind spots** in chat.
4. After **1 explicit OK**, add those stickies into the frame in `violet` with `[AI]` / `[IA]` prefix.

### 2.4 `/lean-inception schedule [--format chat|whatsapp]`
**Goal:** Produce total workshop time estimates (`7h–9h40`, 2/3/5-day agenda splits) and copy-paste-ready invites for WhatsApp/Teams including the board URL and fixed Beacon teleport URL.
- Uses canonical timings from [facilitation-playbook.md](./resources/facilitation-playbook.md).

### 2.5 `/lean-inception extract <board-url>`
**Goal:** Convert completed Sequencer + MVP Canvas outputs into structured `/refin` User Stories and Kanban items.
- Delegates directly to `/miro extract <board-url> --to-refin` and `/miro sync-gitlab miro-to-gitlab`.
- **Upstream Guardrail:** Never mutate `docs/features/` on `main`; output deltas/draft stories only.

---

## 3. Non-Negotiable Guardrails

1. **Zero Spoiler Before Team Divergence:** Never paste AI hints onto the Miro board during `setup` unless the user explicitly overrides Option C.
2. **Miro Lock Awareness:** Never author `data-locked` via SVG; always inform the user how to lock the frame skeleton in the Miro UI and keep the Teleport Beacon outside frames.
3. **Preserve Beacon ID:** Always update/move the existing beacon `data-miro-id` rather than deleting and recreating it, so the shared teleport link stays valid for the entire workshop.
4. **Upstream Living Spec Fidelity:** Keep `docs/discovery/lean-inception-ai-hints.md` strictly as discovery support; living specs in `docs/features/` and `docs/architecture/01-*`..`11-*` are updated only during `/dev finish` (upstream may propose `ADR-NNN` with `status: proposed` only).
5. **Isolated Cost & Draft Sizing:** Log Lean Inception effort with `phase: "inception"` in `docs/metrics/worklog.jsonl` (auto-detected by `worklog.py` for `/lean-inception`), and use T-Shirt or `/estimates score --event draft` without locking `sp_baseline` until `/refin finish`.

---

## 4. Resources

| Resource | Purpose |
| :--- | :--- |
| [facilitation-playbook.md](./resources/facilitation-playbook.md) | Pocket facilitation scripts, 4-step loop, Caroli Sequencer rules, Activity 7 calibration, and workshop timeboxes |
| [miro-board-blueprint.md](./resources/miro-board-blueprint.md) | Spatial geometry, frame catalog, Sticky Stacks palette, Hub Zones, and Teleport Beacon layout for Miro MCP |
