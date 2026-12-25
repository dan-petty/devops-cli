# Proposal: #11405

## Why

The Status sweep of the `implement` row turns a staged item from Ready to In Progress when the plan draft of the item is open (#11405). No Job works on the item. The implement job takes an In Progress item only while a Job holds it (`_takeable_status`), so it never takes this item. The item waits until a person or an agent merges its plan.

The sweep does this only when another item holds In Progress or In Review with no owner and no Job. `sync_statuses` reads the open pull requests for that other item (#8937). It then counts each open pull request whose branch names an item as work on that item, and the branch of a plan draft names its item. On 2026-12-24 between 14:00 and 24:00 UTC, 11 staged bug items lost the Status Ready with no Job. One staged item got a Job before its plan was merged.

## What Changes

- The sweep does not count the recorded plan pull request of a Ready or Planned item (`stage.pr` and `stage.branch`) as work on the item.
- Each other open pull request whose branch names the item still moves the item to In Progress, as today.
- The living spec names the items in In Progress and In Review that the sweep writes since #8937.

The change fits one pull request.

## Capabilities

### Modified Capabilities

- `roadmap-item-labels`: which open pull request the Status sweep counts as work on an item.

## Impact

- Source: `src/devops_cli/roadmap/status_sync.py`, one new function and one changed function.
- An item that lost Ready before the release stays In Progress while its plan draft is open. The merge of its plan makes it Planned, as today.
- More staged items get a Job on the branch of their plan, so fewer plans wait for a merge by a person.
- No setting, command, metric, prompt or manifest changes. The sweep reads one issue more when it counts an open pull request of a Ready or Planned item.

## Feasibility

**Premise verdict:** holds

- `test_a_round_takes_a_staged_item_while_another_item_is_in_review` fails on the base: the round creates no Job.
- `test_a_sweep_leaves_a_staged_item_whose_plan_draft_is_open` fails on the base: the sweep changes the staged item.

## Existing Tool Considered

The fault is one rule in the Status sweep of this project. No open tool covers it. Cost to build: about 10,000 tokens. Internal code deleted: none.
