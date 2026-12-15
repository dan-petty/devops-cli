# Proposal: Replace Hummingbird pink inline code color (#10132)

## Why

`@hummingbirdui/hummingbird` defaults `--code-color` to `--color-pink-600`, rendering inline `<code>` spans in bright pink across Project Reviews, GitHub Pages docs sites, and store views.

## What Changes

- Override `--code-color` in `web/src/styles.css` to use neutral emphasis (`var(--text-color-emphasis)`), style inline `:not(pre) > code` with a subtle neutral background wash, and keep `pre code` transparent.
- Rebuild `src/devops_cli/roadmap/project_review/assets/ui/devops-ui.css`.
- Add a regression test in `tests/docs/test_vue_pages.py` ensuring `color-pink-600` does not appear in `devops-ui.css`.

## Impact

- Removes bright pink text across all Vue 3 / Hummingbird / OpenUI surfaces while keeping crisp light and dark mode contrast.
- Closes #10132.
