# Proposal: #5186

## Why

The cluster hosts nine web UIs through its ingress (Argo CD, Gitea, Grafana, Open WebUI, LiteLLM, Qdrant, Mattermost, Prometheus, and Traefik), each using its default look. `docs/DESIGN.md` defines rules for docs, Grafana, the start page, reports, and the terminal, but not for hosted service UIs. Per the 2026-11-26 infra move, cluster Helm and manifest settings now live in `dan-petty/homelab` (`dan-petty/homelab#294`), while `#5186` keeps the `docs/DESIGN.md` rule and inventory, the Style Dictionary build and hosted-UI CSS maps in `design/` and `src/devops_cli/design/`, and the automated contrast and parity tests in `tests/design/`.

## What Changes

- Add Style Dictionary configurations under `design/sd/hosted/` for each custom-CSS-capable hosted UI (`argocd-light.json`, `argocd-dark.json`, `gitea-light.json`, `gitea-dark.json`) using built-in `css/variables`.
- Add token-only variable maps in `src/devops_cli/design/css/hosted/` (`argocd.css`, `gitea.css`, `gitea-dark.css`, `gitea-auto.css`) covered by the existing `css-color-literal` ast-grep rule.
- Update `Makefile` target `design-tokens` to build the hosted Style Dictionary token layers and emit self-contained light, dark, and system-following (`prefers-color-scheme: dark`) stylesheets under `src/devops_cli/design/hosted/`.
- Add `src/devops_cli/design/hosted.py` and re-export `hosted_css` (and `HOSTED_UIS`) from `devops_cli.design` so package callers and `dan-petty/homelab` release consumers read the bundled stylesheets cleanly.
- Extend `tests/design/test_contrast.py`, `tests/design/test_tokens.py`, `tests/design/test_design_spec.py`, and add `tests/design/test_hosted.py` to cover WCAG 2.2 AA contrast of all mapped UI pairs in both themes, build parity, no color literals in `css/hosted/`, and the nine-service `docs/DESIGN.md` inventory.
- Update `docs/DESIGN.md` with the `"Hosted service UIs"` row in `"Rules for each target"`, the nine-UI inventory table (with upstream documentation links and decisions), and the `design/sd/hosted/` build entries.
- The change carries a spec delta under `design-tokens`: consumers of `devops_cli.design` and `docs/DESIGN.md` observe the new hosted-UI stylesheets, loader API, contrast guarantees, and inventory rules.
- The change fits in one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `design-tokens`: Hosted service UI token stylesheets, contrast and token-only map validation, and hosted UI inventory in `docs/DESIGN.md`.

## Impact

- Code & Build: `Makefile`, `design/sd/hosted/*.json`, `src/devops_cli/design/css/hosted/*.css`, `src/devops_cli/design/hosted/*`, `src/devops_cli/design/hosted.py`, `src/devops_cli/design/__init__.py`
- Documents: `docs/DESIGN.md`
- Tests: `tests/design/test_hosted.py`, `tests/design/test_contrast.py`, `tests/design/test_tokens.py`, `tests/design/test_design_spec.py`
- Follow-up: `dan-petty/homelab#294` applies the generated stylesheets and theme-default settings to cluster manifests.

## Feasibility

- Style Dictionary `5.8.0` is available (`make design-tokens` with `/workspaces/devops-cli/node_modules/.bin/style-dictionary` exited `0` with clean `git diff --exit-code` over `docs/assets/css` and `src/devops_cli/design`).
- Upstream documentation and `dan-petty/homelab` manifests verify options for all nine deployed UIs:
  - Argo CD (`argo-cd` `10.20.0`): supports custom stylesheet URL via `configs.cm."ui.cssurl"` in `argocd-cm`.
  - Gitea (`gitea` `12.7.0`, image `28.4.0`): supports custom CSS files `theme-<name>.css` under `$GITEA_CUSTOM/public/assets/css/`, `[ui] THEMES`, `DEFAULT_THEME`, and `--is-dark-theme` for system-following auto themes.
  - Grafana (`grafana` `14.6.1`): OSS supports `default_theme = system`; custom white-labeling requires Enterprise.
  - Open WebUI (`open-webui` `18.5.0`, `v0.13.5`): supports `DEFAULT_THEME`, `WEBUI_NAME`, `EXTERNAL_PWA_MANIFEST_URL` (no runtime custom CSS setting without image modification).
  - LiteLLM (`ghcr.io/berriai/litellm:1.111.1`): supports `ui_theme_config` (`logo_url`, `logo_url_dark`, `favicon_url`) only.
  - Mattermost (`mattermost-team-edition:12.1.0`): `ThemeSettings.DefaultTheme` (`MM_THEMESETTINGS_DEFAULTTHEME`) and built-in themes only; enterprise theme restrictions/custom branding require Commercial editions.
  - Qdrant (`1.20.2`), Prometheus (`31.0.0`), and Traefik (`43.0.0`): provide only in-UI toggles (Qdrant, Prometheus) or a static light dashboard (Traefik) with no server CSS option, so all three stay as published.
- Commit `66cb933ee` (`#7317`) deleted Kubernetes environment manifests from `devops-cli`, confirming `.github/workflows/ci.yml` (`design-tokens` job, `k8s` skipped cleanly when unchanged) and `tests/gate/construct_gate.py` (`CONST_DESIGN_CSS_FILES = ("src/devops_cli/design/css/**",)`) cover the design package directly.

## Existing Tool Considered

Style Dictionary `5.8.0` (Apache-2.0, in use per ADR 0024) generates CSS custom properties via its built-in `css/variables` format, `ast-grep` enforces `.ast-grep/rules/css-color-literal.yml` over `src/devops_cli/design/css/**`, and `coloraide` checks WCAG 2.x contrast in `tests/design/test_contrast.py`. Only the service-specific CSS variable maps, Makefile concatenation lines, and the small `src/devops_cli/design/hosted.py` resource reader are custom (~2k tokens, ~30 minutes). No Kubernetes proxy, CSS-injecting middleware, patched container image, or upstream fork is introduced.
