# Proposal: #10939

## Why
The packaged UI bundle of #10939 is older than its sources. `package-lock.json` holds Vue 3.5.48, and `devops-ui.iife.js` of git holds Vue 3.5.47. No workflow and no hook compares the bundle with a build. Thus an update of a package of the bundle does not reach the reports, the content-store indexes and the sites of the Vue renderer. A pull request that changes `web/src/` and builds the bundle also gets the package update in its diff.

## What Changes
- The target `make web-ui-check` builds the bundle and fails when a file of `src/devops_cli/roadmap/project_review/assets/ui/` is not the build. Its message names `npm ci --ignore-scripts` and `make web-ui`.
- The workflow `.github/workflows/web-ui-bundle.yml` runs the target in the devtools image on each pull request into `main` that changes an input of the bundle.
- The bundle of git is the build with the packages of `package-lock.json`.
- `web/src/main.ts` loses the block of `hydrateDocsPage` that reads `docs-page-data`, the block of `hydrateReviewPage` that mounts `devops-openui-slot`, the import that only these blocks read, and 3 type fields that no code reads. The component `web/src/components/OpenUiExecutiveSlot.vue` goes with them.
- `web/src/styles.css` loses the rules of `.docs-shell`, `.docs-grid`, `.docs-sidebar` and `.docs-prose`.
- `docs/SDLC.md` and `CONTRIBUTING.md` name the check and the step for a Renovate pull request.

The script and the stylesheet that each page loads change, and a new check can fail a pull request, so the change has a spec delta. The change fits one pull request.

Internal code that the change deletes: 2 blocks, 1 import and 3 type fields of `web/src/main.ts` (41 lines), the component `OpenUiExecutiveSlot.vue` (59 lines), and 19 rule blocks of `web/src/styles.css` with their heading comment (119 lines).

## Capabilities
- `web-ui-bundle` (new): the bundle of git equals its build, the check that proves it, and the dead code that the build no longer holds.

## Impact
Each page that loads the bundle runs Vue 3.5.48. A pull request that changes an input of the bundle shows the check `UI Bundle`. A Renovate pull request that updates a package of the bundle fails this check until its branch holds the new bundle. The check is not a required check, so GitHub auto-merge does not wait for it.

## Feasibility
- The stale bundle: at `origin/main` (e3179526b), `npm ci --ignore-scripts` and `make web-ui` (Vite 8.4.5, Node 24.24.0) change `devops-ui.iife.js` only: `1 file changed, 53 insertions(+), 42 deletions(-)`. `grep -o '=\`3\.5\.[0-9]*\`'` gives `3.5.47` for the file of git and `3.5.48` for the build. `devops-ui.css` does not change.
- The build is deterministic: two builds in one checkout and one build in a `git archive` copy at another path with a new `npm ci` give the same SHA-256 for the two files.
- No check exists: `rg -n "web-ui|review-assets" .github/workflows .pre-commit-config.yaml` finds no line.
- The dead blocks: `rg "devops-openui-slot|docs-page-data"` over `src/` finds a line only in the bundle. No template and no page builder writes the element or the script.
- The dead rules: `rg "docs-shell|docs-grid|docs-sidebar|docs-prose"` over `src/` finds a line only in the bundle stylesheet.
- The inputs of the bundle outside `web/`: `web/src/styles.css:6-9` imports 4 token CSS files of `src/devops_cli/design/`. The `@source` lines `web/src/styles.css:10-12` resolve under `web/src/` and match no folder, so they add no input.
- The devtools image holds Node and npm and does not hold the packages of the bundle: `npm/package.json` of dan-petty/devtools lists 7 tools, and none of them is Vite, Vue, Tailwind CSS, Hummingbird or OpenUI.
- Renovate: the instance of the environment repository allows one repository command, `@devcontainers/cli upgrade` (`allowedCommands` of its `k8s/renovate/values.yaml`). The shared preset `renovate/base.json` holds no `postUpgradeTasks`.
- The required checks of the ruleset `main` are `OpenSpec`, `Semantic PR title`, `Static Analysis` and `Tests & Coverage` (`devops gh api repos/dan-petty/devops-cli/rulesets/<id>`).

## Existing Tool Considered
- git: `git diff --exit-code` after the build is the standard form, and the job `Design Tokens` uses it. The change adds no comparison code.
- Vite (in use, ADR 0075) builds the bundle. npm (`npm ci --ignore-scripts`) installs the packages of the lock file.
- The alternatives check of the issue (2026-12-21) found no open tool that replaces a build and a diff.
- Renovate `postUpgradeTasks` can build the bundle in the update branch. The design records why this change does not use it.
