# llm-pool-load Specification

## Purpose

The `devops ai gateway load` report: the Prometheus queries of the gateway's backends and of the GPUs, the units each figure carries, and the table that a person reads.

## Requirements

### Requirement: GPU queries read the DCGM 4.7 field names

The GPU queries of `devops ai gateway load` SHALL read `DCGM_FI_DEV_GPU_UTIL_RATIO` and `DCGM_FI_DEV_FB_USED_BYTES`, and SHALL group them by `hostname`, `gpu` and `modelName`. They SHALL name neither `DCGM_FI_DEV_GPU_UTIL`, `DCGM_FI_DEV_FB_USED`, `DCGM_FI_DEV_FB_FREE` nor the label `Hostname`.

#### Scenario: The query of each GPU figure

- **WHEN** `uv run pytest -n 4 tests/ai/test_llm_pool_metrics.py` runs the report over the window `1h` with a query that records each expression the report builds
- **THEN** the utilisation query is `avg by (hostname, gpu, modelName) (avg_over_time(DCGM_FI_DEV_GPU_UTIL_RATIO[1h]))` and the memory query is `max by (hostname, gpu, modelName) (max_over_time(DCGM_FI_DEV_FB_USED_BYTES[1h]))`

### Requirement: A GPU row holds its host

The report SHALL give one GPU row for each `hostname` and `gpu` pair, and the host of a row SHALL be the `hostname` label of its series.

#### Scenario: Two hosts with one GPU index and one model

- **WHEN** `uv run pytest -n 4 tests/ai/test_llm_pool_metrics.py` runs a fake Prometheus that serves the GPU `0` of the model `RTX 3090` on the hosts `gpu-node` and `gpu-node-2`
- **THEN** the report holds two GPU rows, and their hosts are `gpu-node` and `gpu-node-2`

### Requirement: GPU load carries the units of the exporter

The mean utilisation of a GPU SHALL be the 0-1 ratio that the exporter serves, with no conversion, and its peak memory SHALL be in bytes under the field `peak_memory_bytes`.

#### Scenario: A ratio sample and a byte sample

- **WHEN** `uv run pytest -n 4 tests/ai/test_llm_pool_metrics.py` runs a fake Prometheus that serves 0.42 for `DCGM_FI_DEV_GPU_UTIL_RATIO` and 1073741824 for `DCGM_FI_DEV_FB_USED_BYTES`
- **THEN** the GPU row gives `mean_utilisation` 0.42 and `peak_memory_bytes` 1073741824

### Requirement: The load table shows a percentage and a readable size

The GPUs table of `devops ai gateway load` SHALL show the mean utilisation as a percentage and the peak memory with the byte formatter of the CLI under the column `Peak Memory`, and the JSON output SHALL hold the bytes of `peak_memory_bytes`.

#### Scenario: The table of a GPU at 42 % with 1 GiB of memory

- **WHEN** `uv run pytest -n 4 tests/ai/test_llm_pool_metrics.py` renders the table of the samples above, and the report as JSON
- **THEN** the utilisation cell is `42%`, the memory cell is `1.0 GB`, and the JSON holds 1073741824 in `peak_memory_bytes`

### Requirement: The backend join reads only deployments with an api_base

The join that attaches `api_base` to the gateway's latency series SHALL select only `litellm_deployment_total_requests_total` series with a non-empty `api_base` label, so that each match group of the join holds one series on its right-hand side.

#### Scenario: A deployment counter with and without api_base

- **WHEN** `uv run pytest -n 4 tests/ai/test_llm_pool_metrics.py` runs a fake Prometheus that answers the deployment counter for a deployment with `api_base` and for a series with no `api_base`
- **THEN** the mean-in-flight query holds `litellm_deployment_total_requests_total{api_base!=""}`, and the report holds the backend row of the deployment with `api_base`
