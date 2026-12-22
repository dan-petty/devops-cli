# Design

## Decisions

- **Global link and button focus outline with `!important`.** Upstream `main.css` sets `body button, body a { outline: none !important; }` (specificity `(0,0,2)`) and `.sidebar__nav-item:focus-visible { outline-offset: -2px; }` (specificity `(0,2,0)`). Setting `a:focus-visible, button:focus-visible` with `!important` for both `outline` and `outline-offset` beats both rules on every page without listing individual components.
- **High-specificity form-row label rule.** Upstream sets `.theme-light .argo-form-row label` and `.theme-dark .argo-form-row label` (specificity `(0,2,1)`). Prefixing with `body` (`(0,2,2)`) wins regardless of stylesheet load order.
- **Keep filled fields on non-login pages as a stated limit.** Making `.argo-field` transparent on layout pages changes its ground from `color.bg` to `color.surface` inside `.white-box`. Leaving `color.bg` and documenting the theme-switch autofill limit in `docs/DESIGN.md` satisfies acceptance criterion 3 with minimal risk.

## Rejected alternatives

- Scoping the outline override only to `.cd-layout`: misses modals, panels, or pages outside `.cd-layout`.
- Making `.argo-field` transparent globally: changes non-login field grounds inside `.white-box` without separate visual review.
