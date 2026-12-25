# Proposal

## Why

Two audits read a failed GitHub request as an empty pull-request list and report a pass. `_get_repo_prs` returns `[]` when `gh pr list` fails or its answer is not JSON (`src/devops_cli/commands/gh.py:262-271`), and `_fetch_merged_prs_payload` returns `[]` on the same conditions and when the JSON is not a list (`src/devops_cli/commands/pr.py:2321-2331`). `devops gh label audit` then prints its compliance line and exits 0, and `devops pr hardening-report --fail-on-missing` prints its no-defect line and exits 0. An operator cannot tell a failed read from a clean repository (#11310).

## What Changes

- `_get_repo_prs` raises `GitHubUnreadError` when the `gh pr list` process exits non-zero, when the output is not JSON, or when the decoded answer is not a JSON list. It returns the list only for a valid JSON list.
- `_fetch_merged_prs_payload` raises `GitHubUnreadError` under the same conditions. It returns the list only for a valid JSON list.
- `devops gh label audit` exits 1 and prints the masked GitHub error text on that error, and still exits 0 with its compliance line for a valid empty list `[]`.
- `devops pr hardening-report` and `devops pr hardening-report --fail-on-missing` exit 1 and print the masked GitHub error text on that error, and still exit 0 with their no-defect line for a valid empty list `[]`.
- The change is observable through two commands and their exit status, so it carries spec deltas for `github-labels` and `pr-hardening-audit`.

The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `github-labels`: two requirements are added for the label audit: a failed or non-list pull-request read raises `GitHubUnreadError` and the command exits 1 with the masked error, and a valid empty JSON list still passes.
- `pr-hardening-audit`: two requirements are added for the hardening report: a failed or non-list merged-pull-request read raises `GitHubUnreadError` and the command exits 1 with the masked error, and a valid empty JSON list still reports no defects.

## Impact

- Code: `src/devops_cli/commands/gh.py` and `src/devops_cli/commands/pr.py`.
- Tests: `tests/commands/test_github_milestones.py` and `tests/commands/test_pr_hardening_report.py`.
- Documents: `devops docs generate` refreshes any generated command document if the new error text changes it; hand-written documents need no change.

## Feasibility

**Premise verdict:** holds

The premise was confirmed on `origin/main` at `694b0c907` (release `0.423.5`) with `git grep -n "def _get_repo_prs\|def _fetch_merged_prs_payload" origin/main -- src/devops_cli/commands`, which prints 2 lines: `src/devops_cli/commands/gh.py:262` and `src/devops_cli/commands/pr.py:2321`. A read of both bodies shows that `res.returncode != 0`, empty or non-JSON stdout and, for `_fetch_merged_prs_payload`, a non-list JSON answer all return `[]` (`gh.py:265-271`, `pr.py:2324-2331`). `audit_labels` (`gh.py:405-429`) treats an empty finding list as the compliance line and exit 0, and `_audit_all_defect_prs` (`pr.py:2446-2488`) treats an empty audit list as the no-defect line and exit 0 before `--fail-on-missing` is checked. The commands report a `DevOpsCLIError` through the one exit seam (`src/devops_cli/core/cli.py:593-604`, `src/devops_cli/main.py:143-161`) with its masked message (`src/devops_cli/exceptions/base.py:50-63`).

## Existing Tool Considered

The alternatives check of 2026-12-24 in the issue body records the verdict `none`. No open, maintained tool or library supplies this behavior: the code reads the existing `gh` process result and decodes its JSON, and the fix removes the silent fallback in two project functions. The written cost to build, keep and fix this change until it works is about 10,000 tokens and about 1 hour of elapsed time; a new dependency would add weight for two local checks.

The change deletes the silent `return []` fallbacks in `_get_repo_prs` (`src/devops_cli/commands/gh.py:271`) and `_fetch_merged_prs_payload` (`src/devops_cli/commands/pr.py:2326`, `:2331`). It adds no function and removes no function.
