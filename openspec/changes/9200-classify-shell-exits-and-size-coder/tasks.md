# Tasks

## 1. A Coder shell call gets the outcome of its finished event

Kind: behavior. Reads: `src/devops_cli/roadmap/tool_metrics.py`, `pydantic_ai_harness/shell/_events.py`. Changes: `src/devops_cli/roadmap/tool_metrics.py`, `tests/roadmap/test_roadmap_tool_error_classes.py`.

- [ ] 1.1 Add three tests to `tests/roadmap/test_roadmap_tool_error_classes.py` that match `test_*shell*exit*`: `test_coder_shell_exit_two_is_exit_nonzero`, `test_coder_shell_exit_none_in_foreground_is_timeout` and `test_coder_shell_exit_none_in_background_is_ok`. Each builds a real Coder run in `tmp_path`: `Agent(script.model(), output_type=str, capabilities=[observe_tool_calls(Hooks[None](), row="implement", toolset="coder"), LocalWorkspace(tmp_path), Coder[None](instructions="Go", repo_context=False, sub_agents=False)])`, with `ModelScript` of `tests/support/model_script.py` and the calls `tool_call("shell", command="exit 2")`, `tool_call("shell", command="sleep 5", timeout=1)` and `tool_call("shell", command="sleep 3", mode="background")`. Each test asserts the one sample of the tool `shell` in `otlp.points(ROADMAP_TOOL_CALLS_TOTAL.name)` with its `outcome` and `error_class`, and that no other sample of that call exists. The run runs real commands, so each test carries `@pytest.mark.live("sh", "sleep")`, and both names are in `LIVE_ALLOWLIST` of `tests/support/live_marks.py`. The three tests fail on the base, because `shell_exit_status` reads the status JSON as exit 0.
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/roadmap/test_roadmap_tool_error_classes.py -k 'shell and exit'`
- [ ] 1.2 In `tool_metrics.py`, add `hooks.on.event(CommandFinishedEvent)`, which counts the call of the tool `shell` with the outcome and error class of the table in the design, and keep the `mode` of each call by `tool_call_id` in `on_execute`. Count a `shell` call in `on_execute` only when it raises. Give `_result_outcome` its `is_shell` branch for `run_command` only, and add the constants `_SHELL_TOOL` and `_BACKGROUND_MODE` beside `_EXIT_CODE_LINE`. Fix the module docstring so that it names the event, the run series and the two paths `start_run` and `end_run`. Delete the text classification of the tool `shell`; the tests of the `run_command` trailers stay, because that format is real for `run_command`.
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/roadmap/test_roadmap_tool_error_classes.py tests/roadmap/stage/test_roadmap_stage_agent.py tests/roadmap/phases/test_roadmap_phase_agent.py`

## 2. A Coder run sends its run series

Kind: behavior. Reads: `src/devops_cli/roadmap/tool_metrics.py`, `src/devops_cli/roadmap/phases/agent.py`, `pydantic_ai_harness/tool_output_limits/_capability.py`. Changes: `src/devops_cli/roadmap/tool_metrics.py`, `src/devops_cli/roadmap/stage/stage_agent.py`, `src/devops_cli/roadmap/phases/agent.py`, `src/devops_cli/telemetry/instruments.py`, `tests/roadmap/test_roadmap_tool_error_classes.py`.
Adds: `_CAP_OUTPUT_LIMITS`

- [ ] 2.1 Add `test_coder_run_accounting_sends_zeros_cut_answer_size_and_calls_per_run` to `tests/roadmap/test_roadmap_tool_error_classes.py`. It builds a real Coder run of the row `implement` with one extra tool `big` that returns `"x" * 70_000`, and a `ModelScript` of `tool_call("shell", command="true")`, `tool_call("big")` and `say("Done.")`. It asserts one sample of value 0 in `otlp.points(ROADMAP_TOOL_CALLS_TOTAL.name)` for each of the 7 tools that the run offers, one sample of value 1 for each of the two calls, one `answer_chars` sample of the tool `big` whose value is the length of the answer that the model read (`ModelScript.tool_answers()`) and is below 70,000, one cut of value 1 with `cap="output_limits"`, one `calls_per_run` sample of value 2, and no sample of `otlp.points(ROADMAP_TOOL_LIMIT_HITS_TOTAL.name)` for that run. The test fails on the base, which sends none of the run series.
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/roadmap/test_roadmap_tool_error_classes.py -k 'coder and run_accounting'`
- [ ] 2.2 Add the run state and the hooks `before_run`, `prepare_tools`, `after_tool_execute` and `after_run` to `observe_tool_calls`, which call `start_run` for the tools that the run offers, emit `answer_chars`, `ROADMAP_TOOL_CUTS_TOTAL` with `_CAP_OUTPUT_LIMITS`, `ROADMAP_TOOL_CALLS_PER_RUN` and `ROADMAP_TOOL_LIMIT_HITS_TOTAL` from `wrapped_up_by`, and do not call `end_run`. List the hooks capability before `Coder` in `build_stage_agent` (`stage/stage_agent.py:105-119`) and `_build_agent` (`phases/agent.py:451-457`). Add `output_limits` to the description of `ROADMAP_TOOL_CUTS_TOTAL` in `telemetry/instruments.py`.
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/roadmap/test_roadmap_tool_error_classes.py tests/roadmap/stage/test_roadmap_stage_agent.py tests/roadmap/phases/test_roadmap_phase_agent.py tests/telemetry/`

## 3. The planner tool panels select a row

Kind: manifests. Reads: `k8s/devops/dashboards/devops-ai-rag.json`, `tests/prometheus/test_dashboard_queries.py`. Changes: `k8s/devops/dashboards/devops-ai-rag.json`, `tests/fixtures/dashboard_queries/devops-ai-rag.yaml`.

- [ ] 3.1 Add the query variable `row` to `templating.list` of `devops-ai-rag.json`, with `definition` and `query` `label_values(devops_cli_roadmap_tool_calls_total, row)`, `allValue` `.*`, `multi` true and `includeAll` true. Replace `row="stage"` with `row=~"$row"` in the query of panel 34 and of panel 35. In `tests/fixtures/dashboard_queries/devops-ai-rag.yaml`, change the `expr` of the two cases of the stage planner to the new queries and add `row: stage` to their `variables`, and add a case group `the implement row calls tools and logs answer sizes` with the series `job="roadmap-implement"`, `row="implement"`, `tool="shell"` and `tool="read_file"`, and a `devops_cli_roadmap_tool_answer_chars` series, with the cases of both panels and the variable `row: implement`. `test_the_expr_of_each_case_is_the_query_of_its_target` fails until each case holds the query of its target.
  - Verification: `$ uv run devops grafana dashboards lint k8s/devops/dashboards/devops-ai-rag.json`
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/prometheus/test_dashboard_queries.py`

## 4. The unused-tool alert covers the implement and fix-checks Jobs

Kind: manifests. Reads: `k8s/devops/monitoring/prometheus-rules-values.yaml`, `tests/prometheus/test_k8s_monitoring_alerting.py`. Changes: `k8s/devops/monitoring/prometheus-rules-values.yaml`, `tests/fixtures/prometheus_rules/roadmap_service_tools_tests.yaml`.

- [ ] 4.1 Widen the 3 selectors of `RoadmapServiceToolUnused` from `job=~"roadmap-service|roadmap-stage"` to `job=~"roadmap-service|roadmap-stage|roadmap-implement|roadmap-fix-checks"`. Add two cases to `tests/fixtures/prometheus_rules/roadmap_service_tools_tests.yaml`, one with `job="roadmap-implement"` and `row="implement"` and one with `job="roadmap-fix-checks"` and `row="fix_checks"`, each a counter that stays at 0 for one tool and a histogram of calls per run that grows, with the alert that fires for that tool. The case `A series of another job stays quiet` proves that the job `devops-cli` still stays quiet.
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/prometheus/test_k8s_monitoring_alerting.py`
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/roadmap/test_roadmap_tool_error_classes.py tests/prometheus/test_dashboard_queries.py tests/prometheus/test_k8s_monitoring_alerting.py`
  - Verification: `$ uv run devops k8s lint k8s/devops`

## 5. Documents

Kind: documents. Changes: `docs/TELEMETRY.md`.

- [ ] 5.1 Regenerate `docs/TELEMETRY.md`, whose row of `devops_cli_roadmap_tool_cuts_total` now names `output_limits`.
  - Verification: `$ uv run devops docs generate`
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: at least 1 day and at most 7 days after the deploy of the release, run `uv run devops prometheus query 'sum(increase(devops_cli_roadmap_tool_calls_total{tool="shell",outcome="error"}[1d])) / sum(increase(devops_cli_roadmap_tool_calls_total{tool="shell"}[1d]))'` and `uv run devops prometheus query 'count by (row) (last_over_time(devops_cli_roadmap_tool_calls_per_run[1d]))'`, and post both values in one comment on #9200. The first is more than 0.01, and the second names `stage` and `implement`. Expect `RoadmapToolErrorsRise` to fire for `shell` in these days, because the 7-day ratio of the day before still holds the old count.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
