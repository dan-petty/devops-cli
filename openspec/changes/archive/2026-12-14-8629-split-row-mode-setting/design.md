# Design: Add the split row mode setting

## Architecture

- `RoadmapSplitConfig` follows `RoadmapResolveConfig` and `RoadmapPagesHealthConfig`, exposing `mode: Annotated[RowMode, Variable()] = Field(default=DEFAULT_ROADMAP_SPLIT_MODE)`.
- `_resolve_split_mode(*, plan_only: bool) -> RowMode` in `src/devops_cli/commands/roadmap_jobs.py` returns `"plan"` whenever `--plan` is set, and otherwise reads `load_settings().roadmap.split.mode`.
- `split_cmd` handles `--dry-run` first, then resolves the mode before `_row_targets`, `_skip_scheduled_run_if_paused`, or `_open_store`. In mode `off`, it prints `MESSAGES.roadmap.split_mode_off` and returns with exit code 0 and zero GitHub requests.
- `k8s/devops/workflowtemplate-roadmap-split.yaml` omits `--plan`, and `k8s/devops/configmap.yaml` sets `roadmap.split.mode: plan` per ADR 0021 rule 5 so a later ConfigMap edit switches the row to `on` without a release.

## Testing

- `tests/config/test_roadmap_split_settings.py` checks default `plan`, valid values `off`/`plan`/`on`, and rejection of unknown values.
- `tests/roadmap/split/test_roadmap_split.py` tests `off`, `plan`, `on`, and `--plan` with `on`/`off` over `GitHubFake`.
- `tests/commands/k8s/test_k8s_devops_stack.py` checks `workflowtemplate-roadmap-split.yaml` args without `--plan` and `configmap.yaml` `roadmap.split.mode == "plan"`.
