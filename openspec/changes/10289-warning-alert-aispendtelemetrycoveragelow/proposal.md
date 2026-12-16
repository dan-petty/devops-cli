# Proposal: #10289

## Why

The warning alert `AiSpendTelemetryCoverageLow` stayed active for 16 minutes: the 6 hour increase of `devops_cli_ai_spend_usd_total{provider="gateway"}` held under 0.8 of the 6 hour increase of `litellm_spend_metric_total` (#10289). The stage engine `kilo` sends its model calls to the gateway from the `kilo` CLI (`src/devops_cli/roadmap/stage/stage_engine_kilo.py:148-232`) and records no spend. Its calls raise the gateway counter and leave the devops-cli counter unchanged. The committed cluster config routes 50% of stage attempts to that engine (`k8s/devops/configmap.yaml:233`), so the ratio cannot reach 0.8 while the Kilo path records nothing. The alert is right: the Kilo stage path records no spend of its own.

## What Changes

- The Kilo stage adapter records one spend ledger entry and one `devops_cli_ai_spend_usd_total` sample for each `step_finish` event of a Kilo run, through `track_request_spend` (`src/devops_cli/ai/spend/ledger.py:975`). Each entry carries `provider="gateway"`, stage `stage`, `request_type="agent_run"`, the `model` of the gateway route that the stage task asks for, the gateway host, and the `input` and `output` token counts of the event, which the adapter reads from `part.tokens` of the Kilo line (`_event_tokens` today reads only a top-level `tokens` field and returns 0 for a real Kilo 7.8.40 event; the top-level read stays as a fallback). The row holds no `served_model`, because the `kilo` binary holds the gateway reply headers and passes no deployment model to devops-cli.
- A Kilo run that the stage deadline stops records the `step_finish` events of the output that the child wrote before the stop. A run that exits nonzero records the events it parsed.
- `AI_CALL_PATHS` gains the value `kilo_cli` (`src/devops_cli/telemetry/instruments.py:146-155`), so the spend ledger row and the counters name the path that sent the call. The description of `devops_cli_ai_requests_total` names it, and `docs/TELEMETRY.md` is generated again.
- A new promtool case in `tests/fixtures/prometheus_rules/ai_spend_tests.yaml` holds 1 USD of gateway spend and 0.9 USD of `devops_cli_ai_spend_usd_total{job="roadmap-stage", provider="gateway"}` over 6 hours, and expects `AiSpendTelemetryCoverageLow` to stay quiet.
- The alert expression, its thresholds and the `k8s/README.md` row stay as they are. The numerator is `sum(increase(devops_cli_ai_spend_usd_total{provider="gateway"}[6h])) or vector(0)` (`k8s/devops/monitoring/prometheus-rules-values.yaml:686`): it has no `job` and no `row` selector, so it already sums a series of the stage path.

## Capabilities

### New Capabilities

None. Every requirement of this change belongs to a capability that exists.

### Modified Capabilities

- `roadmap-stage/phases`: two new requirements, "The Kilo stage engine records gateway spend" and "A stopped Kilo run records the spend of its finished steps", hold the spend records and the counter samples of the Kilo stage path.
- `ai-spend-alerts`: the requirement "A low spend coverage warns" states that the numerator sums every `provider="gateway"` series with no `job` selector, and gains the scenario of the stage path coverage.
- `ai-spend-pricing`: the requirement "Each AI request records its bounded call path" lists `kilo_cli` in the closed tuple and gains the scenario of the Kilo call path. The requirement "A hosted gateway call is priced at the deployment model that the gateway names" states that a Kilo stage call is priced at the route of the stage task, because the Kilo CLI holds the gateway reply headers, and gains a scenario of that row.

## Impact

- `src/devops_cli/roadmap/stage/stage_engine_kilo.py`: the spend records of the Kilo path.
- `src/devops_cli/telemetry/instruments.py`: the `kilo_cli` call path and the description of `devops_cli_ai_requests_total`.
- `docs/TELEMETRY.md`: generated again from `INSTRUMENTS` (`src/devops_cli/docs/generator.py:119`).
- `tests/roadmap/stage/test_roadmap_stage_engine_kilo.py`: three new tests.
- `tests/fixtures/prometheus_rules/ai_spend_tests.yaml`: one new promtool case.
- No manifest changes. `k8s/devops/monitoring/prometheus-rules-values.yaml` and `k8s/README.md` keep their text.
- No dependency change. The change uses `track_request_spend` and the price registry of `genai-prices` that the repository holds.

## Feasibility

The premise holds against this checkout and two probes.

- The Kilo adapter makes gateway calls and records no spend. `run_kilo_stage_agent` (`src/devops_cli/roadmap/stage/stage_engine_kilo.py:148-232`) starts the `kilo` binary with the gateway URL and key in `KILO_CONFIG_CONTENT` (`:56-75`, `:161-175`), parses `step_finish` events for counts (`:133`, `:191`) and holds no call of `track_request_spend`. The command `git grep -n track_request_spend -- src/` prints 17 lines in 7 files (`ai/client/factory.py`, `ai/client/unified.py`, `ai/rag/embeddings.py`, `ai/spend/__init__.py`, `ai/spend/ledger.py`, `ai/spend/transport.py` and `roadmap/agent_run.py`), and no line of `roadmap/stage/stage_engine_kilo.py`. Its 7 call sites are `factory.py:266`, `unified.py:576`, `unified.py:729`, `unified.py:1327`, `embeddings.py:921`, `transport.py:51` and `agent_run.py:815`.
- The Coder stage path records spend through the factory hooks (`src/devops_cli/roadmap/stage/stage_agent.py:104` attaches `spend_capability("agent_run", "stage")`, and `src/devops_cli/ai/client/factory.py:266-283` calls `track_request_spend`), which #9034 added. The Kilo path bypasses that agent.
- Half of the stage attempts use the Kilo engine: `engine_share: 50` at `k8s/devops/configmap.yaml:233`.
- The stage row label reaches the sample: the stage job enters `request_scope(repo=target, row="stage")` (`src/devops_cli/commands/roadmap_jobs.py:943`), and `track_request_spend` labels the spend and request counters with `row` from `request_labels()` (`src/devops_cli/ai/spend/ledger.py:1130`, `:1159`). The phase opens `attempt_context()` and `ensure_agent_run_context("stage", ...)` around the Kilo call (`src/devops_cli/roadmap/stage/stage_job_phases.py:769-779`).
- The recorded cost is above 0. A probe of this checkout (CPython 3.15.3, `uv run python`) called `get_pricing_registry().calculate_request_cost(model="openrouter/deepseek/deepseek-v4.1-flash-1214", prompt_tokens=120, completion_tokens=45, server=<the gateway host of ai.gateway_url>, provider="gateway")` and printed `3.4e-05 builtin:hosted_group_prices`. That route is the `stage` task model of the cluster config (`k8s/devops/configmap.yaml:95`) and is one key of `_HOSTED_GROUP_PRICES` (`src/devops_cli/ai/spend/pricing.py:128-141`). `model_id` of `_gateway_endpoint` returns that route name, because `ai.provider` is `gateway` (`k8s/devops/configmap.yaml:16`; `src/devops_cli/ai/pydantic_ai_bridge.py:52-99`).
- A stopped child's output is readable. The process runner waits with `child.communicate(input, timeout=timeout)` (`src/devops_cli/core/process.py:871`) and raises the `TimeoutExpired` error of that call (`:872-876`). A probe with `subprocess.Popen(..., text=True)` and `communicate(timeout=0.3)` printed `output repr: b'{"type":"step_finish"}\n' <class 'bytes'>`, so the adapter decodes the bytes of `output` before it parses.
- The alert numerator already counts a stage series: `k8s/devops/monitoring/prometheus-rules-values.yaml:686` has no `job` selector, and the existing promtool cases of the group use both `job="roadmap-service"` and `job="roadmap-stage"` series (`tests/fixtures/prometheus_rules/ai_spend_tests.yaml:185-240`).
- `promtool` is on PATH of this environment (`/usr/local/bin/promtool`), so the promtool case runs here.

## Existing Tool Considered

The alternatives block of 2026-12-16 records the verdict `none` and names no tool: its three searches found only generic metrics systems, and no open tool covers a missing devops-cli spend series of one client path. The change builds the missing call on the tools that the repository already holds: `track_request_spend` (`src/devops_cli/ai/spend/ledger.py:975`) and the `genai-prices` price registry. The written cost is about 2,000 tokens to build, keep and fix the adapter call until it matches the existing spend path, and about 2 hours of elapsed time.

No internal code is deleted. The Kilo adapter keeps its parse of the events, and the new call uses the existing spend recorder.
