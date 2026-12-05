# Proposal: #8645

## Why
`src/devops_cli/roadmap/steps/inherit.py:214` calls `store.comment(...)` directly instead of routing its job comment through `RoadmapStore.job_comment`. Because `#5510` and `#6200` merged around the same time, `tests/invariants/test_architectural_invariants.py::test_no_direct_comment_calls_outside_writer` fails on `origin/main` and blocks CI shards across branches.

## What Changes
- Add `CONST_ROADMAP_INHERIT_COMMENT_MARKER` in `src/devops_cli/config/constants.py`.
- Register `CommentJob.INHERIT` in `src/devops_cli/roadmap/stores/comment_registry.py`.
- Update `run_inherit` in `src/devops_cli/roadmap/steps/inherit.py` to write its blocker priority-raise comment via `store.job_comment(CommentTarget.issue(blocker), JobComment(...))`.
- Assert the registered inherit marker on written comments in `tests/roadmap/steps/test_roadmap_step_inherit.py`.

## Capabilities
- `roadmap-inherit`: `run_inherit` routes blocker priority comments through the central `job_comment` writer with `CommentJob.INHERIT`.

## Impact
- `src/devops_cli/config/constants.py`
- `src/devops_cli/roadmap/stores/comment_registry.py`
- `src/devops_cli/roadmap/steps/inherit.py`
- `tests/roadmap/steps/test_roadmap_step_inherit.py`

## Feasibility
- Confirmed on `origin/main` commit `8e5ebd932` by running `uv run pytest tests/invariants/test_architectural_invariants.py -n 0 -k direct_comment_calls`.

## Existing Tool Considered
- Internal central comment registry (`CommentJob`, `JobComment`, `RoadmapStore.job_comment`): reuses the existing writer and marker registry rather than adding any bypass or new library.
