# Proposal: #11547

## Why

`devops roadmap release <item>` leaves a staged Item In Progress for all time (#11547). `released_facts` counts each open pull request whose branch names the Item as work on it (`src/devops_cli/roadmap/claim.py:180`), and the plan draft of a staged Item is such a pull request, so the release writes In Progress again. The Status sweep has the plan-draft rule since #11405 (`src/devops_cli/roadmap/status_sync.py:275-283`), but `_work_is_open` reads the record only for an Item in Ready or Planned (`:278`), so for an Item in In Progress it counts the plan draft as work and no later round repairs the label. The Item waits with no owner and no Job, because the row `implement` takes only Ready and Planned Items (`src/devops_cli/roadmap/implement/implement_outside.py:36`).

## What Changes

- One rule, `status_sync.work_is_open` (the present `_work_is_open` made public), decides whether an open pull request works on an Item. The recorded plan draft is no work on the Item while the Item waits for its implement Job: in Ready, Planned and In Progress. It works on the Item when the Item holds In Review, or when the Item holds In Progress `implement.branch` of its record is the branch of the plan and `implement.result` is empty or `drafted`, because the stage plan pull request can also be the delivery pull request of the Item.
- `released_facts` (`src/devops_cli/roadmap/claim.py:168-187`) calls that rule for its `pull_open` fact, in place of its own count of open pull requests, and judges by the Status that the claim replaced. A release of a staged Item writes Ready, or Planned when `claim.replaced_status` is Planned. An open pull request that is not the recorded plan draft still writes In Progress, and so does the plan draft of an Item that was In Progress before the claim and whose implement run works on the plan branch or delivered there.
- A new agent claim clears `claim.replaced_status` of an earlier claim (`apply_claim`), so the release does not judge by an old value.
- The Status sweep uses the same rule for every Item that it owns, so an unowned In Progress Item with no running Job and only its recorded plan draft open goes back to Ready, or to Planned when its plan is on the default branch.
- Tests cover the release of a staged Item with its plan draft open, in Ready and in Planned, next to another open pull request, after a Job that stopped on the plan branch, after a run that yielded to the claim, and with a stale `claim.replaced_status`. They cover the sweep of a stuck In Progress Item and of a waiting Item whose implement run ended on the plan branch.
- `docs/ROADMAP_WORKFLOW.md` states the plan-draft part of the release facts.

The release writes the `status/*` label of an Item, and the sweep changes the label of an Item in In Progress, so the change carries a spec delta on `roadmap-item-claim` and on `roadmap-item-labels`.

The change fits one pull request.

Calls that ask whether an open pull request names an Item, counted with `git grep -n "issue_of_branch(pull.head_ref) ==" src/` (6 lines):

- `src/devops_cli/roadmap/claim.py:180` (`released_facts`) and `src/devops_cli/roadmap/status_sync.py:280` (`_work_is_open`) are the set that #11547 names: the two paths that derive the Status of an Item. The change moves both on the one rule `work_is_open`.
- `src/devops_cli/roadmap/claim.py:125` (`_service_work_block`) is allowlisted: it answers whether Service work exists on an Item that an agent claims from the Service (#8345), not the Status of the Item.
- `src/devops_cli/roadmap/inbox.py:505` is allowlisted: it reads the last activity moment of an Item for the inbox listing.
- `src/devops_cli/roadmap/steps/open.py:158` is allowlisted: it finds the open pull request of the Item to recover, by branch.
- `src/devops_cli/roadmap/watch_row.py:1192` (`_has_open_pull`) is allowlisted: it asks whether the Item has an open pull request at all before the ready step.

## Capabilities

### Modified Capabilities

- `roadmap-item-labels`: the modified requirement "The plan draft of a staged item is no work on the item" keeps the recorded plan draft as work on an Item in In Review and on an Item in In Progress whose implement run uses the plan branch. The modified requirement "The Service sets the Status from the job record" names an open pull request that works on the Item. The added requirement "One work rule serves the Status sweep and the claim release" names `status_sync.work_is_open` as the rule that both call. The modified requirement makes the sweep return a stuck In Progress Item to Ready or Planned.
- `roadmap-item-claim`: the requirement "A release of an agent claim restores the Status" counts an open pull request by the shared rule, so a staged Item with an open plan draft gets Ready or Planned back. The requirement "A claim records the Status it replaces" clears the value of an earlier claim.

## Impact

- Source: `src/devops_cli/roadmap/status_sync.py` (the rule, its name and its export, the module text) and `src/devops_cli/roadmap/claim.py` (`released_facts`, `apply_claim`).
- Tests: `tests/roadmap/test_roadmap_claim.py` and `tests/roadmap/test_roadmap_status_sync.py`.
- Documentation: `docs/ROADMAP_WORKFLOW.md`.
- No new dependency, no settings change, no data migration. No message and no command option changes, so `devops docs generate` writes no diff.

## Feasibility

**Premise verdict:** holds

Confirmed on `origin/main` `af70ae6c2` (version 0.425.1 of `pyproject.toml:7`) in the plan run:

- `released_facts` counts open pull requests with `any(issue_of_branch(pull.head_ref) == item.number for pull in store.open_pulls())` (`src/devops_cli/roadmap/claim.py:180`), with no plan-draft rule, and `apply_claim` writes the Status from it after it clears the owner (`claim.py:209-213`).
- `_work_is_open` takes the plan of `recorded_plan(item)` only when `item.status in _WRITTEN_FROM`, which is Ready and Planned (`src/devops_cli/roadmap/status_sync.py:278`, `:83`). `recorded_plan` reads `stage.pr` and `stage.branch` (`src/devops_cli/roadmap/stores/store.py:1531-1546`), and the stage job records both when it opens the draft (`src/devops_cli/roadmap/stage/stage.py:1617-1618`).
- An Item in In Progress with no owner and no running Job is a candidate of the sweep (`src/devops_cli/roadmap/status_sync.py:215-227`, `:315-317`), and the sweep reads the open pull requests for it (`:317`). With the plan draft counted as work, `sync_status` returns no write (`:255-256`).
- The plan pull request can be the delivery pull request of the Item: the record then holds `stage.pr` and `implement.pr` with one number (`tests/roadmap/test_roadmap_watch_row.py:2124-2146`), and `_delivery_draft` says that "a Staged item can deliver on its plan pull request" (`src/devops_cli/roadmap/watch_row.py:736-744`).
- The test `test_a_sweep_leaves_a_staged_item_whose_plan_draft_is_open` keeps an Item in In Review whose only open pull request is its recorded plan draft (`tests/roadmap/test_roadmap_status_sync.py:746-776`).
- The test run of the repository was not possible in the plan run: `uv run --offline python -c "import devops_cli"` fails because the wheel of `chardet==7.7.0` is not in the cache and the network is off. Each claim above comes from the source and the tests, not from a test run.

## Existing Tool Considered

No open tool covers the need, as the alternatives check of 2026-12-25 in the body of #11547 records (verdict `none`, `Tool: none found`): no tool holds this repository's roadmap Status rules. The change uses the code that the repository already holds: `derive_status` and `write_status` (`src/devops_cli/roadmap/status_sync.py:111`, `:149`) and `recorded_plan` (`src/devops_cli/roadmap/stores/store.py:1531`).

Cost to build: about 25 lines of source, below 1,000 tokens, and about 15 minutes elapsed. Cost to keep and fix: about the same, because the rule stays one function that the two callers share. The change deletes the separate count of open pull requests in `released_facts` (`src/devops_cli/roadmap/claim.py:180`) and the private `_work_is_open` name (`src/devops_cli/roadmap/status_sync.py:275`), which becomes the public `work_is_open`.
