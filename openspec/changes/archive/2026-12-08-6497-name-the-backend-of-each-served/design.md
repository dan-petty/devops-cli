# Design

## Context

The `backend` label and the ledger `backend` field come from one function, `backend_label(served_by, served_model)` (`src/devops_cli/telemetry/instruments.py:1248-1255`): the host label of `served_by` first, else the provider prefix of `served_model`, else `""`. `track_request_spend` computes it once and writes it to the ledger row and to the metric sample (`src/devops_cli/ai/spend/ledger.py:1020,1050,1093`).

The two spend paths of an agent call give it no `served_by` for a gateway call:

- The pydantic-ai gateway client of a chat group is built with one response hook, `capture_gateway_served_model`, which keeps `x-litellm-model-name` only (`src/devops_cli/ai/client/network.py:207-209`, wired at `src/devops_cli/ai/providers/__init__.py:169-188`). `GatewayCallModel` copies that value into `served_model` for a blocking call and for a streamed one (`src/devops_cli/ai/models/gateway.py:122-161`). The hook reads no `x-litellm-model-api-base`, although `extract_served_by` already reads it for the chat path (`src/devops_cli/ai/client/network.py:126-139`, used at `src/devops_cli/ai/client/openai.py:384-385,450-451`).
- The bridge sets the model attribute `served_by` to the gateway URL (`src/devops_cli/ai/pydantic_ai_bridge.py:247`), and both spend hooks drop it: the factory hook turns it into `None` because it is the gateway server (`src/devops_cli/ai/client/factory.py:255`), and `record_run_spend` passes no `served_by` at all (`src/devops_cli/roadmap/agent_run.py:757-771`).

So a local agent call records `backend=ollama_chat`, the LiteLLM provider of `ollama_chat/qwen3.8:27b`, or `backend=""` when the reply names no deployment model. The chat path of `LLMClient` records `backend=ollama-48gib-fast` for the same reply.

Two constraints shape the fix. The `provider` label of a gateway call reads the model attribute `served_by` (`src/devops_cli/ai/client/factory.py:258-260`, `src/devops_cli/roadmap/agent_run.py:758`), so that attribute keeps the gateway URL. And the rule that decides a hosted call from a local call is the one at `openspec/specs/ai-spend-pricing/spec.md:141`: a reply that names a backend stays decided by that backend, and a reply that names a deployment model and no backend is hosted.

## Goals / Non-Goals

**Goals:**

- The ledger `backend` field and the `backend` label of `devops_cli_ai_requests_total` name the host of the backend for an agent gateway call, blocking or streamed, from the reply's `x-litellm-model-api-base` header.
- The `provider` label of such a call stays `gateway`, and the `server` label stays the gateway host.
- One value per reply: the agent path records what the chat path records.

**Non-Goals:**

- The live attribution of the empty-`backend` CLI calls of case 2, and the empty-`backend` calls of case 1: no label names the call path, so #9133 adds one first.
- A provider or a backend guessed from a bare model name. Criterion 3 of the issue forbids it.
- A new label, a new metric or a new ledger column.
- A change to the hosted-or-local rule of `openspec/specs/ai-spend-pricing/spec.md:141`, to the price of a model, or to the `provider` and `server` labels.

## Decisions

### 1. One hook keeps both gateway headers

`src/devops_cli/ai/client/network.py` gains a second context variable beside `gateway_served_model` (line 146), and the hook keeps both values:

```python
# The backend api base that a gateway response header named for a pydantic-ai agent call (#6497).
gateway_served_backend: ContextVar[str | None] = ContextVar("gateway_served_backend", default=None)


async def capture_gateway_served(response: httpx2.Response) -> None:
    """Response event hook capturing `x-litellm-model-name` and `x-litellm-model-api-base` for
    pydantic-ai agent calls (#6002, #6497)."""
    gateway_served_model.set(extract_served_model(response.headers))
    gateway_served_backend.set(extract_served_by(response.headers))
```

The hook is renamed because it now keeps two values, and `CONTRIBUTING.md` names a function for its responsibility. The import and the `response` entry of the hook move with it in `src/devops_cli/ai/providers/__init__.py:169-188`; `git grep -n capture_gateway_served_model -- src/ tests/` prints 3 lines in 2 files, which are the definition (`src/devops_cli/ai/client/network.py:207`) and the import and the entry (`src/devops_cli/ai/providers/__init__.py:173,187`), so no other file names it.

`extract_served_by` already strips userinfo and refuses a value that holds a credential in a form that it cannot parse, so the label carries no credential (`src/devops_cli/ai/client/network.py:126-139`).

### 2. `GatewayCallModel` keeps the backend api base in `served_backend`

`src/devops_cli/ai/models/gateway.py` adds the attribute beside `served_model` and sets both after the send, for `request` and for `request_stream`:

```python
        self.served_model: str | None = None
        self.served_backend: str | None = None
```

```python
        model_token = gateway_served_model.set(None)
        backend_token = gateway_served_backend.set(None)
        self.served_model = None
        self.served_backend = None
        try:
            with _last_error():
                response = await self._calls.request(
                    messages, model_settings, model_request_parameters
                )
            self.served_model = gateway_served_model.get()
            self.served_backend = gateway_served_backend.get()
            return response
        finally:
            gateway_served_model.reset(model_token)
            gateway_served_backend.reset(backend_token)
```

`request_stream` takes the same shape around the `AsyncExitStack` that it holds today (lines 148-161). A fallback send that fails before its first event leaves both values at `None`, as `served_model` does today.

### 3. The factory spend hook passes the api base as `served_by`

`_record` of `src/devops_cli/ai/client/factory.py:236-276` keeps the model attribute `served_by` for the provider and the server labels, and reads `served_backend` for the spend call:

```python
        m = request_context.model
        asked = str(getattr(m, "model_name", getattr(m, "model_id", "unknown")))
        gateway = getattr(m, "served_by", None)
        endpoint = gateway or getattr(m, "base_url", None)
        answered = response.model_name
        served_model = getattr(m, "served_model", None) or answered
        backend = getattr(m, "served_backend", None) or gateway
        ...
        server_netloc = urlsplit(str(endpoint)).netloc if endpoint else "unknown"
        effective_served_by = None if backend and is_gateway_server(backend) else backend
        try:
            track_request_spend(
                provider=CONST_AI_GATEWAY_PROVIDER if gateway else str(...),
                model=asked,
                server=server_netloc,
                served_by=effective_served_by,
                served_model=served_model,
                ...
```

`getattr(m, "served_backend", None) or gateway` keeps today's value for a model that is not a gateway model: a model with a `served_by` of a local backend passes it, and a model with neither passes `None`. `is_gateway_server` still refuses the gateway host itself, so a hosted reply whose api base is the gateway records no backend and keeps its deployment prefix.

### 4. `record_run_spend` passes the api base as `served_by`

`src/devops_cli/roadmap/agent_run.py:721-771` reads the gateway URL and the backend api base apart, and gives `served_by` to the spend call:

```python
    gateway = getattr(model, "served_by", None)
    served_backend = getattr(model, "served_backend", None)
    served_model = getattr(model, "served_model", None) or (answered[-1] if answered else None)
    ...
    track_request_spend(
        provider=CONST_AI_GATEWAY_PROVIDER if gateway else str(getattr(model, "system", "")),
        model=asked,
        server=urlsplit(gateway).netloc if gateway else "unknown",
        served_by=served_backend,
        served_model=served_model,
        ...
```

Its docstring gains the sentence "A gateway reply also names the api base of the backend that served it, which the model keeps in `served_backend`, and the record stores that api base in `served_by`, so the row and the metric name the host of the backend (#6497)." The docstring names no gateway header, because the check `test_no_forbidden_constructs_remain` (`tests/ai/client/test_url_credential_masking.py:417`) lets only `config/constants.py` and `ai/client/network.py` name one. The `samples` of the attempt context keep the reply's model name, which is what they count today.

### 5. The hosted-or-local rule stays the one of the spec

The api base reaches `track_request_spend` as `served_by`, and `is_local` decides by it first (`src/devops_cli/ai/spend/pricing.py:528-529`), as it does for a chat call. A local backend stays local: `is_local` with `served_model` `ollama_chat/qwen3.8:27b` is true today (`_is_local_tier`, `src/devops_cli/ai/spend/pricing.py:247-258`), and with the api base `http://ollama-48gib-fast.ollama.svc.cluster.local:11434` it is true after the change (`_is_local_api_base` on a `*.local` host, `src/devops_cli/ai/spend/pricing.py:393-405`). The pricing source is `local` in both cases and the cost stays `0`. A hosted reply that names no api base keeps the deployment price it has today.

The api base must be the one that the deployment reports, in the form of its `api_base`, and not a short name: `is_local(provider="gateway", served_by="http://ollama-48gib-fast:11434", served_model="ollama_chat/qwen3.8:27b", model="local/qwen3.8:27b")` returns `False`, while the `*.local` form returns `True` (probe of `uv run python` on `main`). That is the same value that the chat path already passes from the same header (`src/devops_cli/ai/client/openai.py:384-385`), so a reply that misprices on one path misprices on both, and the two paths record one value for one reply.

No second rule is added for the agent path, and no map from a model name to a provider or a backend is added. The requirement "Agent run is priced at the deployment that answered" (`openspec/specs/ai-spend-pricing/spec.md:562`) keeps its scenario, a hosted reply that names no api base, and a local backend stays local on both paths, as the chat path already prices it.

### 6. Case 1 gets a guard test and no code

A bare `served_model` on `main` comes from a reply that names no deployment model: the fallback of `track_request_spend` (`src/devops_cli/ai/spend/ledger.py:1013-1019`), the reply body of `record_run_spend` (`src/devops_cli/roadmap/agent_run.py:748`) and the reply body of the factory hook (`src/devops_cli/ai/client/factory.py:251`). A reply that names no header names no provider, so the only value that a fix could write is a guess, which criterion 3 forbids. The change therefore adds a test that a reply which names `x-litellm-model-name` and no api base records its provider prefix on both spend paths, so a future edit that drops the header or the prefix fails. That test passes on `main`, so it is a test-only group and not a behavior group.

The live series supports the re-scope: the issue's agent return of 2026-12-07 shows 3 empty-`backend` calls in 3 days, all on `job=devops-cli`, and the `roadmap-stage` calls of case 1 are from 2026-12-01 and before.

### 7. The spec delta adds two requirements

`ai-spend-pricing` holds 57 requirements (`openspec list --specs`), and the two additions take it to 59, below the 80 limit. No requirement is MODIFIED, REMOVED or RENAMED: "Agent gateway client captures the deployment model" (`openspec/specs/ai-spend-pricing/spec.md:555`), "The ledger row and the metric share one backend" (`:608`), "An Ollama call keeps its host label" (`:622`) and "No header names no backend" (`:629`) stay true with this change, and the second one is what makes the two new requirements observable.

## Risks / Trade-offs

- **A hosted deployment whose api base is not the provider host would label its calls by that host.** The chat path already passes `extract_served_by` (`src/devops_cli/ai/client/openai.py:384-385`), and the live series of 2026-12-04 shows all about 1,965 hosted calls with `backend=openrouter`, so the two paths agree today; a deployment that changed its api base would change both paths alike, and `backend_label` prefers the api base by design (`openspec/specs/ai-spend-pricing/spec.md:622`). The label is the first label of the host, so an api base such as `https://api.anthropic.com/v1/messages` gives `api` and not `anthropic` (`backend_name`, `src/devops_cli/telemetry/instruments.py:1238-1245`). On 2026-12-08, `count by (api_provider, api_base) (litellm_deployment_total_requests_total{api_provider!~"ollama.*|hosted_vllm"})` returned one hosted deployment only, `api_provider="openrouter"` with the api base `https://openrouter.ai/api/v1/chat/completions`, which gives `openrouter`. A new hosted deployment with an `api.` host changes the label on the chat path today, and on the agent path after this change; a fix of that rule is not in the scope of this change.
- **The three live empty-`backend` CLI calls of case 2 may come from another path.** The metric carries no label for the call path, so this change closes a gap that an offline test proves and claims no live path; #9133 adds the label that attributes them.
- **A reply that names neither header still records no backend.** That is criterion 3, and the guard test of decision 6 keeps the hosted case as it is.
- **The ledger `served_by` column and the observer record change for a gateway agent call.** They hold the backend api base in place of `NULL` for a local call, which is the value the chat path already stores; a reader that treated a non-`NULL` `served_by` as a chat call would read an agent call as one, and the `request_type` column (`agent_run`) already separates them.
- **One more context variable per call.** It is set and reset in the same block as `gateway_served_model`, so a call that raises leaves no value behind.

## Rejected alternatives

- **A map from a bare model name to a provider.** One bare name went to two providers: about 528 `anthropic` calls and about 1,037 `openrouter` calls of `claude-sonnet-5-5` in `roadmap-stage` in 3 days (issue body), so the map records wrong data and criterion 3 forbids it.
- **Changing the model attribute `served_by` to the backend api base.** The `provider` label reads it (`src/devops_cli/ai/client/factory.py:258-260`, `src/devops_cli/roadmap/agent_run.py:758`), so a hosted call would lose the `gateway` provider label and the `server` label would name the backend in place of the gateway.
- **A second header resolver in the two spend hooks.** It copies `extract_served_by` (`src/devops_cli/ai/client/network.py:126-139`), and two copies of one rule drift (AGENTS.md rule 3).
- **Reading the headers in `track_request_spend`.** It receives no response headers and its callers pass `served_by` (`src/devops_cli/ai/spend/ledger.py:957-977`), so each of the three callers would still need the read, and the chat path already reads it before the call.
- **Keeping the hook name `capture_gateway_served_model`.** It would name one of the two values that it keeps, and `CONTRIBUTING.md` names a function for its responsibility.
- **Waiting for #9133 before any code.** The api-base gap is provable offline, as the probe of `proposal.md` shows, so this part needs no live label and no live data.

## Open Questions

- Whether the three live empty-`backend` CLI calls of case 2 come from the pydantic-ai path. The metric and the ledger row carry no label for the call path, so the post-merge query cannot tell, and #9133 adds that label. This change does not depend on the answer: it closes the api-base gap that an offline test proves.
