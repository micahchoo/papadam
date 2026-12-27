---
scope:
  - ui/src/**/*.svelte
  - ui/src/**/*.ts
tags: [i18n, ux, paraglide]
priority: high
source: hand-written
---

User-visible English strings in `ui/` must come from paraglide messages, loaded from `ui/messages/en.json`.

Why: the SvelteKit UI is multi-tenant + i18n-aware. UIConfig per-group sets `data-profile` and CSS vars, but copy itself bypasses translation when hardcoded. Hardcoded strings break re-skinning and locale switching.

How to apply:
- In `.svelte` and `.ts` files under `ui/src/`, any literal that the user can read (button labels, modal copy, toasts, error states, placeholders) must be wrapped via the paraglide `m.*()` helper.
- Acceptable to hardcode:
  - URL paths (`/api/v1/foo/`)
  - Identifiers / CSS class names / data attributes
  - Console log messages / dev-only error strings (these should be prefixed `[dev]` or similar)
  - Test fixtures
- When you find an existing hardcoded user-visible string and you're touching that file: extract it to `ui/messages/en.json` and replace with `m.*()`.
- When adding a new user-visible string: add the key to `ui/messages/en.json` first.
- When modifying a workflow doc that mentions user-visible strings, update its `## Gotchas` i18n row to reflect current state.

Reference: workflow docs in `docs/architecture/workflows/` carry an i18n row in each Gotchas section listing the strings that workflow touches and whether each is hardcoded or routed.
