# Tasks

## 1. One model call slot pool for each tier, taken before the model run

Kind: behavior. Changes: `tests/ai/client/test_ai_client_telemetry.py`,
`tests/ai/client/test_ai_client_network.py`, `tests/ai/client/test_ai_client_structured.py`,
`tests/github/test_service_limits.py`, `tests/security/test_config_declarations.py`,
`src/devops_cli/ai/client/network.py`,
`src/devops_cli/ai/client/structured.py`, `src/devops_cli/ai/client/unified.py`,
`src/devops_cli/ai/spend/pricing.py`, `src/devops_cli/roadmap/job_grade_report.py`,
`src/devops_cli/config/defaults.py`, `src/devops_cli/config/settings.py`,
`src/devops_cli/server/service.py`, `src/devops_cli/telemetry/instruments.py`.

- [x] 1.1 Write the failing tests. In `tests/ai/client/test_ai_client_telemetry.py`:
  `test_a_structured_call_waits_for_its_slot_before_its_chat_span` sets
  `network.set_model_call_limit(1)`, holds the local slot in one thread, runs `chat_structured`
  with a pydantic-ai `TestModel` and the model `local/qwen3.8:27b` in a second thread, frees the
  slot while the call waits, and asserts that the `chat` span starts after the slot is free, that
  the `ai.llm.model_call_slot` span of the call is a child of `ai.client.chat_structured` and ends
  before the `chat` span starts, and that the call sends one observation of
  `devops_cli_ai_model_call_slot_wait_seconds` with `tier="local"` and `outcome="ok"`;
  `test_a_slot_wait_past_its_timeout_fails_the_structured_call` asserts `AIClientError`, one
  observation with `outcome="timeout"` and no `chat` span;
  `test_the_gauge_of_waiting_calls_follows_a_structured_call` asserts that the gauge reads 1 while
  the call waits and 0 after it takes the slot. In `tests/ai/client/test_ai_client_network.py`:
  `test_a_local_call_does_not_wait_behind_a_hosted_call` and
  `test_a_raise_after_the_slot_is_taken_gives_the_slot_back`. In
  `tests/github/test_service_limits.py`: `test_the_service_installs_its_hosted_limit_and_its_slot_timeout`.
  Verification: `$ uv run pytest -n 4 tests/ai/client/test_ai_client_telemetry.py tests/ai/client/test_ai_client_network.py tests/github/test_service_limits.py -k "slot"`

- [x] 1.2 Add the instruments `AI_MODEL_CALL_SLOT_WAIT` (histogram
  `devops_cli_ai_model_call_slot_wait_seconds`) and `AI_MODEL_CALL_SLOT_WAITING` (gauge
  `devops_cli_ai_model_call_slot_waiting`) to `telemetry/instruments.py`. Add the defaults
  `DEFAULT_SERVICE_MODEL_CALL_CONCURRENCY_HOSTED = 4` and
  `DEFAULT_SERVICE_MODEL_CALL_SLOT_TIMEOUT_SECONDS = 1800.0` and the settings
  `service.model_call_concurrency_hosted` and `service.model_call_slot_timeout_seconds`. Add
  their environment variables to `_VARIABLES_OF_LATER_SETTINGS` in
  `tests/security/test_config_declarations.py`.
  Verification: `$ uv run pytest -n 4 tests/github/test_service_limits.py tests/security/test_config_declarations.py`

- [x] 1.3 In `ai/client/network.py`, replace the single `_model_call_sem` with one
  `threading.Semaphore` pool for each tier, `model_call_tier(model)` from the public
  `pricing.is_local_tier` (renamed from `_is_local_tier`), and `_wait_for_model_call_slot` with the
  `ai.llm.model_call_slot` span, the histogram, the gauge and the timeout. A raise after the
  slot is taken gives the slot back. `model_call_slot` takes
  the model name. Delete `model_call_slot_capability` and `get_model_call_limit`. The Service
  installs both limits and the timeout from its settings.
  Verification: `$ uv run pytest -n 4 tests/ai/client/test_ai_client_network.py tests/github/test_service_limits.py`

- [x] 1.4 In `ai/client/structured.py`, take `network.model_call_slot(model_name)` around
  `run_structured_output` in `chat_structured`, and delete the `capabilities` argument of
  `run_structured_output`. In `ai/client/unified.py`, give the model name of the dispatch to
  `model_call_slot`.
  Verification: `$ uv run pytest -n 4 tests/ai/client/test_ai_client_telemetry.py tests/ai/client/test_ai_client_structured.py tests/ai/client/test_ai_client_network.py tests/telemetry/test_library_spans.py`

## 2. Documents name the tiers, the settings and the telemetry

Kind: documents. Changes: `src/devops_cli/docs/generator.py`, `docs/TELEMETRY.md`,
`docs/CONFIGURATION.md`, `docs/ENV_VARS.md`, `docs/CLUSTER.md`,
`src/devops_cli/roadmap/stage/stage_job.py`.

- [x] 2.1 Add the item "Model call slot wait" to the telemetry text of `docs/generator.py`, and
  regenerate `docs/TELEMETRY.md`, `docs/CONFIGURATION.md` and `docs/ENV_VARS.md`. Name the slots of
  each tier in item 17 of `docs/CLUSTER.md` and in the docstring of `roadmap/stage/stage_job.py`.
  Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release is live, `kubectl -n devops get deploy roadmap-service -o jsonpath='{.spec.template.spec.containers[0].image}'` prints an image tag at or after the release of this change. The review agent posts the tag in the comment of the next check.
- Pending an agent: over 24 h, from 24 h to 48 h after the image is live, run `kubectl -n otel port-forward svc/tempo 13200:3200` and send each TraceQL query to the Tempo HTTP search API as `GET http://127.0.0.1:13200/api/search?q=<query>&start=<start>&end=<end>&spss=1000`. The search `{ resource.service.name = "roadmap-service" && name =~ "chat .*" } >> { name = "ai.llm.model_call_slot" }` returns 0 spans, and `{ resource.service.name = "roadmap-service" && name = "ai.llm.model_call_slot" }` returns 1 span or more. Read 10 traces that have `ai.client.chat_structured` spans with `uv run devops telemetry profile --trace-id <trace-id> --json`. In each trace, each `chat` span under `ai.client.chat_structured` starts less than 1 s before its first `POST` span. The review agent posts the three results in one comment on the item.
- Pending an agent: over the same 24 h, `uv run devops prometheus query 'sum by (tier, outcome) (histogram_count(increase(devops_cli_ai_model_call_slot_wait_seconds{job="roadmap-service"}[24h])))'` returns a series for each tier that had calls, and `uv run devops prometheus query '(sum(increase(litellm_proxy_failed_requests_metric_total{exception_status=~"429|5.."}[24h])) or vector(0)) / sum(increase(litellm_proxy_total_requests_metric_total[24h]))'` returns 0.01 or less. The issue names `devops_cli_ai_model_call_slot_wait_seconds_count`, but a devops-cli histogram is a native histogram with no `_count` series, so the check reads `histogram_count`. The review agent posts the two results in one comment on the item.
- Pending a person: review the diff in tuicr (`tuicr -r <base>..HEAD`).
