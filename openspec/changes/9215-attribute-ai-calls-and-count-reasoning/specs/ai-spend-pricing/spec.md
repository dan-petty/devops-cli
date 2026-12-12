## MODIFIED Requirements

### Requirement: Answer counter keeps the group

The agent spend hooks MUST keep the reply body's model group for `asked` and `answered` labels on
`devops_cli_ai_model_answers_total`, and SHALL add the label `served`: the deployment model that
the gateway names in `x-litellm-model-name`, else the reply group. `asked`, `answered` and
`fallback` keep their meaning, so a deployment change inside a group stays no fallback.

#### Scenario: Answer counter ignores deployment header for group routing

- **WHEN** an agent runs on a gateway stub whose reply body names `deepseek-v4.1-flash-1017` and whose header names `openrouter/deepseek/deepseek-v4.1-flash`
- **THEN** `devops_cli_ai_model_answers_total` records `asked="deepseek-v4.1-flash-1017"`, `answered="deepseek-v4.1-flash-1017"`, and `fallback="false"`

#### Scenario: The per-request hook names the deployment that answered

- **WHEN** the spend hook of `build_agent` counts the reply of a request whose gateway named `openrouter/deepseek/deepseek-v4.1-flash` in `x-litellm-model-name` and whose body named `deepseek-v4.1-flash-1017`
- **THEN** the count holds `served="openrouter/deepseek/deepseek-v4.1-flash"`, the group in `asked` and `answered`, and `fallback="false"`

#### Scenario: A run names the deployment that the gateway named last

- **WHEN** the test `test_record_run_spend_order_2_deployment_header_prices_and_keeps_answer_group` runs `record_run_spend` on a model whose gateway named `openrouter/deepseek/deepseek-v4.1-flash` and whose reply body named `deepseek-v4.1-flash-1017`
- **THEN** the test finds `served="openrouter/deepseek/deepseek-v4.1-flash"` and still finds `fallback="false"` for the answer count of the run

#### Scenario: A reply with no deployment header names its group

- **WHEN** the spend hook of `build_agent` and `record_run_spend` count a reply of `deepseek-v4.1-flash-1017` whose gateway named no deployment
- **THEN** each count holds `served="deepseek-v4.1-flash-1017"`

### Requirement: A run records and counts the model that answered
`record_run_spend` SHALL store the model name of the replies of a run in `served_model` of the spend record, and SHALL add 1 per reply to `devops_cli_ai_model_answers_total` with the labels `asked`, `answered`, `served`, `fallback` and `row`. `fallback` SHALL be `true` when the answered model is neither the asked model nor the asked model under a provider prefix, and `false` otherwise. `served` is the deployment of "Answer counter keeps the group". A reply with no model name SHALL add no count.

#### Scenario: Another model answers
- **WHEN** a run of `claude-sonnet-5-5` ends with a reply that names `deepseek-v4.1-flash-1017`
- **THEN** the record has `model` `claude-sonnet-5-5` and `served_model` `deepseek-v4.1-flash-1017`, and the count has `fallback` `true`

#### Scenario: The asked model answers under a provider prefix
- **WHEN** a run of `qwen3-coder:30b` ends with a reply that names `ollama_chat/qwen3-coder:30b`
- **THEN** the count has `fallback` `false`, because `fallback` is `true` only when the answered model is neither the asked model nor the asked model under a provider prefix

#### Scenario: A reply names no model
- **WHEN** a run ends with a reply that has no model name
- **THEN** the run adds no answer count

### Requirement: An agent of build_agent records and counts each model request
The spend hook of `build_agent` SHALL write one spend record for each model request, with the cached prompt tokens of the reply, and SHALL add 1 to `devops_cli_ai_model_answers_total` for a reply that names its model, with the labels of `record_run_spend`. A request SHALL add one count only.

#### Scenario: A stage, refine or alternatives run with two model requests
- **WHEN** the run of `investigate` sends two model requests in the row `refine`
- **THEN** the ledger has two records, and the answer count adds 2 with `row` `refine`

#### Scenario: A request with cached prompt tokens through the hook
- **WHEN** a request of an agent on the DeepSeek group reads 900,000 of its 1,000,000 prompt tokens from the cache of the provider
- **THEN** the record costs the cached input rate for the 900,000 tokens

## ADDED Requirements

### Requirement: The AI counters name the request type

`track_request_spend` SHALL add the label `request_type` to `devops_cli_ai_requests_total`, `devops_cli_ai_tokens_total` and `devops_cli_ai_spend_usd_total`, with the value of its `request_type` argument. The code passes 11 values, so the label is bounded.

#### Scenario: A judge request

- **WHEN** a test whose name matches `test_*request_type*` in `tests/ai/spend/` calls `track_request_spend(request_type="judge", ...)` and reads the points of the three counters
- **THEN** each point of the request, token and spend counters holds `request_type="judge"`

### Requirement: The job result counts each token once

The spend record of a request SHALL give `record_attempt_ai` the prompt tokens plus the completion tokens of the reply, and SHALL NOT add its reasoning tokens again, because the output tokens of pydantic-ai hold them.

#### Scenario: A reply with reasoning tokens

- **WHEN** a test gives the usage `input_tokens=5`, `output_tokens=10` and `output_reasoning_tokens=8` to `track_request_spend` and records the value that `record_attempt_ai` receives
- **THEN** `record_attempt_ai` receives 15 tokens
