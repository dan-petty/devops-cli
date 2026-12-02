# Proposal

## Why

A plan run of the stage job ends with no plan when one model reply reaches the output token limit before it holds a part, and the item starts again from the beginning. The failure message names `CONST_AI_CLAUDE_GROUP_MAX_OUTPUT_TOKENS`, a constant that only a Claude group of the gateway reads, so a DeepSeek task gets advice that changes nothing. Issue #8057 asks for a message that names the limit that applied to the request and for a record of the finish reason and the output token count.

## What Changes

- The gateway wrapper `GatewayCallModel` takes the output limit of the task and merges it under the settings of the wrapped model, so a request of a task that sets a limit carries it and a Claude group keeps its own cap.
- A task that sets `ai.tasks.<task>.max_tokens` sends that value as `max_tokens` through the gateway, and `request_output_limit` answers the limit that applied to a model name.
- The failure message of a reply that the output token limit cut names the model that ran, the limit that applied to its request and the setting that raises that limit.
- The run trace holds the output token count of the last reply in `last_output_tokens`.
- The job record of an item holds the reason of a failed stage under `stage.failed_detail`, with the finish reason `length` and the output token count of a reply that the limit cut.
- `docs/ROADMAP_WORKFLOW.md` and `docs/roadmap/stage.md` list the new record key.
- The spec delta renames and modifies the requirement `A request to a Claude group carries an output cap` of `ai-gateway-routing`, and modifies the requirement `A reply cut by the output token limit names the limit` of `roadmap-stage/replies` and the requirement `A failed item is recorded in its job record` of `roadmap-stage/round`, because a request, a failure message and a job record are observable.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `ai-gateway-routing`: A request carries the output cap of its model or its task
- `roadmap-stage/replies`: A reply cut by the output token limit names the limit
- `roadmap-stage/round`: A failed item is recorded in its job record

## Impact

- Code: `src/devops_cli/ai/models/gateway.py`, `src/devops_cli/ai/pydantic_ai_bridge.py`, `src/devops_cli/roadmap/agent_run.py`, `src/devops_cli/roadmap/stage/stage_toolbox.py`, `src/devops_cli/lang/en/messages.py`, `src/devops_cli/roadmap/stores/store.py`, `src/devops_cli/roadmap/stage/stage.py`
- Documents: `docs/ROADMAP_WORKFLOW.md`, `docs/roadmap/stage.md`
- Tests: `tests/ai/models/test_gateway_call.py`, `tests/ai/test_pydantic_ai_profiles_and_providers.py`, `tests/roadmap/stage/test_roadmap_stage_toolbox.py`, `tests/roadmap/stage/test_roadmap_stage_item_writes.py`

## Feasibility

- The premise is confirmed: one raise site builds the message of a cut reply. `references` for `stage_output_limit` lists `src/devops_cli/lang/en/messages.py:4692:` `stage_output_limit: str = (` and `src/devops_cli/roadmap/stage/stage_toolbox.py:292:` `return RoadmapStageError(MESSAGES.roadmap.stage_output_limit.format(reason=result.message))`. Probe line, word for word: "The path `src/devops_cli/lang/en/messages.py` is a file of the staging commit."
- The message names the wrong setting. `read_file` of `src/devops_cli/lang/en/messages.py` lines 4685 to 4700 showed `src/devops_cli/lang/en/messages.py:4694:` `held a plan: {reason}. Raise CONST_AI_CLAUDE_GROUP_MAX_OUTPUT_TOKENS, or use a model`, which sends a DeepSeek reader to the constant of the Claude group.
- The staged constant is `src/devops_cli/config/constants.py:3599:` `CONST_AI_CLAUDE_GROUP_MAX_OUTPUT_TOKENS: Final[int] = 32_000`, and the plan claims the value 32000. Probe line, word for word: "The path `src/devops_cli/config/constants.py` is a file of the staging commit."
- The Claude group alone sets that cap. `read_file` of `src/devops_cli/ai/pydantic_ai_bridge.py` lines 110 to 150 showed `src/devops_cli/ai/pydantic_ai_bridge.py:132:` `max_tokens=CONST_AI_CLAUDE_GROUP_MAX_OUTPUT_TOKENS, parallel_tool_calls=False`, so a task outside the group never reads that constant. Probe line, word for word: "The path `src/devops_cli/ai/pydantic_ai_bridge.py` is a file of the staging commit."
- The cause of the cut reply. `read_file` of `src/devops_cli/ai/models/gateway.py` lines 80 to 130 showed `src/devops_cli/ai/models/gateway.py:101:` `defaults: ModelSettings = {"request_timeout": request_timeout, "max_retries": 0}` and `src/devops_cli/ai/models/gateway.py:117:` `return merge_model_settings(self._defaults, self.wrapped.settings)`, so a task that sets no limit sends no limit and the provider default applies.
- `search_code` for `_gateway_call_model` answered `src/devops_cli/ai/pydantic_ai_bridge.py:238`, and `read_file` of that file lines 190 to 300 showed the call `GatewayCallModel(model_obj, max_retries=..., request_timeout=..., first_token_timeout=...)` with no output limit, so the setting that the message names reaches no gateway request today.
- The task limit is a real setting. `src/devops_cli/config/settings.py:855:` `max_tokens: int | None = Field(` carries it, and a `search_code` of `docs` for `stage.max_tokens` answered `docs/ENV_VARS.md:120:` `DEVOPS_CLI_AI_TASK_STAGE_MAX_TOKENS`, the variable of that setting.
- The one raise site holds the task and the trace. `read_file` of `src/devops_cli/roadmap/stage/stage_toolbox.py` lines 140 to 300 showed `src/devops_cli/roadmap/stage/stage_toolbox.py:148:` `self._task = task`, `src/devops_cli/roadmap/stage/stage_toolbox.py:152:` `settings = load_settings()` and the function `_stopped` at line 287, so the limit text resolves there.
- The run trace. `read_file` of `src/devops_cli/roadmap/agent_run.py` lines 440 to 455 showed `src/devops_cli/roadmap/agent_run.py:447:` `last_input_tokens: int = 0` and `src/devops_cli/roadmap/agent_run.py:448:` `finish_reason: str = ""`, and `read_file` of lines 515 to 560 showed `src/devops_cli/roadmap/agent_run.py:549:` `self.output_tokens += reply.usage.output_tokens`, so the count of the last reply is missing.
- The record keys. `read_file` of `src/devops_cli/roadmap/stores/store.py` lines 285 to 340 showed `src/devops_cli/roadmap/stores/store.py:295:` `FAILED_ERROR = "stage.failed_error"` and `src/devops_cli/roadmap/stores/store.py:329:` `STAGE_LEDGER_KEYS: Final[frozenset[StageRecordKey]] = frozenset(`; `search_code` for `FAILED_ERROR` in `src` answered `src/devops_cli/roadmap/stage/stage.py:4458:` `StageRecordKey.FAILED_ERROR: failure.error`, and `read_file` of `src/devops_cli/roadmap/stage/stage.py` lines 4430 to 4470 showed `_record_failures` at line 4439.
- `read_file` of `src/devops_cli/roadmap/stage/stage.py` lines 1130 to 1160 showed `src/devops_cli/roadmap/stage/stage.py:1148:` `reason: str = ""` in the class `StageFailure`, and `read_file` of lines 2975 to 3000 showed that this reason is `mask_secrets(str(exc))`, the message of the error, so the finish reason and the count must be in the message and in the record key.
- The documentation tables. `read_file` of `docs/ROADMAP_WORKFLOW.md` lines 155 to 168 showed the record table with `stage.failed_at`, `stage.failed_error`, `stage.failed_step` and `stage.failed_class`, and `read_file` of `docs/roadmap/stage.md` lines 148 to 160 showed the same four keys.
- `search_code` for `request_output_limit` answered no match, `search_code` for `output_limit_text` answered no match and `search_code` for `last_output_tokens` answered no match, so the plan creates those three names.
- `references` for `stage_output_limit` lists 3 files, and no test module is one of them, so group 3 breaks no test that asserts the old message. `search_code` for `Raise CONST_AI_CLAUDE_GROUP_MAX_OUTPUT_TOKENS` answered 2 lines: the message in `src/devops_cli/lang/en/messages.py` and the stored reply of a golden eval case in `tests/fixtures/roadmap_eval/completeness/change-4228-complete/draft.diff`.
- `list_files` of `tests/ai/models` answered `tests/ai/models/test_gateway_call.py` and `tests/ai/models/test_pydantic_ai_ollama.py`, and `list_files` of `tests/roadmap/stage` answered `tests/roadmap/stage/test_roadmap_stage_toolbox.py`, `tests/roadmap/stage/test_roadmap_stage_item_writes.py` and `tests/roadmap/stage/test_roadmap_stage_plan_defect_limit.py`; `read_file` of `tests/roadmap/stage/test_roadmap_stage_plan_defect_limit.py` lines 1 to 80 showed its docstring about the limit of refused plans, and `read_file` of `tests/ai/test_pydantic_ai_profiles_and_providers.py` lines 525 to 560 showed its Claude group settings test, so group 2 and group 3 write into the modules that hold those tests.
- `find_issues` with `stage max_tokens output token limit` answered `#8057 open fix(roadmap): a plan run dies at the model output limit`, `#4400 open chore(roadmap): investigate how Sonnet differs in stage`, `#3066 open feat(roadmap): cost and token budgets per item and per day` and `#4411 open chore(roadmap): Compare Sonnet and DeepSeek on stage and implement work`; none of the other three changes a file of this plan, so this plan depends on none of them.
- `read_issue 4220` answered `#4220 issue, closed (completed): fix(roadmap): a Claude stage reply stops at 4096 tokens`, so the Claude cap of 32000 is already in the tree and no order is needed.
- `read_issue 5491` answered `#5491 issue, open: fix(roadmap): the review prompt gives the repair rounds of the setting`; it changes a prompt file and a template value that this plan does not change, so this plan depends on it not.
- `references` for `CONST_AI_CLAUDE_GROUP_MAX_OUTPUT_TOKENS` lists `src/devops_cli/ai/pydantic_ai_bridge.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/lang/en/messages.py`, `tests/ai/test_pydantic_ai_profiles_and_providers.py` and `tests/fixtures/roadmap_eval/completeness/change-4228-complete/draft.diff` outside `openspec/changes/archive/`; group 2 changes the bridge and the test module, group 3 changes the messages, and the decisions below keep the constant and the fixture unchanged.
- No function that the plan calls needs a checkout, a client or a network: `request_output_limit` takes a model name and the configuration of a task, and `output_limit_text` takes a task name, the settings of that task and the trace of one run.
- The verify commands introduce no program: `uv`, `python` and `pytest` are in the runner image, and the pod sets `readOnlyRootFilesystem: true`, `runAsNonRoot: true`, `capabilities.drop: ALL`, `allowPrivilegeEscalation: false` and `seccompProfile: RuntimeDefault`. A failed verify is the failure class `test`, whose action is `repair`, and no tool of `NOT_IN_RUNNER` runs.
- First checks of the implementation: `uv run devops ci test tests/ai/models/test_gateway_call.py`, `uv run devops ci test tests/ai/test_pydantic_ai_profiles_and_providers.py`, `uv run devops ci test tests/roadmap/stage/test_roadmap_stage_toolbox.py`, `uv run devops ci test tests/roadmap/stage/test_roadmap_stage_item_writes.py` and `uv run devops ci docs`.
- The live check belongs to the owner: a plan run of the DeepSeek stage task after the merge, whose failure record names the limit that applied and holds the finish reason `length` and the output token count.
- No claim covers every member of a set: the limit text comes from the settings, the model name and the trace of one run, so the plan needs no census and claims no count.

## Existing Tool Considered

No open, maintained tool covers the need. The alternatives check of 2026-12-01 recorded the verdict `none` and named only LLM gateways and agent frameworks, such as LiteLLM and pydantic-ai, and none of them formats the failure message or the failure record of this project. The written cost to build, keep and fix the message, the record and the task limit: 30k tokens and 3 hours.

## Dependencies

- #8060: shares `docs/ENV_VARS.md`; this plan changes no file under that path, so no order is needed.
- #8071: shares `docs/ENV_VARS.md`; this plan changes no file under that path, so no order is needed.
