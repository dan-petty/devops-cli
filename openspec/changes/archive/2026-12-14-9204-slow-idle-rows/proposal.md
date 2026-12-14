# Change: Slow idle `refine`, `implement`, and `open` rows via `RowCadenceConfig` (#9204)

## Why
Quiet repositories currently run `refine`, `implement`, and `open` every 7 minutes (~19,302 GitHub requests/day outside `dan-petty/devops-cli`), even when no actionable work exists. `RefinePlan.queue` also counted waiting items, preventing quiet queues from reaching 0, and `implement` used a fixed interval with no queue.

## What Changes
- Subtract `len(selection.waiting)` from `len(ordered)` in `_select_round` (`src/devops_cli/roadmap/refine/refine.py`) so waiting items do not inflate `RefinePlan.queue` while items past the round limit remain counted.
- Inherit `RowCadenceConfig` in `RoadmapImplementConfig` (`src/devops_cli/config/settings.py`) with `interval_minutes` defaulting to `DEFAULT_ROADMAP_IMPLEMENT_INTERVAL_MINUTES` (7).
- Switch the `implement` row in `src/devops_cli/roadmap/run.py` to `cadence=attrgetter("implement")` and return `JobOutcome(queue=len(result.created) + int(result.waiting))` from `_run_implement_adapter`.
- Configure `interval_minutes: 30`, `backlog_interval_minutes: 7`, and `backlog_threshold: 1` for `roadmap.refine`, `roadmap.implement`, and `roadmap.open` in `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml`.
- Update `docs/CLUSTER.md` items 16 and 23, update instrument descriptions in `src/devops_cli/telemetry/instruments.py`, regenerate docs (`docs/TELEMETRY.md`, `docs/CONFIGURATION.md`, `docs/ENV_VARS.md`), and add tests.

## Impact
- Affected specs: `roadmap-row-cadence`
- Affected code: `src/devops_cli/roadmap/refine/refine.py`, `src/devops_cli/config/settings.py`, `src/devops_cli/roadmap/run.py`, `src/devops_cli/telemetry/instruments.py`
- Affected manifests: `k8s/devops/configmap.yaml`, `k8s/devops/configmap-sandbox.yaml`
- Affected docs: `docs/CLUSTER.md`, `docs/TELEMETRY.md`, `docs/CONFIGURATION.md`, `docs/ENV_VARS.md`
- Affected tests: `tests/roadmap/test_roadmap_refine_queue_waiting.py`, `tests/roadmap/implement/test_roadmap_implement_cadence_backlog.py`, `tests/config/test_roadmap_row_cadence_settings.py`, `tests/security/test_config_declarations.py`
