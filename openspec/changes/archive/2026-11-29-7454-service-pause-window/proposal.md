# Proposal: #7454

## Why

Maintenance windows require waiting until no roadmap runner Jobs start in the Service namespace. `devops ai quiesce` only gates AI calls and does not prevent Service polling from launching new runner Jobs.

## What Changes

- Add `CONST_ROADMAP_PAUSE_KEY` (`"roadmap:pause"`) and `src/devops_cli/roadmap/pause.py` using `roadmap_state_tier()` (`valkey-roadmap`) to store the pause end time with a matching TTL.
- Add `devops roadmap pause --until <time>` and `devops roadmap resume` commands in `roadmap_jobs.py` / `roadmap.py`.
- Mark Service poll rounds with `service_poll_context` in `RepoWorker._execute_batch`, log active pause end times in `ServiceManager._poll`, and gate new runner Job launches in `implement_submit.py`, `fix_checks_row.py`, and `job_launcher.launch` without touching running Jobs.
- Include `pause.until` in `GET /api/v1/status` and mount `status_router` on `create_service_app()`.

## Capabilities

- `service-rest-routes`: `GET /api/v1/status` reports `pause.until` while a maintenance pause is active.

## Impact

- `src/devops_cli/config/constants.py`, `src/devops_cli/roadmap/pause.py`, `src/devops_cli/roadmap/job_launcher.py`, `src/devops_cli/roadmap/implement/implement_submit.py`, `src/devops_cli/roadmap/fix_checks_row.py`
- `src/devops_cli/server/service.py`, `src/devops_cli/server/routes/status.py`, `src/devops_cli/commands/roadmap_jobs.py`, `src/devops_cli/commands/roadmap.py`, `src/devops_cli/lang/en/help.py`
- `tests/commands/test_roadmap_split.py`, `tests/roadmap/test_roadmap_pause.py`

## Feasibility

Verified against `valkey.cache.roadmap_state_tier`, `server/service.py` (`ServiceManager._poll`, `RepoWorker._execute_batch`), `job_launcher.launch`, and `server/routes/status.py`.

## Existing Tool Considered

Considered `kubernetes-sigs/kueue` (`ClusterQueue stopPolicy`), which lacks Workflow pause support, automatic TTL expiry, and Service status integration. Building in Valkey + Service poll gate reuses `roadmap_state_tier()`. Cost: ~70k tokens and ~2 days elapsed.
