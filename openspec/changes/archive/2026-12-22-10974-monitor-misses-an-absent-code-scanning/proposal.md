# Proposal

## Why

`devops pr monitor` and `devops pr ready` judge a pull request from the merge-readiness verdict
(`src/devops_cli/github/merge_readiness.py:774-814`) and, in the monitor, from the review gate
(`src/devops_cli/github/pr_monitor.py:507-535`). Neither reads a `code_scanning` rule of the base
branch: the verdict reads the rules only to learn whether they require no check at all, and keeps
the `required_status_checks` contexts alone (`src/devops_cli/github/merge_readiness.py:299-307`,
`src/devops_cli/github/check_verdict.py:360-374`). A pull request that GitHub blocks because a
required code scanning tool has no result for the head is therefore ready to both commands while
every visible check is green (issue #10974, open; the body records pull request #10971, closed, and
its head `61846c8ca`).

The monitor's review gate names an approval of the head commit whenever `resolve_review_decision`
does not return `APPROVED` and `--require-reviews` is on
(`src/devops_cli/github/pr_monitor.py:528-534`), whatever the rules of the base branch require.
The ruleset of `main` sets `required_approving_review_count: 0` (`github/repository.yaml:43`), so
the reason the monitor gave for pull request #10971, closed, was false.

Two reads of the live repository show both sides. `gh api
repos/dan-petty/devops-cli/rules/branches/main` answers a `code_scanning` rule whose
`parameters.code_scanning_tools` names the tool `CodeQL`, and a `pull_request` rule with
`required_approving_review_count: 0`. `gh api
repos/dan-petty/devops-cli/commits/6522c909175327aeaab5dd6ae34917d35afa4d10/check-runs` answers the
check run `CodeQL` of the app `github-advanced-security` beside the Actions jobs `Analyze (python)`
and `Analyze (javascript-typescript)` of the app `github-actions`.

## What Changes

- `read_branch_rules` reads the rules of the base branch once into `BranchRules`: the required
  check names, the `required_approving_review_count` of the `pull_request` rule (0 when the rules
  hold none) and the `tool` of each entry of `code_scanning_tools` of each `code_scanning` rule.
  `read_required_check_names` keeps its signature and delegates to it.
- The verdict reads the rules once and keeps them on `MergeReadiness.branch_rules`;
  `_judge_checks` takes the rules instead of reading them again.
- A new judge `_judge_code_scanning` reads the check runs of the head through the endpoint that
  `_fetch_check_runs_from_rest` already reads (`src/devops_cli/github/check_verdict.py:309-332`)
  and blocks, one blocker per tool, for each required tool whose name holds no check run of the app
  `github-advanced-security`. The blocker names the tool and gives the fix: push a new head, with
  an empty commit or an amended commit, to start the run. A read of the check runs that fails
  blocks as `code_scanning_unread`.
- `BlockerKind` gains `CODE_SCANNING` (monitor exit 2, `pr ready` and `check-readiness` exit 1) and
  `CODE_SCANNING_UNREAD`, which joins `CHECK_FAILURE_KINDS` and `READ_FAILURE_KINDS` as
  `CHECKS_UNREAD` does.
- The monitor's review gate names the review approval only when the rules require at least one
  approval. Rules that cannot be read keep the blocker.
- `devops pr ready` names the absent result before it marks a draft ready, through the verdict, and
  on a pull request that is already ready, through a read of the code scanning blockers that exits
  1.
- `MESSAGES.pr` gains `code_scanning_absent` and `code_scanning_unread`. The docstrings of `pr
  monitor` and `pr ready` state the new blocker and the approval count, and `uv run devops docs
  generate` rewrites `docs/commands/pr.md`.

## Capabilities

Modified: `pr-merge-readiness`, `pr-monitor`.

## Impact

- `src/devops_cli/github/check_verdict.py`, `src/devops_cli/github/merge_readiness.py`,
  `src/devops_cli/github/pr_monitor.py`, `src/devops_cli/github/pr_plans.py`,
  `src/devops_cli/commands/pr.py`, `src/devops_cli/lang/en/messages.py`, `docs/commands/pr.md`.
- `devops pr check-readiness` and `devops pr merge-check` name the absent result too, because the
  blocker is in the verdict (`src/devops_cli/commands/pr.py:1981-1983`). `merge-check` prints it
  under the criterion that reads the blockers of no other criterion
  (`src/devops_cli/github/merge_check.py:149-155`).
- Each verdict reads the rules of the base branch once, and reads the check runs of the head once
  when the rules hold a `code_scanning` rule.
- `tests/github/test_merge_readiness.py:456-467` asserts that the verdict reads no rule. It changes
  to one read of the rules and still no read of the check runs. `tests/commands/test_pr_dry_run.py:225-249`
  asserts `condition="the head reports no check"` on `_branch_rules_request`; it updates with
  `src/devops_cli/github/pr_plans.py:491-501` to match the unconditional read of the rules.
  `tests/commands/test_pr.py:152-156` (`_GitHub.rules`) gains the approval count, and the
  review-gate tests (`tests/commands/test_pr.py:1213-1252`, `tests/commands/test_pr.py:1276-1305`)
  ask for 1.

## Feasibility

**Premise verdict:** holds

The gap is in this checkout at the lines above, the live rules of `main` hold the `code_scanning`
rule for CodeQL and `required_approving_review_count: 0`, and the head of a pull request of this
repository holds the check run `CodeQL` of the app `github-advanced-security`. No merged change
names a code scanning rule or the approval count of the rules.

## Existing Tool Considered

The alternatives check of 2026-12-22 records the verdict `none`: it found no maintained
open-source tool that reads a ruleset `code_scanning` rule with the head check runs and names an
absent CodeQL run as a blocker. `gh pr checks` lists the checks of the head but reads no rule of
the base branch, so it cannot tell an absent required result from a repository that requires none.
The change extends the verdict that both commands already read
(`src/devops_cli/github/merge_readiness.py:774-814`), which already reads the rules of the base
branch and the check runs of the head. No new dependency.

## Dependencies

None.
