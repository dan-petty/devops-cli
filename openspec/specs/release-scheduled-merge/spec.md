# release-scheduled-merge Specification

## Purpose
When the release pull request of release-please merges by itself on a schedule: daily the workflow `release-merge.yml` picks the pull request that passes every guard and squash-merges it with the release App token, and a person can hold it with a label.

## Requirements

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

### Requirement: The release check refuses a file outside the release set
The command `python -m devops_cli.release.release_files` SHALL read the files that the pull request changes from the compare of `main` and its head commit, SHALL exit 1 with one reason for each path that `RELEASE_FILES` does not hold or that the pull request does not modify, and SHALL exit 0 when every path is a release file that the pull request modifies.

#### Scenario: The command refuses a source file
- **WHEN** The compare of `main` and the head commit holds only `src/devops_cli/main.py`.
- **THEN** `check_release_files` exits 1 and writes the reason that names `src/devops_cli/main.py`.

#### Scenario: A clean release pull request
- **WHEN** The compare holds only `.release-please-manifest.json`, `CHANGELOG.md`, `pyproject.toml` and `uv.lock`, each with the status `modified`.
- **THEN** `check_release_files` exits 0 and writes the line that names the pull request as allowed.

#### Scenario: A failed read of GitHub
- **WHEN** The compare read answers an error of the GitHub API.
- **THEN** `check_release_files` exits 1 and writes the reason of the failed read.

### Requirement: The job Tests on Main runs the release check from the base commit
The job `Tests on Main` of `.github/workflows/ci.yml` SHALL check out the base commit of the pull request, SHALL run `python -m devops_cli.release.release_files` before the step that reads the push run of `main`, and SHALL fail when that command exits 1. The changed workflow SHALL pass `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files`.

#### Scenario: The changed workflow passes the validator
- **WHEN** The developer runs `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files` on the changed `.github/workflows/ci.yml`.
- **THEN** The command exits 0 and reports no finding.

### Requirement: Required pull request checks never skip
The four checks required by the `main` ruleset (`Static Analysis`, `OpenSpec`, `Tests & Coverage`, and `Semantic PR title`) SHALL trigger on `pull_request` for `main` without any `if` condition that skips pull requests or `release-please--*` branches.

#### Scenario: Required jobs run on every pull request
- **WHEN** `tests/invariants/test_workflow_contracts.py` inspects `.github/workflows/ci.yml` and `.github/workflows/pr-checks.yml`
- **THEN** `Static Analysis`, `OpenSpec`, `Tests & Coverage`, and `Semantic PR title` each exist and cannot skip on `pull_request`
