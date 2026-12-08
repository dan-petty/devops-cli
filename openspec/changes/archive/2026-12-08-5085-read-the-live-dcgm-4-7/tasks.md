# Tasks

## 1. Read the live GPU fields and carry the units of the exporter

Kind: behavior. Reads: `src/devops_cli/ai/pool_load.py`, `src/devops_cli/commands/ai_gateway.py`, `src/devops_cli/output/formatters/scalars.py`, `tests/ai/test_llm_pool_metrics.py`. Changes: `src/devops_cli/ai/pool_load.py`, `src/devops_cli/commands/ai_gateway.py`, `tests/ai/test_llm_pool_metrics.py`.
Adds: `GpuLoad.peak_memory_bytes`. Removes: `GpuLoad.peak_memory_mib`.

- [x] 1.1 In `tests/ai/test_llm_pool_metrics.py` make `_fake_prometheus` and `_fake_prometheus_http` serve only the new names, the new units and the label `hostname`: the GPU `0` of the model `RTX 3090` on the host `gpu-node` with utilisation 0.42 and memory 1073741824, and on the host `gpu-node-2` with utilisation 0.10 and memory 536870912. Rewrite `test_pool_load_reports_views_of_each_backend` to assert the host, GPU, model, `mean_utilisation` and `peak_memory_bytes` of the two rows. Add a test whose query records each expression and asserts the two GPU queries are the ones of the requirement `GPU queries read the DCGM 4.7 field names`. Change `test_load_reports_the_pool_as_json` to assert 2 GPU rows with their hosts, and `test_load_table_and_an_empty_pool` to assert `42%`, `10%`, `1.0 GB`, `0.5 GB` and `gpu-node`. They fail first because `pool_load` reads the old names, the label `Hostname` and `peak_memory_mib`.
  - Verification: `$ uv run pytest -n 4 tests/ai/test_llm_pool_metrics.py` fails on the base
- [x] 1.2 In `src/devops_cli/ai/pool_load.py` set `by = "by (hostname, gpu, modelName)"`, read `DCGM_FI_DEV_GPU_UTIL_RATIO` in the utilisation query and `DCGM_FI_DEV_FB_USED_BYTES` in the memory query, take the host from `labels.get("hostname", "")`, and rename the field `peak_memory_mib` to `peak_memory_bytes` with no conversion. In `src/devops_cli/commands/ai_gateway.py` import `format_bytes` from `devops_cli.output`, render the utilisation with `:.0%`, render the memory with `format_bytes`, and rename the column `Peak Memory (MiB)` to `Peak Memory`
  - Verification: `$ uv run pytest -n 4 tests/ai/test_llm_pool_metrics.py` passes
- [x] 1.3 Regenerate the command pages, which carry the help text of `devops ai gateway load`
  - Verification: `$ uv run devops docs generate`

## 2. Join only the deployments that carry an api_base

Kind: behavior. Reads: `src/devops_cli/ai/pool_load.py`, `tests/ai/test_llm_pool_metrics.py`. Changes: `src/devops_cli/ai/pool_load.py`, `tests/ai/test_llm_pool_metrics.py`.

- [x] 2.1 In `tests/ai/test_llm_pool_metrics.py` answer the deployment counter for a deployment with `api_base` and for a series with no `api_base`, and write a test that records each expression, asserts that the mean-in-flight query holds `litellm_deployment_total_requests_total{api_base!=""}`, and asserts the backend rows of the report. It fails first because the join names the counter with no selector
  - Verification: `$ uv run pytest -n 4 tests/ai/test_llm_pool_metrics.py` fails on the base
- [x] 2.2 In `src/devops_cli/ai/pool_load.py` select the series with an `api_base` in `_DEPLOYMENT`: `on (model_id) group_left (api_base) group by (model_id, api_base) (litellm_deployment_total_requests_total{api_base!=""})`
  - Verification: `$ uv run pytest -n 4 tests/ai/test_llm_pool_metrics.py` passes
- [x] 2.3 Run the mean-in-flight query of `_backends` with the window `1h` on the Prometheus of the cluster, and put the rows and the absence of HTTP 422 in the pull request body. It needs `prometheus.url` and a network to the cluster
  - Verification: `$ uv run devops prometheus query 'sum by (api_base) (increase(litellm_llm_api_latency_metric_sum[1h]) * on (model_id) group_left (api_base) group by (model_id, api_base) (litellm_deployment_total_requests_total{api_base!=""})) / 3600'`

## 3. Refuse a case that is not the query of its panel

Kind: behavior. Reads: `src/devops_cli/prometheus/dashboard_queries.py`, `src/devops_cli/k8s/check.py`, `tests/prometheus/test_dashboard_queries.py`, `tests/commands/k8s/test_k8s_check.py`. Changes: `src/devops_cli/prometheus/dashboard_queries.py`, `tests/prometheus/test_dashboard_queries.py`, `tests/commands/k8s/test_k8s_check.py`.

- [x] 3.1 Write the failing tests. In `tests/prometheus/test_dashboard_queries.py` give the target of the `unfilled` sample the `expr` of its case, and add to `test_dashboard_query_helpers_reject_invalid_durations_derived_vars_and_missing_targets` a case whose `expr` differs from the `expr` of its target, which expects `ValidationError` with the dashboard, the panel and the refId. In `tests/commands/k8s/test_k8s_check.py` add a test that writes its own `monitoring/dashboards/llm-stack.yaml` whose case `expr` differs from the target of the fake dashboard, and asserts that `devops k8s check` exits 1, names `llm-stack.json`, the panel and the refId, and runs no promtool. They fail first because `_render_case` compares no `expr`
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_dashboard_queries.py tests/commands/k8s/test_k8s_check.py` fails on the base
- [x] 3.2 In `_render_case` of `src/devops_cli/prometheus/dashboard_queries.py` raise `ValidationError` when `case["expr"]` is not the `expr` of the matched target, after the check of the target count and before `interpolate`, with the dashboard, the panel and the refId in the message
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_dashboard_queries.py tests/commands/k8s/test_k8s_check.py` passes
- [x] 3.3 Run `devops k8s check` on the environment tree of a dan-petty/homelab checkout with the guard in place and the case file of group 4 not yet changed, and put the finding for `llm-stack.json` in the pull request body. The finding must name `GPU SM Activity and Occupancy` and the refId, because the live panel runs the DCGM 4.7 names and the case does not
  - Verification: `$ ! uv run devops k8s check --k8s-dir repos/homelab/k8s`

## 4. Read the live DCGM 4.7 series in the catalog and in the dashboard cases

Kind: other. Reads: `src/devops_cli/roadmap/project_review/catalog.yaml`, `src/devops_cli/k8s/dashboard_queries/llm-stack.yaml`, `tests/commands/k8s/test_k8s_check.py`. Changes: `src/devops_cli/roadmap/project_review/catalog.yaml`, `src/devops_cli/k8s/dashboard_queries/llm-stack.yaml`, `tests/commands/k8s/test_k8s_check.py`.

- [x] 4.1 In `src/devops_cli/roadmap/project_review/catalog.yaml` set the query of `prometheus.gpu_memory` to `max by (modelName, gpu) (max_over_time((DCGM_FI_DEV_FB_USED_BYTES / DCGM_FI_DEV_FB_CAPACITY_BYTES)[{range}:5m]))` and its `base` to `DCGM_FI_DEV_FB_USED_BYTES`, and keep the shape, the unit and the grouping
  - Verification: `$ uv run devops roadmap review run --dry-run`
- [x] 4.2 Name `DCGM_FI_PROF_SM_UTIL_RATIO` and `DCGM_FI_PROF_SM_OCCUPANCY_RATIO` in the input series and in the two `expr` lines of `src/devops_cli/k8s/dashboard_queries/llm-stack.yaml`, and give the fake dashboard `llm-stack.json` of `tests/commands/k8s/test_k8s_check.py` the same two targets. Rename the field in the canned promtool output of that test module and in the assertion that reads it. The `expr` of each case is the `expr` of its panel target, so the guard of group 3 passes
  - Verification: `$ uv run pytest -n 4 tests/commands/k8s/test_k8s_check.py`
- [x] 4.3 Run `devops k8s check` on the same environment tree again, and put the run with no failure for `llm-stack.json` in the pull request body. A finding for `llm-stack.json` names the text that the case must take; a finding for `devops-roadmap-service.json` names a case of that dashboard whose `expr` must take the text of its panel
  - Verification: `$ uv run devops k8s check --k8s-dir repos/homelab/k8s`

## 5. Document the guard and the case files of an environment tree

Kind: other. Reads: `docs/TESTING.md`. Changes: `docs/TESTING.md`.

- [x] 5.1 In the section `Dashboard queries` of `docs/TESTING.md` correct the last bullet, which says that a test fails for a case whose `expr` is not the query of its target: state that the renderer refuses such a case and that `devops k8s check` reports the refusal as a finding that names the dashboard, the panel and the refId. Add a bullet that names the case files of an environment tree, `src/devops_cli/k8s/dashboard_queries/<dashboard>.yaml`, which `devops k8s check` evaluates against the dashboard of the tree
  - Verification: `$ uv run devops docs check`

## 6. Integration checks

Kind: other. Reads: the files of groups 1 to 5. Changes: none.

- [x] 6.1 The three test modules of the change pass together
  - Verification: `$ uv run pytest -n 4 tests/ai/test_llm_pool_metrics.py tests/commands/k8s/test_k8s_check.py tests/prometheus/test_dashboard_queries.py`
- [x] 6.2 No stale DCGM field name is left in the product or its tests
  - Verification: `$ ! git grep -n -E "DCGM_FI_DEV_(GPU_UTIL|FB_USED|FB_FREE)\b|DCGM_FI_PROF_SM_(ACTIVE|OCCUPANCY)\b" -- src tests`
- [x] 6.3 No read of the label `Hostname` is left in the GPU queries or their tests
  - Verification: `$ ! git grep -n Hostname -- src/devops_cli/ai/pool_load.py tests/ai/test_llm_pool_metrics.py`
- [x] 6.4 No read of the old memory field is left
  - Verification: `$ ! git grep -n peak_memory_mib -- src tests`
- [x] 6.5 Every hook of the repository passes
  - Verification: `$ make lint`

## Workflow follow-up

- Pending a person: take the release that holds the change (`RELEASE_CYCLE.md`), so the step below runs on the released code.
- Pending an agent: after the release that holds the change, run `uv run devops ai gateway load` and post in one comment on #5085 the number of GPU rows, the number of backend rows and the result of each check of the command. Each GPU row has a host, a utilisation from 0 % to 100 % and a memory value, and the command gets no HTTP 422. The comment names no host and no backend address.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
