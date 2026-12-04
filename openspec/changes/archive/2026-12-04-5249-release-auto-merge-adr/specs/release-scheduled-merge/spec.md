# release-scheduled-merge Delta Specification

## MODIFIED Requirements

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

### Requirement: The pull request must be a release pull request of the release App
`devops_cli.release.merge_candidate` SHALL pick a pull request only when it is open and not a draft, its author is the release App, its head is a `release-please--branches--main` branch of the same repository, its base is `main`, its title is `chore(main): release <version>` with a version that parses, and it has the label `autorelease: pending` and not `hold-release`, without refusing on running checks or mergeability state.

#### Scenario: One guard fails
- **WHEN** a pull request fails exactly one of these static guards
- **THEN** `refusals` returns one reason that names the guard

## REMOVED Requirements

### Requirement: The checks must pass
**Reason**: Under owner decision 1 (#5249), `release-merge.yml` arms `gh pr merge --auto --squash --match-head-commit` after static guards so GitHub's `main` ruleset required checks gate merge instead of failing `merge_candidate` while checks still run.
**Migration**: Required checks `Static Analysis`, `Tests & Coverage`, and `Semantic PR title` enforce merge readiness on GitHub, backed by the non-skip workflow contract in `tests/invariants/test_workflow_contracts.py`.

## ADDED Requirements

### Requirement: Required pull request checks never skip
The three checks required by the `main` ruleset (`Static Analysis`, `Tests & Coverage`, and `Semantic PR title`) SHALL trigger on `pull_request` for `main` without any `if` condition that skips pull requests or `release-please--*` branches.

#### Scenario: Required jobs run on every pull request
- **WHEN** `tests/invariants/test_workflow_contracts.py` inspects `.github/workflows/ci.yml` and `.github/workflows/pr-checks.yml`
- **THEN** `Static Analysis`, `Tests & Coverage`, and `Semantic PR title` each exist and cannot skip on `pull_request`
