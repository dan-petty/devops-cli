## MODIFIED Requirements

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

## ADDED Requirements

### Requirement: The job Tests on Main reads the release files with gh api
The step `Check Release Pull Request Files` SHALL read the compare of the base branch and the head commit with `gh api`. It SHALL give the `files` list to `release_files` as a JSON file. The step SHALL fail when `gh api` fails.

#### Scenario: The read gives a list
- **WHEN** `gh api` ends with no error.
- **THEN** The step starts `release_files` with the number of the pull request and the file that holds the output of `gh api`.

#### Scenario: The read fails
- **WHEN** `gh api` ends with an error in the step `Check Release Pull Request Files`.
- **THEN** The step fails and does not start `release_files`.
