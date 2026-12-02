# Proposal: #5491

## Why

The stage review prompt (`src/devops_cli/ai/tasks/roadmap_stage_verify_tools.md`) tells the review model that an open finding sends the plan back `up to two repair rounds`. That count comes from `roadmap.stage.verify_repair_rounds` (default 2) and can be extended up to `roadmap.stage.verify_repair_rounds_ceiling` (default 4) while a review fixes more findings than it adds (#5491). Live deployments configure another value (such as 4), so the prompt gives the review model a wrong limit.

## What Changes

- Add `verify_repair_rounds` and `verify_repair_rounds_ceiling` to `_CALL_BUDGET_PLACEHOLDERS` in `src/devops_cli/roadmap/stage/stage_tools.py` so `with_call_budget` replaces `{{verify_repair_rounds}}` and `{{verify_repair_rounds_ceiling}}` from `roadmap.stage`.
- Update line 5 of `src/devops_cli/ai/tasks/roadmap_stage_verify_tools.md` to render `up to {{verify_repair_rounds}} repair rounds` and state that one more round can follow while a review fixes more findings than it adds, up to `{{verify_repair_rounds_ceiling}}` repair rounds in total.
- Add tests in `tests/roadmap/stage/test_roadmap_stage_verify.py` covering default settings, configured settings, absence of `up to two repair rounds`, and no unreplaced placeholders.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-stage/verification`: The review prompt renders base and ceiling repair-round counts from settings.

## Impact

- Code: `src/devops_cli/roadmap/stage/stage_tools.py`, `src/devops_cli/ai/tasks/roadmap_stage_verify_tools.md`
- Tests: `tests/roadmap/stage/test_roadmap_stage_verify.py`

## Feasibility

- `src/devops_cli/ai/tasks/roadmap_stage_verify_tools.md:5` holds literal `up to two repair rounds`.
- `src/devops_cli/roadmap/stage/stage_verify.py:598` passes `load_task_prompt("roadmap_stage_verify_tools.md")` through `with_call_budget(...)`.
- `src/devops_cli/roadmap/stage/stage_tools.py:103-117` defines `_CALL_BUDGET_PLACEHOLDERS` and substitutes matching `RoadmapStageConfig` fields (`verify_repair_rounds`, `verify_repair_rounds_ceiling` in `src/devops_cli/config/settings.py:1519-1526`).

## Existing Tool Considered

No open tool renders `roadmap.stage.verify_repair_rounds` and `roadmap.stage.verify_repair_rounds_ceiling` into this internal prompt file; `with_call_budget` already exists in `stage_tools.py` and extending its tuple takes two entries (~1k tokens, under 1 hour).
