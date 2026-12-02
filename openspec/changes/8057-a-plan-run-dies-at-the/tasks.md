# Tasks

## 1. Carry the task output limit into the gateway wrapper

Kind: behavior. Reads: `src/devops_cli/ai/models/gateway.py`, `tests/ai/models/test_gateway_call.py`. Changes: `src/devops_cli/ai/models/gateway.py`, `tests/ai/models/test_gateway_call.py`.

- [ ] 1.1 Add a failing test to `tests/ai/models/test_gateway_call.py`: the settings of a `GatewayCallModel` built with the task limit hold that value in `max_tokens`, and the settings of one built with no limit hold none (requirement 'A request carries the output cap of its model or its task', its scenario 'A task that sets its own output limit')
  - Verification: `$ uv run devops ci test tests/ai/models/test_gateway_call.py` fails on the base
- [ ] 1.2 Give `GatewayCallModel.__init__` in `src/devops_cli/ai/models/gateway.py` the keyword-only argument `max_tokens: int | None = None`, and add `defaults["max_tokens"] = max_tokens` when it is set, so `settings` merges it under the settings of the wrapped model, which keeps 32000 for a Claude group
  - Verification: `$ uv run devops ci test tests/ai/models/test_gateway_call.py` passes

## 2. Send the task limit on a gateway request and read the limit of a task

Kind: behavior. Reads: `src/devops_cli/ai/pydantic_ai_bridge.py`, `src/devops_cli/ai/models/gateway.py`, `src/devops_cli/config/settings.py`, `tests/ai/test_pydantic_ai_profiles_and_providers.py`, `tests/ai/agents/test_pydantic_ai_concurrency.py`, `tests/ai/client/test_agent_factory.py`, `tests/ai/client/test_ai_gateway_base_url.py`, `tests/ai/client/test_gateway_caller_headers.py`, `tests/ai/client/test_roadmap_agent_run.py`, `tests/ai/models/test_gateway_call.py`, `tests/ai/models/test_pydantic_ai_ollama.py`, `tests/ai/test_jev.py`, `tests/ai/test_jev_gateway_route.py`, `tests/ai/test_jev_one_model_many_requests.py`, `tests/ai/test_pydantic_ai_workflows.py`, `tests/http/test_http_egress.py`, `tests/roadmap/implement/test_roadmap_implement_step_output_cap.py`, `tests/roadmap/stage/test_roadmap_stage_ready_jev.py`, `tests/roadmap/test_jev_completeness.py`, `tests/roadmap/test_jev_completeness_eval.py`, `tests/telemetry/test_library_spans.py`. Changes: `src/devops_cli/ai/pydantic_ai_bridge.py`, `tests/ai/test_pydantic_ai_profiles_and_providers.py`.
Adds: `request_output_limit`

- [ ] 2.1 Add a failing test to `tests/ai/test_pydantic_ai_profiles_and_providers.py`: `request_output_limit` answers `CONST_AI_CLAUDE_GROUP_MAX_OUTPUT_TOKENS` for a Claude group of the gateway, the value of `ai.tasks.stage.max_tokens` for a task that sets one, and None for a task that sets none (requirement 'A request carries the output cap of its model or its task', its scenario 'A task that sets its own output limit')
  - Verification: `$ uv run devops ci test tests/ai/test_pydantic_ai_profiles_and_providers.py` fails on the base
- [ ] 2.2 Pass `max_tokens=ai_cfg.max_tokens` in `_gateway_call_model` of `src/devops_cli/ai/pydantic_ai_bridge.py`. Add `request_output_limit(name, ai_cfg)` beside `_is_claude_group_name`: it answers `CONST_AI_CLAUDE_GROUP_MAX_OUTPUT_TOKENS` for a Claude group of the gateway, else the task limit of `ai.tasks.<task>.max_tokens`, else None
  - Verification: `$ uv run devops ci test tests/ai/test_pydantic_ai_profiles_and_providers.py` passes

## 3. Name the limit and the count of a cut reply

Kind: behavior. Reads: `src/devops_cli/roadmap/agent_run.py`, `src/devops_cli/roadmap/stage/stage_toolbox.py`, `src/devops_cli/lang/en/messages.py`, `src/devops_cli/ai/pydantic_ai_bridge.py`, `tests/roadmap/stage/test_roadmap_stage_toolbox.py`, `tests/roadmap/implement/test_roadmap_implement_amend.py`. Changes: `src/devops_cli/roadmap/agent_run.py`, `src/devops_cli/roadmap/stage/stage_toolbox.py`, `src/devops_cli/lang/en/messages.py`, `tests/roadmap/stage/test_roadmap_stage_toolbox.py`.
Adds: `last_output_tokens`, `output_limit_text`

- [ ] 3.1 Add a failing test to `tests/roadmap/stage/test_roadmap_stage_toolbox.py`: the trace of a run whose last reply holds the finish reason `length` and an output token count holds that count in `last_output_tokens`; the error of a cut reply of a task outside the Claude group names the model that ran, the limit that applied, the setting `ai.tasks.stage.max_tokens` of that task and the count, and holds no `CONST_AI_CLAUDE_GROUP_MAX_OUTPUT_TOKENS`; the error of a Claude group task holds `CONST_AI_CLAUDE_GROUP_MAX_OUTPUT_TOKENS` and `32000` (requirement 'A reply cut by the output token limit names the limit', its scenarios 'A task outside the Claude group sets no task limit', 'A task whose request carried its own limit' and 'A Claude group stage task at 32000')
  - Verification: `$ uv run devops ci test tests/roadmap/stage/test_roadmap_stage_toolbox.py` fails on the base
- [ ] 3.2 Add the field `last_output_tokens: int = 0` to `RunTrace` in `src/devops_cli/roadmap/agent_run.py` beside `last_input_tokens`, set it in `_add_reply` from `reply.usage.output_tokens`, and carry it in `RunTrace.combined`. Give `stage_output_limit` in `src/devops_cli/lang/en/messages.py` the placeholders for the model, the limit, the setting, the finish reason and the output token count, and drop the Claude group constant from its text. Add `output_limit_text(task, trace)` to `src/devops_cli/roadmap/stage/stage_toolbox.py`: it reads the task configuration from the settings that the toolbox loads, calls `request_output_limit`, names `CONST_AI_CLAUDE_GROUP_MAX_OUTPUT_TOKENS` and 32000 for a Claude group, else the key `ai.tasks.<task>.max_tokens` with its value, else the provider default of the model. Pass the task name into `_stopped`, and fill the placeholders from `trace.answered`, `trace.finish_reason` and `trace.last_output_tokens`
  - Verification: `$ uv run devops ci test tests/roadmap/stage/test_roadmap_stage_toolbox.py` passes

## 4. Write the failure reason in the item record

Kind: behavior. Reads: `src/devops_cli/roadmap/stores/store.py`, `src/devops_cli/roadmap/stage/stage.py`, `docs/ROADMAP_WORKFLOW.md`, `tests/roadmap/stage/test_roadmap_stage_item_writes.py`, `tests/roadmap/stage/test_roadmap_stage.py`. Changes: `src/devops_cli/roadmap/stores/store.py`, `src/devops_cli/roadmap/stage/stage.py`, `docs/ROADMAP_WORKFLOW.md`, `tests/roadmap/stage/test_roadmap_stage_item_writes.py`.
Adds: `FAILED_DETAIL`

- [ ] 4.1 Add a failing test to `tests/roadmap/stage/test_roadmap_stage_item_writes.py`: the record of an item whose plan a cut reply failed holds `stage.failed_detail` with the finish reason `length` and the output token count (requirement 'A failed item is recorded in its job record', its scenario 'A reply cut by the output token limit is recorded')
  - Verification: `$ uv run devops ci test tests/roadmap/stage/test_roadmap_stage_item_writes.py` fails on the base
- [ ] 4.2 Add `FAILED_DETAIL = "stage.failed_detail"` to `StageRecordKey` and to `STAGE_LEDGER_KEYS` in `src/devops_cli/roadmap/stores/store.py`. Write `failure.reason` under that key in `_record_failures` of `src/devops_cli/roadmap/stage/stage.py`, where the other failure keys are written, and clear the key where those keys are cleared. Add the key to the record table of `docs/ROADMAP_WORKFLOW.md`, in the same group as the code that writes it
  - Verification: `$ uv run devops ci test tests/roadmap/stage/test_roadmap_stage_item_writes.py` passes
- [ ] 4.3 Edit `docs/ROADMAP_WORKFLOW.md`
  - Verification: `$ uv run devops ci docs` passes

## 5. Document the failure detail key on the stage page

Kind: other. Reads: `docs/roadmap/stage.md`. Changes: `docs/roadmap/stage.md`.

- [ ] 5.1 Add `stage.failed_detail` to the paragraph of `docs/roadmap/stage.md` that describes the failure record of an item: the key holds the reason of the failure, and for a reply that the output token limit cut it holds the finish reason and the output token count
  - Verification: `$ uv run devops ci docs` passes
- [ ] 5.2 Edit `docs/roadmap/stage.md`
  - Verification: `$ uv run devops ci docs` passes

## Criteria

- Group 3: A plan run of a DeepSeek task states in its message the limit that applied to its request.
- Group 4: The cause of the cut reply is recorded in the issue with the finish reason and the output token count of the request.

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
