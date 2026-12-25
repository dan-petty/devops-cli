# Design

## Context

See `proposal.md` for the defect and its impact. The current paths are:

- `draft_readiness` (`src/devops_cli/roadmap/implement/implement_pull.py:257-277`) judges completeness, then the check runs, then `extra_checks`. `Draft` (`:75-91`) holds no review records. `read_draft` (`:298-390`) builds a `Draft` from the pull request, its compare files, the change folder and the store, but not from the issue comments.
- `ReviewRecordsSummary` and `read_pr_review_records` (`src/devops_cli/github/review_records.py:62-73`, `:252-291`) return the current-head records, stale records and clean lenses. `_latest_of_each_lens` (`:181-195`) keeps the newest record of each login, lens and head. `merge_readiness._judge_defects` (`src/devops_cli/github/merge_readiness.py:766-805`) uses a latest time over all current-head records for the merge gate.
- `WatchState` (`src/devops_cli/roadmap/steps/watch.py:97-145`) holds labels, checks, review state and the delivery facts, but no review records. `_ready_steps` (`:470-480`) allows `DueStep.READY` when `ready_held` sees only `verdict/mergeable` labels. `watch_row._evaluate_pull` (`src/devops_cli/roadmap/watch_row.py:553-700`) builds the state and calls `due_steps`.
- `write_verdict` (`src/devops_cli/roadmap/steps/review.py:816-861`) calls `read_ready_draft` and then `mark_ready` for a mergeable draft. `mark_ready` (`src/devops_cli/roadmap/steps/ready.py:106-141`) asks `draft_readiness` and raises when the answer is not ready.
- The GitHub API fake answers `GET /repos/<owner>/<repo>/issues/<n>/comments?per_page=100` and `review_record_comment` (`tests/support/fakes/github.py:256-285`) builds a record payload. `_route_draft` in `tests/roadmap/test_roadmap_watch_row.py:183-207` answers the reads of `draft_readiness`; it currently names no comment route.

## Goals / Non-Goals

**Goals:**

- One per-lens rule decides whether a head has an open `defects` record, and every draft ready path uses it through `draft_readiness`.
- A record for another head does not hold the draft, and a later `clean` record of the same lens for the head removes the hold.
- `due_steps` is pure and holds `DueStep.READY` for a state whose `review_records` hold an open `defects` lens.
- The watch row reads the review records of a ready candidate before it routes that candidate, and the review step leaves a draft with an open `defects` record as a draft.
- The new tests prove the watch row and the review step on `GitHubApiFake`.

**Non-Goals:**

- No change to the rule of the merge gate `_judge_defects`. `devops pr merge-check` and `devops pr check-readiness` do not get the hold of one lens. They change only in the authors whose records they read.
- No change to `devops pr review-record`.
- No change to the review verdict rules, the review labels, or the action text of an unrelated verdict.
- No new command, option, setting or dependency.

## Decisions

### One per-lens open-defect helper in review_records

Add `record_last_write(record: ReviewRecord) -> datetime` and `open_defect_lenses(summary: ReviewRecordsSummary | None, head: str) -> tuple[str, ...]` to `src/devops_cli/github/review_records.py`, and export both. Move the existing private `_record_last_write` (`src/devops_cli/github/merge_readiness.py:758-764`) into `record_last_write` and import it in `merge_readiness.py`, so both readers use the same time rule: `updated_at`, else `created_at`, UTC. A record with neither takes `datetime.min` in UTC.

`open_defect_lenses` returns `()` when `summary` is `None`. It keeps `summary.records` whose `head == head` and that are not `stale` (a stale record for another head therefore cannot hold). For each lens it takes the latest last-write time among the kept records. The lens is open when any record at that latest time has `ReviewVerdict.DEFECTS`. It returns the sorted lens names. Thus:

- a later `clean` record of the same lens has a later last-write time and is the latest record, so the lens is not open;
- a `defects` record and a `clean` record of one lens at equal last-write time leave the lens open, which fails closed as the merge gate does (`merge_readiness.py:796-800`);
- a `clean` record of another lens does not clear the open lens, because the time is taken for each lens;
- a record of an older head is not in the current-head set.

### Draft carries the records; read_draft fills them

Add `review_records: ReviewRecordsSummary | None = None` to `Draft` (`src/devops_cli/roadmap/implement/implement_pull.py:75-91`). A default of `None` keeps each existing constructor and test that builds a `Draft` unchanged.

`read_draft` calls `read_pr_review_records(repo, number, client=client, head=pull.head_sha)` once and passes `review_records` to every `Draft` that it returns, including the early returns for a branch with no issue and for a non-implement kind. The call names the head, so `read_pr_review_records` does not read the pull request again (`review_records.py:258-260`). A comments read error propagates like the compare and contents reads of `read_draft`. All callers of `read_draft` that can mark a draft ready then hold the records: `read_ready_draft` for the watch row and the review step, the ready path of `fix-checks`, and `devops pr ready`. `devops pr ready` passes the records that its merge verdict read (`read_records=False`), so the read runs once. `merge-check` and `check-readiness` read no records for the draft, so their result does not get stricter.

The implement Job builds its `Draft` with no records (`_require_complete`), so a record does not stop an item there. The watch row holds the ready mark of that draft.

Add `_judge_review_records(draft)` to `implement_pull.py` and call it in `draft_readiness` after `_judge_checks` and before the loop over `extra_checks`. It returns `None` when `open_defect_lenses(draft.review_records, draft.pull.head_sha)` is empty. Otherwise it returns `Readiness(Answer.REFUSE, MESSAGES.roadmap.draft_review_defects.format(head=draft.pull.head_sha, lenses=", ".join(lenses)))`. Add that message beside `draft_unticked_tasks` in `src/devops_cli/lang/en/messages.py:3971-3980`: `"Head {head} has a `defects` review record for lens {lenses}."`. Completeness and check-run failures keep their current order and reasons. A draft whose summary is `None` or has no open lens answers as today.

### Watch row reads records for a ready candidate

Add `review_records: ReviewRecordsSummary | None = None` to `WatchState` (`src/devops_cli/roadmap/steps/watch.py:97-145`). At the start of `_ready_steps` (`:470-480`) return `()` when `open_defect_lenses(state.review_records, state.head_sha)` is not empty. That check comes before the `ready_held` branch and before the `ReviewNext.READY` branch, so a green bot pull request whose head has an open defect never routes to `DueStep.READY`, whether the review gate is off or says ready.

In `_evaluate_pull` (`src/devops_cli/roadmap/watch_row.py:553-700`), after it builds `state`, compute `steps = due_steps(state)`. When `DueStep.READY` is in `steps`, call `read_pr_review_records(ctx.repo, pr_number, head=head_sha)`. On success set `state = replace(state, review_records=summary)` and compute `steps = due_steps(state)` again. On `(DevOpsCLIError, OSError)` log a warning that names the pull request and error, and remove `DueStep.READY` from `steps`, so a failed record read sends no ready mark. The rest of the round uses that `state` and those `steps`.

The watch row reads comments only for a pull request that the preliminary `due_steps` routes to `READY`; a pull request that is failed, pending, conflicting, behind, stopped or held by a verdict label sends no comments read. `_ready_plan` still reads the draft fresh with `read_ready_draft`, whose `read_draft` reads the records of the head again, so a record that appears before the mark still holds it. In that case it returns before it posts the draft-readiness comment and before it writes `ready_head`: the next round reads the record and logs the lens.

The row reads the records of a draft only (`state.draft`), because a pull request that is ready needs no ready mark.

`ready_head` of the ledger says that the row judged a head, and the row does not judge that head again. A refusal for an open record is no judgement: `FixChecksReport.held_by_record` is true for it, and `_ready_after_fix` then writes no `ready_head`. A person can also change a ready pull request back to a draft and record `defects` for a head that the ledger already holds. So `_with_review_records` clears `ready_head` when a lens is open. In both cases, a later `clean` record of the lens lets the row mark the same head ready.

### Only a trusted account gives a record

The repository is public, and any account can comment. `read_pr_review_records` gives the comments to `trusted_replies` (`src/devops_cli/roadmap/trust.py`) before it parses them: an author with write access, or the bot of the Service App. This is the rule of each other job that reads a comment. `IssueComment` of the client gets the property `author_login` for it. Thus an outside comment gives no hold and no clean lens.

`_parse_payload` gives no record for a line that `json.loads` refuses with any `ValueError` or a `RecursionError`, for `commands` that are no list, and for a time that has no value in UTC. Before, some of these lines ended `devops pr merge-check` with an error.

### Review step asks draft_readiness before the mark

In `write_verdict` (`src/devops_cli/roadmap/steps/review.py:816-861`), after `read_ready_draft`, call `readiness = draft_readiness(draft)` (import the wrapper from `devops_cli.roadmap.steps.ready` and `Answer` from `devops_cli.roadmap.implement.implement_pull`). Call `mark_ready` and record `stage.ready` for a plan only when `readiness.answer is Answer.READY`. Otherwise log the pull request, head and `readiness.reason`, leave the pull request a draft, and give the report the action `f"leave the draft: {readiness.reason}"`. The verdict, label, reviews and record stay as the review step writes them. `mark_ready` itself also continues to call `draft_readiness`, so no path that holds a `draft` that `read_ready_draft` read can mark an open-defect head.

## Rejected alternatives

- **Reuse `merge_readiness._judge_defects` as the shared rule.** `_judge_defects` takes the latest last-write time across all current-head records and clears the defect when any latest record is clean (`src/devops_cli/github/merge_readiness.py:796-800`). The required case is that a later clean record of the **same lens** removes the hold while a defect record of a lens stays open; using the global rule would also clear a `defects` lens with a clean record of another lens. It is also private to `merge_readiness.py`. A per-lens helper in `review_records.py` reuses the reader and the time rule without changing `merge-check`.
- **Pass one more closure through `extra_checks` that reads the records inside the check.** `Draft` holds no repository (`src/devops_cli/roadmap/implement/implement_pull.py:75-91`), so the closure would need an extra repository/number pair at each call site, and every caller could forget it. A direct `draft_readiness(draft)` call would then answer ready unless the caller supplied the closure. Putting the summary on `Draft` keeps the decision pure, testable offline and used by every `read_draft` caller.
- **Read review records for every open roadmap pull request in each watch round.** That adds one REST comments read for each failed, pending, conflicting or claimed pull request. The ready step is the only consumer of the rule in `due_steps`, so `_evaluate_pull` reads the records only when the preliminary `due_steps` contains `DueStep.READY` (`src/devops_cli/roadmap/steps/watch.py:470-480`).

## Risks / Trade-offs

- [Every `read_draft` now sends one issue-comments read] → The read is one paginated call with the known head, and it replaces the information that the old paths never read at all. A ready candidate in the watch row reads the comments again in `_ready_plan`; that second read closes the race between the watch state read and the ready mark.
- [A comments read error during `read_draft` reaches a caller that did not handle it before] → The watch row catches the error for a ready candidate and drops `DueStep.READY`, so it sends no ready mark. The review step and the CLI already stop on a failed GitHub read, and they send no ready mark either.
- [Equal last-write times between a `defects` and a `clean` record of one lens] → The lens stays open, which fails closed. A later record with a later time clears it.
- [Tests on `GitHubApiFake` that reach `read_draft` do not answer the comments route] → Add the comments route with `[]` to `_route_draft` and to each inline ready route in `tests/roadmap/test_roadmap_watch_row.py`, and update the request list of the compare-and-file test in `tests/roadmap/test_roadmap_draft_readiness.py`.

## Open Questions

None.
