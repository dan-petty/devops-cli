# Proposal

## Why

Issue #6497: the `backend` label of `devops_cli_ai_requests_total` and the `backend` field of the spend ledger row must name the backend that served each gateway call. The fix of #5546 (commit 06dabb7b5, in each release since v0.248.0) named the provider of a hosted reply, but the pydantic-ai gateway path reads one header only: a local agent call records the LiteLLM provider `ollama_chat` or an empty value in place of the Ollama host that served it.

## What Changes

- The response hook of the pydantic-ai gateway client keeps `x-litellm-model-api-base` as well as `x-litellm-model-name`, in one hook, `capture_gateway_served`.
- `GatewayCallModel` keeps the backend api base in `served_backend` beside `served_model`, for a blocking call and for a streamed one.
- `spend_capability` and `record_run_spend` pass that api base to `track_request_spend` as `served_by`, so the ledger row's `backend` field and the metric's `backend` label name the host of the backend, and the `provider` label stays `gateway`.
- Case 1 of the issue (a served model name with no provider prefix) gets no code change. On main a bare `served_model` comes only from a gateway reply that names no `x-litellm-model-name` header, and the only way to fill `backend` from a bare name is a provider guess, which criterion 3 of the issue forbids. A test guards the deployment label, and the live attribution of the remaining empty-`backend` calls moves to #9133.
- `backend_label` keeps its rule. The requirement "No header names no backend" (`openspec/specs/ai-spend-pricing/spec.md:629`) already holds on main, so the change adds no requirement for it.

No **BREAKING** change. The change is observable: the `backend` field of a spend ledger row and the `backend` label of a metric sample change for an agent gateway call that a local backend served, so the change carries a spec delta.

## Capabilities

### Modified Capabilities

- `ai-spend-pricing`: two requirements are added. The pydantic-ai gateway client captures the backend api base of a reply on the model, and both agent spend hooks name it on the ledger row and on `devops_cli_ai_requests_total`. The capability holds 57 requirements (`openspec list --specs`), and the two additions take it to 59, below the 80-requirement limit.

## Impact

- `src/devops_cli/ai/client/network.py`: the response hook and the context variable of the backend api base.
- `src/devops_cli/ai/models/gateway.py`: `GatewayCallModel.served_backend`.
- `src/devops_cli/ai/providers/__init__.py`: the hook name in the gateway client of a chat group.
- `src/devops_cli/ai/client/factory.py`: the spend hook of `build_agent`.
- `src/devops_cli/roadmap/agent_run.py`: `record_run_spend`.
- `tests/ai/client/test_agent_factory.py`, `tests/ai/client/test_roadmap_agent_run.py`.
- `openspec/specs/ai-spend-pricing/spec.md`, through the delta of this change.

## Feasibility

The premise is confirmed against the code of `main` at commit `9a6c222c7`, with a probe that ran under `uv run python` (Python of `uv.lock`, OpenSpec 2.3.0):

- A fake `httpx2.Response` that carries only `x-litellm-model-api-base: http://ollama-48gib-fast.ollama.svc.cluster.local:11434`, sent through `devops_cli.ai.client.network.capture_gateway_served_model`, leaves `gateway_served_model` at `None`. The hook reads `extract_served_model` and no other header (`src/devops_cli/ai/client/network.py:207-209`).
- `backend_label(None, "ollama_chat/qwen3.8:27b")` returns `'ollama_chat'`, and `backend_label('http://ollama-48gib-fast.ollama.svc.cluster.local:11434', "ollama_chat/qwen3.8:27b")` returns `'ollama-48gib-fast'`. So a local call on the pydantic-ai path names the LiteLLM provider today, and it names the host once the api base reaches the label.
- `backend_label(None, "claude-sonnet-5-5")` and `backend_label(None, "deepseek-v4.1-flash-1017")` return `''`, so criterion 3 of the issue holds on `main`.

Case 1 is re-scoped, and no compensating code is written for it. The issue's own agent return of 2026-12-07 gives the live evidence: `sum by (job, model) (increase(devops_cli_ai_requests_total{backend="",cached="false"}[3d]))` returns only `job=devops-cli, model=local/qwen3.8:27b` (3 calls), and the 7-day window adds the `roadmap-stage` calls of 2026-12-01 and before. The code confirms the mechanism that stays: a bare `served_model` comes from a gateway reply that names no deployment model, from the fallback of `track_request_spend` (`src/devops_cli/ai/spend/ledger.py:1013-1019`), the reply body of `record_run_spend` (`src/devops_cli/roadmap/agent_run.py:748`) or the reply body of the factory spend hook (`src/devops_cli/ai/client/factory.py:251`). A reply that names no header names no provider, so a test of that cause cannot pass without a model-name guess. Criterion 1 asks for a test of the cause that fails first, and criterion 3 forbids the only fix that would make it pass; the plan therefore adds a guard test for the deployment label and no code for case 1.

The live call path of case 2 cannot be named from the series either: the metric and the ledger row carry no label for the call path, the command or the request type. The api-base gap that this change fixes is provable offline, and the live attribution of the remaining empty-`backend` CLI calls moves to #9133.

The change fits one pull request.

## Existing Tool Considered

LiteLLM (`https://github.com/BerriAI/litellm`, NOASSERTION, last activity 2026-12-07, maintained) is the open gateway that serves each call, and the alternatives check of 2026-12-07 in the issue body gives the verdict `covers`. Its response headers name the deployment model and the backend api base of a call, which are the two values that this change reads, so the client adds no dependency and no model-name map. The block names what the tool lacks: the gateway sets no metric label and no ledger field, so the client reads the two headers and sets one value, `backend_label`, for both. When a reply carries neither header, the client records no backend and guesses none.

Internal code that the change deletes: the single-header hook `capture_gateway_served_model` (`src/devops_cli/ai/client/network.py:207-209`) leaves in place of `capture_gateway_served`, which keeps both headers, and its import and entry in `src/devops_cli/ai/providers/__init__.py:169-188` change with it. No other code is deleted.

A model-name map would be built, kept and fixed in place of the header read. Its cost is the table of every bare group and every backend behind it, which the live series shows is wrong: one bare name went to two providers, about 528 `anthropic` calls and about 1,037 `openrouter` calls of `claude-sonnet-5-5` in `roadmap-stage` in 3 days (issue body).
