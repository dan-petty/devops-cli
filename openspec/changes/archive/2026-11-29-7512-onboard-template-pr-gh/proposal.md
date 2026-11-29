# Proposal: #7512

## Why
The template pull request rows (`src/devops_cli/github/onboard/template_pr.py`) currently poll `/commits/<head>/check-runs` in a sleep loop (`_wait_for_checks`, `_read_checks`) and send raw GraphQL `mergeStateStatus`, `enablePullRequestAutoMerge`, and `mergePullRequest` mutations through `_AUTO_MERGE_MUTATION`, `_MERGE_MUTATION`, and `_MERGE_STATE_QUERY`. Replacing those custom pollers and GraphQL mutations with `gh pr checks` (`--watch --interval 15`, then `read_pr_checks` with `--json name,state,bucket,workflow,link`) and `gh pr merge <n> --repo <repo> --auto --squash --match-head-commit <sha>` delegates check waiting and head-matched auto-merge/merge directly to `gh`.

## What Changes
- **REMOVE** `_read_checks`, `_wait_for_checks`, `_AUTO_MERGE_MUTATION`, `_MERGE_MUTATION`, `_MERGE_STATE_QUERY`, `_MERGEABLE_NOW`, and the `pull-auto-merge` route from `template_pr.py` and `routes.py`.
- **CHANGE** Row 9 (`template_row`) in `template_pr.py` to wait on confirmed runs with `gh pr checks <number> --repo <repo> --watch --interval 15` (timeout `_CHECKS_WAIT_SECONDS`, exit 124 mapped to `RowState.WAITING`) and read every check with `read_pr_checks(number, repo)` (no `--required`), mapping `fail`/`cancel` to `RowState.FAILED`, `pending`/`no checks reported` to `RowState.WAITING`, and `pass`/`skipping` to `RowState.APPLIED`/`RowState.WAITING` while passing `SUCCESS` (`successful_checks`) and `SKIPPED` (`skipped_checks`) names to Row 10.
- **CHANGE** Row 11 (`ready_row`) and `routes.py` to keep `pull-ready` (`markPullRequestReadyForReview`) and replace `pull-auto-merge` with `pull-merge` (`RUN gh pr merge {pull}`), executing `gh pr merge <number> --repo <repo> --auto --squash --match-head-commit <sha>` only with `--confirm` and recording `RUN gh pr merge <number>` in `--plan`.
- **UPDATE** `READS` in `routes.py`, `openspec/specs/repos-onboard/spec.md`, `tests/support/github_repository.py`, `tests/github/onboard/test_onboard_routes.py`, and `tests/github/onboard/test_onboard_rows.py`.

## Capabilities

### Modified Capabilities
- `repos-onboard`: Wait for and read template PR checks with `gh pr checks`, record `successful_checks`/`skipped_checks` for Row 10, and merge with `gh pr merge --auto --squash --match-head-commit` via the `pull-merge` route.

## Impact
- `src/devops_cli/github/onboard/template_pr.py`, `src/devops_cli/github/onboard/routes.py`
- `openspec/specs/repos-onboard/spec.md`
- `tests/support/github_repository.py`, `tests/github/onboard/test_onboard_rows.py`, `tests/github/onboard/test_onboard_routes.py`

## Feasibility
Confirmed: `src/devops_cli/github/check_verdict.py` already provides `read_pr_checks(number, repo)` returning `CheckVerdictSummary` with `bucket`, uppercase/lowercase `state`, and `no checks reported` handling; `run_gh` maps `subprocess.TimeoutExpired` to exit code `124` with `"GitHub API command timed out after <timeout> seconds"`; `RouteWriter.run` supports `RUN` routes that record into plans without running under `--plan`.

## Existing Tool Considered
GitHub CLI (`gh`, MIT, v2.106.0) covers waiting for PR checks (`gh pr checks --watch`), listing every check as JSON (`read_pr_checks` using `gh pr checks --json name,state,bucket,workflow,link`), and head-checked auto-merge (`gh pr merge --auto --squash --match-head-commit`). Only the onboard `RowState`/`RowContext` adapter and `pull-merge` route mapping remain internal code.
