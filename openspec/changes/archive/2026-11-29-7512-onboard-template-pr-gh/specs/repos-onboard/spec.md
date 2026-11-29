## MODIFIED Requirements

### Requirement: The command starts the merge of the template pull request
After the checks of the template pull request pass, row 11 SHALL mark it ready with `markPullRequestReadyForReview` and merge it via the `pull-merge` route using `gh pr merge <number> --repo <repo> --auto --squash --match-head-commit <sha>`. When the head of the pull request is not the head that the checks ran on, the row SHALL be `waiting` and SHALL send no write or merge command.

#### Scenario: A pull request with nothing to wait for
- **WHEN** the checks of head `abc123` pass and `--confirm` reaches row 11
- **THEN** the row marks the pull request ready with `markPullRequestReadyForReview`, runs `gh pr merge <number> --repo <repo> --auto --squash --match-head-commit abc123`, and sends no `enablePullRequestAutoMerge` or `mergePullRequest` mutation

#### Scenario: A head that moves after its checks
- **WHEN** a commit reaches the template branch after the run reads the checks of its head
- **THEN** row 11 is `waiting`, and no `gh pr merge` command is started

#### Scenario: A plan of a repository whose checks passed
- **WHEN** `--plan` runs on a repository whose template pull request passed its checks
- **THEN** the recorded writes hold `RUN gh pr merge <number>`, and the process fake sees no `gh pr merge` call

## ADDED Requirements

### Requirement: Wait for and read template PR checks with gh
Row 9 SHALL wait on confirmed runs with `gh pr checks <number> --repo <repo> --watch --interval 15` (timeout `_CHECKS_WAIT_SECONDS`) and read all checks with `gh pr checks <number> --repo <repo> --json name,state,bucket,workflow,link` without `--required`.

#### Scenario: A confirmed run waits and reads every check
- **WHEN** `gh pr checks <number> --repo <repo> --watch --interval 15` exits 0 and `gh pr checks --json` returns checks
- **THEN** the recorded processes contain the `--watch` call followed by the `--json` call

#### Scenario: A non-required check fails
- **WHEN** `gh pr checks --json` reports `Trivy` with bucket `fail`
- **THEN** row 9 is `failed` naming `Trivy` and no `gh pr merge` call starts

#### Scenario: Watch timeout or pending or no checks leaves row 9 waiting
- **WHEN** `gh pr checks --watch` exits 124, or `--json` returns bucket `pending`, or `--json` exits 1 with `no checks reported`
- **THEN** row 9 is `waiting` and no `gh pr merge` call starts

#### Scenario: Successful and skipped names reach row 10
- **WHEN** `gh pr checks --json` lists `K8s` with state `SKIPPED` and `Lint` with state `SUCCESS` under `--confirm`
- **THEN** the ruleset of row 10 requires `Lint` and not `K8s`

### Requirement: Legacy poll helpers and GraphQL merge mutations are removed
`src/devops_cli/github/onboard/template_pr.py` SHALL remove `_read_checks`, `_wait_for_checks`, `_AUTO_MERGE_MUTATION`, `_MERGE_MUTATION`, `_MERGE_STATE_QUERY`, and `_MERGEABLE_NOW`, and `ROUTES` in `src/devops_cli/github/onboard/routes.py` SHALL hold `pull-merge` and no `enablePullRequestAutoMerge` or `mergePullRequest` route while keeping `pull-ready`.

#### Scenario: Legacy names and routes are absent
- **WHEN** a test inspects `template_pr` and `ROUTES`
- **THEN** none of the removed symbols exist, `pull-merge` is in `ROUTES`, and `pull-ready` names `markPullRequestReadyForReview`
