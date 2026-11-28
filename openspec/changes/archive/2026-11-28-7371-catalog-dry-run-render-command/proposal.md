# Proposal: #7371

## Why

`devops k8s catalog --dry-run` builds its own simplified `helm template` line in `_render_dry_run` instead of the command built for a real run. It misses `--namespace`, `--skip-tests`, `--values`, uses `application` instead of `helm.releaseName`, and prints `--repo` for OCI chart references.

## What Changes

- Extract `application_chart_commands` in `src/devops_cli/k8s/image_pins.py` so both `application_renders` and the catalog dry run share the same `_chart_command` builder.
- Extend `CatalogChartPull` and `collect_catalog_charts` in `src/devops_cli/k8s/catalog.py` to build each chart's `argv` with `application_chart_commands` without spawning any subprocess when no `$ref` values file needs origin resolution.
- Pass `chart.argv` to `PlannedRequest` in `_render_dry_run` (`src/devops_cli/commands/k8s/catalog.py`).
- Add regression test coverage in `tests/k8s/test_k8s_catalog.py`.

## Capabilities

- `k8s-service-catalog`: Update the `Dry run` requirement so each planned `helm template` command matches `application_renders`, handles OCI references without `--repo`, and still runs no subprocess.

## Impact

- Modified files: `src/devops_cli/k8s/image_pins.py`, `src/devops_cli/k8s/catalog.py`, `src/devops_cli/commands/k8s/catalog.py`, `tests/k8s/test_k8s_catalog.py`.
- No breaking API changes and no new external tools.

## Feasibility

Confirmed in `src/devops_cli/commands/k8s/catalog.py:30-55` (`_render_dry_run` hardcodes `["helm", "template", chart.application, chart.chart, "--repo", chart.repo_url, "--version", chart.version]`) and `src/devops_cli/k8s/image_pins.py:260-320` (`_chart_command`).

## Existing Tool Considered

None. The alternatives check of `2026-11-27` in #7371 recorded verdict `none`: general Helm clients do not build a catalog plan from Argo CD Applications. Reusing `_chart_command` costs ~6k tokens and ~30 minutes without adding a tool.
