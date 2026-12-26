# Proposal

## Why

A failed check of a delivery draft with the class `ci_infra` stops the roadmap item for good at its first failure, although `ACTION_BY_CLASS` gives this class the action `retry` and nothing in the watch row does that retry (#11652). In the 7 days to 2026-12-25 21:00 UTC, the watch row stopped 8 delivery drafts with this class, and 7 of the 8 causes were outside the change: a fetch limit, a failed schema download, a step time limit, cancelled checks and a check at its time limit. #11599 (closed; its try path is merged in `7f359cfe6` through PR #11621) gives one new try to a cancelled check on the mark `implement.cancel_try`; a failed check of class `ci_infra` does not get that try.

The watch row reads no log. The class comes from the check name (`classify_failure` with no log text; `src/devops_cli/roadmap/failure.py:536-558`), so a real finding of a check such as `CodeQL` costs one more run of the checks before its stop. The issue accepts that cost.

## What Changes

- The watch row gives a delivery draft one new try before the stop when a failed check has the class `ci_infra`, on the same count `implement.cancel_try` and the same push path as the cancelled-check try of #11599 (closed; merged in `7f359cfe6`). It pushes one empty commit on the head branch, then writes `implement.cancel_try` as `<pull>:<head sha>`, with no comment, no Status change and no result line. A failed push stops the item in that round, with no mark.
- The item stops when a check of class `ci_infra` fails again, or a check is cancelled, on a later head after that try. A cancelled check and a failed check of class `ci_infra` share the one count: a cancelled check after the try of a failed check, and a failed check of class `ci_infra` after the try of a cancelled check, get no second try.
- A failed check whose class is in `FIX_CHECK_CLASSES` keeps the fix-checks path, also when a failed check of class `ci_infra` is on the same head. The fix-check selection reads a fix-class failed check among the failed checks, so a ci_infra check before it in the rollup does not hide it.
- A branch with a commit by a person gets no try: the row pushes nothing on it, and the item stops as before. This also corrects the cancelled-check try of #11599.
- A fixed table of join-gate names holds one name, `CI gate` (count 1). The watch row ignores a failed join-gate check when another failed check is on the same head, so the gate does not prevent the try and the stop names the cause check. A join-gate check that is the only failed check keeps its path.
- The try makes its new head with the existing push path (`GET /git/commits/<head>`, `POST /git/commits`, `PATCH /git/refs/heads/<branch>`). The Service token holds `contents: write` and `actions: read` (`src/devops_cli/config/constants.py:1748-1756`), so the try adds no permission.
- Update the stop and retry descriptions in the message table and in the documents of the watch row and the implement row. The change adds spec deltas to `roadmap-watch-row` and fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-watch-row`: the cancelled-check try becomes one try for a cancelled check or a failed check of class `ci_infra`, on one count and one push path; the stop, mixed-cause, fix-checks path, join-gate and token-permission rules are stated as requirements and scenarios.

## Impact

- Source: `src/devops_cli/roadmap/steps/watch.py`, `src/devops_cli/roadmap/watch_row.py`, `src/devops_cli/roadmap/stores/store.py`, `src/devops_cli/roadmap/stop_clear.py`, `src/devops_cli/lang/en/messages.py`.
- Tests: `tests/roadmap/test_roadmap_watch_row.py`, `tests/roadmap/steps/test_roadmap_due_steps.py`.
- Documents: `docs/ROADMAP_WORKFLOW.md`, `docs/roadmap/implement.md`; `uv run devops docs generate` rewrites any generated document that reads the message table.
- No new package, setting, manifest, metric, workflow or permission. No new record key.

## Feasibility

**Premise verdict:** holds

- The branch is based on `origin/main` at `efbd21cc1` with the scaffold commit `0f8b0f608`. On this tree `_evaluate_pull` calls `_stop_unowned_draft` for `DueStep.STOP` (`src/devops_cli/roadmap/watch_row.py:725-726`), which calls only `_cancel_try` before its stop flow (`watch_row.py:916`). `cancel_retry_check` returns a check only for the `CANCEL` bucket when no check is in `FAIL` (`src/devops_cli/roadmap/steps/watch.py:317-335`).
- A probe of the pure functions on this tree with a delivery draft of one failed `Semantic PR title` check printed `verdict: failed`, `unrepaired: Semantic PR title`, `due_steps: (<DueStep.STOP: 'stop'>,)` and `cancel_retry_check: None`; `classify_failure(FailureEvidence(check="Semantic PR title"))` is `ci_infra` (`failure.py:558`). A probe with two failed checks `Browser` then `Tests & Coverage` printed `fix_checks_check: None` and `due` `stop`, and a probe with `CI gate` then `K8s / Validate` printed `verdict.check: CI gate`, `unrepaired: CI gate` and `due` `stop`. The probes ran with `.venv/bin/python` on Python 3.15.3 and the tree at `0f8b0f608`.
- #11599 is closed, and its try path is merged on this tree in `7f359cfe6` (PR #11621): `implement.cancel_try` in `src/devops_cli/roadmap/stores/store.py:525`, the push path `_push_cancel_try_commit` and `_cancel_try` in `watch_row.py:843-895`, and the retry clear in `stop_clear.py:256`. The current tree holds that path, so this change reuses it with no new count.
- The Service token permissions are in `CONST_GITHUB_APP_TOKEN_PERMISSIONS` (`src/devops_cli/config/constants.py:1748-1756`): `contents: write`, `actions: read`, `issues: write`, `pull_requests: write`, `checks: read`, `metadata: read`, `workflows: write`, and no `actions: write`. `_token_permissions` returns that table for the Service token (`src/devops_cli/github/app_installation.py:691-692`). The try path needs `contents: write` alone.
- The join-gate table is a design choice with one entry, `CI gate` (count 1); the check name appears in the test fixtures at `tests/commands/test_pr_merge.py:91` and `:107` and in the issue body. The watch row reads no log and no workflow file, as `failure.py:536-558` classifies a check from its name when no log is given.

## Existing Tool Considered

The alternatives check in the body of #11652 records `none` on 2026-12-25 after two searches; it found only in-workflow job retry pages and runner images, not a library for a failed-check retry in the watch row. The retry must make a new head of the pull request and count one try on the item record, and the GitHub Actions re-run API needs `actions: write`, which the Service token does not hold (`src/devops_cli/config/constants.py:1748-1756`). This change edits the existing watch-row code and adds no package. Written cost: about 6,000 tokens to build, about 400 tokens each month to keep, and about 4 hours of elapsed time to fix defects until it is correct. Internal code deleted: none; the change renames and broadens the existing try predicate and push path.
