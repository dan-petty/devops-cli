# Proposal: #9906

## Why

The review records of a pull request name their lens (`ReviewRecord.lens`, a `Persona`), and
`ReviewRecordsSummary` counts the distinct clean lenses of the head commit in `clean_lenses` and
`clean_lens_count`. #9735 and #9907 shipped this data model. The merge check
(`evaluate_merge_check` in `src/devops_cli/github/merge_check.py`) does not use it. It cannot
require two clean review records from two distinct lenses, and it does not print the lens count
(#9906).

## What Changes

- `MergeReadiness` (`src/devops_cli/github/merge_readiness.py`) gets the field `review_records`.
  `_judge_defects` sets it to the summary that it already reads, so the merge check makes no
  second read.
- `src/devops_cli/github/merge_check.py` gets the criterion `review_lenses`, which passes only
  when `ReviewRecordsSummary.clean_lens_count` is 2 or more. The criterion is the last of the
  criteria. When two clean records come from one lens, the criterion fails and its detail names
  the lens. When the summary is not available, the criterion fails closed with `read_error` set.
- `MergeCheckReport` gets the field `lenses_line`, for example `lenses: devsecops=1 qa=1`,
  `lenses: none` or `lenses: unknown`.
- `devops pr merge-check` (`src/devops_cli/commands/pr.py`) prints `lenses_line` on its own line
  after the criterion lines.
- The help text of `devops pr merge-check` names the new criterion, and `docs/commands/pr.md` and
  `docs/CLI_REFERENCE.md` are regenerated.
- The merge check output is observable, so the change carries a spec delta on
  `pr-merge-readiness`: it modifies the requirement `Read-only merge-check command` and adds the
  requirements of the new criterion and line. No breaking change for a caller of the Python API:
  `evaluate_merge_check` keeps its signature. The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `pr-merge-readiness`: the merge check has the criterion `review_lenses` and prints the line
  `lenses:`, and its single read of the review records serves both the defect verdict and the
  lens criterion.

## Impact

- `src/devops_cli/github/merge_readiness.py`, `src/devops_cli/github/merge_check.py`,
  `src/devops_cli/commands/pr.py`, `tests/github/test_merge_readiness.py`,
  `tests/github/test_merge_check_lenses.py`, `tests/commands/test_pr_merge_check.py`,
  `docs/commands/pr.md`, `docs/CLI_REFERENCE.md`.
- `devops pr merge-check` prints one more line. It exits 1 for a head that has fewer than two
  clean lenses, so a pull request that has no review records fails the merge check.
- No new request: the command keeps one `GET` of the issue comments and no `GET` of the pull
  request through the GitHub session.
- No new dependency, setting or constant of `config/`.

## Feasibility

The premise holds in this checkout (base `e7a4d9dc5`).

- `rg -n "clean_lens" src --glob '*.py'` finds `clean_lenses` and `clean_lens_count` in
  `src/devops_cli/github/review_records.py:63-64` and `:222-232`, and a print in
  `src/devops_cli/commands/pr.py:2896-2897` (`devops pr review-records`). It finds no use in the
  merge check.
- `rg -n "lens" src/devops_cli/github/merge_check.py` finds 0 lines, so the merge check does not
  read the lens.
- `uv run python -c "from devops_cli.ai.personas import Persona; print([p.value for p in Persona])"`
  prints `['devsecops', 'architect', 'pm', 'auditor', 'qa', 'challenger']`, the closed lens set.
- `src/devops_cli/github/merge_readiness.py:729-733` already calls `read_pr_review_records` with
  the head commit for the defect verdict, and `devops pr merge-check` runs that function through
  `_evaluate_pr_readiness` (`src/devops_cli/commands/pr.py:2121`).
- A probe of `devops pr merge-check 42` on the fakes of `tests/commands/test_pr_merge_check.py`
  printed these REST requests: `GET compare/main...<head>?per_page=1`,
  `GET issues/42/comments?per_page=100`, `GET contents/.../tasks.md?ref=<head>` and one more
  `GET compare/...`. One request reads the comments and none reads `pulls/42` through the session.
- `tests/github/test_review_records.py::test_read_pr_review_records_separates_current_from_stale_and_deduplicates_clean_lenses`
  already proves that a record of an older commit is marked stale and does not count, that two
  clean records of one lens count once, and that a `defects` record does not count as clean.
  `uv run pytest -n 4 tests/commands/test_pr_merge_check.py tests/github/test_review_records.py`
  passes with 16 tests before the change.

The change adds a criterion over a set of records. The set is the review records of the head
commit, and its census is the summary that the reader returns: the tests of task 1.1 build each
case (no record, one lens, two clean records of one lens, two distinct lenses, a stale record, a
`defects` record). The count in a live pull request is unverified: no live read is part of the
plan.

## Existing Tool Considered

The issue records the alternatives check of 2026-12-14 with the verdict `none`. It found only
GitHub branch protection and review tools that count approvals and CODEOWNERS. None of them
records a review lens or counts clean records per lens. The change builds a small criterion in the
merge check of this project: about 5,000 tokens to build and test, about 1,000 tokens to keep and
fix, and about 20 minutes elapsed. It deletes no internal code.
