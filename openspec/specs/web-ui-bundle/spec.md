# web-ui-bundle Specification

## Purpose

The packaged web UI bundle of git is the build of its sources with the packages of the lock file. A step of a required check proves it on each pull request, and the bundle holds no code of an element that no page holds.

## Requirements

### Requirement: Bundle matches build
The UI bundle of git under `src/devops_cli/roadmap/project_review/assets/ui/` SHALL be the output of `make web-ui` with the packages of `package-lock.json` of git.

#### Scenario: Rebuild leaves no diff
- **WHEN** `npm ci --ignore-scripts` and `make web-ui` run at the commit
- **THEN** `git diff --exit-code -- src/devops_cli/roadmap/project_review/assets/ui/` exits 0.

### Requirement: Check fails on stale bundle
`make web-ui-check` SHALL run `make web-ui` and SHALL fail when the build changes, adds or deletes a file under `src/devops_cli/roadmap/project_review/assets/`.

#### Scenario: Stale bundle fails check
- **WHEN** `make web-ui-check` runs on a commit where `make web-ui` changes a file under `src/devops_cli/roadmap/project_review/assets/`
- **THEN** `make web-ui-check` exits non-zero, lists the changed file and prints `make web-ui`.

#### Scenario: New build output fails check
- **WHEN** `make web-ui-check` runs and the build writes a file that git does not hold
- **THEN** `make web-ui-check` exits non-zero and lists the new file.

#### Scenario: Deleted bundle file fails check
- **WHEN** `make web-ui-check` runs and the build deletes a file of the bundle folder that git holds
- **THEN** `make web-ui-check` exits non-zero and lists the deleted file.

#### Scenario: Equal bundle passes check
- **WHEN** `make web-ui-check` runs on a commit where the assets of git are the build
- **THEN** `make web-ui-check` exits 0.

### Requirement: CI runs the bundle check
The job of the required check `Semantic PR title` in `.github/workflows/pr-checks.yml` SHALL run `make web-ui-check` on each pull request into `main`, after its `npm ci --ignore-scripts` step. The step SHALL have no condition, no `continue-on-error` and no path filter. On a failure it SHALL write an annotation that names the bundle and `make web-ui`. No other workflow SHALL run the bundle check.

#### Scenario: Workflow syntax passes
- **WHEN** `uv run pre-commit run actionlint --hook-stage manual --all-files` runs
- **THEN** actionlint exits 0.

#### Scenario: Workflow audit passes
- **WHEN** `uv run pre-commit run zizmor --hook-stage manual --all-files` runs
- **THEN** zizmor exits 0.

#### Scenario: Required job holds the bundle step
- **WHEN** `uv run pytest tests/invariants/test_workflow_contracts.py -k bundle` runs
- **THEN** it passes: one step of `semantic-title` runs `make web-ui-check` after the install, with no `if` and no `continue-on-error`.
- **AND** the trigger has no path filter, and `.github/workflows/web-ui-bundle.yml` does not exist.

#### Scenario: Stale bundle fails the required check
- **WHEN** a pull request into `main` holds a file of the bundle folder that is not the build
- **THEN** a live run of the check `Semantic PR title` fails at the step `Check the Packaged UI Bundle`, and the run shows the annotation with `make web-ui`.

#### Scenario: Equal bundle passes the required check
- **WHEN** a pull request into `main` holds the bundle that is the build, and its title is correct
- **THEN** a live run of the check `Semantic PR title` passes, and the step `Check the Packaged UI Bundle` ran.

### Requirement: Renovate PR gets build instruction
When a Renovate pull request updates a package of the bundle and does not hold the new bundle, the required check `Semantic PR title` SHALL fail. Its output SHALL name `npm ci --ignore-scripts` and `make web-ui`. GitHub auto-merge then does not merge the pull request. `.github/renovate.json` SHALL hold no rule that turns off auto-merge for these packages.

#### Scenario: Dependency update without bundle
- **WHEN** `make web-ui-check` runs after a package update that changes the bundle
- **THEN** `make web-ui-check` exits non-zero and prints `make web-ui`.

#### Scenario: Auto-merge stays on
- **WHEN** `uv run pytest tests/invariants/test_workflow_contracts.py -k renovate` runs
- **THEN** it passes: no rule of `.github/renovate.json` sets `automerge` or `platformAutomerge` to false.

### Requirement: Dead main.ts blocks removed
The source of `web/src/main.ts` SHALL contain no block that reads `docs-page-data` and no block that hydrates `devops-openui-slot`. `web/src/` SHALL hold no component `OpenUiExecutiveSlot`, which only these blocks mounted.

#### Scenario: Dead blocks absent
- **WHEN** `git grep -n -e docs-page-data -e devops-openui-slot -- web/src/main.ts src/devops_cli/roadmap/project_review/assets/ui` runs
- **THEN** it finds no line.

#### Scenario: Dead component absent
- **WHEN** `git grep -n OpenUiExecutiveSlot -- web/src src/devops_cli/roadmap/project_review/assets/ui` runs
- **THEN** it finds no line.

### Requirement: Dead CSS rules removed
The source of `web/src/styles.css` SHALL contain no rule for `.docs-shell`, `.docs-grid`, `.docs-sidebar` or `.docs-prose`.

#### Scenario: Dead CSS rules absent
- **WHEN** `git grep -n -e docs-shell -e docs-grid -e docs-sidebar -e docs-prose -- web/src/styles.css src/devops_cli/roadmap/project_review/assets/ui` runs
- **THEN** it finds no line.

### Requirement: Renovate branch needs only the build
A run of `make web-ui` SHALL be the one step that a Renovate update of `chart.js` or of a package of the bundle needs. The commit on the `renovate/*` branch SHALL change only files under `src/devops_cli/roadmap/project_review/assets/`. An update that also needs a change of `web/` SHALL get its own pull request.

#### Scenario: Title needs no step
- **WHEN** Renovate opens a pull request for `chart.js` or a package of the bundle, and an agent commits the output of `make web-ui` to its branch
- **THEN** the check `Semantic PR title` passes with the title that Renovate wrote, and the merge commit has the type `fix`.

### Requirement: Chart.js copy matches installed package
`make web-ui` SHALL copy `chart.umd.min.js` of the installed `chart.js` package to `src/devops_cli/roadmap/project_review/assets/vendor/` and SHALL write the version of that package to `vendor/chart.js.version`. The published path `vendor/chart.js/<version>/chart.umd.min.js` SHALL take its version from that file, and no other file under `src/` SHALL hold a version of Chart.js that a person keeps.

#### Scenario: Changed pin with the old copy fails check
- **WHEN** `package.json` and `package-lock.json` pin another version of `chart.js`, and `npm ci --ignore-scripts` and `make web-ui-check` run with the old copy in git
- **THEN** `make web-ui-check` exits non-zero, lists `vendor/chart.umd.min.js` and `vendor/chart.js.version`, and prints `make web-ui`.

#### Scenario: Written copy passes check
- **WHEN** the output of `make web-ui` is in git, and `make web-ui-check` runs again
- **THEN** `make web-ui-check` exits 0, and `CHART_JS_REL_PATH` holds the version of the pin.
