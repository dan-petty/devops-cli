# Proposal

## Why

Refine asks the same owner question on an item again and again while the item waits on an open issue of another `service.repos` repository, because it records that wait as a suspected block with a `person` step: a change of any path that the wait text cites then ends the wait and the model asks the question in new words (#9123). The issue counts 8 such comments on #6003 since 2026-11-18, 7 on #5011 since 2026-11-27 and 3 on #8889 since 2026-12-07, and each one costs a model call and a comment that a person must read.

## What Changes

- A refine round reads the issue references of the suspected block of its proposal. A reference to an issue of another `service.repos` repository that is open becomes a blocker of the item: the round records it in `refine.blocked_by` as `owner/name#<n>` and sets the next step `blocked`, and it posts no owner question. A closed issue, and a reference to a repository outside `service.repos`, names no blocker and the round sends no request for it.
- The wait of such an item ends only when the recorded issue closes. A change of a path that the wait text cites, such as `AGENTS.md` or a `Dockerfile` that Renovate changes, gives the item no new look, because a `blocked` step never reads the references of its wait text.
- `CONST_ROADMAP_REFINE_RULES_SINCE` moves to a later time, because the change sets another next step: an item that waits under the older rules gets one new round and records the blocker of its suspected block.
- `docs/roadmap/refine.md` states the new rule and the new time of the constant.

Why this carries a spec delta: a consumer observes the next step and the comment of a roadmap item, the `refine.blocked_by` value of its record, and the number of model calls that a waiting item costs. The delta changes `roadmap-refine/waits`.

The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-refine/waits`: a suspected block that names an open issue of another `service.repos` repository records a blocker instead of a person step, and only the close of that issue ends the wait. The requirement "Live release comments resolve release waits without asking a person" no longer keeps `NextStep.PERSON` for that block.

## Impact

- `src/devops_cli/roadmap/refine/refine.py`: one new helper beside `_resolve_release_block` (`:5544`), and one line in `refine_one_item` after the call of `_resolve_release_block` (`:5885`) that adds the open issues of the suspected block to the blockers of the round. The helpers `_wait_issue_refs` (`:3504`), `_suspected_block` (`:2386`) and `BlockerReads.is_open` (`src/devops_cli/roadmap/dependencies.py:78`) are reused and do not change.
- `src/devops_cli/config/constants.py`: `CONST_ROADMAP_REFINE_RULES_SINCE` (`:3859`) and the comment above it (`:3849-3858`).
- `tests/roadmap/refine/test_roadmap_refine_cross_repo_block.py`: a new file with the tests of the record, of the cited path that ends no wait, and of the close that ends the wait.
- `tests/roadmap/refine/test_roadmap_refine_person_wait.py`: one guard test of the new time of the constant.
- `docs/roadmap/refine.md`: the rule of a suspected block (`:50`) and the time of the constant (`:36`).
- No new setting, command, option or message. A repository outside `service.repos` keeps today's behavior, and its store is never opened.

## Feasibility

- **The premise, on this tree.** A probe of the plan ran `uv run python` (Python 3.15.3) with `next_step_of` over a proposal whose suspected block is "The close of `dan-petty/homelab#306` adds the metric to CONTEXT.md" and got `step: person | blockers: ()`, with the block text as the detail that `owner_question_of` turns into the question. `_wait_refs` over the same text gave `dan-petty/homelab#306,CONTEXT.md`: the issue and the cited path. `_named_cause_ended` (`refine.py:3634`) returns true when a path of those references changed, and `_still_waiting` consults it for a `person` step only (`refine.py:4261`, `:4340`), which is the repeated question of the issue.
- **The record fields of the issue's table.** `next_step_of` returns `NextStep.PERSON` with the suspected block and no blockers (`refine.py:2621-2629`), and `_refine_marks` writes `refine.next_step: person` with `refine.blocked_by` unset, as the table of the issue gives them. The snapshot at `/run/roadmap/work/github` holds no labels and truncates each body at 1,500 characters, so this plan reads the `refine.wait_refs` values of the table from the issue and not from the snapshot.
- **The line numbers of the issue.** The issue cites `_named_cause_ended` at `refine.py:3562` and `_wait_refs` at `:3538` at sha `7181598`; on this tree they are at `:3634` and `:3619`, and both hold the behavior that the issue describes.
- **The mechanism that the change reuses.** `BlockerRef` already holds `owner/name#<n>` (`refine.py:3376-3397`), `_blocked_wait_details` keeps a `blocked` wait while `reads` finds a recorded blocker of another `service.repos` repository open and returns `None` after it closes (`:4003-4051`), and `BlockerReads.is_open` (`dependencies.py:78-95`) reads the store of that repository once and sends no request for a repository outside `service.repos`. `_resolve_release_block` (`refine.py:5544-5584`) already turns a suspected block that names an open issue of this repository into a blocker, so the change extends that record to another `service.repos` repository.
- **The record and the end of the wait, on this tree.** A probe with the in-memory store of `tests/support/fakes/roadmap_store.py` gave `step: blocked` with the details and the blockers `('dan-petty/homelab#1',)` for `next_step_of` over a proposal whose suspected block names that open issue. `_blocked_wait_details` over a record with `refine.blocked_by` = `dan-petty/homelab#1` and `refine.wait_refs` = `dan-petty/homelab#1,CONTEXT.md` returned `('dan-petty/homelab#1',)` while the issue was open and `None` after it closed, and `_still_waiting` kept the wait of the `blocked` step with no comment read and no new look at `CONTEXT.md`.
- **The census.** The set that the issue names is the repositories in `service.repos`. `uv run devops config show` reports `service.repos` as `not set` on this checkout (line 361 of its output), so the plan run counts no member of that set and the count is unverified; task 1.1 runs that command as the census and decides each repository that a checkout names. The set of readers of a suspected block is countable here: `git grep -n "_suspected_block(" src/devops_cli/roadmap/refine/refine.py` finds 4 call sites, and each is decided. `check_ready` (`:2556`) keeps the item not ready and does not change; `next_step_of` (`:2626`) gives the blockers their precedence and does not change; `_resolve_release_block` (`:5562`) reads issues of this repository only and does not change; the round (`:5950`) records the block paths of a blocked item and does not change. The change adds one reader, which reads the references of another `service.repos` repository only.

## Existing Tool Considered

Verdict `none`, as the alternatives check of 2026-12-12 in the issue body records: no open, maintained tool or library turns a wait on another repository's issue into a blocker of a roadmap item, and the need is the refine state logic of this project. The change builds that logic and states its written cost: about 2,000-5,000 tokens to write the parser call, the blocker record and the tests, and 2-4 hours of elapsed time to write them and keep them, as the issue's Proposed design gives them.

The internal code that the change deletes: none. The change adds one helper and one line, and reuses `_wait_issue_refs`, `_suspected_block` and `BlockerReads.is_open` as they are.
