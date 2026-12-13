# Design

## Context

See `proposal.md` (Why) for the problem. This section holds the state that shapes the approach.

- The three AI counters and the answer counter get their labels from one place each:
  `track_request_spend` builds the `source` dict of `src/devops_cli/ai/spend/ledger.py:1089-1096`,
  and `model_answer_labels` (`:1123-1134`) builds the labels of the answer count.
- `build_agent` (`src/devops_cli/ai/client/factory.py:321-375`) takes `name: str | None = None`
  and passes it to the `Agent` only when it is set. pydantic-ai 2.80.0 names the run span
  `invoke_agent <name>`, or `invoke_agent agent` when the name is None
  (`pydantic_ai/agent/__init__.py:2566`, `pydantic_ai/_instrumentation.py:1540-1541`).
- `investigate` (`src/devops_cli/roadmap/refine/refine_investigation.py:815-836`) is the one
  builder that the refine investigation, the refine judge, the alternatives check and the answer
  step share, and it calls `build_agent` at `:866`. #9194 moved the judge into it, so the judge
  builds no agent of its own.
- `record_run_spend` (`src/devops_cli/roadmap/agent_run.py:772-827`) counts the replies of a run
  after the turn, so it reads the deployment that the gateway named last from the model, as the
  `served_model` of its own ledger row does.
- The `request_type` argument holds 11 values: the 9 literals `agent_run`, `ask_jev`,
  `chat_cache_hit`, `chat_dispatch`, `chat_structured`, `decision`, `intake`, `judge` and
  `stream`, the default `chat`, and `CONST_SPEND_REQUEST_TYPE_EMBEDDING` (`embedding`).
- A census with the `ast` module of this checkout counts 11 `build_agent` calls, 4 `investigate`
  calls and 3 direct `Agent(...)` calls in `src/devops_cli`, and 36 `build_agent` calls and 14
  `investigate` calls under `tests/`. The probe for `build_agent` in `src/` is
  `uv run python -c "import ast,pathlib; print(sum(1 for p in pathlib.Path('src').rglob('*.py') for n in ast.walk(ast.parse(p.read_text())) if isinstance(n,ast.Call) and getattr(n.func,'id',getattr(n.func,'attr',''))=='build_agent'))"`,
  and the same probe with the other name and root gives each other count.

## Goals / Non-Goals

**Goals:**

- Each of the three AI counters names the kind of call, each agent run has its own span name, the
  answer counter names the deployment that answered, and the job result line counts the
  completion tokens once.
- Each label stays bounded, so the series budget of the Service and of a short pod does not grow
  with a value that a caller sets.

**Non-Goals:**

- No dashboard panel or alert is added, and no existing query of a panel is changed: a panel
  that sums a counter still sums it across the new labels.
- No change to the ledger schema. `request_type` and `served_model` are columns today, and the
  labels take their values from the same call.
- No `fallback` change. A deployment change inside a group stays `fallback="false"`, as
  `openspec/specs/ai-spend-pricing/spec.md:576` asks.

## Decisions

1. **The request type label comes from the existing argument and joins the shared `source`
   dict.** `track_request_spend` sets `source["request_type"] = request_type`, so the request,
   token and spend counters, the `cache_read` and `reasoning` token series, and the spend point
   all carry it. The 11 values of the code bound the label. No caller changes.

2. **`name` is a required keyword argument of `build_agent`.** The signature takes
   `name: str`, and `agent_kwargs["name"] = name` runs on every call, so the default
   `invoke_agent agent` span cannot come back. `mypy` then finds each caller that omits the name,
   which is the guard that keeps a new agent from landing unnamed. The names are:

   | Call site | `name` |
   | :--- | :--- |
   | `src/devops_cli/commands/ai.py:1364` | `chat` |
   | `src/devops_cli/roadmap/attempt_evaluation.py:267` | `attempt_evaluation` |
   | `src/devops_cli/roadmap/decision_step.py:227` | `decision` |
   | `src/devops_cli/roadmap/intake/intake_jev.py:369` | `intake_jev` |
   | `src/devops_cli/roadmap/project_review/narrative.py:263` | `project_review_narrative` |
   | `src/devops_cli/roadmap/resolve_answer.py:640` | `resolve_refute` |
   | `src/devops_cli/ai/client/structured.py:321` | `structured` |
   | `src/devops_cli/ai/jev.py:212` | `jev_route` |
   | `src/devops_cli/ai/jev_ask.py:357` | `jev_ask` |
   | `src/devops_cli/research/judge.py:154` | `research_judge` |
   | `src/devops_cli/roadmap/refine/refine_investigation.py:866` | the `name` of `investigate` |

   The `build_agent` call of `investigate` passes the `name` that it receives, so the judge and
   the investigation keep separate span names with one builder. Every other `build_agent` call
   passes a string literal.

3. **`investigate` takes the agent name from its caller.** It gains a required keyword-only
   `name: str`, which it passes to `build_agent`. The callers pass `refine_judge`
   (`refine_judge.py:128`), `refine_investigation` (`refine.py:6321`), `alternatives_check`
   (`alternatives.py:1889`) and `resolve_answer` (`resolve_answer.py:614`). The judge and the
   investigation therefore keep separate span names and separate `row="refine"` series, and a
   later change can name one without the other.

4. **The three direct `Agent(...)` calls get a literal name.** `stage_agent.py:105` passes
   `stage_plan`, `phases/agent.py:443` passes `implement_coder` and `phases/rebase.py:176`
   passes `rebase`. They build the agent without `build_agent`, so they carry no spend hook and
   need the name only for the span.

5. **The `served` label is one more argument of `model_answer_labels`.** The signature becomes
   `model_answer_labels(asked, answered, *, served)`, and the returned dict gains
   `"served": served`. The per-request hook of `factory.py` passes
   `served_model = getattr(m, "served_model", None) or answered`, which is the deployment that
   the gateway named for that request. `record_run_spend` reads
   `served_last = getattr(model, "served_model", None)` before its loop and passes
   `served=served_last or name` for each reply, so a turn whose replies name no header keeps the
   group. Its `served_model` for the ledger stays `served_last or answered[-1]`. A reply that
   names no model still adds no count.
   The docstrings of `model_answer_labels` and `record_run_spend` list the labels of the count, so
   both name `served` in the same commit.

6. **The spend record gives `record_attempt_ai` the prompt plus the completion tokens.** The
   reasoning tokens stay in the ledger column and on the `type="reasoning"` token series, and
   they leave the job result line, which is the only sum that counted them twice.

7. **The test call sites change in the same commit as the required name.** 36 `build_agent`
   calls in 9 files under `tests/` and 14 `investigate` calls in 3 files pass a literal name.
   A test that builds an agent for another purpose passes the name of the behavior that it
   checks, such as `test_agent` or `stage`.

8. **The texts and the page follow the labels.** The three counter texts add `request_type` to the
   list of their labels, and the text of `AI_MODEL_ANSWERS_TOTAL` adds `served` as "the deployment
   model that the gateway names, else the reply group". The AI paragraph of
   `src/devops_cli/docs/generator.py:1465-1479` names `request_type` and `served`. Its measurement
   of 2026-11-11 (53 series, at most 318 with the row) held with the row label only, so the page
   states it as a lower bound that each of the 11 request types and each served deployment splits
   further. `uv run devops docs generate` writes `docs/TELEMETRY.md` from that text.

## Risks / Trade-offs

- [The `request_type` label splits each AI series up to 11 ways, and a row such as `refine`
  splits into judge, chat_structured and agent_run.] → The values are literals of the code, and
  the four AI counters keep at most one series for each model, row, request type and served
  deployment. A panel that sums a counter still sums across the label, so no panel query
  changes.
- [A `served` value that a gateway sets is not a literal of the code.] → The values are the
  deployment models of the gateway config, a fixed set, as the `model` label of the same series
  already is. A reply with no header keeps the group, so the label is never empty.
- [The exact-label assertions of these tests break with the new `served` key.] → They are in the
  group that adds the label: `tests/ai/client/test_roadmap_agent_run.py:551-593`,
  `tests/ai/client/test_agent_factory.py:87` and `:412`,
  `tests/roadmap/refine/test_roadmap_refine_investigation.py:890`.
- [The required `name` breaks 50 call sites under `tests/`.] → One group updates them, and its
  verification runs each file.
- [#9133 adds a `call_path` label to the same `source` dict of `track_request_spend`.] → The two
  labels are different dimensions and neither change blocks the other. The one that lands
  second adds its key beside the first.

## Rejected alternatives

- **Set `fallback` from a compare of the asked name with the served deployment.** The
  requirement `openspec/specs/ai-spend-pricing/spec.md:576` keeps `fallback="false"` for a
  deployment change inside a group, and the role groups `devops-chat`, `devops-coder` and
  `devops-reasoning` are served by `ollama_chat/qwen3.8:27b`, so each of their answers would
  count as a fallback. `devops-chat` is the default route
  (`CONST_AI_GATEWAY_DEFAULT_ROUTE` in `src/devops_cli/config/constants.py`). A new label answers the question without
  changing the meaning of `fallback`.
- **Give `build_agent` an optional name with a default such as `task`.** `build_agent` takes
  `task` for `chat`, `project_review` and the other tasks, so several agents would share one
  span name, and the three direct `Agent(...)` calls would keep `invoke_agent agent`. The
  generic span would stay for each caller that a person forgot.
- **Keep a `build_agent` call for the refine judge.** #9194 moved the judge into `investigate`
  (`src/devops_cli/roadmap/refine/refine_judge.py:128-146` holds no `build_agent` call), and a
  second call would undo that change and count the judge spend twice.
- **Add the reasoning tokens to the completion tokens of the job result.** pydantic-ai 2.80.0
  states at `pydantic_ai/usage.py:168-169` that `output_reasoning_tokens` is "Included in
  `output_tokens`". The sum would keep the 1.87 factor of the issue: 42.9M of the 49.4M
  completion tokens of refine were reasoning.
