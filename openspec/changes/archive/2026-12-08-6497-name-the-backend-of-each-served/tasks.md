# Tasks

## 1. The gateway client of an agent keeps the backend api base

Kind: behavior. Reads: `src/devops_cli/ai/client/network.py`, `src/devops_cli/ai/models/gateway.py`, `src/devops_cli/ai/providers/__init__.py`, `src/devops_cli/ai/client/factory.py`, `src/devops_cli/ai/spend/pricing.py`, `tests/ai/client/test_agent_factory.py`, `tests/support/fakes/http.py`, `tests/support/llm_stream_fakes.py`. Changes: `src/devops_cli/ai/client/network.py`, `src/devops_cli/ai/models/gateway.py`, `src/devops_cli/ai/providers/__init__.py`, `src/devops_cli/ai/client/factory.py`, `tests/ai/client/test_agent_factory.py`.

- [x] 1.1 Write the failing tests first. In `tests/ai/client/test_agent_factory.py`, beside `test_build_agent_gateway_deployment_header_prices_and_keeps_answer_group` at line 345, add `test_an_agent_gateway_call_names_the_backend_api_base_of_the_reply`, which follows that test's `web` stub and `_GATEWAY_URL` settings: the reply sets `x-litellm-model-api-base` to `http://ollama-48gib-fast.ollama.svc.cluster.local:11434` and `x-litellm-model-name` to `ollama_chat/qwen3.8:27b`, the test runs the agent blocking and streamed, and it asserts that the `backend` column of the ledger row is `ollama-48gib-fast` and that the `backend` label of the `devops_cli_ai_requests_total` sample is `ollama-48gib-fast` with `provider` `gateway`. Add `test_an_agent_gateway_call_names_the_backend_api_base_with_no_deployment_model`, whose reply sets the api base header only, and which asserts the same `backend` on both.
  - Verification: `$ uv run pytest -n 4 tests/ai/client/test_agent_factory.py -k backend_api_base` fails on the base
- [x] 1.2 Add `gateway_served_backend` beside `gateway_served_model` in `src/devops_cli/ai/client/network.py`, set both values in the renamed hook `capture_gateway_served` with `extract_served_by`, and rename the import and the `response` entry of the hook in `src/devops_cli/ai/providers/__init__.py:169-188`, as decision 1 of `design.md` writes them.
  - Verification: `$ ! git grep -n capture_gateway_served_model src/ tests/`
  - Verification: `$ uv run pytest -n 4 tests/ai/client/test_ai_client_network.py tests/ai/client/test_gateway_caller_headers.py`
- [x] 1.3 Keep the value in `GatewayCallModel.served_backend` for `request` and for `request_stream` in `src/devops_cli/ai/models/gateway.py`, and pass it to `track_request_spend` as `served_by` in `_record` of `src/devops_cli/ai/client/factory.py`, keeping the model attribute `served_by` for the `provider` and `server` labels, as decisions 2 and 3 of `design.md` write them.
  - Verification: `$ uv run pytest -n 4 tests/ai/client/test_agent_factory.py`

## 2. A run records the backend of its gateway call

Kind: behavior. Reads: `src/devops_cli/roadmap/agent_run.py`, `src/devops_cli/ai/spend/ledger.py`, `src/devops_cli/ai/spend/pricing.py`, `tests/ai/client/test_roadmap_agent_run.py`. Changes: `src/devops_cli/roadmap/agent_run.py`, `tests/ai/client/test_roadmap_agent_run.py`.

- [x] 2.1 Write the failing test first, in `tests/ai/client/test_roadmap_agent_run.py` beside `_GatewayModel` at line 623: `test_record_run_spend_names_the_backend_api_base_of_the_reply` records a model that keeps `served_backend` as `http://ollama-48gib-fast.ollama.svc.cluster.local:11434` beside its gateway `served_by`, and a reply whose model name is `ollama_chat/qwen3.8:27b`, and it asserts that the `backend` column of the ledger row is `ollama-48gib-fast`, that its `served_by` column is that api base, and that its `pricing_source` is `local`.
  - Verification: `$ uv run pytest -n 4 tests/ai/client/test_roadmap_agent_run.py -k backend_api_base` fails on the base
- [x] 2.2 Pass the backend api base to `track_request_spend` as `served_by` in `record_run_spend`, keep the model attribute `served_by` for the `provider` and `server` labels, and name the value in the docstring, as decision 4 of `design.md` writes them.
  - Verification: `$ uv run pytest -n 4 tests/ai/client/test_roadmap_agent_run.py`

## 3. The deployment label of a hosted reply is guarded

Kind: other (test-only). Reads: `tests/ai/client/test_agent_factory.py`, `tests/ai/client/test_roadmap_agent_run.py`, `src/devops_cli/telemetry/instruments.py`. Changes: `tests/ai/client/test_agent_factory.py`, `tests/ai/client/test_roadmap_agent_run.py`.

- [x] 3.1 Add the guard test of decision 6 of `design.md`: `test_a_hosted_agent_gateway_call_keeps_its_provider_label` in `tests/ai/client/test_agent_factory.py` and `test_record_run_spend_keeps_the_provider_prefix_of_a_hosted_reply` in `tests/ai/client/test_roadmap_agent_run.py`, whose reply sets `x-litellm-model-name` to `openrouter/anthropic/claude-sonnet-5-5` and sets no `x-litellm-model-api-base`, assert `backend` `openrouter` in the ledger row and in the `devops_cli_ai_requests_total` sample. The tests pass on `main`, and they fail on a future edit that drops the deployment model or its provider prefix.
  - Verification: `$ uv run pytest -n 4 tests/ai/client/test_agent_factory.py tests/ai/client/test_roadmap_agent_run.py -k "provider_label or provider_prefix"`

## 4. The whole change passes the checks of the repository

Kind: other. Reads: `pyproject.toml`, `.pre-commit-config.yaml`. Changes: none.

- [x] 4.1 Run the checks over every file, and the tests of the packages that the change touches.
  - Verification: `$ make lint`
  - Verification: `$ uv run pytest -n 4 tests/ai/client/test_agent_factory.py tests/ai/client/test_roadmap_agent_run.py tests/ai/client/test_ai_client_network.py tests/telemetry/test_telemetry_instruments.py tests/ai/spend/test_ai_spend_ledger.py`

## Workflow follow-up

- #9133: a bounded `call_path` label on the spend ledger row and on `devops_cli_ai_requests_total`, so the live empty-`backend` calls of case 2 are attributed to the client path that sent them (design decision 6).
- Pending a person: merge the pull request and take the release steps, so that a release carries the change.
- Pending an agent: at least 24 hours and at most 7 days after the release that carries the change is rolled out, run `devops prometheus query 'sum by (job, model) (increase(devops_cli_ai_requests_total{backend="",cached="false"}[24h]))'` and post its result in one comment on the issue; the result is no series on a job other than `devops-cli`.
- Pending a person: review the diff in tuicr (`tuicr -r <base>..HEAD`).
