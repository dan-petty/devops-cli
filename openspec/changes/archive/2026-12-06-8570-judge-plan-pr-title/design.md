# Design

## Decisions
- Extend `kind_of` so `implement_pr == pull_str` always checks `is_plan_title_prefix(title, has_spec_scope=has_spec_scope)` regardless of whether `stage.pr` also holds the pull request number.
- Track `RunReport.delivered_title` in `RunReport.delivery_metadata` and `_open_draft` so `RunReport.end_drafted` (and post-delivery stops) recognize when delivery metadata already replaced the stage-plan title, even when a test fake serves static `GET /pulls/{n}` status payloads.
- Guard `prepare_implement`, `RunReport.stop`, and `RunReport.end_drafted` with `is_stage_plan_pull`, which evaluates `kind_of` with a synthetic `implement.pr` against the pull request title from GitHub (or `delivered_title`).

## Rejected alternatives
- Only fixing `kind_of` without guarding `prepare_implement` and `RunReport`: rejected because writing `implement.pr` onto an open stage-plan pull request before delivery leaves misleading tracking state on stopped or in-progress items.
