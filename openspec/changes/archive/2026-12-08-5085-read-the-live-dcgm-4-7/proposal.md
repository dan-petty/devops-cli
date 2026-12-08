# Proposal: #5085

## Why

Since 2026-12-05 the cluster serves only the DCGM 4.7 field names of dcgm-exporter 4.9.0, with the units of that release and the label `hostname`, and the product still reads `DCGM_FI_DEV_GPU_UTIL` in percent, `DCGM_FI_DEV_FB_USED` in MiB and the label `Hostname`. So `devops ai gateway load` gets no GPU row, its Host column is empty, GPUs of two hosts with one index and model merge into one row, and the `prometheus.gpu_memory` fact of the review catalog gets no data; the same command also stops on HTTP 422, because the `_DEPLOYMENT` join matches the deployment series that hold no `api_base` as well.

## What Changes

- `src/devops_cli/ai/pool_load.py` reads `DCGM_FI_DEV_GPU_UTIL_RATIO`, a 0-1 ratio, and `DCGM_FI_DEV_FB_USED_BYTES`, in bytes, groups them by `hostname`, `gpu` and `modelName`, and takes the host of a row from the `hostname` label. It names no `DCGM_FI_DEV_GPU_UTIL`, `DCGM_FI_DEV_FB_USED` and no `Hostname`.
- `GpuLoad.peak_memory_mib` becomes `GpuLoad.peak_memory_bytes`, and `GpuLoad.mean_utilisation` keeps its name and holds the 0-1 ratio. The model keeps the units of the exporter, with no conversion constant.
- The `_DEPLOYMENT` join of `src/devops_cli/ai/pool_load.py` selects only `litellm_deployment_total_requests_total{api_base!=""}`, so each match group of the join holds one series on its right-hand side.
- `src/devops_cli/commands/ai_gateway.py` shows the ratio with `:.0%` and the memory with `format_bytes` of `src/devops_cli/output/formatters/scalars.py` under the column `Peak Memory`, and the JSON output keeps the bytes of `peak_memory_bytes`.
- `src/devops_cli/roadmap/project_review/catalog.yaml` reads `prometheus.gpu_memory` as `max by (modelName, gpu) (max_over_time((DCGM_FI_DEV_FB_USED_BYTES / DCGM_FI_DEV_FB_CAPACITY_BYTES)[{range}:5m]))`, with `base: 'DCGM_FI_DEV_FB_USED_BYTES'` and the grouping it has.
- `src/devops_cli/k8s/dashboard_queries/llm-stack.yaml` names `DCGM_FI_PROF_SM_UTIL_RATIO` and `DCGM_FI_PROF_SM_OCCUPANCY_RATIO` in its input series and in its two `expr` lines.
- `src/devops_cli/prometheus/dashboard_queries.py` refuses a case whose `expr` is not the `expr` of its panel target, and `devops k8s check` reports that refusal as a finding for the dashboard. Today the guard lives only in `tests/prometheus/test_dashboard_queries.py:193`, which reads the case files of `tests/fixtures/dashboard_queries/` and no case file of `src/devops_cli/k8s/dashboard_queries/`.
- `tests/ai/test_llm_pool_metrics.py`, `tests/commands/k8s/test_k8s_check.py` and `tests/prometheus/test_dashboard_queries.py` serve only the new names, the new units and the label `hostname`.
- `docs/TESTING.md` states the guard and names the case files of an environment tree.
- The change carries a spec delta: it adds the capability `llm-pool-load` and modifies the requirement `Dashboard panel cases run through promtool` of `k8s-environment-check`, because the output of a command and the finding of a check are observable. The review catalog is data: no requirement of `roadmap-project-review` names the query of one fact, and the requirement `The shipped catalog covers the review facts` keeps its Kubernetes Q20 fact, so that file changes with no delta.
- The change fits one pull request. The chart, the image, the counter list, the alert rules and the dashboards are dan-petty/homelab work and are done there.

## Capabilities

### New Capabilities

- `llm-pool-load`: the `devops ai gateway load` report: the Prometheus queries of the gateway's backends and of the GPUs, the units each figure carries, and the table it prints.

### Modified Capabilities

- `k8s-environment-check`: the promtool cases of a dashboard panel must give the query of that panel, and a case that gives another query is a finding of `devops k8s check`.

## Impact

- Code: `src/devops_cli/ai/pool_load.py`, `src/devops_cli/commands/ai_gateway.py`, `src/devops_cli/prometheus/dashboard_queries.py`, `src/devops_cli/roadmap/project_review/catalog.yaml`, `src/devops_cli/k8s/dashboard_queries/llm-stack.yaml`.
- Tests: `tests/ai/test_llm_pool_metrics.py`, `tests/commands/k8s/test_k8s_check.py`, `tests/prometheus/test_dashboard_queries.py`.
- Documents: `docs/TESTING.md`.
- The live system: the Prometheus of the cluster and the environment tree of a dan-petty/homelab checkout.
- Size: `git grep -n -E "DCGM_FI_DEV_(GPU_UTIL|FB_USED|FB_FREE)\b|DCGM_FI_PROF_SM_(ACTIVE|OCCUPANCY)\b" -- src tests` gives 19 lines in 5 files, `git grep -n Hostname -- src/devops_cli/ai/pool_load.py tests/ai/test_llm_pool_metrics.py` gives 7 lines in 2 files, `git grep -n peak_memory -- src tests` gives 4 lines in 3 files, and `ls src/devops_cli/k8s/dashboard_queries/*.yaml tests/fixtures/dashboard_queries/*.yaml` gives 10 case files.

## Feasibility

- The field names, the units and the label come from the release notes of dcgm-exporter 4.9.0 (https://github.com/NVIDIA/dcgm-exporter/releases/tag/4.9.0), which #5085 cites: the release renames the default and profiling fields to their DCGM 4.7 names, gives utilisation as a 0-1 ratio and GPU memory as bytes, collects `DCGM_FI_DEV_FB_CAPACITY_BYTES` by default, and renames the label `Hostname` to `hostname` (https://github.com/NVIDIA/dcgm-exporter/pull/655).
- The cluster serves those names and no old name. The census in #5085 (2026-12-06, `uv run devops prometheus query 'count(<name>)'`) gives 9 series of each of `DCGM_FI_DEV_GPU_UTIL_RATIO`, `DCGM_FI_DEV_FB_USED_BYTES` and `DCGM_FI_DEV_FB_CAPACITY_BYTES`, 5 series of each profiling field, and no result for each old name.
- `git grep` in this checkout confirms the product still reads the old names: 19 lines in the 5 files above. Separately, `git grep -n peak_memory_mib -- src tests` gives 4 lines in 3 files, and `git grep -n Hostname -- src/devops_cli/ai/pool_load.py tests/ai/test_llm_pool_metrics.py` gives 7 lines in 2 files.
- `uv run pytest -n 4 tests/ai/test_llm_pool_metrics.py tests/commands/k8s/test_k8s_check.py tests/prometheus/test_dashboard_queries.py` gives 65 passed on this tree, so the fakes and the guard tests run offline and the base is green.
- `uv run devops roadmap review run --dry-run` loads `catalog.yaml` through `load_catalog` (`src/devops_cli/commands/roadmap_review.py:81`) before it prints anything, and exits 0 on this tree, so the command is the proof of the catalog change. The loader refuses a `base` metric that the query does not name (`src/devops_cli/roadmap/project_review/catalog.py:363`), and the new query names `DCGM_FI_DEV_FB_USED_BYTES`.
- `_render_case` (`src/devops_cli/prometheus/dashboard_queries.py:133-155`) matches the target of a case and uses it for the variables only; it compares no `expr`. `_run_dashboard_promtool` (`src/devops_cli/k8s/check.py:138-141`) turns a `ValueError` of the renderer into a finding, and `ValidationError` is a `ValueError` (`src/devops_cli/exceptions/validation.py:13`).
- The archived change 2026-11-17-2407 records the targets of the panel `GPU SM Activity and Occupancy` as `avg by (hostname, gpu, modelName) (DCGM_FI_PROF_SM_ACTIVE)` and `avg by (hostname, gpu, modelName) (DCGM_FI_PROF_SM_OCCUPANCY)`, the text that `src/devops_cli/k8s/dashboard_queries/llm-stack.yaml:22` and `:31` hold. The drift that #5085 reports is therefore the field name that the homelab upgrade renamed, and the case takes the text of its panel again once it names the new field.
- Not confirmed here: the text of the panel targets in a dan-petty/homelab checkout, because this checkout holds no clone of that repository, and the answer of the live Prometheus. The tasks name the two live commands, and the design records both as risks.
- The premise holds, so no re-scope is needed. The catalog fact keeps its id and its Kubernetes Q20 entry, and the load table keeps its columns.

## Existing Tool Considered

NVIDIA/dcgm-exporter (https://github.com/NVIDIA/dcgm-exporter), Apache-2.0, maintained, is in use: its 4.9.0 release serves the DCGM 4.7 names and units that the cluster now writes. It cannot rewrite this repository's queries, its catalog fact, its table, its case files or its tests, so the change is the rewrite of those references and adds no component.

The change deletes `GpuLoad.peak_memory_mib`, the three reads of the label `Hostname` in `_gpus`, the column label `Peak Memory (MiB)`, and each old DCGM field name in the 5 files above. It deletes no module and no function.
