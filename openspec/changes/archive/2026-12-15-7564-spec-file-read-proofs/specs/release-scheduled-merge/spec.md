## MODIFIED Requirements

### Requirement: The files of the guard are the files that release-please writes
`RELEASE_FILES` SHALL equal the manifest, `CHANGELOG.md`, `pyproject.toml` and the extra files that `release-please-config.json` names.

#### Scenario: The guard follows the configuration
- **WHEN** `uv run pre-commit run actionlint --all-files --hook-stage manual` runs on `.github/workflows/release-merge.yml`
- **THEN** its extra files and the files above are exactly `RELEASE_FILES`

### Requirement: A person holds a release with a label, and the rule is documented
`.github/labels.yml` SHALL declare `hold-release` describing that the release workflow keeps auto-merge off. `RELEASE_CYCLE.md` SHALL document setting `hold-release`, disabling auto-merge once, and removing `hold-release` to resume automatic releases.

#### Scenario: The label and the procedure
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs
- **THEN** `hold-release` is declared and `RELEASE_CYCLE.md` documents the `hold-release` and **Disable auto-merge** procedure without naming `release-merge.yml`
