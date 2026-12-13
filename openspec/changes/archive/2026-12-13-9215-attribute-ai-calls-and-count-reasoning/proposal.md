# Proposal: #9215

## Why

The AI metrics of devops-cli cannot show which kind of call spends tokens, the agent spans of
every row share the name `invoke_agent agent`, the answer counter hides the deployment that
answered, and the job result line counts the reasoning tokens twice (#9215). In the 7 days to
2026-12-09 the refine writer, the refine investigation and the refine judge all counted as
`row="refine"`, a growth of judge tokens showed only in the pod logs, and about 1,210 agent runs
of five Services gave one span name. The same window shows 4,033 calls that LiteLLM sent from
the dated DeepSeek group to the undated model, while every answer count read
`fallback="false"`. Refine reasoning was 42.9M of 49.4M completion tokens, so the part of the
`tokens=` field above the input was about 1.87 times its true size.

## What Changes

- `track_request_spend` adds the label `request_type` to `devops_cli_ai_requests_total`,
  `devops_cli_ai_tokens_total` and `devops_cli_ai_spend_usd_total`, from the argument that it
  already takes and writes only to the ledger. The code uses 11 values, so the label is bounded.
- `build_agent` makes `name` a required keyword argument and always passes it to the
  pydantic-ai `Agent`, so each run span is `invoke_agent <name>`. Each of the 11 `build_agent`
  call sites in `src/devops_cli` passes a fixed name, and so do the 3 direct `Agent(...)` calls.
- `investigate` takes a required keyword argument `name` and passes it to `build_agent`. Each of
  its 4 call sites passes a fixed literal: the refine judge `refine_judge` and the refine
  investigation `refine_investigation`, which #9194 made one function call apart.
- `model_answer_labels` adds the label `served`: the deployment model that the gateway names in
  `x-litellm-model-name`, else the reply group. The per-request hook passes the deployment of
  its request, and `record_run_spend` passes the deployment that the gateway named last, as the
  `served_model` of the same record does. `asked`, `answered` and `fallback` keep their meaning.
- The spend record gives `record_attempt_ai` the prompt tokens plus the completion tokens, and
  no longer adds the reasoning tokens, which pydantic-ai already holds in the output tokens.
- The texts of the four AI instruments, the AI paragraph of the telemetry page and the
  generated `docs/TELEMETRY.md` name the new labels.

The change carries a spec delta because a metric label, a span name and the `tokens=` field of a
job result line are behavior that a consumer observes.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `ai-spend-pricing`: two new requirements hold the `request_type` label and the token
  arithmetic. Two existing requirements add the `served` label: "Answer counter keeps the
  group" and "A run records and counts the model that answered". The requirement "An agent of
  build_agent records and counts each model request" lists no label (it points to the labels of
  `record_run_spend`), so it needs no change.
- `library-spans`: two new requirements hold the agent name of each run span and the fixed name
  of each agent call in the source.
- `metric-instruments`: one new requirement holds the text of the four AI instruments and the
  telemetry page.

## Impact

- `src/devops_cli/ai/spend/ledger.py`: the labels of the three counters, the `served` label and
  the token arithmetic.
- `src/devops_cli/ai/client/factory.py`: the required `name` of `build_agent` and the `served`
  label of the per-request hook.
- `src/devops_cli/roadmap/agent_run.py`: the `served` label of `record_run_spend`.
- `src/devops_cli/roadmap/refine/refine_investigation.py`: the `name` of `investigate`.
- The 11 `build_agent` call sites, the 4 `investigate` call sites and the 3 direct `Agent(...)`
  calls.
- `src/devops_cli/telemetry/instruments.py`, `src/devops_cli/docs/generator.py` and the
  generated `docs/TELEMETRY.md`.
- The tests that call `build_agent` or `investigate`, and the tests that assert the labels of
  `devops_cli_ai_model_answers_total`.
- No dependency, no manifest and no setting changes.

The change fits one pull request: the four items meet in `track_request_spend`,
`build_agent` and the answer counter, and the required `name` breaks every caller at once.

## Feasibility

Confirmed in this checkout on 2026-12-12, with pydantic-ai 2.80.0 from `pyproject.toml:43`:

- `src/devops_cli/ai/spend/ledger.py:1089-1096` builds one `source` dict for the request, token
  and spend counters from `provider`, `model`, `server`, `backend`, `operation` and `row`, and
  `request_type` reaches only `record_request` (`:1053`) and the call observers (`:1079`).
- `src/devops_cli/ai/spend/ledger.py:1109-1116` gives `record_attempt_ai`
  `prompt_tokens + completion_tokens + reasoning_tokens`.
- `pydantic_ai/usage.py:168-169` states that `output_reasoning_tokens` is "Included in
  `output_tokens`", and `src/devops_cli/ai/client/factory.py:266-268` gives the hook both.
- `src/devops_cli/ai/spend/ledger.py:1123-1134` builds the answer labels from `asked`,
  `answered`, `fallback` and `row` only, and its two callers are
  `src/devops_cli/ai/client/factory.py:254` and `src/devops_cli/roadmap/agent_run.py:799`.
- `src/devops_cli/ai/client/factory.py:321-375` takes `name: str | None = None` and passes it
  only when it is not None. `pydantic_ai/agent/__init__.py:2566` names the run
  `self.name or 'agent'`, and `pydantic_ai/_instrumentation.py:1540-1541` builds
  `invoke_agent <agent_name>`.
- A census with the `ast` module of this checkout counts 11 `build_agent` calls in
  `src/devops_cli` (the issue says 12), 1 of them named (`narrative.py:263`), 4 `investigate`
  calls, and 3 direct `Agent(...)` calls at `stage_agent.py:105`, `phases/agent.py:443` and
  `phases/rebase.py:176` (the issue says `:175`). The same probe counts 36 `build_agent` calls
  and 14 `investigate` calls under `tests/`, 1 of them named.
- #9194 is closed in this checkout: `src/devops_cli/roadmap/refine/refine_judge.py:128-146`
  runs the judge through `investigate(...)` with `request_type="judge"`, and the module holds no
  `build_agent` call. The name of the judge must come from `investigate`.
- `CONST_AI_GATEWAY_DEFAULT_ROUTE` in `src/devops_cli/config/constants.py` sets `CONST_AI_GATEWAY_DEFAULT_ROUTE = "devops-chat"`,
  so a compare of the asked name with the served deployment would mark each default answer a
  fallback. That confirms the design of item 3 of the issue.
- `openspec/specs/ai-spend-pricing/spec.md:576-581` holds the requirement "Answer counter keeps
  the group" with one scenario.

## Existing Tool Considered

pydantic-ai 2.80.0, which the project already uses, covers the need: `Agent(name=...)` names the
OpenTelemetry span of each run, and its `RequestUsage` reports the input, output and reasoning
tokens as separate fields. No new dependency, no custom span and no second metric is necessary.
The counter labels, the `served` label and the token arithmetic stay changes in devops-cli,
because no tool of the project names the request type of a call or the deployment that answered
one. The internal code that the change deletes is the default `name: str | None = None` and the
`if name is not None` branch of `build_agent`, and the `+ reasoning_tokens` term of
`track_request_spend`.
