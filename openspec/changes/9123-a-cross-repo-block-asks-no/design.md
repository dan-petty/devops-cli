# Design

## Context

See `proposal.md` - Why for the motivation. This design takes the state of the refine round of this tree (`src/devops_cli/roadmap/refine/refine.py`). It cites each function by name and gives no line number, because the lines of that file move with each change to it:

- `next_step_of` is pure: it takes the blockers as an argument, and it returns `NextStep.BLOCKED` with those blockers before it reads the suspected block. A blocker of another repository is already a `BlockerRef` of the form `owner/name#<n>` (`recorded_blockers`).
- `_resolve_release_block` already turns a suspected block that names an open issue of this repository into a blocker of the round, and it leaves the step `person` when the block names no issue of this repository.
- A `blocked` wait ends in `_still_waiting` when `_blocked_wait_details` finds no open blocker and no unlive release. `_wait_still_on` consults the references of the wait text (`_named_cause_ended`) only for a `person` step (`names_cause`), and `_cited_code_changed` reads only `refine.block_paths`.
- `BlockerReads` opens the store of a `service.repos` repository once, and `is_open` answers for a reference and sends no request for a repository outside `service.repos`. `refine_one_item` builds one instance and gives it to the selection and the round.

## Goals / Non-Goals

**Goals:**

- A suspected block that names an open issue of another `service.repos` repository becomes a `blocked` wait with that issue in `refine.blocked_by`, and it asks no owner question.
- Only the close of that issue ends the wait; a commit on the default branch that changes a cited path of the wait text gives the item no new look.

**Non-Goals:**

- The fallback line of the issue ("keep only the paths that the wait text names as the cause of the block in `wait_refs`"). The primary solution of the issue makes the wait a block, so the cited paths end nothing.
- A release wait for an issue of another repository. The `Live since` state of a release is read from this repository's comments (`_live_release_of`).
- A change of `src/devops_cli/ai/tasks/roadmap_refine_proposal.md`. The model already writes such a wait as a suspected block; the code now decides what the block is.

## Decisions

1. **The round reads the suspected block of the proposal and adds its open service-repository issues to the blockers.** A new helper `_suspected_repository_blockers(proposal, item, *, repo, reads)` sits beside `_resolve_release_block`. It takes `_suspected_block(proposal)` and `_wait_issue_refs(text, item.number, repo=_repo_from_item(item, repo), service_repos=reads.service_repos)`, keeps each reference whose `_parse_issue_ref` gives a repository and that `reads.is_open(ref)` finds open, and returns them in the order of the text. `refine_one_item` unions the result with the blockers that `_resolve_release_block` gives, keeps the first occurrence of each reference, and passes the tuple to `check_ready` and `next_step_of`, which return `NextStep.BLOCKED` with the reference as the detail and as `blocked_by`. `owner_question_of` returns no question for a step that is not `person`, so `step_comment` posts the event comment of the step `blocked`.
   - The reading sits in the round and not in `next_step_of`, because `next_step_of` is pure and has no store; the round owns the one `BlockerReads` cache of the item, so each reference costs one store read in the whole round.
   - The helper reads the proposal and not the body, so a round that the model answers with another suspected block decides again, and a stale reference does not stay a blocker after the model drops it.
   - The docstring of `refine_one_item` names the body as the source of a blocker of another repository; it names the suspected block of the proposal too.
2. **The body keeps the section that the model wrote; the blocker lives in the job record.** The round does not append the reference to `repository_dependencies`, so `render_proposal_section` writes no new line under Dependencies. The record is the source of truth for the wait (`recorded_blockers`), as it already is for a blocker that the body names.
3. **`refine.block_paths` does not change.** The cited paths of the issue's evidence are in `refine.wait_refs`, which the issue's table names, and `block_paths` holds the paths that the model gives as the cause of the block (`blocked` and `block_paths` in `refine_one_item`). A change of a recorded block path still ends the wait (`_cited_code_changed`), which is the rule of #2005 that `openspec/specs/roadmap-refine/waits/spec.md` states; a change of a path that only the wait text cites ends nothing for a `blocked` step, because `_wait_still_on` reads those references for a `person` step only.
4. **`CONST_ROADMAP_REFINE_RULES_SINCE` moves to a later time.** The comment above the constant requires a change to a rule that sets a next step to set a later time, and `_set_by_older_rules` gives a `person` or `blocked` wait that older rules set one new round. The new time is later than `2026-12-09T13:00:00+00:00` and no later than the merge of the pull request, so a round after the merge records a version that is not older than the constant. The effect is that each item that waits on a person under the older rules gets one round, and that round records the blocker of its suspected block instead of another owner question, which is what the three items of the issue's table need.
5. **A closed issue of another repository records no blocker and keeps the `person` step.** Another repository has no `Live since` state that this code reads (`_live_release_of`), and a read of its comments would cost a request per round. Such a block keeps today's step, and a person answers it.

## Risks / Trade-offs

- [An item waits on an issue of another repository that never closes, so the item stops moving] → That is the wait that the issue asks for (#8448), and a person ends it with a reply or a body edit; each change of the rules gives the item one new look (`_set_by_older_rules`, `:3728`).
- [A suspected block names several open references, and the item waits on all of them] → The existing rule of `next_step_of` for a list of blockers already holds that, and the details name each one.
- [`service.repos` is `not set` on a checkout, so no reference becomes a blocker there] → `BlockerReads.is_open` sends no request for a repository outside `service.repos`, and the tests install a fake store and the setting `DEVOPS_CLI_SERVICE_REPOS`, as `tests/roadmap/refine/test_roadmap_refine_person_wait.py` does in `test_cross_repo_service_issue_close_wakes_person_wait_and_unconfigured_repo_sends_no_request`.
- [The rules bump costs one model call for each item that waits under the older rules] → The repository rule requires the bump, and the round that it buys is the one that records the blocker; an item that waits on a person under the current rules costs nothing.

## Rejected alternatives

- **Append the reference to `repository_dependencies` so the section names it under Dependencies.** Rejected: `body_dependencies` reads a "Dependencies" heading anywhere in the body, so the next round would read the reference from the section after the issue closed, and the section would name a closed dependency for the life of the body. The model also declared a suspected block, not a dependency.
- **Keep the `person` step and keep only the cause paths in `wait_refs` (the fallback of the issue).** Rejected: it still posts an owner question for a wait that no person can answer, and `wait_refs` holds the issue reference of #6003 alone (`dan-petty/homelab#306`), so a filter of paths would leave that item asking the question.
- **Read the state of the reference in `next_step_of`.** Rejected: `next_step_of` is pure and takes no store, and the tests of it call it with no store; a read there would open a store in a pure function.
- **Treat a closed issue of another repository as an ended wait with no `Live since` comment.** Rejected: the release state of #8454 reads the `Live since` comments of this repository (`_live_release_of`, `:4085`), and another repository holds no such comment in this store.

## Open Questions

None. The two unknowns of the work are decided above: where the reference is recorded (decision 1) and what a closed issue of another repository does (decision 5).
