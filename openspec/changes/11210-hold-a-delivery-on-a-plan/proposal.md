# Proposal: #11210

## Why

The watch row does not hold the merge of a Service delivery that uses the plan pull request of its item (#11210). `_hold_pre_merge` returns at once when `is_plan` is true (`src/devops_cli/roadmap/watch_row.py:1221`). `is_plan` comes from the item record (`recorded_plan`, `src/devops_cli/roadmap/watch_row.py:425-441`), so it stays true after `implement` puts the delivery on the plan branch. An armed auto-merge can then merge the delivery before a step before the merge finishes. The readiness gate `_judge_pre_merge` decides by the pull request title (`src/devops_cli/github/merge_readiness.py:716`), so the two gates disagree on the same pull request.

## What Changes

- The watch row passes the title of each pull request to `_hold_pre_merge` from both the GraphQL read and the REST fallback, and `_hold_pre_merge` skips a pull request only when its title names a plan, using `plan_issue` (`src/devops_cli/roadmap/grounding.py:365-370`). The item record `is_plan` stays for the other watch-row rules, but it no longer decides the hold.
- A delivery pull request on the recorded plan branch gets the same pre-merge hold as any other delivery: an unfinished step before the merge turns off an armed auto-merge and posts one comment that names the step, and no merge request is made.
- New tests cover a delivery title on a recorded plan pull request with armed auto-merge and an unfinished step, a plan title on the same record, a delivery without a plan record, the REST fallback for a delivery title and for a plan title, and agreement with `_judge_pre_merge` for the same title and item record. The existing plan-pull-request test gives its GraphQL node the plan title.
- `docs/ROADMAP_WORKFLOW.md` states that both gates identify a plan pull request by its title, so a delivery on a plan branch is held while a plan is not.
- This changes the Service's watch-row behavior, which a consumer observes, so it carries a spec delta. It fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-watch-row`: the pre-merge hold of the watch row decides whether a pull request is a plan by its title, the same rule as the readiness gate, so a delivery on a plan branch is held and a plan is not.

## Impact

- Source: `src/devops_cli/roadmap/watch_row.py`.
- Tests: `tests/roadmap/test_roadmap_watch_row.py`.
- Documents: `docs/ROADMAP_WORKFLOW.md`.
- No dependency, command, option, setting or manifest changes.

## Feasibility

**Premise verdict:** holds

Confirmed on `origin/main` `01c0cf355` with the source of this checkout and the existing pre-merge tests (`uv run pytest -q tests/roadmap/test_roadmap_watch_row.py -k "unfinished_step or armed_auto_merge or gate_once or section_before_the_merge or two_unfinished_steps"` gave `5 passed`):

- `_hold_pre_merge` returns when `is_plan` is true (`src/devops_cli/roadmap/watch_row.py:1221`), before it reads the changed files or turns off auto-merge.
- The GraphQL path sets `is_plan = True` when `_find_plan_item` matches the item's recorded plan number and head branch (`src/devops_cli/roadmap/watch_row.py:425-441,1270-1285`); the REST path sets it from the same record (`src/devops_cli/roadmap/watch_row.py:1345-1356`). The record does not change when a delivery uses the plan branch (`docs/ROADMAP_WORKFLOW.md:399`).
- `_judge_pre_merge` returns early only when `plan_issue(title)` names a plan (`src/devops_cli/github/merge_readiness.py:716`), and `plan_issue` matches the title prefix `docs(?:\((?:spec|openspec)\))?: plan #<number> ` (`src/devops_cli/roadmap/grounding.py:358-370`).
- Both the GraphQL query (`title` at `src/devops_cli/roadmap/watch_row.py:197`) and `PullStatus` (`title` at `src/devops_cli/github/client.py:170`) already carry the title, so no new GitHub read is needed.

## Existing Tool Considered

The alternatives check in the issue body records verdict `none`. No open, maintained tool or library covers a disagreement between two functions of this repository; the existing `plan_issue` title rule in `src/devops_cli/roadmap/grounding.py` already serves the readiness gate and is reused here. No new dependency. Cost to build, keep and fix: about 1,000-2,000 tokens and under 1 hour. Internal code deleted: the `is_plan` parameter and early-return branch of `_hold_pre_merge`; no other code is deleted.
