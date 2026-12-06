# Proposal: #8454

## Why
Refine turns every `suspected_block` into `NextStep.PERSON` with an owner question, even when the block names an issue `#N` of this repository whose release is already live (`Live since <time>` from `release_comments`), or whose release has not yet reached `Live since`.

## What Changes
Teach `refine.py` to parse `release_comments` `Live since` comments on closed own-repository issues named in `suspected_block` (reading each closed named issue's comments at most once per round and never reading open named issues), pass resolved release tags and live times to the proposal model in `release_states`, clear live release waits without posting owner questions, record resolved tags in `RefineRecordKey.RELEASE_TAG` (`store.py`), hold unlive release waits under `NextStep.BLOCKED` with `RefineRecordKey.BLOCKED_BY` until `Live since` arrives, bump `CONST_ROADMAP_REFINE_RULES_SINCE`, document the rule in `docs/roadmap/refine.md`, and add tests in `tests/roadmap/refine/test_roadmap_refine_release_wait.py`.

## Capabilities
- `roadmap-refine/waits`

## Impact
Refine stops asking the owner about releases that are already live or still rolling out after an issue closes, while keeping `NextStep.PERSON` unchanged for suspected blocks that name no issue of this repository.

## Feasibility
Confirmed in `src/devops_cli/roadmap/release_comments.py` (`Live since` marker format) and `src/devops_cli/roadmap/refine/refine.py` (`_Selection`, `_blocked_wait_details`, `_proposal_request`, `refine_one_item`, `_refine_marks`).

## Existing Tool Considered
Alternatives check of 2026-12-06 recorded `none`: the behavior is internal to refine reading `release_comments` comments from the repository store.
