# Design

## Context

Two product rules of #10049 stay with this repository after the homelab pint configuration fix (dan-petty/homelab#1551, dan-petty/homelab#1382), as the run of 2026-12-16 in the issue records: `RoadmapResolveUsefulShareLow` (`devops_cli_alerting_rules.yml`, group `roadmap-stewards`) reads `devops_cli_roadmap_row_useful_total`, which no process emits before the first counted row, and the Sloth SLO `runner-jobs-duration` has no sample of `slo:sli_error:ratio_rate5m`, `slo:sli_error:ratio_rate4w` or of its alert selector while no runner Job completed. See `proposal.md` for the problem.

The repository's own pint hook cannot see this: it runs `pint --offline lint` (`.pre-commit-config.yaml:351`), which queries no Prometheus, so a missing series is a live finding only.

## Goals / Non-Goals

**Goals:**

- Give `devops_cli_roadmap_row_useful_total` a series in each `resolve` or `split` row run, in `plan` mode too, with no series for a `--dry-run`.
- Give the `runner-jobs-duration` error ratio a sample of the value 0 in a window with no completed runner Job, without changing the ratio of a window that holds completed Jobs.
- Prove the empty window offline with the promtool fixture of the SLO.
- Keep the markers of the existing promtool cases and the alerts of the SLO.

**Non-Goals:**

- Change the pint configuration, which lives in `dan-petty/homelab` (`find . -name "pint-watch-config.yaml"` finds no file in this checkout).
- Change an alert expression, an objective or a window.
- Add a metric, a label or a dependency.

## Decisions

### Prime the row useful counter in `measure_useful`

`measure_useful` is the one helper that emits the counter, and it emits it only inside the loop over the items whose 7 days ended and only when `write` is true (`src/devops_cli/roadmap/resolve_measure.py:253`); it returns `None` before the loop when no item is due (`:244`). The live paths all pass `write` true and the plan paths pass it false: `publish_resolve` passes `write=effective_mode == "on"` (`src/devops_cli/roadmap/resolve_phases.py:764`), `run_resolve` passes `write=not plan_only` (`src/devops_cli/roadmap/resolve.py:704`), `run_split` passes `write=True` under `if not plan_only` (`src/devops_cli/roadmap/split/split.py:679`), and the roadmap job passes `write=not effective_plan` (`src/devops_cli/commands/roadmap_jobs.py:569`).

`start_useful_count(row)` calls `prime_counter(ROADMAP_ROW_USEFUL_TOTAL, [{"row": row.value, "useful": "true"}, {"row": row.value, "useful": "false"}])`. `measure_useful` calls it as its first statement, for each value of `write`, so the two zero children exist before the loop that can count an item, and they exist in a run whose due list is empty. `run_split` calls `measure_useful` only in a live run, so its plan run calls `start_useful_count` itself. `prime_counter` emits 0 and flushes (`src/devops_cli/telemetry/instruments.py:1336`), so the sample reaches the collector before the first increment.

Both rows run in `plan` mode (`roadmap.resolve.mode` and `roadmap.split.mode`), so a prime in live runs only never runs (live Prometheus, 2026-12-16: no series of the counter in 30 days). A row is a CronWorkflow, so its series is present only around each run. pint 0.90.0 reports a series that is sometimes present with the severity `warning` (`internal/checks/promql_series.go`, case 8), and `PintRuleProblem` fires for `bug` and `fatal` only.

The module docstring of `src/devops_cli/roadmap/resolve_measure.py:12-14` gains the zero start. The instrument text of `ROADMAP_ROW_USEFUL_TOTAL` (`src/devops_cli/telemetry/instruments.py:600`) already says "At most 4 series: 2 rows and 2 values of useful", which the prime keeps true, so `docs/TELEMETRY.md` needs no regeneration.

### Give `total_query` the branch `or vector(1)`

The Sloth events SLI divides `error_query` by `total_query` (`src/devops_cli/prometheus/slo_specs.py:104-110`). `error_query` ends with `or vector(0)` (`k8s/devops/monitoring/slos/runner-jobs-duration.yaml:27`) but `total_query` is a bare `count(...) > 0` (`:28-29`), which is empty when no runner Job completed in the window; PromQL then drops the ratio and Sloth records nothing.

`total_query` gains the branch `or vector(1)`, so an empty window gives `0 / 1 = 0` and the recordings take a sample at every evaluation. A window with completed Jobs is unchanged, because `count(...) > 0` is not empty then and `or` keeps the left side. The comment above the SLI in the spec and its `description` gain a sentence that a window with no completed runner Job counts one valid event with no error event.

Promtool 3.17.0 on a copy of the three groups: with no input series, before the change, the case reports `got: nil` for `slo:sli_error:ratio_rate5m` and for `slo:sli_error:ratio_rate4w`; with `or vector(1)` on `total_query` the case passes with the value 0 for both, and the four cases of `tests/fixtures/prometheus_rules/slo_runner_jobs_duration_tests.yaml` still pass.

### Regenerate the groups through the existing renderer

`k8s/devops/monitoring/prometheus-rules-values.yaml` holds the Sloth groups and is generated from the specs by `src/devops_cli/prometheus/slo_render.py` through the manual hook `sloth-render`; no group of the values file is edited by hand. The change edits the spec and runs the hook.

### Assert the empty window in the promtool fixture

The fixture gains one case with no input series that reads the `slo:sli_error:ratio_rate5m` and `slo:sli_error:ratio_rate4w` samples of the value 0 and `alert_rule_test` with `exp_alerts: []` for `RunnerJobsDuration`. The case samples each minute and ends at 10 minutes, inside the rounds bound of the monitoring tests (`openspec/specs/product-monitoring-content/spec.md:65`).

### Update the SLO 2 text

`k8s/README.md:290` states the ratio as "runner Jobs that end in under 3,600 s / runner Jobs that end", and `:296` states that SLO 2 counts only the runner Jobs that end. Both gain the empty window, in the SLO 2 row and in the sentence under the table, so the document says nothing the SLI does not do.

## Rejected alternatives

- **Prime in live runs only, as the first plan said.** Both rows run in `plan` mode, so no run primes and the pint finding stays. A zero sample counts no item and changes no item, so a plan run can send it.
- **Set the rows to `on`.** The mode is an operator decision with its own gate (the gold set for `resolve`, ADR 0049 for `split`).

- **`or vector(0)` on `total_query`.** The ratio becomes `0 / 0`, and promtool 3.17.0 reports `got: "NaN"` for `slo:sli_error:ratio_rate5m` in the empty-window case, not the 0 that #10049 asks for; the same branch also makes `slo:sli_error:ratio_rate4w` and `slo:period_burn_rate:ratio` NaN for the whole quiet window.
- **An `ignoreLabelsValue` entry for `slo:sli_error:ratio_rate*` in the homelab pint configuration.** The recording names are shared by every Sloth SLO of the product: `record: slo:sli_error:ratio_rate5m` sits at `k8s/devops/monitoring/prometheus-rules-values.yaml:1380`, `:1557`, `:1734` and `:1911` for four different SLOs, so the entry would quiet the other three SLOs as well, and it would leave the recordings without a sample. The configuration file is also outside this checkout.
- **An `ignoreMetrics` entry for `devops_cli_roadmap_row_useful_total`.** Both alerts that read the counter need 20 counted rows (`k8s/devops/monitoring/prometheus-rules-values.yaml:918` and `:935`), and `sum(increase(...[14d]))` of a missing series stays empty, so the entry would hide a rule that can never fire instead of fixing it.
- **Prime in each of the four call sites of `measure_useful`.** The four calls (`src/devops_cli/roadmap/resolve_phases.py:764`, `src/devops_cli/roadmap/resolve.py:704`, `src/devops_cli/roadmap/split/split.py:679`, `src/devops_cli/commands/roadmap_jobs.py:569`) would repeat the label set and the `write` condition, and a fifth caller would forget it.
- **Write the ratio itself with `sli.raw.error_ratio_query`.** The specification loader reads only `sli.events.error_query` and `sli.events.total_query` (`src/devops_cli/prometheus/slo_specs.py:109-110`), so a raw ratio would fail the load of every SLO of the folder.

## Risks / Trade-offs

- **The 4-week average of `runner-jobs-duration` now includes windows with no completed runner Job.** Each such evaluation adds a 0 to `sum_over_time` and a 1 to `count_over_time` in `slo:sli_error:ratio_rate4w`, so the 4-week error ratio becomes the time share of the windows that held a slow runner Job. The SLO objective (90 %) is a 28-day average and the alerts read the 5-minute to 6-hour windows, so a quiet window makes the burn rate 0 and fires nothing. → the SLO 2 text states the zero ratio of the empty window.
- **The synthetic valid event of the empty window is not a runner Job.** A window with no completed runner Job counts 1 valid event and 0 error events rather than 0 valid events. → `RunnerJobsDuration` fires above a burn rate of 13.44 times the 10 % budget, which the branch cannot reach.
- **The row pods emit two series each that only carry zeros until the first counted row.** The instrument already declares "At most 4 series: 2 rows and 2 values of useful" (`src/devops_cli/telemetry/instruments.py:600`), so the budget of `openspec/specs/telemetry-series-budget/spec.md` is unchanged.
- **pint may blame a selector of the Sloth groups that the change does not touch.** A probe of pint 0.90.0 (`pint version` prints `0.90.0`) with a local HTTP server that answers `/api/v1/query`, `/api/v1/query_range` and `/api/v1/metadata` with canned data, `kube_job_status_*` present for the first 80 % of the 1w range and absent at now, reports `promql/series` for 12 of the 17 rules of the three `runner-jobs-duration` groups (the 7 `slo:sli_error:ratio_rate*` recordings, `slo:sli_error:ratio_rate4w`, `slo:period_burn_rate:ratio`, `slo:period_error_budget_remaining:ratio` and the two `RunnerJobsDuration` alerts), and none for them once `total_query` holds `or vector(1)`; the same holds when the `kube_job_status_*` selectors are absent for the whole range. The probe feeds pint its answers by hand, so it proves which problem pint reports for that shape of answer and not the state of the live Prometheus. → the post-merge query of `tasks.md` reads `pint_problem` for all names that read the two series.
- **The homelab pint configuration is outside this repository.** → the post-merge query of `tasks.md` is the proof that the four names of #10049 leave `pint_problem`.

## Migration Plan

Deploy the image that carries the change, then the next `resolve` and `split` row runs prime the counter and the next evaluation of the regenerated groups records the zero ratio. Rollback is `git revert` of the pull request; the recorded zero samples age out of Prometheus.

## Open Questions

- The run of 2026-12-16 in the issue names four rule names and the severity `bug`, but records no `problem` label of the `pint_problem` series, so which selector pint blamed live is unverified. The change gives a series at now to every one of the 17 rules of the three `runner-jobs-duration` groups and to both rules that read the useful counter, so either blamed selector is covered. The post-merge query names all of them, not only the four of the issue.
