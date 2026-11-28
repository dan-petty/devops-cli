# Design

## Decisions
- **Reconcile only in `GitHubRoadmapStore.create_issue` on exit 124**: Check `proc.returncode == 124` (the exit code `run_gh` returns on `subprocess.TimeoutExpired`). Read at most the first page (`_NEWEST_ISSUES_PAGE = 10`) of `newest_issues_path(self._repo)` through `_listing_session().paginate(...)`, matching the first open non-pull-request issue whose `title` equals `title` and whose labels contain all `source/*` labels passed in `labels`. Generic `_write` stays unchanged because comment and label writes have no unique lookup key.
- **Immediate `Filed #N.` reporting**: Pass an optional `on_filed` callback into `apply_intake` / `_apply_decision` so CLI callers print `Filed #{number}.` as soon as `create_issue` returns, before follow-up writes run, while preserving `IntakeApplied.filed`.
- **Count external placements**: When `_apply_decision` catches `RoadmapItemChangedError`, check `store.item(issue_num, fresh=True)`. If another writer already set a `priority/*` label, treat the candidate as placed (`placed=1`, `placed_critical_or_p0` from the live priority, `filed=(issue_num,)` when newly created).
- **Distinct failure message after filing**: Carry `filed: bool` and `step: str` on `PlacementFailure`. When a failure occurs after `create_issue` returned an issue number, report `Filed #{number}.` with the failed step (`exc.operation` / step context) without printing `"the next run tries them again"`, while leaving pre-create failures on the existing retry message.

## Rejected alternatives
- **Retrying `POST /issues` in the same run**: Rejected because a timed-out POST may already have created the issue on GitHub and retrying would create a duplicate.
- **Using GitHub search API (`search/issues`)**: Rejected because search indexing lags newly created issues whereas `/issues?sort=created&direction=desc` reflects new creations immediately in one page read.
- **Reconciling inside `intake.py`**: Rejected because `GitHubRoadmapStore.create_issue` owns the `title`, `labels`, and REST session needed for lookup.
