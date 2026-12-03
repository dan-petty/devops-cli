# Proposal: #8185

## Why

Refine records the step `failed` after 3 failed rounds of a job, and only an edit of the body of the item ends that wait. A release that ends the cause of the failure does not end it, so the items that failed on that cause stay failed, and no one is told to edit them. 18 open items hold `refine.next_step` `failed`: 12 of this repository, among them the 11 items of the check `acceptance_criteria` that a release ended, and 6 of another repository, among them the 3 items of the check `judge_refused` that #8182 corrects. The rule of #4795 gives one new round to a wait on a person that older rules set, and it does not read the step `failed`.

## What Changes

- A round that records a job failure records the version of its rules in `refine.rules`, in `src/devops_cli/roadmap/refine/refine.py`. A failed round writes no proposal, so it records no version today.
- The selection gives one new round to an unchanged item whose step `failed` was set by rules older than `CONST_ROADMAP_REFINE_RULES_SINCE`. A `failed` record with no version counts as older. The new round counts its tries from 1, so 3 new failures set `failed` again with the present version.
- `CONST_ROADMAP_REFINE_RULES_SINCE` in `src/devops_cli/config/constants.py` holds 2026-12-03T18:00:00Z, later than the time of the rule of #8248. Each open item that older rules left failed gets one round, and each wait on a person that older rules set gets one too.
- `docs/roadmap/refine.md` states that a `failed` step that older rules set gets one new round, gives the new time and lists the key in the table of the record. `docs/ROADMAP_WORKFLOW.md` states that a round that records a job failure records the version too.
- The limit of 3 tries, `CONST_ROADMAP_REFINE_MAX_TRIES`, is 3. The change adds no setting, no new check and no timer.

## Capabilities

- `roadmap-refine/proposal`: the job failure at the limit of tries, its record, and the new round that older rules give it.

## Impact

An item that older rules left at the step `failed` gets one new round with no body edit, and a round that records a job failure writes one more key of the job record. An item that the present rules set at `failed` keeps waiting for a body edit. The change fits one pull request.

## Dependencies

- No open plan creates a path that this change needs: the change reads the job record of an item and the constants of the roadmap, and no other open plan creates those.

## Feasibility

- The probe line says "The path `src/devops_cli/roadmap/refine/refine.py` is a file of the staging commit." and that file holds `_settled_step_wait` at `src/devops_cli/roadmap/refine/refine.py:3124`, which returns the wait of the steps `EDIT` and `FAILED` before `_wait_still_on` reads the version of the rules.
- The probe line says "The path `src/devops_cli/config/constants.py` is a file of the staging commit." and `CONST_ROADMAP_REFINE_RULES_SINCE` holds `datetime(2026, 12, 3, 16, 0, 0, tzinfo=UTC)` at `src/devops_cli/config/constants.py:3839`.
- `git grep -n "RefineRecordKey.RULES" src/devops_cli/roadmap/refine/refine.py` prints one line, `5225:        RefineRecordKey.RULES: _RULES_VERSION,`, so a round that writes a proposal records the version and the failure path of `_failure_marks` at `src/devops_cli/roadmap/refine/refine.py:5085` writes none.
- `git grep -n "and _set_by_older_rules" src/devops_cli/roadmap/refine/refine.py` prints `3393:    if (names_cause or step is NextStep.BLOCKED) and _set_by_older_rules(item, since):`, so the rule of #4795 reads a wait on a person and a blocked wait and never the step `failed`.
- The change moves the 18 open items whose numbers the issue names: each one holds the step `failed` and a version older than the new time, so each one gets one round. The rule reads no other item, because it selects on the recorded step and version alone.
- The first check of the implementation against the real system is `uv run devops gh issue list --state open --limit 1500 --json number,body --jq '.[] | select((.body // "") | test("\"refine.next_step\": \"failed\"")) | .number'`, which lists the items of a repository that hold the step `failed`.
- The second check is `uv run devops roadmap explain <number>` for one item of that list, which gives the wait of the step `failed` before the round and the new step after it.
- The count of open items whose wait on a person the new time also moves is unverified in this run: no command here reads the job records of the open items of both repositories. A person counts them before the merge with the first command of this section, with `"refine.next_step": "person"` in place of `failed`.

## Existing Tool Considered

The alternatives check of 2026-12-03 in the issue body gives the verdict `none` and names no tool: no open, maintained tool or library covers the wait rule of an internal roadmap job, and the issue asks for the project's own rule. The change builds its own code: about 3,000 tokens of code and tests to build, about 400 tokens to keep and maintain for each later change of the rule, and about 2 hours of work. This change builds its own tool.
