# Proposal

## Why

When GitHub cancels a check of a delivery draft, the row `watch` stops the item for good with the class `ci_infra`, whose action is `retry`, and nothing does that retry (#11599). A cancelled check says nothing about the change: it comes from a slow runner, a time limit or an outage. In the 24 hours to 2026-12-25 15:40 UTC this stopped two good deliveries of this repository, item #11403 (closed) at pull request #11472 (merged) on the `OpenSpec` check at its limit of 6 minutes, and item #11558 (closed) at pull request #11580 (merged) on the `Browser` check at its limit of 2 minutes after a checkout of 110 s. Both commits passed the same check on the next try. The archived change folder `2026-12-25-11597-give-the-browser-check-more-time` gave the `Browser` check more time, so the stop path remains the cause for each other cancelled check.

## What Changes

- The row `watch` gives the first cancelled check of a delivery draft one new try before it stops the item. It writes one empty commit on the head branch of the pull request with the GitHub Git Data API, and that new head starts each check of the pull request again. The round posts no stop comment, sets no Status Blocked and writes no result line.
- The item record holds the one cancel try in `implement.cancel_try`, with the pull request and the head of the cancelled check, as `<pull>:<head sha>`. The mark goes in after the push, so it says only what happened. A repeated round on the same head starts no second try and writes no second mark. When GitHub does not take the push, the row stops the item in that round, as before this change.
- A check that is cancelled again on a later head stops the item once with the class `ci_infra`, and the stop comment names the try that the row made. No new head starts on that round.
- A failed check keeps its present path. The cancel try applies only when the named check is in the `CANCEL` bucket and no check of the head is in the `FAIL` bucket, so a failed check beside a cancelled check stops or repairs as it does now.
- `implement: retry`, and a return of the item to New, clear `implement.cancel_try` with the stop, so a person's retry gives the item its one try again and a returned item starts clean.
- The stop comment gains one sentence for this case, and the documents that state the stop path and the job-record keys of the watch row and of the implement row state the cancel try and its clear rules.
- The behavior changes carry spec deltas on `roadmap-watch-row`, `roadmap-implement-job/stops` and `roadmap-return`. The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-watch-row`: an added requirement states that a cancelled check of a delivery draft with no failed check gets one cancel try: one new head, the mark `implement.cancel_try`, no comment and no stop on the first round, one stop with the class `ci_infra` that names the try when the check is cancelled again on a later head, and no second try for a repeated round on the same head. The requirement "The watch row stops the item of a delivery draft that no actor takes" states the stop path with the cancel try before it, and the requirement "A retry gives a draft with a failed check back to the watch row" states that a cancelled check after a retry gets one new try first.
- `roadmap-implement-job/stops`: an added requirement states that `implement: retry` clears `implement.cancel_try` with the stop, and that a continuation of the Service keeps it.
- `roadmap-return`: the requirement "Return clears implement run keys" names `implement.cancel_try` among the keys that `apply_return` clears.

## Impact

- Source: `src/devops_cli/roadmap/watch_row.py`, `src/devops_cli/roadmap/steps/watch.py`, `src/devops_cli/roadmap/stores/store.py`, `src/devops_cli/roadmap/stop_clear.py`, `src/devops_cli/roadmap/implement/record_clear.py`, `src/devops_cli/lang/en/messages.py`.
- Tests: `tests/roadmap/test_roadmap_watch_row.py`, `tests/roadmap/test_roadmap_stop_clear.py`, `tests/roadmap/test_roadmap_return.py`, `tests/roadmap/steps/test_roadmap_due_steps.py`.
- Documents: `docs/ROADMAP_WORKFLOW.md`, `docs/roadmap/implement.md`; `uv run devops docs generate` rewrites any generated document that reads the message table.
- No new dependency, setting, manifest, metric or permission. The Service token already asks for `contents: write` (`src/devops_cli/github/app_installation.py:691-692`, `src/devops_cli/config/constants.py:1735-1743`), so the empty commit adds no permission.

## Feasibility

**Premise verdict:** holds

- This checkout is a branch from `origin/main` at `8a35c2961` (devops-cli 0.427.2). On that tree the stop of a cancelled check is the code path the issue names: `_evaluate_pull` calls `_stop_unowned_draft` when `DueStep.STOP` is due (`src/devops_cli/roadmap/watch_row.py:715-716`), which writes the stop comment, Status Blocked, `implement.failure` and `implement.result` stopped (`watch_row.py:848-908`), and `_stop_class` gives `ci_infra` for a check in the `CANCEL` bucket (`watch_row.py:962-971`).
- A probe of the pure step functions on this tree with a delivery draft of one `CANCEL` check `OpenSpec` and one passed check printed `verdict: failed OpenSpec`, `unrepaired: OpenSpec`, `steps: (<DueStep.STOP: 'stop'>,)` and `_stop_class` `ci_infra`. The same probe printed no member of `ImplementRecordKey` whose name holds `cancel` (`src/devops_cli/roadmap/stores/store.py:485-539`), so no mark counts a cancel try now.
- The same probe with `OpenSpec` cancelled beside a failed `Semantic PR title` gave `unrepaired_check` `OpenSpec` and `due_steps` `stop`, and beside a failed `Tests & Coverage` gave `unrepaired_check` `None` and `due_steps` `fix_checks` with `repairs=True` (`src/devops_cli/roadmap/steps/watch.py:302-314`, `:441-445`). A stop predicate that looked only at the class of the stop would treat the first of these as a cancelled check, so the predicate reads the buckets.
- The commit and ref writes use the API that this repository already calls: `GitHubPullWriter.open_pull` reads `git/commits`, posts `git/trees` and `git/commits` and patches `git/refs/heads/<branch>` with the same session (`src/devops_cli/roadmap/outcome_fit.py:199-243`). The head branch starts the checks again: `.github/workflows/ci.yml:6-10` runs the workflow that holds the `OpenSpec` and `Browser` jobs on `pull_request` `synchronize` with no path filter.
- The permissions of the Service token are in `_token_permissions` (`src/devops_cli/github/app_installation.py:679-692`) and in `CONST_GITHUB_APP_TOKEN_PERMISSIONS` (`src/devops_cli/config/constants.py:1735-1743`): `contents: write`, `pull_requests: write`, `issues: write`, `checks: read`, `actions: read`, `metadata: read`. The watch row of the Service runs with that token and sets no narrower scope: `_run_watch` calls `watch_round` with no `token_permissions_scope` (`src/devops_cli/roadmap/run.py:792-800`), and the scopes of `token_permissions_scope` belong to the rows `REFINE` (`src/devops_cli/commands/roadmap_jobs.py:254`), `ALTERNATIVES` (`roadmap_jobs.py:492`), `DOCS_AUDIT` (`src/devops_cli/roadmap/steps/docs_audit.py:882`) and to the phases of a runner Job. No permission changes.
- The tests of the watch row could not run in the planning environment: `/app/.venv/bin/python3` has no `pytest` module and the checkout has no `.venv`. The probes above ran with `PYTHONPATH=src python3` on Python 3.15.3 and devops-cli 0.427.2.

## Existing Tool Considered

The alternatives check in the body of #11599 records `none` on 2026-12-25 and names no open tool: tenacity and similar libraries retry a call, while this need starts a new check run through a new head and counts a try on the item record. GitHub's re-run API also needs `actions: write`, which the Service token does not ask for (the issue forbids a new permission). This change edits the existing watch-row code and adds no dependency. Cost to build, keep and fix: about 40,000 to 80,000 tokens and 1 to 2 hours of elapsed time. Internal code deleted: none.
