# Design

## Decisions
- Reuse Alertmanager `/api/v2/silences` via a shared `fetch_alertmanager_silences` helper in `src/devops_cli/roadmap/incident.py` and match active, pending, and expired silences against historical firing intervals.
- Keep `body` excluded from serialized listing records by computing `pending_person_count` inside `read_listing` before stripping `body`.
- Leave `roadmap.project_review.toil_minutes` unset (`None`) by default so toil never fabricates a zero value when unconfigured.
- Place golden-signal, capacity, and toil helpers in `src/devops_cli/roadmap/project_review/sre_signals.py` to keep `sre.py` focused and within complexity limits.

## Rejected alternatives
- Re-fetching raw Alertmanager state only for active silences: rejected because expired silences in the 7-day window must suppress historical alert windows.
- Treating missing toil sources or unset `toil_minutes` as `0`: rejected per DESIGN C12 e; missing inputs must state a reason.
