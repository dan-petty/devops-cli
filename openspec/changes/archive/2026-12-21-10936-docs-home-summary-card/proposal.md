# Proposal: #10936

## Why
The home page of each site that `devops docs site build --renderer vue` builds shows a card "Executive summary" above the text of the page (#10936). The card holds build data ("resume documentation (0.3.0, commit 9291828) — 4 published pages."), which the footer of the page shows also. The owner reported the card on 2026-12-21 as an odd section of the resume site.

## What Changes
- `src/devops_cli/docs/vue_pages.py`: `_render_page_html` writes no element `devops-openui-slot`, no `summary_text` and no script `docs-page-data`. The parameter `total_pages` goes away, because only the card read it.
- `tests/docs/test_vue_pages.py`: one new test of the home page.

## Capabilities
- Modified: `docs-site`.

## Impact
The home page of each site of the shared Pages workflow starts with the text of `README.md`. The footer keeps the version, the commit and the build time. The project review pages keep their summary cards, because they do not use `_render_page_html`. The change fits one pull request.

The script of the bundle keeps its code that draws the card on a docs page. That code does nothing when the page holds no element `devops-openui-slot`. This change does not build the bundle again: a build from the unchanged source gives other bytes than the file of git, because the lock file has Vue 3.5.48 and the bundle of git holds Vue 3.5.47.

## Feasibility
- `rg -n "devops-openui-slot|docs-page-data" src web/src` finds the element in `src/devops_cli/docs/vue_pages.py`, in the functions `hydrateDocsPage` and `hydrateReviewPage` of `web/src/main.ts` and in the bundle. Only `vue_pages.py` writes the element and the script, and `hydrateDocsPage` reads the script only for the card.
- `https://dan-petty.github.io/resume/` (devops-cli 0.405.0) holds the element and the text "resume documentation (0.3.0, commit 9291828) — 4 published pages."
- The new test fails before the change with the element in the page, and passes after it.

## Existing Tool Considered
No tool is necessary: the change deletes 18 lines of `vue_pages.py` and adds no code.
