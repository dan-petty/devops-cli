# Proposal: #8905

## Why
The generated Gitea stylesheets (`gitea.css`, `gitea-light.css`, `gitea-dark.css`) are incomplete and broken against Gitea v28.4.0 (#8905):
- `src/devops_cli/design/css/hosted/gitea.css` defines only 32 properties (28 theme properties), leaving 263 built-in Gitea `--color-*` properties and `--is-dark-theme` undefined when loaded as a standalone theme.
- `@import "./theme-gitea-light.css"` fails with HTTP 404 on Gitea 28 because Vite hashes built-in themes (`css/[name].[hash:8].css`, `vite.config.ts:273-275`) while custom themes are unhashed (`services/webtheme/webtheme.go:122-125`).
- `src/devops_cli/design/css/hosted/gitea.css:23` sets `--color-border: var(--color-border)`, forming a CSS cycle that invalidates `--color-border` and `--color-light-border`.
- `--color-secondary: var(--color-surface)` hides Gitea borders (`1.08:1` light, `1.11:1` dark).
- `docs/DESIGN.md` has stale links and settings for Gitea, Open WebUI, LiteLLM, and `dan-petty/homelab#294`/`#1031`.

## What Changes
- Generate one override stylesheet `src/devops_cli/design/hosted/gitea.css` scoped to `html[data-theme="gitea-light"]`, `html[data-theme="gitea-dark"]`, and `html[data-theme="gitea-auto"]` (with `@media (prefers-color-scheme: dark)` for `gitea-auto`), leaving color-vision themes untouched.
- Fix `src/devops_cli/design/css/hosted/gitea.css`: scope `:root` and `:focus-visible` to the three base theme selectors, remove the cyclic `--color-border` rule, and set `--color-secondary: var(--color-border)`.
- Delete `src/devops_cli/design/css/hosted/gitea-auto.css`, `src/devops_cli/design/css/hosted/gitea-dark.css`, `src/devops_cli/design/hosted/gitea-light.css`, and `src/devops_cli/design/hosted/gitea-dark.css`.
- Restrict `hosted_css("gitea", mode)` to `mode == "auto"`.
- Add a Playwright test in `tests/design/` verifying computed properties and focus outline across `gitea-light`, `gitea-dark`, `gitea-auto`, and `gitea-light-tritanopia`.
- Update `docs/DESIGN.md` rows and links for Gitea, Open WebUI, LiteLLM, and `dan-petty/homelab#1031`.

## Capabilities
- `design-tokens`: Update `Hosted service UI token stylesheets` so `gitea` ships one override bundle (`auto` mode only) without `-light.css`, `-dark.css`, or `--is-dark-theme`.

## Impact
- `design/sd/hosted/gitea-light.json`, `design/sd/hosted/gitea-dark.json`
- `src/devops_cli/design/css/hosted/gitea.css`, `src/devops_cli/design/hosted/gitea.css`, `src/devops_cli/design/hosted.py`
- `Makefile`, `tests/design/`, `docs/DESIGN.md`
- Fits one pull request (delivered with `#8882`).

## Feasibility
Confirmed against `go-gitea/gitea` v28.4.0 and upstream documentation:
- `https://docs.gitea.com/administration/customizing-gitea#other-additions-to-the-page` (HTTP 200) documents `$GITEA_CUSTOM/templates/custom/header.tmpl`, included after the built-in theme stylesheet (`templates/base/head.tmpl:21`).
- `templates/base/head.tmpl:2` sets `<html ... data-theme="{{ctx.CurrentWebTheme.InternalName}}">`.
- `https://docs.openwebui.com/reference/env-configuration/` (HTTP 200) has no `DEFAULT_THEME`.
- `https://docs.litellm.ai/docs/proxy/ui/ui_edit_logo` (HTTP 200) documents `ui_theme_config`.

## Existing Tool Considered
Gitea built-in themes with `templates/custom/header.tmpl`, Style Dictionary (Apache-2.0, ADR 0024) with its `css/variables` `selector` option, and Playwright (already in `pyproject.toml`). Deletes `gitea-auto.css`, `gitea-dark.css`, `hosted/gitea-light.css`, and `hosted/gitea-dark.css`.
