# Tasks

## 1. The three AI counters name the request type

Kind: behavior. Reads: `src/devops_cli/ai/spend/ledger.py`, `src/devops_cli/telemetry/instruments.py`, `tests/ai/spend/test_ai_spend_ledger.py`. Changes: the same three files.

- [x] 1.1 Write the failing test `test_track_request_spend_request_type_labels_the_three_counters` in `tests/ai/spend/test_ai_spend_ledger.py`: it patches `devops_cli.telemetry.instruments.emit` with a recorder, calls `track_request_spend(request_type="judge", ...)` on a temporary `SpendLedger`, and finds `request_type="judge"` on each point of `AI_REQUESTS_TOTAL`, `AI_TOKENS_TOTAL` and `AI_SPEND_USD_TOTAL`
  - Verification: `$ uv run pytest -n 4 tests/ai/spend/test_ai_spend_ledger.py`
- [x] 1.2 Add `"request_type": request_type` to the `source` dict of `track_request_spend`, name the label in its docstring, and name `request_type` in the text of `AI_REQUESTS_TOTAL`, `AI_TOKENS_TOTAL` and `AI_SPEND_USD_TOTAL` (design.md, Decision 1)
  - Verification: `$ uv run pytest -n 4 tests/ai/spend/test_ai_spend_ledger.py tests/telemetry/test_telemetry_instruments.py`

## 2. The job result counts each token once

Kind: behavior. Reads: `src/devops_cli/ai/spend/ledger.py:1107-1116`, `tests/ai/spend/test_ai_spend_ledger.py`. Changes: the same two files.

- [x] 2.1 Write the failing test `test_track_request_spend_gives_the_job_result_prompt_and_completion_tokens` in `tests/ai/spend/test_ai_spend_ledger.py`: it patches `devops_cli.roadmap.job_result.record_attempt_ai` with a recorder, calls `track_request_spend` with `prompt_tokens=5`, `completion_tokens=10` and `reasoning_tokens=8`, and finds the value 15
  - Verification: `$ uv run pytest -n 4 tests/ai/spend/test_ai_spend_ledger.py`
- [x] 2.2 Give `record_attempt_ai` the sum `prompt_tokens + completion_tokens`, and keep the reasoning tokens on the ledger column and on the `type="reasoning"` token series (design.md, Decision 6)
  - Verification: `$ uv run pytest -n 4 tests/ai/spend/test_ai_spend_ledger.py`

## 3. Each agent run has its own span name

Kind: behavior. Reads: `src/devops_cli/ai/client/factory.py:321-375`, `src/devops_cli/roadmap/refine/refine_investigation.py:815-883`, the 11 `build_agent` call sites, the 4 `investigate` call sites, the 3 direct `Agent(...)` calls, `tests/telemetry/test_library_spans.py`, `tests/roadmap/refine/test_roadmap_refine_judge_limits.py:113-129`. Changes: those files and the new `tests/ai/client/test_agent_names.py`.

- [x] 3.1 Write the failing tests. The new `tests/ai/client/test_agent_names.py` holds `test_build_agent_requires_a_name` (a call with no `name` raises `TypeError`), `test_each_build_agent_call_names_its_agent` (the call of `refine_investigation.py` passes the `name` of `investigate`), `test_each_investigate_call_names_its_agent`, `test_each_direct_agent_call_names_its_agent` and `test_the_refine_judge_and_the_investigation_pass_different_names` (each parses the source with `ast`, and every other `name` value is a string literal). `tests/telemetry/test_library_spans.py` holds `test_an_agent_span_is_named_after_the_agent`, which builds an agent with `name="stage"`, runs it in a `service.job` span, and finds the span `invoke_agent stage` under it. `test_the_spend_of_the_judge_keeps_its_type_and_stage` records `name` beside `request_type` and `stage` and finds `{"request_type": "judge", "stage": "refine", "name": "refine_judge"}`
  - Verification: `$ uv run pytest -n 4 tests/ai/client/test_agent_names.py tests/telemetry/test_library_spans.py tests/roadmap/refine/test_roadmap_refine_judge_limits.py`
- [x] 3.2 Make `name` a required keyword argument of `build_agent` and pass it to the `Agent` on every call, add the required keyword-only `name` to `investigate` and pass it to `build_agent`, and pass the names of design.md (Decision 2 to 4) at the 11 `build_agent` call sites, the 4 `investigate` call sites and the 3 direct `Agent(...)` calls
  - Verification: `$ uv run mypy src/devops_cli`
- [x] 3.3 Pass a string literal `name` at each of the 36 `build_agent` calls and the 14 `investigate` calls under `tests/`, so that the suite runs (design.md, Decision 7)
  - Verification: `$ uv run pytest -n 4 tests/ai/client/test_agent_factory.py tests/ai/client/test_ai_client_factory.py tests/ai/client/test_gateway_caller_headers.py tests/ai/test_jev.py tests/ai/test_jev_gateway_route.py tests/ai/test_jev_one_model_many_requests.py tests/ai/test_jev_spend.py tests/ai/test_pydantic_ai_profiles_and_providers.py tests/telemetry/test_library_spans.py tests/roadmap/refine/test_roadmap_refine_investigation.py tests/roadmap/test_roadmap_mcp.py tests/roadmap/test_roadmap_tool_error_classes.py`

## 4. The answer counter names the served deployment

Kind: behavior. Reads: `src/devops_cli/ai/spend/ledger.py:1123-1134`, `src/devops_cli/ai/client/factory.py:246-254`, `src/devops_cli/roadmap/agent_run.py:790-800`, `src/devops_cli/telemetry/instruments.py:162-170`. Changes: those files, `tests/ai/client/test_roadmap_agent_run.py`, `tests/ai/client/test_agent_factory.py`, `tests/roadmap/refine/test_roadmap_refine_investigation.py`.

- [x] 4.1 Write the failing tests: `test_record_run_spend_order_2_deployment_header_prices_and_keeps_answer_group` finds `served="openrouter/deepseek/deepseek-v4.1-flash"` and still `fallback="false"`; the two cases of `test_build_agent_gateway_deployment_header_prices_and_keeps_answer_group` find `served` `openrouter/deepseek/deepseek-v4.1-flash` for the order-2 header and `deepseek-v4.1-flash-1017` for no header; `test_a_fallback_answer_is_counted_with_the_model_that_answered`, `test_the_asked_model_with_a_provider_prefix_is_no_fallback`, `test_each_reply_of_a_run_is_counted_under_the_model_that_answered_it`, `test_each_model_request_of_an_agent_adds_one_answer_count` and `test_each_model_request_of_the_run_counts_its_answer_one_time_under_its_row` hold the `served` key of each count. A new `test_the_ai_instrument_texts_name_the_new_labels` in `tests/telemetry/test_telemetry_instruments.py` finds `request_type` in the text of the three counters and `served` in the text of the answer counter
  - Verification: `$ uv run pytest -n 4 tests/ai/client/test_roadmap_agent_run.py tests/ai/client/test_agent_factory.py tests/roadmap/refine/test_roadmap_refine_investigation.py tests/telemetry/test_telemetry_instruments.py`
- [x] 4.2 Add the keyword argument `served` to `model_answer_labels` and the key `served` to its dict, pass the deployment of the request from the hook of `factory.py`, pass the deployment that the gateway named last from `record_run_spend` (else the reply name), name `served` in the text of `AI_MODEL_ANSWERS_TOTAL`, and name `served` in the docstrings of `model_answer_labels` (`ledger.py:1123-1129`) and `record_run_spend` (`agent_run.py:783-785`), which list the labels (design.md, Decision 5)
  - Verification: `$ uv run pytest -n 4 tests/ai/client/test_roadmap_agent_run.py tests/ai/client/test_agent_factory.py tests/roadmap/refine/test_roadmap_refine_investigation.py tests/telemetry/test_telemetry_instruments.py`
- [x] 4.3 Name `served` in the label list of the live requirement "A run records and counts the model that answered" of `openspec/specs/ai-spend-pricing/spec.md` (the change holds it as a MODIFIED requirement; the requirement "An agent of build_agent records and counts each model request" lists no label and stays unchanged), so no requirement lists the labels of `devops_cli_ai_model_answers_total` without `served`
  - Verification: `$ git grep -n 'labels .asked., .answered.' -- openspec/specs` finds `served` on each line that it prints (the check prints one line, `spec.md:156`). Edit the live spec by hand in this task, so that the check runs before the archive step

## 5. Documents

Kind: documents. Reads: `src/devops_cli/docs/generator.py:1450-1480`, `docs/TELEMETRY.md`. Changes: the same two files.

- [x] 5.1 Name `request_type` and `served` in the AI paragraph of `generate_telemetry_docs`, and state that its measurement of 2026-11-11 (53 series, at most 318 with the row) held with the row label only and is a lower bound that each request type and each served deployment splits further (design.md, Decision 8), then run `uv run devops docs generate` to write `docs/TELEMETRY.md`
  - Verification: `$ uv run devops docs check`
- [x] 5.2 Validate the specs and the change with the new requirements and scenarios
  - Verification: `$ openspec validate --specs --strict && openspec validate 9215-attribute-ai-calls-and-count-reasoning --strict`
- [x] 5.3 Run the lint gate of the repository over every file, and correct each finding
  - Verification: `$ make lint`

## Workflow follow-up

- Archive the change as the last commit of the pull request, with `uv run devops openspec archive 9215-attribute-ai-calls-and-count-reasoning`.
- Pending an agent: between 24 hours and 6 days after the release, `uv run devops prometheus query 'sum by (request_type)(increase(devops_cli_ai_tokens_total{row="refine"}[1d]))' --format json` returns separate `judge`, `chat_structured` and `agent_run` series. The review agent posts the result in one comment on #9215.
- Pending an agent: in the same window, `uv run devops prometheus query 'sum(increase(traces_spanmetrics_calls_total{span_name="invoke_agent agent"}[1d]))' --format json` returns 0. The review agent posts the result in the same comment on #9215.
- Pending an agent: between 7 and 13 days after the release, while Prometheus still holds each of the 7 days, `uv run devops prometheus query 'sum(increase(devops_cli_ai_model_answers_total{asked="openrouter/deepseek/deepseek-v4.1-flash-1017",served="openrouter/deepseek/deepseek-v4.1-flash"}[7d]))' --format json` and `uv run devops prometheus query 'sum(increase(litellm_requests_metric_total{model="deepseek/deepseek-v4.1-flash",requested_model="openrouter/deepseek/deepseek-v4.1-flash-1017"}[7d]))' --format json` return a LiteLLM count of at least 100 and a served count of at least 80% of that count. The review agent posts both results in the same comment on #9215.
- Related: #9133 adds a bounded `call_path` label to `devops_cli_ai_requests_total` and to the ledger row, in the same `track_request_spend`. The two labels are different dimensions, and neither change blocks the other.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`) before the merge, because the change alters paths under `src/`, and a person merges the pull request and takes the human review round (SECURITY.md, Agent Steps; docs/SDLC.md).
- Pending a person: take the release steps after the merge, because SECURITY.md leaves them with a person. The three checks above wait for that release.
