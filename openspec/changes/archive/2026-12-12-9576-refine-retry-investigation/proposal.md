# Proposal: #9576

## Why
A refine retry after a judge refusal cannot check facts (#9576). `needs_investigation` in `src/devops_cli/roadmap/refine/refine.py` is true only for an open question that is not a person's, or a decision marked `(proposed)`, and `_validate_and_investigate` runs the read-tool agent (`search_code`, `list_files`, `read_file`) only then. A retry after a refusal puts the open findings in `request["judge_findings"]` but makes one model call with no tool. The model must correct a `false_premise` or `ignores_existing_code` finding (a count, a name, a file section) from the packed context alone. 5 of 5 sampled findings were true against the tree, so the judge is right and the retry cannot check the fact. In 12 hours (2026-12-12) 7 rows had tries 2 or more, `judge_refused`, `model_calls=1` and `tool_calls=0`. The items #8979, #8872, #7504, #1335, #8871 and #1339 failed 3 tries.

## What Changes
- Add `judge_findings_need_facts` to `refine.py`. It is true when a line of `judge_findings` names a finding of the type `false_premise` or `ignores_existing_code`.
- `_validate_and_investigate` runs `_investigate` when `needs_investigation` is true or `judge_findings_need_facts` is true for the request.
- Add a paragraph to `src/devops_cli/ai/tasks/roadmap_refine_investigation.md`: check each finding of `judge_findings` with the tools before the reply, then correct the fact or drop the claim.
- Update `docs/roadmap/refine.md` (What refine investigates).
- The limit of 3 tries (`roadmap.refine.max_tries`) and the soft-cap extension do not change. An investigation round costs about 1.0M to 1.4M tokens, against about 70k for a plain retry. The round runs only for a retry with a finding of those two types.

The change fits one pull request.

## Capabilities
- `roadmap-refine/investigation`: ADDED requirement "A retry with a fact finding runs the investigation".

## Impact
- A retry whose request holds a `false_premise` or `ignores_existing_code` finding makes the investigation calls with the tools, in addition to the one proposal call. A first round, and a retry after a form, path or `spec_delta_wrong` failure, do not.
- The cost of such a retry grows from about 70k tokens to about 1.0M to 1.4M tokens. The same round now has the means to clear the finding, so the 3 tries are not spent on a finding that the model cannot check.

## Feasibility
- `needs_investigation` (`src/devops_cli/roadmap/refine/refine.py`, the function before `_suspected_block`) reads the open questions and the decisions marked `(proposed)` only.
- `_judge_findings` (same file) returns the lines of `refine.judge_findings` and appends the whole failure of the earlier try. A finding line comes from `finding_line` (`src/devops_cli/roadmap/stage/stage_verify.py`) with the type in code marks, such as ``major `false_premise` at proposal (key_questions): ...``.
- The stored lines of the 12-hour measurement (`failing_items.json`) hold 7 `judge_refused` items, and each line names `false_premise` or `ignores_existing_code`.

## Existing Tool Considered
The investigation that the repository already has (`_investigate`, with `search_code`, `list_files` and `read_file` over `pydantic-ai`) covers the need. The change adds one gate and one paragraph of the prompt and builds no new tool. Build cost: about 30 lines, one test and one document edit, under 50k tokens. The change deletes no internal code.
