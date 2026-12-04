# Proposal: #4815

## Why

A closed job record loses the plan size because `stage.groups` is no longer written (#6197) and `_remove_staged` clears plan keys on close. In addition, `devops_cli_roadmap_stage_total` has no plan-size or item-class labels, so pass rates and implement failure rates by plan size cannot be read from closed job records or Prometheus counters without reading OpenSpec folders.

## What Changes

- Add `StageRecordKey.SIZE` (`stage.size`) holding `groups`, `tasks`, `requirements`, and `paths`, and exclude it from `STAGE_PLAN_KEYS` and `STAGE_REMOVAL_KEYS` so `_remove_staged` and plan rejections preserve it while a new staged plan overwrites it.
- Compute `stage.size` from the staged files using `parse_task_groups`, `read_spec`, and `group_files`.
- Add bounded labels `size_bucket` (`none`, `s`, `m`, `l`, `xl`) and `item_class` (`CONST_BRANCH_TYPES`, default `chore`) to `devops_cli_roadmap_stage_total`, `devops_cli_service_implement_jobs_total`, and `devops_cli_service_implement_failures_total`, primed at zero in `prime_service_counters`.
- Update `docs/TELEMETRY.md` (via `ROADMAP_STAGE_TOTAL` and `generator.py`) and `docs/ROADMAP_WORKFLOW.md`.

## Capabilities

- `roadmap-stage-size`: Persistent `stage.size` job record key, plan size measurement, bounded `size_bucket` and `item_class` labels across stage and implement counters, zero-series priming, and synchronized documentation.

## Impact

- Modified modules: `src/devops_cli/roadmap/stores/store.py`, `src/devops_cli/roadmap/stage/stage.py`, `src/devops_cli/roadmap/implement/implement_submit.py`, `src/devops_cli/server/counter_series.py`, `src/devops_cli/telemetry/instruments.py`, `src/devops_cli/docs/generator.py`.
- Added module: `src/devops_cli/roadmap/stage/stage_size.py`.
- Updated docs: `docs/TELEMETRY.md`, `docs/ROADMAP_WORKFLOW.md`.

## Feasibility

Verified against `origin/main`: `StageRecordKey`, `STAGE_PLAN_KEYS`, `STAGE_REMOVAL_KEYS`, `parse_task_groups`, `read_spec`, `group_files`, `emit_stage_results`, `_emit_implement_metrics`, and `prime_service_counters` are all present in their documented locations.

## Existing Tool Considered

Reuses the in-use `markdown-it-py` parser (`parse_task_groups`), `read_spec`, `group_files`, `commit_type`, and Prometheus client metrics in the repository. Cost to build the persistent record key, size-bucket classification, counter labels, priming, and docs updates is about 50,000 tokens and 1.5 hours.
