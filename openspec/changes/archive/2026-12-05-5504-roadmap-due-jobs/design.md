# Design

## Decisions

- **Pure functional core (`due_jobs`)**: Takes `DueSubject(item, pulls, running_units, watch_states, effort_passes, outside_hash)` (or `Item` directly) with zero I/O or global mutable state, delegating phase derivation to `phase.py` and PR repair/status steps to `watch.due_steps`.
- **Single source of truth for PR steps**: Maps `DueStep` values returned by `due_steps(state)` into `Job` members instead of reimplementing verdict/repair predicates.
- **Outside hash excludes both marker blocks**: Uses `hash_text(text_of_a_person(item.body))` so editing only `<!-- devops-roadmap-refine:start -->...<!-- devops-roadmap-refine:end -->` preserves the outside hash and keeps `ALTERNATIVES` / premise checks non-due.
- **One Staged path**: When `phase` is `Phase.STAGED`, evaluates either `effort_passes=True` continuation (PR watch step if present, else `IMPLEMENT`) or `effort_passes=False` G1 wait/watch steps, never returning both continuation and G1 ready/stage paths together.
- **Pipeline table in `docs/ROADMAP_WORKFLOW.md`**: Documents every active job row listed in `docs/roadmap/jobs.md` plus `ROW_TOKEN_PERMISSIONS` row names and unbuilt row issues (`#4574`, `#4540`, etc.).

## Rejected alternatives

- **Duplicating `watch.py` verdict rules inside `due.py`**: Would diverge from existing `due_steps` repair/conflict guards.
- **Including unbuilt planned jobs in `Job` runtime predicates**: Kept runtime `Job` enum focused on runnable jobs/steps today, while unbuilt jobs are documented with their issue links in the workflow table.
