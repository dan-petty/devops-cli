# Tasks

## 1. Record the gateway spend of the Kilo stage engine

Kind: behavior. Reads: `src/devops_cli/roadmap/stage/stage_engine_kilo.py`, `src/devops_cli/ai/spend/ledger.py`, `src/devops_cli/ai/spend/pricing.py`, `src/devops_cli/telemetry/instruments.py`, `src/devops_cli/github/request_scope.py`, `src/devops_cli/commands/roadmap_jobs.py`, `src/devops_cli/roadmap/stage/stage_job_phases.py`, `tests/roadmap/stage/test_roadmap_stage_engine_kilo.py`, `tests/roadmap/stage/test_roadmap_stage_agent.py`, `tests/ai/client/test_agent_factory.py`, `tests/support/spend.py`, `tests/support/fakes/process.py`, `tests/support/fakes/otlp.py`. Changes: `tests/roadmap/stage/test_roadmap_stage_engine_kilo.py`, `src/devops_cli/telemetry/instruments.py`, `src/devops_cli/roadmap/stage/stage_engine_kilo.py`.

- [ ] 1.1 Write four failing tests in `tests/roadmap/stage/test_roadmap_stage_engine_kilo.py`, after `_prepare_kilo` and `_fake_kilo_side_effect`. Each test takes the `spend_ledger` fixture of `tests/support/spend.py` and reads `ai_spend_records` with `sqlite3.connect(spend_ledger.db_path)`, as `tests/roadmap/stage/test_roadmap_stage_agent.py:147-167` does. The fixture keeps the write inside the run's temporary directory, as the spend write guard requires (`tests/support/spend_write_guard.py:65-73`). Name them so that `-k records_gateway_spend`, `-k emits_spend_counter`, `-k stopped_run` and `-k event_tokens` each select one test.
  - `test_kilo_stage_records_gateway_spend_for_each_step`: the fake `kilo` prints the real `kilo` 7.8.40 event `{"type":"step_finish","part":{"type":"step-finish","tokens":{"input":120,"output":45,"reasoning":0,"cache":{"read":0,"write":0}}}}` (the shape that the probe of design D1 recorded) and exits 0, as `test_kilo_engine_writes_patch_summary_and_outcome` does (`:97-103`). The test asserts one row with `provider="gateway"`, `stage="stage"`, `request_type="agent_run"`, `call_path="kilo_cli"`, `prompt_tokens=120` and `completion_tokens=45`, a `model` equal to `load_settings().ai.for_task("stage").model`, an empty `served_model`, and `outcome.end is StageEnd.ENDED`.
  - `test_kilo_stage_spend_emits_spend_counter`: the same run inside `with request_scope(row="stage"):`, as `src/devops_cli/commands/roadmap_jobs.py:943` wraps the stage phase. With the `otlp` fixture (`tests/ai/client/test_agent_factory.py:103-114`), the test asserts that `otlp.points("devops_cli_ai_spend_usd_total")` holds a point whose attributes have `provider="gateway"` and `row="stage"`.
  - `test_kilo_stopped_run_records_step_spend`: the fake `kilo` answers with `ProcessAnswer(side_effect=subprocess.TimeoutExpired(cmd, 1.0, output=b'{"type": "step_finish", "part": {"type": "step-finish", "tokens": {"input": 120, "output": 45, "reasoning": 0, "cache": {"read": 0, "write": 0}}}}\n'))`, which `ProcessFake` raises (`tests/support/fakes/process.py:644-648`). The test asserts one ledger row with the six fields of the first test, and `(outcome.end, outcome.input_tokens) == (StageEnd.TIMEOUT, 0)`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_engine_kilo.py` (fails before 1.2 and 1.3, passes after)
  - `test_kilo_event_tokens_read_part_tokens`: a unit test of `_event_tokens` with the real event above, which asserts `(120, 45)`, and with the old top-level shape `{"type": "step_finish", "tokens": {"input": 7, "output": 3}}`, which asserts `(7, 3)` (the fallback). On the old reader the first assertion returns `(0, 0)`, so the test fails before 1.3. The fixture of `test_kilo_engine_writes_patch_summary_and_outcome` (`:~99`) also changes to the real event, and its assertion on the attempt summary token counts stays.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_engine_kilo.py -k event_tokens` (fails before 1.3, passes after)
- [ ] 1.2 Add `AI_CALL_PATH_KILO_CLI: Final[str] = "kilo_cli"` to `src/devops_cli/telemetry/instruments.py` beside the four call path constants (`:146-155`), add it to `AI_CALL_PATHS` and to `__all__`, and name it in the parenthesised list of the description of `AI_REQUESTS_TOTAL` (`:171-181`).
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_telemetry_instruments.py tests/ai/spend/test_ai_spend_call_path.py`
- [ ] 1.3 Change `src/devops_cli/roadmap/stage/stage_engine_kilo.py` as design D1 to D3 give it.
  - Fix `_event_tokens` to read `event["part"]["tokens"]["input"]` and `["output"]` first, and the top-level `event["tokens"]` (with the `input_tokens` and `output_tokens` aliases) as a fallback; it ignores `total`, `reasoning` and `cache`.
  - Let `_parse_json_events` return the `(input, output)` token pair of each `step_finish` event beside the counts that it returns today.
  - Add `_record_gateway_spend(steps, *, model_id, base_url)` that calls `track_request_spend` once for each pair, with `provider=CONST_AI_GATEWAY_PROVIDER`, `model=model_id`, `server=urlsplit(base_url).netloc` or `"unknown"` when `base_url` is `None`, `request_type="agent_run"`, `stage="stage"` and `call_path=AI_CALL_PATH_KILO_CLI`, and no `served_model`. Call it once in `run_kilo_stage_agent` after `_parse_json_events(completed.stdout)` (`:191`), before the code picks the end (`:202-232`).
  - Add `_output_text(output: str | bytes | None) -> str`, which returns `""` for `None`, the text of a `bytes` value decoded as UTF-8 with `errors="replace"`, and a `str` value as it is. In the `except subprocess.TimeoutExpired as expired:` branch (`:186-187`), parse `_output_text(expired.output)` with `_parse_json_events`, call `_record_gateway_spend`, and return the same `KiloRunMetrics(end=StageEnd.TIMEOUT)` as today.
  - Keep the McCabe count of each function at or under the cap of 10 and the nesting at or under 4 (`CONTRIBUTING.md`, Quality limits): `run_kilo_stage_agent` is 8 today. Add no `except` block around the recording call.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_engine_kilo.py tests/roadmap/stage/test_roadmap_stage_job.py tests/prometheus/test_k8s_monitoring_alerting.py`
  - Verification: `$ uv run ruff check src/devops_cli/roadmap/stage/stage_engine_kilo.py src/devops_cli/telemetry/instruments.py && uv run mypy src/devops_cli/roadmap/stage/stage_engine_kilo.py src/devops_cli/telemetry/instruments.py`

## 2. Prove the stage path coverage in the promtool cases

Kind: test-only edits. Reads: `tests/fixtures/prometheus_rules/ai_spend_tests.yaml`, `tests/prometheus/test_k8s_monitoring_alerting.py`, `k8s/devops/monitoring/prometheus-rules-values.yaml:659-694`. Changes: `tests/fixtures/prometheus_rules/ai_spend_tests.yaml`.

- [ ] 2.1 Add one case to `tests/fixtures/prometheus_rules/ai_spend_tests.yaml`, beside the coverage cases at `:185-240`. The case holds a `litellm_spend_metric_total` series with `end_user="roadmap-stage"` that rises by 1 USD in 6 hours, and a `devops_cli_ai_spend_usd_total` series with `job="roadmap-stage"`, `provider="gateway"` and `row="stage"` that rises by 0.9 USD in 6 hours. Its `alert_rule_test` evaluates `AiSpendTelemetryCoverageLow` at `eval_time: 3h` and expects `exp_alerts: []`. Change no rule in `k8s/devops/monitoring/prometheus-rules-values.yaml` and no annotation text.
  - Verification (regression guard, passes on the base too): `$ uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py::test_promtool_accepts_every_alert_rule`
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`

## 3. Generate the telemetry reference again

Kind: documents. Reads: `src/devops_cli/telemetry/instruments.py`, `src/devops_cli/docs/generator.py`, `docs/TELEMETRY.md`. Changes: `docs/TELEMETRY.md`.

- [ ] 3.1 After 1.2 and before this task, `uv run devops docs check` fails on the description of `devops_cli_ai_requests_total`. Run `uv run devops docs generate` and commit the new `docs/TELEMETRY.md`. Change no other document: `k8s/README.md:338` stays as it is, because the alert keeps its expression and its first read step (design D4).
  - Verification: `$ grep -q kilo_cli docs/TELEMETRY.md` (fails on the base)
  - Verification (regression guard, passes on the base): `$ uv run devops docs check`

## 4. Integration checks

Kind: other. Reads: `Makefile`, `openspec/changes/10289-warning-alert-aispendtelemetrycoveragelow/.openspec.yaml`. Changes: none.

- [ ] 4.1 Run the targeted tests and the lint target of the repository.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_engine_kilo.py tests/telemetry/test_telemetry_instruments.py tests/ai/spend/test_ai_spend_call_path.py tests/prometheus/test_k8s_monitoring_alerting.py`
  - Verification: `$ make lint`
- [ ] 4.2 Run the test suite with the coverage floor.
  - Verification: `$ make test`
- [ ] 4.3 Prove that the change folder is valid. Both commands are regression guards: they pass on the base too.
  - Verification (regression guard): `$ uv run devops docs check && uv run devops openspec validate 10289-warning-alert-aispendtelemetrycoveragelow --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 10289-warning-alert-aispendtelemetrycoveragelow` after every task is ticked and the checks pass.
- Pending an agent: after a release that holds this change runs stage attempts on the Kilo engine, run `uv run devops prometheus query 'sum by (job) (increase(devops_cli_ai_spend_usd_total{provider="gateway"}[6h]))'` and `uv run devops prometheus query 'sum(increase(litellm_spend_metric_total[6h]))'`, and post both results, their ratio, and whether `AiSpendTelemetryCoverageLow` fired in that window in one comment on #10289.
- Pending an agent: when the ratio of the comment above stays under 0.8, file a follow-up issue that reads the cache token counts (`part.tokens.cache.read` and `part.tokens.cache.write`) and the served model of the Kilo `step_finish` event (design, Risks and Trade-offs).
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
