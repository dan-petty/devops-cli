# Design

## Context

See `proposal.md`, Why. The constraints that shape the approach:

- dcgm-exporter 4.9.0 serves the DCGM 4.7 names with its own units, and the cluster serves only those names since 2026-12-05. A query of an old name returns no series, not an error, so the load table silently loses its GPU rows and the catalog fact loses its data.
- The exporter serves utilisation as a 0-1 ratio and GPU memory in bytes. `DCGM_FI_DEV_FB_CAPACITY_BYTES` is the total memory of a GPU, in bytes, and the exporter collects it by default.
- The label that names a GPU host is `hostname`. The series carry no `Hostname`.
- `_render_case` (`src/devops_cli/prometheus/dashboard_queries.py:133-155`) evaluates the copy of the query that a case file holds and uses its panel target for the variables only, so a case passes after its panel query changed.
- `devops k8s check` runs the case files of `src/devops_cli/k8s/dashboard_queries/` against the dashboard of an environment tree (`src/devops_cli/k8s/check.py:156-169`), and a `ValueError` of the renderer becomes a finding (`src/devops_cli/k8s/check.py:138-141`).

## Goals / Non-Goals

**Goals:**

- Each product query reads a series that the cluster serves today.
- Each figure states its unit in its name, and the table renders that unit for a person.
- A case file cannot pass while it tests a query that its panel no longer runs.

**Non-Goals:**

- The chart, the image, the counter list, the alert rules and the dashboards: they are dan-petty/homelab work and are done there.
- The finding that `devops k8s check` reports for `devops-roadmap-service.json`, where `SERIES_NAME_PATTERN` (`src/devops_cli/k8s/check.py:24`) reads `devops_cli_item` inside the label name `label_roadmap_devops_cli_item`. It is another problem and no issue names it yet.
- A conversion constant or a compatibility mode: the repository is pre-1.0 and reads only the live names.

## Decisions

- **Read the new names only.** The GPU queries name `DCGM_FI_DEV_GPU_UTIL_RATIO` and `DCGM_FI_DEV_FB_USED_BYTES`, and group by `hostname`. Rejected: `DCGM_FI_DEV_GPU_UTIL_RATIO or DCGM_FI_DEV_GPU_UTIL`, which returns two series for each GPU while the old name has a 3-day history, and keeps a dead name in the code. Evidence: the census in #5085 counts 9 series of each new field and no result for each old one.
- **Keep the units of the exporter in the model.** `GpuLoad.mean_utilisation` holds the 0-1 ratio and `GpuLoad.peak_memory_mib` becomes `GpuLoad.peak_memory_bytes`. The table converts nothing: it renders the ratio with `:.0%` and the memory with `format_bytes` (`src/devops_cli/output/formatters/scalars.py:261`), which gives `1.0 GB` for 1073741824. Rejected: divide the bytes by 1048576 in the query to keep MiB, which adds a constant that can drift from the exporter, and a raw byte cell such as `25769803776`, which a person cannot read at a glance. The JSON output keeps the bytes, so a script that reads it needs no unit.
- **Filter the right-hand side of the join.** `_DEPLOYMENT` becomes `on (model_id) group_left (api_base) group by (model_id, api_base) (litellm_deployment_total_requests_total{api_base!=""})`, so the join reads only the deployment series that carry an `api_base`. Prometheus then answers the mean-in-flight query instead of HTTP 422 "found duplicate series for the match group ... on the right hand-side", which the extra series with no `api_base` causes. Rejected: leave the right-hand side unfiltered, which keeps the 422 and stops #4499's quiet check; a second issue for the join, which changes the same file in a parallel pull request (AGENTS.md rule 1).
- **Divide used bytes by capacity bytes in the catalog fact.** The query is `max by (modelName, gpu) (max_over_time((DCGM_FI_DEV_FB_USED_BYTES / DCGM_FI_DEV_FB_CAPACITY_BYTES)[{range}:5m]))`, with `base: 'DCGM_FI_DEV_FB_USED_BYTES'` and the grouping the fact has. Rejected: `DCGM_FI_DEV_FB_USED_BYTES / (DCGM_FI_DEV_FB_USED_BYTES + DCGM_FI_DEV_FB_FREE_BYTES)`, which needs two series and adds a sum that the capacity already gives; keep MiB, which the exporter no longer serves.
- **Refuse a case whose `expr` is not its panel query.** `_render_case` compares `case["expr"]` with `matched[0]["expr"]` after the check of the target count (`src/devops_cli/prometheus/dashboard_queries.py:142`) and before `interpolate` (`:147`), and raises `ValidationError` with the dashboard, the panel and the refId. The compare is of the raw text, as the test at `tests/prometheus/test_dashboard_queries.py:193` compares it. `_run_dashboard_promtool` already turns a `ValueError` into a finding, so `devops k8s check` reports it. Rejected: remove `expr` from the case files and read the query from the panel, which changes the case format, each case file and `docs/TESTING.md`; keep the guard in the test only, which reads the case files of `tests/fixtures/dashboard_queries/` and no case file of `src/devops_cli/k8s/dashboard_queries/`, so the two environment case files stay unguarded.
- **The case takes the text of its panel.** `src/devops_cli/k8s/dashboard_queries/llm-stack.yaml` names `DCGM_FI_PROF_SM_UTIL_RATIO` and `DCGM_FI_PROF_SM_OCCUPANCY_RATIO` in its input series and in its two `expr` lines, and the fake dashboard of `tests/commands/k8s/test_k8s_check.py` takes the same two lines, because `devops k8s check` runs the committed case file against the dashboard of the tree. Evidence: the archived change 2026-11-17-2407 records the two targets as `avg by (hostname, gpu, modelName) (DCGM_FI_PROF_SM_ACTIVE)` and `avg by (hostname, gpu, modelName) (DCGM_FI_PROF_SM_OCCUPANCY)`, which is the text the case holds, so the drift of #5085 is the renamed field and the case matches its panel again once it names the new one.

## Risks / Trade-offs

- The text of the panel targets of `GPU SM Activity and Occupancy` is in dan-petty/homelab, which this checkout does not hold, so the case may still differ from its panel in another way than the field name. → The task runs `uv run devops k8s check --k8s-dir repos/homelab/k8s` with the guard in place and before the case change: it must report the drift of `llm-stack.json`, and the case takes the text that the finding names. The same command after the case change must report no failure for `llm-stack.json`.
- The guard also covers `devops-roadmap-service.yaml`, whose 3 cases agree with their panels on 2026-12-07 (#5085). → The same live check names any drift, and a case that drifts takes the text of its panel in the same pull request.
- A GPU that serves no `DCGM_FI_DEV_GPU_UTIL_RATIO` series gets no row, because the report reads the utilisation series first and looks the memory up for each of them. → Accepted: that is what the report does today, and a GPU that runs a workload reports a utilisation.
- A fake cannot reproduce the HTTP 422 of Prometheus, because the duplicate series is the server's answer to the join. → The test asserts the query text, and the live `uv run devops prometheus query` of the mean-in-flight query with the window `1h` proves the answer before the merge. A query that still gets the 422 means that a match group holds two series with a non-empty `api_base`; the plan then stops, and the pull request carries the answer as the evidence.

## Open Questions

- Which exact text the panel targets of `GPU SM Activity and Occupancy` hold in dan-petty/homelab. The live check names it, and the case takes that text; no decision of the specs or of the task breakdown depends on the answer, because the requirement is that the case gives the query of its panel.
