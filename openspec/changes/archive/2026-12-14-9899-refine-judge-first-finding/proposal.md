## Why

Part 3 of #9819 asks to group `refine_judge` refusals over 14 days by finding, but no store holds the refusal finding once the item moves on. The `refine_judge` result line records `round`, `findings`, and `body_hash`, with no finding name.

## What Changes

- Add an optional `finding` name field to `log_judge_result` in `src/devops_cli/roadmap/refine/refine_judge.py`.
- Pass the leading rule (`findings[0].type.value`) when `refine_judge` refuses a proposal, and omit `finding` when `refine_judge` approves a proposal.
- Update the `refine_judge` row in `src/devops_cli/roadmap/job_result.py` and `docs/roadmap/job-success.md`.

## Capabilities

### Modified Capabilities
- `roadmap-refine/review`: Record the rule of the first open finding as `finding=<rule>` on each `refine_judge` refusal result line.

## Impact

- `src/devops_cli/roadmap/refine/refine_judge.py`
- `src/devops_cli/roadmap/job_result.py`
- `docs/roadmap/job-success.md`
- `tests/roadmap/refine/test_roadmap_refine_job_result.py`
