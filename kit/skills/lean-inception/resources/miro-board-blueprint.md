# Miro Board Blueprint — Lean Inception & Project Hub

> Reusable spatial architecture for `/lean-inception setup` using Miro MCP (`board_create` + `canvas_create_from_svg` + `canvas_update_from_svg`). Designed to work cleanly on **Miro Free** (single master Project Hub board, zero locked-template collisions).

---

## 1. Canvas Layout & Coordinates (Clean Origin `0,0`)

| Zone / Frame | Position `(x, y)` | Size `(w × h)` | Purpose |
| :--- | :---: | :---: | :--- |
| **Stage 0: Intro, Briefing & Playbook** | `(-1960, 0)` | `1440 × 2160` | Brand header (optional logo on `#0F172A`), neutral Briefing (`15 min`), Loop & Rules (`10 min`), and 3×3 grid of pocket scripts with clickable deep-links (`?moveToWidget=<id>`) to Activities 1–9. |
| **Sticky Stacks Palette** | `(-460, 300)` | `400 × 1860` | 5 square `sticky-stack` dispensers (`245 × 324`): `yellow` (Team Ideas), `green` (High Confidence), `orange` (Medium Confidence), `red` (Low Confidence / Risk), `pink` (Doubts / Parking Lot). Reserve `violet` exclusively for AI `[AI]`/`[IA]` stickies. |
| **Timeline (Days 1–5)** | `(0, 0)` | `7940 × 240` | Brand badge + title/subtitle + 5 color-coded Day cards aligned across the full width of the 9 activities. |
| **Support Column** | `(0, 300)`..`(0, 1420)` | `720 × 1860` | Stacked frames: `Agenda & Kickoff` (`540h`), `Parking Lot` (`500h`), and neutral `Domain Glossary` (`740h`). |
| **Activities 1–9** | `(780, 300)` step `+800` | `760 × 1860` each | Clean work frames for all 9 Caroli activities (`x = 780, 1580, 2380, 3180, 3980, 4780, 5580, 6380, 7180`). Right edge ends at `7940`, matching the Timeline. |
| **Zone 2: Architecture & Compliance** | `(780, 2260)` | `3560 × 900` | Post-inception placeholder for `/miro generate diagram` aligned with `docs/architecture/` `01–11` topics (stack, data/tenancy, APIs, IAM/compliance, infra/ops) and `FT<Slug>` Wave 0 enablers. |
| **Zone 3: Story Map & Backlog (`/refin`)** | `(4380, 2260)` | `3560 × 900` | Post-inception placeholder for `/miro extract --to-refin` & Kanban sync (Backbone, Slice 1 MVP, Slice 2+). |
| **Teleport Beacon (`WE ARE HERE`)** | `(-1920, -200)` | `440 × 155` + `flag` stamp | **Placed outside all frames** as a `<g data-group>` so it drags freely across locked frames. |

---

## 2. Miro MCP Authoring Rules

1. **Create Fresh Instead of Editing Locked Templates:**
   - Never rely on duplicating a template whose frames carry `data-locked="true"`, as Miro MCP cannot rename, move, or delete locked widgets. Always call `board_create` + `canvas_create_from_svg`.
2. **Batch SVG Calls Cleanly:**
   - Split creation into 2–3 focused `canvas_create_from_svg` calls (e.g., Timeline + Support + Act. 1–5; Act. 6–9 + Hub Zones; Stage 0 + Sticky Stacks + Beacon) and verify `failed_items: []` and `data-rendered-bounds` after each call.
3. **Brand Logo Contrast Rule:**
   - If the project registers a white/light logo in `docs/brand/`, always place it over a dark banner rectangle (`#0F172A`) authored **before** the `<image>` tag (z-index follows creation order).
4. **Fixed Teleport Link Pattern:**
   - Record the beacon's `data-miro-id` in `docs/discovery/lean-inception-ai-hints.md`.
   - Share `https://miro.com/app/board/<board-id>/?moveToWidget=<beacon-id>` in the meeting chat so lost or late participants teleport straight to the active stage in 1 click.
5. **Post-Creation Lock Protocol (User UI Action):**
   - Instruct the facilitator to run `Ctrl + A` → `Ctrl + Shift + L` in Miro, then unlock only the **Teleport Beacon** (and Sticky Stacks if needed). Even with frames locked, participants can add stickies and `/lean-inception inject` can still create new AI stickies inside them.
