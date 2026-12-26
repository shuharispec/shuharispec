# Prototype & Design System Rules (`prototype-rules.md`)

> Single configuration file read by the `/pro` v2 engine before generating or modifying UI.

## 1. Project Identity & Stack

- **Project Name:** `<Project Name>`
- **Framework:** `Angular 19 (Standalone, Signals, @if/@for)` *(or React / Next.js / Vue)*
- **Styling:** `Tailwind CSS 3.4`
- **Design Spec (Tokens):** `../../DESIGN.md`
- **Component Dictionary:** `./COMPONENTS.md`
- **Shared UI Directory:** `./src/app/shared/ui/`
- **Showcase Route:** `/design-system` (`./src/app/features/design-system/design-system-showcase.component.ts`)
- **Mock State Service:** `./src/app/shared/services/mock-state.service.ts`
- **Preview Command:** `npm start`

## 2. Layout & Grid Rules

- **App Shell:** Responsive sidebar (`lg:w-64`) + fluid main content container (`max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8`).
- **Grid System:** Tailwind CSS Grid / Flexbox (`grid-cols-1`, `sm:grid-cols-2`, `lg:grid-cols-4`).
- **Tokens:** Always prefer semantic tokens synced from `DESIGN.md` over arbitrary hex values.

## 3. Component & Naming Conventions

- **Selector Prefix:** `ui-` for Design System primitives (`ui-button`, `ui-input`, `ui-badge`), `app-` for feature components.
- **Anti-Raw-HTML:** Never use raw `<button>`, `<input>`, `<select>`, or alert `<div>` blocks where a matching primitive exists in `COMPONENTS.md`.
- **Accessibility:** Every interactive control must have visible focus rings, proper `aria-*` attributes, and WCAG AA contrast.

## 4. State Management (`MockStateService`)

- Supported states: `filled` | `empty` | `loading` | `error`.
- All Showcase previews and prototype screens must react to `MockStateService.state()`.

## 5. Optional Modules

*(Leave commented/omitted if not used by this project. Legacy projects such as MgFlor can configure these keys here without coupling the core `/pro` skill.)*

- **Simplex Directory:** `none` *(e.g., `../simplex/`)*
- **Virtual Components Directory:** `none`
- **Navigation Map:** `none` *(e.g., `../plan/telas.json`)*
- **Custom Build Workflow:** `none`
