# Proposal: #11062

## Why

In Argo CD with `argocd.css`, keyboard readers cannot see focus on links or buttons outside the login page because argo-ui sets `outline: none !important` on `body button` and `body a`, and sets `outline-offset: -2px` on `.sidebar__nav-item:focus-visible`. Form row labels outside the login page also keep the upstream light-theme color (`#6D7F8B`), which has 4.15:1 contrast instead of 4.5:1 or more.

## What Changes

- Apply `outline: var(--border-width-focus) solid var(--color-focus) !important` and `outline-offset: var(--border-width-focus) !important` to `a:focus-visible, button:focus-visible` in `src/devops_cli/design/css/hosted/argocd.css` instead of only under `.login`.
- Apply `color: var(--color-fg-muted)` to `body .theme-light .argo-form-row label` and `body .theme-dark .argo-form-row label` alongside `.login .argo-form-row label`.
- Rebuild `src/devops_cli/design/hosted/argocd*.css` with `make design-tokens`.
- Update `docs/DESIGN.md` to record focus outlines and form-row labels across all pages, and state the filled-field autofill limit on non-login pages.
- Extend `test_argocd_page_follows_the_theme_class_and_not_the_system_theme` in `tests/design/test_hosted.py` to check focus outlines on links and buttons and form-row label contrast in both themes.

## Capabilities

- `design-tokens`: Argo CD layout pages show keyboard focus outlines and readable form-row labels.

## Impact

- Regenerated hosted bundles: `src/devops_cli/design/hosted/argocd.css`, `argocd-light.css`, `argocd-dark.css`.
- No API, CLI, or cluster manifest changes.

## Feasibility

Verified in `src/devops_cli/design/css/hosted/argocd.css` and `tests/fixtures/argocd_ui/main.css` (lines 54-56, 164-170, 313-316). Computed contrast ratios: `color.fg-muted` is 5.94:1 on light `surface` (6.43:1 on `bg`) and 6.98:1 on dark `surface` (7.72:1 on `bg`); `color.focus` is 5.37:1 on light `surface` (5.81:1 on `bg`) and 8.49:1 on dark `surface` (9.39:1 on `bg`).

## Existing Tool Considered

None applies. The fix edits CSS rules in the existing `argocd.css` map and rebuilds the bundles with Style Dictionary (`make design-tokens`). Cost: about 1,500 tokens and 20 minutes.
