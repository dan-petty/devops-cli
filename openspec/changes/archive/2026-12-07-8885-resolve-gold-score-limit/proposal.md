# Proposal: #8885

## Why
`devops roadmap resolve` cannot run without `--plan` inside the cluster pod because `live_run_problem` checks only `roadmap_eval/resolve/gold_score.json` in `DEVOPS_CLI_DATA_DIR`, which is an `emptyDir` volume in `k8s/devops/workflowtemplate-roadmap-resolve.yaml`. In addition, `roadmap.resolve.limit` exists in settings (`src/devops_cli/config/settings.py`) and `k8s/devops/configmap.yaml`, but `resolve_cmd` never reads it when `--limit` is omitted and the WorkflowTemplate passes `--limit 5`.

## What Changes
- Run `devops roadmap eval resolve` and commit the passing score at `src/devops_cli/roadmap/gold_score.json` as package data.
- Update `live_run_problem` (`src/devops_cli/roadmap/resolve_measure.py`) to read `gold_score_path()` in the data directory first, then fall back to the packaged `gold_score.json`.
- Update `resolve_cmd` (`src/devops_cli/commands/roadmap_jobs.py`) to fall back to `roadmap.resolve.limit` when `--limit` is omitted.
- Remove `--limit 5` from `k8s/devops/workflowtemplate-roadmap-resolve.yaml` (keeping `--plan`, which #7280 owns).
- Update `HELP.roadmap.resolve` and `HELP.roadmap.resolve_limit` (`src/devops_cli/lang/en/help.py`) to name the packaged score and `roadmap.resolve.limit`, and regenerate `docs/commands/roadmap.md`.

## Capabilities

### Modified Capabilities
- `roadmap-resolve`: Fall back to packaged `gold_score.json` when the data directory holds no score, read `roadmap.resolve.limit` when `--limit` is omitted, and remove `--limit` from the WorkflowTemplate.

## Impact
- `src/devops_cli/roadmap/gold_score.json` (new package data file)
- `src/devops_cli/roadmap/resolve_measure.py`
- `src/devops_cli/commands/roadmap_jobs.py`
- `src/devops_cli/lang/en/help.py`
- `k8s/devops/workflowtemplate-roadmap-resolve.yaml`
- `docs/commands/roadmap.md`
- `tests/roadmap/test_roadmap_resolve_answer.py`, `tests/roadmap/test_roadmap_resolve.py`

## Feasibility
Confirmed in `src/devops_cli/roadmap/resolve_measure.py:101-120`, `src/devops_cli/commands/roadmap_jobs.py:316-374`, `src/devops_cli/config/settings.py:2303-2315`, `k8s/devops/workflowtemplate-roadmap-resolve.yaml:65`, and by running `UV_COMPILE_BYTECODE=0 uv run devops roadmap eval resolve` (`58/58` answers matched, `19/19` P_STEP criteria, `0/10` OWNER answered).

## Existing Tool Considered
Uses `devops roadmap eval resolve` (#8283), existing `roadmap.resolve.limit` settings (ADR 0048), and Hatchling package data alongside the existing `.json` files in `src/devops_cli/roadmap/`.
