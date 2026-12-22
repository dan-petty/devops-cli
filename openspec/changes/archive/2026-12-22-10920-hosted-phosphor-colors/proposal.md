# Proposal: #10920

## Why
The owner set the concept "phosphor session" as the look of each page (#10917). The generated CSS bundles of Argo CD, Gitea and Homepage hold the variables of the phosphor layer, but their maps read none of them (#10920). Thus the three hosted UIs show no color of the layer.

## What Changes
- `src/devops_cli/design/css/hosted/argocd.css`: the open page of the sidebar has `color.phosphor` (text and left border) in place of `color.accent`. Its selector becomes `.sidebar .sidebar__nav-item--active`, with the hover and the focus state, because `.sidebar a` of the same file is stronger than `.sidebar__nav-item--active`.
- `src/devops_cli/design/css/hosted/gitea.css`: the open tab of a tab row has `color.phosphor`. The console of the Actions view and the code view are on `color.screen`, and each console variable of Gitea takes a token.
- `src/devops_cli/design/css/hosted/homepage.css`: the selected tab has `color.phosphor` on `color.surface`.
- `make design-tokens` builds the five bundles of `src/devops_cli/design/hosted/` again from the changed maps.
- `docs/DESIGN.md`: the section "Hosted service UIs" gets the part "Phosphor colors of the hosted maps", with one table row for each of the 9 colors of the layer.
- No config of `design/sd/hosted/` changes. See Feasibility.
- A user who loads a bundle sees other colors, so the change has a spec delta.
- The change deletes no internal code.

## Capabilities
- `design-tokens`: add the requirements of the phosphor variables in the hosted bundles, of the phosphor colors in the hosted maps and of their part in the design spec.

## Impact
- `src/devops_cli/design/css/hosted/argocd.css`, `gitea.css` and `homepage.css`.
- `src/devops_cli/design/hosted/argocd.css`, `argocd-light.css`, `argocd-dark.css`, `gitea.css` and `homepage.css` (build outputs).
- `tests/design/test_hosted.py` and `tests/design/test_contrast.py`.
- `docs/DESIGN.md`.
- dan-petty/homelab holds a copy of `argocd.css` of v0.323.4 and the styles of its start page. dan-petty/homelab#1979 is the open item that replaces them.
- The change fits one pull request.

## Feasibility
- **The variable sets hold the phosphor colors before this change.** Each config of `design/sd/hosted/` has the full token file of its theme as its `source`, so the build of #10917 wrote the variables: `grep -c -- '--color-phosphor:' src/devops_cli/design/hosted/tokens-*.css` gives 1 for each of the 8 files on `origin/main`. `make design-tokens` with the changed maps changes no `tokens-*.css` file. The first requirement of #10920 thus needs a test and no config change.
- **The 9 colors.** The table "Tokens of the layer" of `docs/DESIGN.md` holds 9 tokens with the prefix `color.`: `tests/design/test_hosted.py::test_each_hosted_bundle_holds_each_phosphor_color_of_each_theme` counts them and reads 5 bundles.
- **Argo CD.** `ui/src/app/sidebar/sidebar.tsx:87` of argoproj/argo-cd v3.6.7 gives the open item the class `sidebar__nav-item--active` on an `a` element. `ui/src/app/sidebar/sidebar.scss:117-123` sets its color, also for `:hover` and `:focus`. With the selector of `origin/main`, the browser test gave the open item `#1c1c1a` (`color.fg`) and not the mapped color.
- **Gitea.** `web_src/css/modules/menu.css:404-413` of go-gitea/gitea v28.5.0 gives the open tab `--color-text-dark`, so no theme variable is only for it. The theme files of the branches `release/v1.25`, `release/v1.27` and `main` hold 9 console variables in total and `--color-code-bg`. `web_src/css/features/console.css` and `web_src/js/components/RepoActionView.vue` put the console text on the console backgrounds.
- **Homepage.** `src/components/tab.jsx` of gethomepage/homepage v2.9.1 draws a tab as `button` with `role="tab"` and `aria-selected`.
- **Contrast.** `tests/design/test_contrast.py::test_each_phosphor_pair_of_a_hosted_map_passes_wcag_aa_in_both_themes` reads 12 pairs from the maps. The lowest ratio is 4.67:1 (light `color.fg-muted` on `color.border`).
- **Unverified.** No test loads a bundle in a live Argo CD, Gitea or Homepage. The browser test uses the markup and the rule of each upstream source.
- **The start page of dan-petty/homelab is not Homepage.** dan-petty/homelab#1491 made it a Vue page, so `homepage.css` has no user in that repository. The change keeps the bundle, as #10920 names it.

## Existing Tool Considered
Style Dictionary (Apache-2.0, in use by ADR 0024) builds the variable sets, and the custom CSS option of each UI takes the bundle: `ui.cssurl` of Argo CD, the custom `header.tmpl` of Gitea and `custom.css` of Homepage. The change adds no tool, no proxy that adds CSS, no changed image and no fork. It builds nothing in place of a tool and deletes no internal code.
