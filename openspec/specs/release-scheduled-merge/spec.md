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
The command `python -m devops_cli.release.release_files` SHALL read the changed files of the pull request from the JSON file that `--files` names, and SHALL send no network request. That file holds the `files` list of the GitHub compare of the base branch and the head commit. The command SHALL exit 1 with one reason for each path that `RELEASE_FILES` does not hold or whose status is not `modified`. It SHALL exit 0 when every path is a release file with the status `modified`.

#### Scenario: The command refuses a source file
- **WHEN** The list holds only `src/devops_cli/main.py`.
- **THEN** `check_release_files` exits 1 and writes the reason that names `src/devops_cli/main.py`.

#### Scenario: The command refuses a renamed file
- **WHEN** The list holds `uv.lock` with the status `renamed` and the previous name `old.lock`.
- **THEN** `check_release_files` exits 1 and writes one reason for `uv.lock` and one reason for `old.lock`.

#### Scenario: A clean release pull request
- **WHEN** The list holds only `.release-please-manifest.json`, `CHANGELOG.md`, `pyproject.toml` and `uv.lock`, each with the status `modified`.
- **THEN** `check_release_files` exits 0 and writes the line that names the pull request as allowed.

#### Scenario: A failed read of GitHub
- **WHEN** The read of GitHub gives no list, so the file is missing, is not JSON or does not hold a list of changed files.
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

### Requirement: The job Tests on Main reads the release files with gh api
The step `Check Release Pull Request Files` SHALL read the compare of the base branch and the head commit with `gh api`. It SHALL give the `files` list to `release_files` as a JSON file. The step SHALL fail when `gh api` fails.

#### Scenario: The read gives a list
- **WHEN** `gh api` ends with no error.
- **THEN** The step starts `release_files` with the number of the pull request and the file that holds the output of `gh api`.

#### Scenario: The read fails
- **WHEN** `gh api` ends with an error in the step `Check Release Pull Request Files`.
- **THEN** The step fails and does not start `release_files`.
