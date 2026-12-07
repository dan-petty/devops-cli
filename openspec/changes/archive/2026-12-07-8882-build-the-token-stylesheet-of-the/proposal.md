# Proposal: #8882

## Why
`docs/DESIGN.md` specifies that the cluster start page (Homepage) uses a `custom.css` bundle built from the design tokens and a short class map, with dark values under `html.dark`. Today `src/devops_cli/design/hosted/` builds stylesheets only for Argo CD and Gitea (`HOSTED_UIS = ("argocd", "gitea")`), leaving `dan-petty/homelab#1031` without a generated Homepage stylesheet (#8882).

## What Changes
- Add Style Dictionary configurations `design/sd/hosted/homepage-light.json` (`:root`) and `design/sd/hosted/homepage-dark.json` (`html.dark`).
- Add the token-only map `src/devops_cli/design/css/hosted/homepage.css` for body, links, cards, descriptions, status, and focus rules.
- Update `Makefile` (`design-tokens`) to build and concatenate `src/devops_cli/design/hosted/homepage.css`.
- Add `"homepage"` to `HostedService` and `HOSTED_UIS` in `src/devops_cli/design/hosted.py` with `"auto"` as its only valid mode.
- Update `docs/DESIGN.md` to reference `#8882`, `src/devops_cli/design/hosted/homepage.css`, and the Homepage source of `html.dark`.

## Capabilities
- `design-tokens`: Extend `Hosted service UI token stylesheets` and `Contrast and token-only maps for hosted service UIs` to cover `homepage`.

## Impact
- `design/sd/hosted/homepage-light.json`, `design/sd/hosted/homepage-dark.json`
- `src/devops_cli/design/css/hosted/homepage.css`, `src/devops_cli/design/hosted/homepage.css`, `src/devops_cli/design/hosted.py`
- `Makefile`, `tests/design/`, `docs/DESIGN.md`
- Fits one pull request (delivered together with `#8905`, which modifies the same files).

## Feasibility
Confirmed against `gethomepage/homepage` v2.9.1 (the image deployed in `dan-petty/homelab/k8s/startpage/deployment.yaml`):
- `tailwind.config.js:6` configures `darkMode: "class"`.
- `src/utils/contexts/theme.jsx:20-26` toggles `light` and `dark` classes on `window.document.documentElement` (`html.dark`).
- `src/styles/globals.css:25-31`, `src/components/services/item.jsx`, `src/components/bookmarks/item.jsx`, `src/components/services/group.jsx`, and `src/components/services/kubernetes-status.jsx` define the selectors used by the map.
- `https://gethomepage.dev/configs/custom-css-js/` returns HTTP 200 and documents mounting `custom.css` into Homepage's config directory.

## Existing Tool Considered
Style Dictionary (Apache-2.0, already pinned in `package-lock.json`) with its built-in `css/variables` format and `selector` option (ADR 0024). Homepage's built-in `custom.css` mechanism is used directly with no custom build script or patched container image.
