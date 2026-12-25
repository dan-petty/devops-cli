# Proposal: #11405

## Why

The Status sweep of the `implement` row turns a staged item from Ready to In Progress when the plan draft of the item is open (#11405). No Job works on the item. The implement job takes an In Progress item only while a Job holds it (`_takeable_status`), so it never takes this item. The item waits until a person or an agent merges its plan.

The sweep does this only when another item holds In Progress or In Review. `sync_statuses` reads the open pull requests for that other item (#8937). It then gave the fact `pull_open` for each item that a branch of an open pull request names. On 2026-12-24 between 14:00 and 24:00 UTC, 11 staged bug items lost the Status Ready with no Job. One staged item got a Job before its plan was merged.

## What Changes

- The sweep gives the fact `pull_open` for no item. An open pull request still keeps an unowned item in In Progress or In Review, because the sweep leaves such an item out.
- A Ready or Planned item with an open pull request keeps its Status until a Job, an agent or a person takes it.

The change fits one pull request.

## Capabilities

### Modified Capabilities

- `roadmap-implement-job/selection`: the Status sweep of a round leaves an item that waits for its Job.

## Impact

- Source: `src/devops_cli/roadmap/status_sync.py`. The change removes one parameter and adds no code path.
- An item that lost Ready before the release stays In Progress while its plan draft is open. The merge of its plan makes it Planned, as today.
- More staged items get a Job on the branch of their plan, so fewer plans wait for a merge by a person.
- No setting, command, metric, prompt or manifest changes.

## Feasibility

**Premise verdict:** holds

- `test_a_round_takes_a_staged_item_while_another_item_is_in_review` fails on the base: the round creates no Job, and the staged item holds In Progress.
- `test_a_sweep_leaves_an_item_that_waits_for_its_job_when_its_pull_request_is_open` fails on the base for a Ready and for a Planned item.

## Existing Tool Considered

The fault is one argument in the Status sweep of this project. No open tool covers it. Cost to build: about 5,000 tokens. Internal code deleted: the parameter `pull_open` of `_sync_one`.
