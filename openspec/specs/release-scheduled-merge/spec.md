# release-scheduled-merge Specification

## Purpose
When the release pull request of release-please merges by itself on a schedule: every 6 hours the workflow `release-merge.yml` picks the pull request that passes every guard and squash-merges it with the release App token, and a person can hold it with a label.

## Requirements

### Requirement: The workflow runs every 6 hours with read-only permissions
`.github/workflows/release-merge.yml` SHALL run on `cron: "0 */6 * * *"` and on `workflow_dispatch` and on no other event. It SHALL have one job, the concurrency group `release-merge` without cancellation, no workflow-level permission, and the job permissions `contents: read` and `pull-requests: read` without `checks: read`.

#### Scenario: The trigger and the permissions
- **WHEN** `.github/workflows/release-merge.yml` is read
- **THEN** the triggers are the schedule `0 */6 * * *` and `workflow_dispatch`, the permissions are `contents: read` and `pull-requests: read`, and the group is `release-merge`

### Requirement: The pick reads and the merge step merges the picked commit
The step `Pick the Release Pull Request` SHALL run `python -m devops_cli.release.merge_candidate` with `GITHUB_TOKEN`. The step `Merge the Release Pull Request` SHALL run only when the pick printed a number, and SHALL run `gh pr merge "$NUMBER" --repo "$REPOSITORY" --auto --squash --match-head-commit "$HEAD_SHA"`.

#### Scenario: The merge step
- **WHEN** `.github/workflows/release-merge.yml` is read
- **THEN** the merge step has the condition `steps.pick.outputs.number != ''` and arms auto-merge with `--auto --squash --match-head-commit "$HEAD_SHA"`

### Requirement: Only the merge step gets the release App token
The step `Mint the Release App Token` SHALL ask for `contents: write` and `pull-requests: write` only. Only the step `Merge the Release Pull Request` SHALL read the token. No `run` script SHALL hold an expression, and no step SHALL push a branch or a tag, edit a pull request or make a release.

#### Scenario: The token reaches one step
- **WHEN** `.github/workflows/release-merge.yml` is read
- **THEN** the mint step has exactly those two permissions, the pick step has no reference to the token, the merge step has `GH_TOKEN: ${{ steps.app.outputs.token }}`, and no script holds `${{`

### Requirement: The pull request must be a release pull request of the release App
`devops_cli.release.merge_candidate` SHALL pick a pull request only when it is open and not a draft, its author is the release App, its head is a `release-please--branches--main` branch of the same repository, its base is `main`, its title is `chore(main): release <version>` with a version that parses, and it has the label `autorelease: pending` and not `hold-release`, without refusing on running checks or mergeability state.

#### Scenario: One guard fails
- **WHEN** a pull request fails exactly one of these static guards
- **THEN** `refusals` returns one reason that names the guard

### Requirement: The pull request must change only the files that release-please writes
It SHALL pick a pull request only when every file it changes is `.release-please-manifest.json`, `CHANGELOG.md`, `pyproject.toml` or `uv.lock` with the status `modified`. A file that is added, removed or renamed, or any other path, SHALL refuse the merge.

#### Scenario: A source file in the pull request
- **WHEN** the pull request changes `src/devops_cli/main.py` besides `CHANGELOG.md`
- **THEN** `refusals` returns one reason that names the path

### Requirement: A run picks at most one pull request and a failed read fails the run
It SHALL pick the lowest-numbered pull request that passes and no other. `main` SHALL print `number=<n>` and `sha=<head commit>` on standard output for a pick and nothing there otherwise. When GitHub cannot be read, `main` SHALL exit with status 1.

#### Scenario: Two release pull requests
- **WHEN** two pull requests with the label pass every guard
- **THEN** the pick returns the lower number and does not read the other

#### Scenario: A failed read is not a refusal
- **WHEN** GitHub answers a read with an error
- **THEN** `main` exits with status 1 and prints nothing on standard output

### Requirement: The files of the guard are the files that release-please writes
`RELEASE_FILES` SHALL equal the manifest, `CHANGELOG.md`, `pyproject.toml` and the extra files that `release-please-config.json` names.

#### Scenario: The guard follows the configuration
- **WHEN** `release-please-config.json` is read
- **THEN** its extra files and the files above are exactly `RELEASE_FILES`

### Requirement: A person holds a release with a label, and the rule is documented
`.github/labels.yml` SHALL declare `hold-release`. `RELEASE_CYCLE.md` SHALL name `release-merge.yml`, the cadence of 6 hours, `hold-release` and how to disable the workflow.

#### Scenario: The label and the procedure
- **WHEN** `.github/labels.yml` and `RELEASE_CYCLE.md` are read
- **THEN** the label is declared and the procedure names the workflow, the cadence, the label and **Disable workflow**

### Requirement: The pick reads the files from the compare of the base branch
It SHALL read the files of a pull request from the compare of its base branch and its head commit, the diff that the squash merge applies. It MUST NOT read the pulls files list, because GitHub can keep a stale `base.sha` after the merge base moved, and then that list holds files of `main`.

#### Scenario: A stale base sha
- **WHEN** the payload `base.sha` of a release pull request is not the merge base, and its pulls files list holds a file of `main` beside the release files
- **THEN** the pick reads the compare of `main` and the head commit, sends no pulls files request, and picks the pull request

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
The three checks required by the `main` ruleset (`Static Analysis`, `Tests & Coverage`, and `Semantic PR title`) SHALL trigger on `pull_request` for `main` without any `if` condition that skips pull requests or `release-please--*` branches.

#### Scenario: Required jobs run on every pull request
- **WHEN** `tests/invariants/test_workflow_contracts.py` inspects `.github/workflows/ci.yml` and `.github/workflows/pr-checks.yml`
- **THEN** `Static Analysis`, `Tests & Coverage`, and `Semantic PR title` each exist and cannot skip on `pull_request`
