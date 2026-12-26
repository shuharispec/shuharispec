# UI Component Dictionary (`COMPONENTS.md`)

> Single source of truth for all reusable Design System primitives.
> **Rule:** Every primitive listed here MUST be used instead of raw HTML elements (Anti-Raw-HTML) and MUST be demonstrated on the Living Showcase route.

---

## Summary Table

| Primitive | Selector | File | Primary Use |
| :--- | :--- | :--- | :--- |
| Button | `ui-button` | `src/app/shared/ui/ui-button.component.ts` | Primary, secondary, ghost, and danger actions |
| Input | `ui-input` | `src/app/shared/ui/ui-input.component.ts` | Text, email, password, and search form fields |

---

## Component Specifications

### `ui-button`
- **Import:** `UiButtonComponent` from `@shared/ui` (or relative `shared/ui`)
- **Inputs:**
  - `variant`: `'primary' | 'secondary' | 'ghost' | 'danger'` (default: `'primary'`)
  - `size`: `'sm' | 'md' | 'lg'` (default: `'md'`)
  - `type`: `'button' | 'submit' | 'reset'` (default: `'button'`)
  - `disabled`: `boolean` (default: `false`)
  - `loading`: `boolean` (default: `false`)
  - `fullWidth`: `boolean` (default: `false`)
- **Usage:**
  ```html
  <ui-button variant="primary" (click)="onSave()">Save Changes</ui-button>
  ```
