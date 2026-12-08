# Proposal

## Why

A dashboard panel that sums `increase()` over the Job series of a counter counts each short Job series wrong, and #6425 measures both errors on 2026-12-04 05:00 UTC with `uv run devops prometheus query '<expression>' --time 2026-12-04T05:00:00Z`:

- **A lost first count.** `devops_cli_command_total{job="roadmap-stage"}`, 7 days: 77 of 162 series hold one sample and 131 do not start at 0, so `sum(increase(...))` gives 172.9 against 245 for `sum(last_over_time(...))`. `increase()` drops a series with one sample (`docs/TELEMETRY.md:64`). A command counts at the end of its process (`src/devops_cli/main.py:273`, `:301`, `:314`, `:341`), so that count is the first point of its stream and the created-timestamp zero sample of Prometheus (`docs/TELEMETRY.md:68-71`) stands at the same time as it and does not cover it. `prime_counter` (`src/devops_cli/telemetry/instruments.py:1203`) writes that zero sample itself, and no Job code calls it: `git grep -n prime_counter src/` finds the definition, its export (`instruments.py:1397`), the Service's own method (`src/devops_cli/telemetry/metrics.py:103`) and the 13 calls of that method under `src/devops_cli/server/`, and nothing else.
- **A count that is too high.** `devops_cli_roadmap_stage_total{job="roadmap-stage"}`, 7 days: no series holds one sample, but `increase()` gives 1.5 for each of the 121 series with the samples 0 and 1, so `sum(increase(...))` gives 303.1 against 176. Prometheus extrapolates `increase()` to the ends of the range, and no zero sample removes that error, so the panels need a new form.

Both errors come from `increase()` over short Job series.

## What Changes

1. `src/devops_cli/main.py` counts each command through one helper, `_count_command(command_name, status)`. In a cluster pod (`runs_in_cluster()`, `src/devops_cli/core/caller.py:62`) the helper writes a zero sample of `devops_cli_command_total` for the label set of the count with `prime_counter` before the first count of that label set, once per label set per process, and then counts. The four `emit(COMMAND_TOTAL, ...)` calls (`main.py:273`, `:301`, `:314`, `:341`) call the helper. A command on a workstation keeps its one point and gets no zero sample.
2. 11 target expressions in 5 panels of 3 dashboards count a Job series with `(last_over_time(S[$w]) unless last_over_time(S[$w] offset $w)) or increase(S[$w])` instead of `increase(S[$w])`: `Traffic: calls of each command in the range` A and `Commands: calls, errors and latency in the range` A, B and C of `k8s/devops/dashboards/devops-cli.json`; `Plans per Day` A, B and C of `k8s/devops/dashboards/roadmap-pipeline.json`; `Outcomes: plan PRs per day by repository` A, B and C and `Outcomes: tokens per plan PR` A of `k8s/devops/dashboards/roadmap-service-telemetry.json`. The census of this plan counts them: 11 target expressions read `devops_cli_command_total` or `devops_cli_roadmap_stage_total` through `increase()`, in 5 panels of 3 dashboards, and each one changes. A series with no sample before the range gives its last value, so a series with the samples 0 and 1 counts as 1, and a series with a sample before the range keeps its `increase()`.
3. The 7 case entries of those panels in `tests/fixtures/dashboard_queries/` hold the new expression and keep their expected samples. One new case group of each of the two counters models a short Job series with the samples 0 and 1 inside the range: `increase()` gives 1.5 for it, and the new form gives 1.
4. `docs/TELEMETRY.md` states that a devops process in a cluster pod writes a zero sample of each label set of `devops_cli_command_total` before its first count. The page is generated from prose in `src/devops_cli/docs/generator.py` (`generate_telemetry_docs`), so the prose changes there and `uv run devops docs generate` writes the page.

The record of each query with its value before and after the fix is a comment on #6425 and not the body of the pull request: the 2-day window of the check starts at the deploy, which follows the merge, and the values before the fix are those of the issue's measurement of 2026-12-04 05:00 UTC. The change names the queries and the results that the comment holds.

Rejected: rely on the created-timestamp zero sample, because the command count is the first point of its stream and 77 of 162 series still hold one sample. Rejected: call `prime_counter` for a label set that the process guesses at its start, because the status is unknown until the command ends, so the process would write a zero series that no count uses. Rejected: keep `increase()` in the panels, because it drops a series with one sample and gives 1.5 for the samples 0 and 1. Rejected: `last_over_time()` for every series, because it counts the whole total of a long-lived series instead of the growth in the range. Rejected: change the 89 other target expressions of the 6 dashboards that call `increase()` over a `devops_cli_*` counter, because the issue measures these two counters and names their panels, and each of the others needs its own measurement of the series that a short-lived process writes.

## Capabilities

### New Capabilities

- `job-counter-panels`: how a dashboard panel that counts a Job counter reads a short-lived series once, and which panels hold that form.

### Modified Capabilities

- `command-telemetry`: the zero sample of `devops_cli_command_total` gains its caller in a cluster pod, and a process outside a cluster pod writes none.

## Impact

- `src/devops_cli/main.py`: `_count_command` writes the zero sample of the command counter in a cluster pod, and the four `emit(COMMAND_TOTAL, ...)` calls use it.
- `src/devops_cli/telemetry/instruments.py`: no change; `prime_counter` (`:1203`) gains its first caller outside the Service.
- `k8s/devops/dashboards/devops-cli.json`, `k8s/devops/dashboards/roadmap-pipeline.json`, `k8s/devops/dashboards/roadmap-service-telemetry.json`: the expression of 11 targets in 5 panels.
- `tests/telemetry/test_telemetry_instruments.py`: three tests of the samples that `_count_command` writes.
- `tests/fixtures/dashboard_queries/devops-cli.yaml`, `tests/fixtures/dashboard_queries/roadmap-pipeline.yaml`, `tests/fixtures/dashboard_queries/roadmap-service-telemetry.yaml`: 7 case expressions, and one new case group of each of the two counters.
- `src/devops_cli/docs/generator.py` and the generated `docs/TELEMETRY.md`: the zero sample of the command counter.
- No new metric, label or panel: the 5 panels keep their titles, units and variables, and only their values change.

## Feasibility

- **The two errors, on the PromQL engine of the cluster.** `promtool --version` prints `promtool, version 3.16.0`. A probe of this plan ran `promtool test rules` over a series with the samples 0 and 1 at 15 min inside a 2 day range: `increase(short[2d])` gave `1.5` and `last_over_time(short[2d])` gave `1`, and the new form gave `1`. A second probe over a long series (`0+0.125x48` at 1 h) gave `increase(long[1d])` = `3` and `last_over_time(long[1d])` = `6`, and the new form gave `3`, so a series with a sample before the range keeps its value.
- **The new form of each panel.** A probe ran the full new expression of `Plans per Day` A over the series of its case (`0+0.125x48` at 1 h, `$__interval` 1 d, `$__range` 24 h, eval 48 h) and got `{repo="dan-petty/devops-cli"} 3`, the value that its case expects today, and the new form of the command panel over the series of its case (`0+9x192` at 15 min) gave the same rounded values as today. A probe over a short series with the samples 0 and 1 at 1 h inside the 1 day range gave `1.5` for `increase()` and `1` for the new form.
- **The zero sample of the helper.** `prime_counter` emits the zero sample and flushes it (`instruments.py:1203-1217`), and `test_prime_counter_emits_zero_before_first_increment` (`tests/telemetry/test_telemetry_instruments.py:1003`) proves the order against the fake collector. `runs_in_cluster()` reads `KUBERNETES_SERVICE_HOST` (`src/devops_cli/core/caller.py:62-64`), which Kubernetes sets in every pod container.
- **The census.** `git grep` and a Python probe of this plan found 11 target expressions in 5 panels of 3 dashboards that call `increase()` over `devops_cli_command_total` or `devops_cli_roadmap_stage_total`, 7 case entries that hold those expressions, 0 callers of `instruments.prime_counter`, and 89 other target expressions of the 6 dashboards that call `increase()` over another `devops_cli_*` counter.

## Existing Tool Considered

Prometheus (https://github.com/prometheus/prometheus), Apache-2.0, last activity 2026-12-07, maintained. Verdict: in-use, as the alternatives check of 2026-12-07 in the issue body records. The change uses PromQL `last_over_time()` for a series with no sample before the range and `increase()` for an older series, the form that `RoadmapServiceModelRequestsHigh` already uses (`k8s/devops/monitoring/prometheus-rules-values.yaml:254-261`), and the OpenTelemetry SDK's zero `Counter.add` through `prime_counter` (`instruments.py:1203`). No new tool, and no cost to build a tool. The internal code that the change deletes: the four inline `emit(COMMAND_TOTAL, 1.0, {...})` calls fold into the helper, and the 11 `increase()`-only expressions leave the dashboards.
