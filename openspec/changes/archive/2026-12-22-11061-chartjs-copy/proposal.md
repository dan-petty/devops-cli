# Proposal: #11061

## Why
An update of `chart.js` in `package.json` can merge while the product ships the old file. The packaged file is a copy that only `make review-assets` wrote, and no check ran that target. The version in the published path was a second constant that a person kept by hand.

## What Changes
- `make web-ui` also copies `chart.umd.min.js` from the installed package and writes the version of that package to `assets/vendor/chart.js.version`. The target `review-assets` goes, because `make web-ui` does all its work.
- `make web-ui-check` compares the whole folder `src/devops_cli/roadmap/project_review/assets/` with git. The step `Check the Packaged UI Bundle` of the required check `Semantic PR title` thus fails for a stale copy also.
- `assets.py` reads `CHART_JS_VERSION` from the file that the target writes.
- The bundle rule of `.github/renovate.json` gives `chart.js` the prefix `fix(deps):`.

The packaged files and the published path stay as they are for Chart.js 4.6.3.

## Capabilities
- `web-ui-bundle` (modified): the check covers the Chart.js copy and its version.
- `release-concurrency-and-renovate` (modified): the prefix rule covers `chart.js`.

## Impact
A Renovate update of `chart.js` needs the same one step as an update of the bundle: run `make web-ui` on its branch and commit the folder `assets/`. Each such update makes a patch release.

## Feasibility
- With the pin and the lock file at 4.6.2, `make web-ui-check` of commit 9e8c38a17 exits 0, and `CHART_JS_VERSION` stays `4.6.3`. The premise is correct.
- With this change the same state exits 2 and lists `vendor/chart.umd.min.js` and `vendor/chart.js.version`. After `make web-ui`, the check exits 0 and the path is `vendor/chart.js/4.6.2/chart.umd.min.js`.

## Existing Tool Considered
- `npm ci`, `cp`, `node -p` and `git diff --exit-code` do the work in the target that exists. The change adds no script and no install.
