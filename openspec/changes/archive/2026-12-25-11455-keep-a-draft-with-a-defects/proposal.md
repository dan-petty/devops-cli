# Proposal

## Why

The Service marks a draft pull request ready again when an independent review recorded `defects` for its current head. A ready pull request can merge within minutes, so a proven defect can reach `main` (#11455). `draft_readiness` reads completeness and check runs only (`src/devops_cli/roadmap/implement/implement_pull.py:257-277`), `ready_held` reads verdict labels only (`src/devops_cli/roadmap/steps/watch.py:386-389`), and `devops pr review-record` writes a comment only (`src/devops_cli/github/review_records.py:208-243`, `src/devops_cli/commands/pr.py:2824-2831`).

## What Changes

- Add one shared rule over `ReviewRecordsSummary`: a lens holds the draft when its latest current-head record has the verdict `defects`. A record for another head does not count. A later `clean` record of the same lens for the same head clears the hold. Records with equal last-write time hold on `defects`.
- `Draft` carries the review records of its head. `read_draft` reads them with `read_pr_review_records`, and `draft_readiness` answers refuse with a reason that names the lens when a current-head `defects` record is open. A draft with no record goes ready as today.
- The watch row reads the review records of a green candidate pull request. `due_steps` returns no `DueStep.READY` while an open `defects` record exists for the head, so the row does not route the pull request to the ready mark.
- The watch row judges a held head again after a later `clean` record of the lens. It posts no comment for a hold.
- The record reader takes a record only from an account with write access or from the bot of the Service App, and a line that it cannot parse gives no record.
- The review step asks `draft_readiness` before it marks a draft ready. A current-head `defects` record leaves the pull request a draft.
- The change adds a message for the refusal in `src/devops_cli/lang/en/messages.py`, adds tests on the GitHub API fake for the watch row and the review step, and updates the documents that list the refusal reasons of `draft_readiness`.
- The change alters Service behavior that a user observes, so it has spec deltas for `roadmap-implement-job/pull-request`, `roadmap-watch-row`, `roadmap-pr-review` and `pr-review-records`.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-implement-job/pull-request`: `draft_readiness` holds a draft whose current head has an open `defects` review record, ignores an older head, clears the hold on a later `clean` record of the same lens, and keeps today's readiness when no record exists.
- `roadmap-watch-row`: `due_steps` and the watch row return no `DueStep.READY` for a green pull request whose current head has an open `defects` review record.
- `pr-review-records`: the reader takes a record only from a trusted account, and a line that cannot be parsed gives no record.
- `roadmap-pr-review`: the review step marks a draft ready only when its current head has no open `defects` review record.

## Impact

- Code: `src/devops_cli/github/review_records.py`, `src/devops_cli/github/merge_readiness.py`, `src/devops_cli/github/client.py`, `src/devops_cli/commands/pr.py`, `src/devops_cli/roadmap/implement/implement_pull.py`, `src/devops_cli/roadmap/steps/fix_checks.py`, `src/devops_cli/roadmap/steps/watch.py`, `src/devops_cli/roadmap/watch_row.py`, `src/devops_cli/roadmap/steps/review.py`, `src/devops_cli/lang/en/messages.py`.
- Tests: `tests/github/test_review_records.py`, `tests/roadmap/test_roadmap_draft_readiness.py`, `tests/roadmap/steps/test_roadmap_due_steps.py`, `tests/roadmap/test_roadmap_watch_row.py`, `tests/roadmap/steps/test_roadmap_step_review.py`.
- Documents: `docs/roadmap/implement.md`, `docs/ROADMAP_WORKFLOW.md`. The new message runs `devops docs generate`; it changes no generated command document.
- APIs: one GitHub issue-comments read for each `read_draft` call that can mark a draft ready, and one more for a green draft in a watch round. No new dependency, setting or command option.
- Specs: deltas in `specs/roadmap-implement-job/pull-request/spec.md`, `specs/roadmap-watch-row/spec.md`, `specs/roadmap-pr-review/spec.md` and `specs/pr-review-records/spec.md` of this change.

## Feasibility

**Premise verdict:** holds

The tree at branch base `c9eb8e57d` (devops-cli `0.424.10`) holds the defect as the issue states it:

- `src/devops_cli/roadmap/implement/implement_pull.py:257-277`: `draft_readiness` checks completeness, check runs and each extra check; it reads no review record. A probe of `Draft.__dataclass_fields__` prints `['kind', 'pull', 'item', 'checks', 'change', 'declared', 'files', 'files_truncated']`, and `draft_readiness` answers `ready` for a complete implement draft with passing checks.
- `src/devops_cli/roadmap/steps/watch.py:386-389`: `ready_held` reads only verdict labels other than `verdict/mergeable`. A probe prints `ready_held(('verdict/mergeable',)) -> False`, and `due_steps` of a green bot draft with `verdict/mergeable` returns `(<DueStep.READY: 'ready'>,)`.
- `src/devops_cli/commands/pr.py:2824-2831` calls `record_pr_review`, and `src/devops_cli/github/review_records.py:208-243` writes one issue comment through `post_client_job_comment`; it changes no label.
- `src/devops_cli/github/review_records.py:181-195` and `:252-291`: `read_pr_review_records` keeps the latest record of each login, lens and head, separates current-head records from stale records, and gives the clean lenses.
- `src/devops_cli/github/merge_readiness.py:766-805`: `_judge_defects` reads the review records for `merge-check`, which the issue names as the existing defect gate.
- `uv run pytest -n 4 tests/roadmap/steps/test_roadmap_due_steps.py -q` prints `86 passed in 29.17s`; the current suite accepts `DueStep.READY` for a green bot pull request with `verdict/mergeable`.

## Existing Tool Considered

The alternatives check in #11455 records the verdict `none` and names no tool, so no open, maintained tool or library covers this need. The change builds one small rule from the existing `read_pr_review_records` reader and the existing `extra_checks` hook of `draft_readiness`. The cost is about 15,000 to 25,000 tokens to build, keep and fix the check until it matches, and about 1 to 2 hours of elapsed time.

Internal code deleted: the private `_record_last_write` in `src/devops_cli/github/merge_readiness.py:758-764` moves to `src/devops_cli/github/review_records.py` as one shared `record_last_write` helper, so the duplicate goes away.
