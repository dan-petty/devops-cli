# Design

## Decisions
- **Ship `gold_score.json` as package data next to `resolve_measure.py`**: Matches how `question_class_cuts.json` and other `.json` files under `src/devops_cli/roadmap/` are bundled in the wheel.
- **Data directory precedes packaged score**: `live_run_problem` checks `gold_score_path()` first and reads the packaged score only when no data-directory file exists, so an operator override still wins. Accept an optional `packaged_path: Path | None = None` parameter on `live_run_problem` for deterministic tests without patching module attributes.
- **Read `roadmap.resolve.limit` when `--limit` is omitted**: Both live/plan `run_resolve` and `dry_run_resolve` in `resolve_cmd` resolve `effective_limit = settings.roadmap.resolve.limit if limit is None else limit` (except when `--item` targets one item, where `select_resolve_candidates` already ignores `limit`).
- **Remove only `--limit 5` from `workflowtemplate-roadmap-resolve.yaml`**: Keep `--plan` intact per #7280 ownership.

## Rejected alternatives
- **Evaluate the 87-case gold set on every pod run**: Rejected because each run executes every 4 hours and wastes model calls.
- **Store `gold_score.json` in Valkey or a persistent volume**: Rejected per ADR 0047 and to keep job pods stateless and reviewed in git.
