# Design

## Decisions
- **Reuse `onboard_repository` directly from `src/devops_cli/github/onboard/service_onboard.py`**: Run a read-only check pass (`confirm=False, wait_for_checks=False`) over rows `{2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 15, 16}` (plus `run_onboard_for_repo` / `run_onboard_managed_repos`), then run a scoped write pass (`confirm=True, only=frozenset({8, 9}), wait_for_checks=False`) only when row 8 or 9 is `RowState.PENDING`, and re-evaluate the read-only pass once if writes occurred so the issue body converges cleanly on Round 1 and Round 2 sends zero writes.
- **No check-run polling in automated Service runs**: Gate `/check-runs` reads and `_wait_for_checks` in `src/devops_cli/github/onboard/template_pr.py` behind `OnboardOptions.wait_for_checks: bool = True`.
- **Single idempotent onboarding issue**: Identify the open issue via `CONST_ROADMAP_ONBOARD_ISSUE_MARKER`, redact rendered bodies with `mask_secrets(..., syntax="data")`, `POST` when absent and `PATCH` only when the body differs. Keep `RowState.NOT_READABLE` (such as missing `copier`) non-failing while recording person steps in the issue and skipping writes.
- **`onboard` status row cadence and position**: Place `onboard` right after `release_comments` and before `github_status`/`cloudflare_status` in `STATUS_LANE_ROWS` (`src/devops_cli/roadmap/run.py`) with `needs_clone=False`, `first_run_due=True`, and prime interval `DEFAULT_ROADMAP_ONBOARD_INTERVAL_MINUTES = 241`.
- **`devops roadmap explain` link**: Populate `Explanation.onboarding_issue` from open store issues matching `CONST_ROADMAP_ONBOARD_ISSUE_MARKER` when `stage` rejects an item with `CONST_OPENSPEC_CONFIG_PATH` in its reason, and render `MESSAGES.roadmap.explain_onboarding_issue`.

## Rejected alternatives
- **Duplicate onboarding logic inside `src/devops_cli/roadmap/`**: Rejected; copying row checks creates two code paths that drift from `src/devops_cli/github/onboard/run.py`.
- **Spawn `devops repos onboard` as a subprocess**: Rejected; in-process `onboard_repository` already accepts `GitHubSession`, `Settings`, and `OnboardOptions`.
- **Run all onboarding rows with `confirm=True`**: Rejected; `template_pr.py` / `settings_rows.py` rows 2, 10, and 11 modify repository settings, rulesets, and merges, which belong to a person per `AGENTS.md` and `src/devops_cli/github/onboard/routes.py`.
- **Fail the row when `copier` is missing (`NOT_READABLE`)**: Rejected; failing repeats alert noise instead of recording the `uv tool install copier` person step in the onboarding issue without writes.
