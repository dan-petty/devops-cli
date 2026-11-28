# Design

## Decisions

- Extract `_application_context` and `application_chart_commands(trees, name, doc)` in `src/devops_cli/k8s/image_pins.py` so both `application_chart_commands` and `application_renders` invoke `_chart_command(trees, name, source, namespace, refs)` directly.
- In `src/devops_cli/k8s/catalog.py`, add `argv: tuple[str, ...] = ()` to `CatalogChartPull` and build it inside `collect_catalog_charts` using `SourceTrees(..., dry_run=True)` and `application_chart_commands`. Only resolve `repository_origin(env.repo)` when a chart source uses a `$<ref>/` value file, preserving zero subprocess calls when charts use local or inline values.
- In `_render_dry_run` (`src/devops_cli/commands/k8s/catalog.py`), pass `argv=chart.argv` to `PlannedRequest` so the printed plan matches the exact command line of a run.

## Rejected alternatives

- Call `collect_image_pins(env)` inside `_render_dry_run`: `collect_image_pins` calls `repository_origin`, `helm template`, and `kubectl kustomize` via `run_subprocess`, which records subprocess calls in fakes and fails the `no subprocess call is recorded` requirement of `k8s-service-catalog`.
- Build a separate command builder inside `_render_dry_run`: duplicates `_chart_command` and risks future flag drift.
