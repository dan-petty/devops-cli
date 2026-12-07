# Design

## Decisions
- Load `gitea.css` as an override after Gitea's built-in theme via `templates/custom/header.tmpl` so the built-in theme supplies all 263 unmapped `--color-*` tokens and `--is-dark-theme`.
- Scope light tokens (`tokens-gitea-light.css`) to `html[data-theme="gitea-light"], html[data-theme="gitea-auto"]`, dark media tokens (`tokens-gitea-dark.css`) to `@media (prefers-color-scheme: dark)` + `html[data-theme="gitea-auto"]`, and explicit dark tokens (`tokens-gitea-dark-explicit.css`) to `html[data-theme="gitea-dark"]`.
- Scope `src/devops_cli/design/css/hosted/gitea.css` and its `:focus-visible` rule to the three base themes so color-vision themes (`gitea-light-tritanopia`, etc.) retain upstream colors and browser focus outlines.
- Remove `--color-border: var(--color-border)` (self-referential cycle) and map `--color-secondary: var(--color-border)` so Gitea borders render at `1.38:1` (light) / `1.62:1` (dark) instead of `1.08:1` / `1.11:1`.

## Rejected alternatives
- **`@import "./theme-gitea-light.css"` inside a custom theme:** Rejected because Vite hashes built-in themes (`css/[name].[hash:8].css` in `vite.config.ts:273-275`) while custom themes are unhashed (`services/webtheme/webtheme.go:122-125`), causing HTTP 404.
- **Copying the built-in theme into `hosted/gitea-*.css`:** Rejected because each theme has ~292 variables that drift across Gitea releases.
- **Mapping all 291 Gitea color properties manually:** Rejected for the same maintenance and drift cost.
