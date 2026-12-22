## ADDED Requirements

### Requirement: Chart.js copy matches installed package
`make web-ui` SHALL copy `chart.umd.min.js` of the installed `chart.js` package to `src/devops_cli/roadmap/project_review/assets/vendor/` and SHALL write the version of that package to `vendor/chart.js.version`. The published path `vendor/chart.js/<version>/chart.umd.min.js` SHALL take its version from that file, and no other file under `src/` SHALL hold a version of Chart.js that a person keeps.

#### Scenario: Changed pin with the old copy fails check
- **WHEN** `package.json` and `package-lock.json` pin another version of `chart.js`, and `npm ci --ignore-scripts` and `make web-ui-check` run with the old copy in git
- **THEN** `make web-ui-check` exits non-zero, lists `vendor/chart.umd.min.js` and `vendor/chart.js.version`, and prints `make web-ui`.

#### Scenario: Written copy passes check
- **WHEN** the output of `make web-ui` is in git, and `make web-ui-check` runs again
- **THEN** `make web-ui-check` exits 0, and `CHART_JS_REL_PATH` holds the version of the pin.

## MODIFIED Requirements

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

### Requirement: Renovate branch needs only the build
A run of `make web-ui` SHALL be the one step that a Renovate update of `chart.js` or of a package of the bundle needs. The commit on the `renovate/*` branch SHALL change only files under `src/devops_cli/roadmap/project_review/assets/`. An update that also needs a change of `web/` SHALL get its own pull request.

#### Scenario: Title needs no step
- **WHEN** Renovate opens a pull request for `chart.js` or a package of the bundle, and an agent commits the output of `make web-ui` to its branch
- **THEN** the check `Semantic PR title` passes with the title that Renovate wrote, and the merge commit has the type `fix`.
