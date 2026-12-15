## Why

A maintenance pause (`roadmap:pause` in `valkey-roadmap`, checked by `is_service_poll_paused()`) already stopped `implement`, `fix_checks`, and `job_launcher` from creating new Workflows, but `stage_submit.py` and `alternatives_submit.py` still claimed items and called `api.create_workflow` while a maintenance pause was active (#7820).

## What Changes

- Check `is_service_poll_paused()` in `src/devops_cli/roadmap/stage/stage_submit.py` (`run_stage_round` and `_submit`) before claiming items or calling `api.create_workflow`.
- Check `is_service_poll_paused()` in `src/devops_cli/roadmap/alternatives_submit.py` (`run_alternatives_round`) before calling `api.create_workflow`.
- Add pause and resume tests in `tests/roadmap/stage/test_roadmap_stage_submit.py` and `tests/roadmap/test_roadmap_alternatives_pod.py`.

## Capabilities

### Modified Capabilities
- `roadmap-maintenance-pause`: Pause `stage` and `alternatives` Service Workflow submissions while `is_service_poll_paused()` is true.

## Impact

- `src/devops_cli/roadmap/stage/stage_submit.py`
- `src/devops_cli/roadmap/alternatives_submit.py`
- `tests/roadmap/stage/test_roadmap_stage_submit.py`
- `tests/roadmap/test_roadmap_alternatives_pod.py`
