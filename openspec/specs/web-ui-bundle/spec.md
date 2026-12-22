# web-ui-bundle Specification

## Purpose

The packaged web UI bundle of git is the build of its sources with the packages of the lock file. A check on each pull request that changes an input of the bundle proves it, and the bundle holds no code of an element that no page holds.

## Requirements

### Requirement: Bundle matches build
The UI bundle of git under `src/devops_cli/roadmap/project_review/assets/ui/` SHALL be the output of `make web-ui` with the packages of `package-lock.json` of git.

#### Scenario: Rebuild leaves no diff
- **WHEN** `npm ci --ignore-scripts` and `make web-ui` run at the commit
- **THEN** `git diff --exit-code -- src/devops_cli/roadmap/project_review/assets/ui/` exits 0.

### Requirement: Check fails on stale bundle
`make web-ui-check` SHALL build the bundle and SHALL fail when the build changes, adds or deletes a file under `src/devops_cli/roadmap/project_review/assets/ui/`.

#### Scenario: Stale bundle fails check
- **WHEN** `make web-ui-check` runs on a commit where `make web-ui` changes a file under `src/devops_cli/roadmap/project_review/assets/ui/`
- **THEN** `make web-ui-check` exits non-zero, lists the changed file and prints `make web-ui`.

#### Scenario: New build output fails check
- **WHEN** `make web-ui-check` runs and the build writes a file that git does not hold
- **THEN** `make web-ui-check` exits non-zero and lists the new file.

#### Scenario: Deleted bundle file fails check
- **WHEN** `make web-ui-check` runs and the build deletes a file of the bundle folder that git holds
- **THEN** `make web-ui-check` exits non-zero and lists the deleted file.

#### Scenario: Equal bundle passes check
- **WHEN** `make web-ui-check` runs on a commit where the bundle of git is the build
- **THEN** `make web-ui-check` exits 0.

### Requirement: CI runs the bundle check
The workflow `.github/workflows/web-ui-bundle.yml` SHALL run `npm ci --ignore-scripts` and `make web-ui-check` in the devtools image on each pull request into `main` that changes an input of the bundle: a file of `web/`, `package.json`, `package-lock.json`, a token CSS file that `web/src/styles.css` imports, the bundle folder, the `Makefile` or the workflow file.

#### Scenario: Workflow syntax passes
- **WHEN** `uv run pre-commit run actionlint --hook-stage manual --all-files` runs
- **THEN** actionlint exits 0.

#### Scenario: Workflow audit passes
- **WHEN** `uv run pre-commit run zizmor --hook-stage manual --all-files` runs
- **THEN** zizmor exits 0.

### Requirement: Renovate PR gets build instruction
When a Renovate pull request updates a package of the bundle and does not hold the new bundle, the check SHALL fail and SHALL name `npm ci --ignore-scripts` and `make web-ui`.

#### Scenario: Dependency update without bundle
- **WHEN** `make web-ui-check` runs after a package update that changes the bundle
- **THEN** `make web-ui-check` exits non-zero and prints `make web-ui`.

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
