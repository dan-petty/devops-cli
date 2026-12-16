# Tasks

## 1. Record the gateway spend of the Kilo stage engine

The build replaced the invented event shape of these tasks with a captured run, and it records the cache and reasoning tokens (design, Changes of the build). Tasks 1.1 to 1.3 below hold that change.

Kind: behavior. Reads: `src/devops_cli/roadmap/stage/stage_engine_kilo.py`, `src/devops_cli/ai/spend/ledger.py`, `src/devops_cli/ai/spend/pricing.py`, `src/devops_cli/telemetry/instruments.py`, `src/devops_cli/github/request_scope.py`, `src/devops_cli/commands/roadmap_jobs.py`, `src/devops_cli/roadmap/stage/stage_job_phases.py`, `tests/roadmap/stage/test_roadmap_stage_engine_kilo.py`, `tests/roadmap/stage/test_roadmap_stage_agent.py`, `tests/ai/client/test_agent_factory.py`, `tests/support/spend.py`, `tests/support/fakes/process.py`, `tests/support/fakes/otlp.py`. Changes: `tests/roadmap/stage/test_roadmap_stage_engine_kilo.py`, `src/devops_cli/telemetry/instruments.py`, `src/devops_cli/roadmap/stage/stage_engine_kilo.py`.

- [x] 1.1 Write failing tests in `tests/roadmap/stage/test_roadmap_stage_engine_kilo.py` on the captured output of `tests/fixtures/kilo/run-json-7.8.40.jsonl`: `records_gateway_spend` (one record for each reply, for exit 0 and exit 1), `emits_spend_counter` (the point with the stage row) and `stopped_run` (the record of a step that finished before the deadline). The test of the patch and outcome reads the same sample.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_engine_kilo.py` (fails before 1.3, passes after)
- [x] 1.2 Add `AI_CALL_PATH_KILO_CLI: Final[str] = "kilo_cli"` to `src/devops_cli/telemetry/instruments.py` beside the four call path constants (`:146-155`), add it to `AI_CALL_PATHS` and to `__all__`, and name it in the parenthesised list of the description of `AI_REQUESTS_TOTAL` (`:171-181`).
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_telemetry_instruments.py tests/ai/spend/test_ai_spend_call_path.py`
- [x] 1.3 Change `src/devops_cli/roadmap/stage/stage_engine_kilo.py` as design D1 to D3 give it.
  - Read the tokens of each `step_finish` event from `part.tokens`, with the cache and reasoning counts, and let `_parse_json_events` return one entry for each event.
  - Add `_record_gateway_spend(steps, *, model_id, base_url)` that calls `track_request_spend` once for each pair, with `provider=CONST_AI_GATEWAY_PROVIDER`, `model=model_id`, `server=urlsplit(base_url).netloc` or `"unknown"` when `base_url` is `None`, `request_type="agent_run"`, `stage="stage"` and `call_path=AI_CALL_PATH_KILO_CLI`, and no `served_model`. Call it once in `run_kilo_stage_agent` after `_parse_json_events(completed.stdout)` (`:191`), before the code picks the end (`:202-232`).
  - Add `_output_text(output: str | bytes | None) -> str`, which returns `""` for `None`, the text of a `bytes` value decoded as UTF-8 with `errors="replace"`, and a `str` value as it is. In the `except subprocess.TimeoutExpired as expired:` branch (`:186-187`), parse `_output_text(expired.output)` with `_parse_json_events`, call `_record_gateway_spend`, and return the same `KiloRunMetrics(end=StageEnd.TIMEOUT)` as today.
  - Keep the McCabe count of each function at or under the cap of 10 and the nesting at or under 4 (`CONTRIBUTING.md`, Quality limits): `run_kilo_stage_agent` is 8 today. Add no `except` block around the recording call.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_engine_kilo.py tests/roadmap/stage/test_roadmap_stage_job.py tests/prometheus/test_k8s_monitoring_alerting.py`
  - Verification: `$ uv run ruff check src/devops_cli/roadmap/stage/stage_engine_kilo.py src/devops_cli/telemetry/instruments.py && uv run mypy src/devops_cli/roadmap/stage/stage_engine_kilo.py src/devops_cli/telemetry/instruments.py`

## 2. Prove the stage path coverage in the promtool cases

Kind: test-only edits. Reads: `tests/fixtures/prometheus_rules/ai_spend_tests.yaml`, `tests/prometheus/test_k8s_monitoring_alerting.py`, `k8s/devops/monitoring/prometheus-rules-values.yaml:659-694`. Changes: `tests/fixtures/prometheus_rules/ai_spend_tests.yaml`.

- [x] 2.1 Add one case to `tests/fixtures/prometheus_rules/ai_spend_tests.yaml`, beside the coverage cases at `:185-240`. The case holds a `litellm_spend_metric_total` series with `end_user="roadmap-stage"` that rises by 1 USD in 6 hours, and a `devops_cli_ai_spend_usd_total` series with `job="roadmap-stage"`, `provider="gateway"` and `row="stage"` that rises by 0.9 USD in 6 hours. Its `alert_rule_test` evaluates `AiSpendTelemetryCoverageLow` at `eval_time: 3h` and expects `exp_alerts: []`. Change no rule in `k8s/devops/monitoring/prometheus-rules-values.yaml` and no annotation text.
  - Verification (regression guard, passes on the base too): `$ uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py::test_promtool_accepts_every_alert_rule`
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`

## 3. Generate the telemetry reference again

Kind: documents. Reads: `src/devops_cli/telemetry/instruments.py`, `src/devops_cli/docs/generator.py`, `docs/TELEMETRY.md`. Changes: `docs/TELEMETRY.md`.

- [x] 3.1 After 1.2 and before this task, `uv run devops docs check` fails on the description of `devops_cli_ai_requests_total`. Run `uv run devops docs generate` and commit the new `docs/TELEMETRY.md`. Change no other document: `k8s/README.md:338` stays as it is, because the alert keeps its expression and its first read step (design D4).
  - Verification: `$ grep -q kilo_cli docs/TELEMETRY.md` (fails on the base)
  - Verification (regression guard, passes on the base): `$ uv run devops docs check`

## 4. Integration checks

Kind: other. Reads: `Makefile`, `openspec/changes/10289-warning-alert-aispendtelemetrycoveragelow/.openspec.yaml`. Changes: none.

- [x] 4.1 Run the targeted tests and the lint target of the repository.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_engine_kilo.py tests/telemetry/test_telemetry_instruments.py tests/ai/spend/test_ai_spend_call_path.py tests/prometheus/test_k8s_monitoring_alerting.py`
  - Verification: `$ make lint`
- [x] 4.2 Run the test suite with the coverage floor.
  - Verification: `$ make test`
- [x] 4.3 Prove that the change folder is valid. Both commands are regression guards: they pass on the base too.
  - Verification (regression guard): `$ uv run devops docs check && uv run devops openspec validate 10289-warning-alert-aispendtelemetrycoveragelow --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 10289-warning-alert-aispendtelemetrycoveragelow` after every task is ticked and the checks pass.
- Pending an agent: after a release that holds this change runs stage attempts on the Kilo engine, run `uv run devops prometheus query 'sum by (job) (increase(devops_cli_ai_spend_usd_total{provider="gateway"}[6h]))'` and `uv run devops prometheus query 'sum(increase(litellm_spend_metric_total[6h]))'`, and post both results, their ratio, and whether `AiSpendTelemetryCoverageLow` fired in that window in one comment on #10289.
- Pending an agent: when the ratio of the comment above stays under 0.8, file a follow-up issue that reads the cache token counts (`part.tokens.cache.read` and `part.tokens.cache.write`) and the served model of the Kilo `step_finish` event (design, Risks and Trade-offs).
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
