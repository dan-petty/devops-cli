# Design

## Context

The proposal gives the cause: the Kilo stage engine calls the gateway from the `kilo` binary and records no spend. This design covers the how. The requirements are in the delta specifications `specs/roadmap-stage/phases/spec.md`, `specs/ai-spend-alerts/spec.md` and `specs/ai-spend-pricing/spec.md`.

The state that shapes the approach:

- The Kilo adapter `run_kilo_stage_agent` (`src/devops_cli/roadmap/stage/stage_engine_kilo.py:148-232`) runs `kilo run --auto --pure --format json` with `KILO_CONFIG_CONTENT` that names the gateway URL, the model key and the route `_gateway_endpoint` returns (`:40-53`, `:56-75`, `:161-175`). It decodes one JSON object per line (`_decode_event`, `:94-103`), counts `step_finish` and `tool_use` events and sums token fields (`_event_tokens`, `:105-114`, and `_parse_json_events`, `:117-145`). `_event_tokens` reads only a top-level `event["tokens"]`. The installed `kilo` 7.8.40 puts the counts of a step in `event["part"]["tokens"]`: a probe that ran `kilo run --auto --pure --format json` against a local fake OpenAI-compatible server (120 prompt tokens, 45 completion tokens, no real key, no network beyond 127.0.0.1) printed `{"type":"step_finish",...,"part":{"type":"step-finish","tokens":{"input":120,"output":45,"reasoning":0,"cache":{"read":0,"write":0}}}}` (with more fields, among them `part.tokens.total` 165) and no top-level `tokens`. The reader of this checkout therefore returns 0 and 0 for a real event. The fixture of `tests/roadmap/stage/test_roadmap_stage_engine_kilo.py` (`:~99`) uses a top-level `tokens` shape that the real binary does not print.
- The Coder path of the same phase records spend through the pydantic-ai hooks that `build_stage_agent` attaches (`src/devops_cli/roadmap/stage/stage_agent.py:104`, `src/devops_cli/ai/client/factory.py:266-283`). `run_stage_agent` opens `attempt_context()` and `ensure_agent_run_context("stage", ...)` around both engines (`src/devops_cli/roadmap/stage/stage_job_phases.py:769-779`), and the stage job command opens `request_scope(repo=target, row="stage")` (`src/devops_cli/commands/roadmap_jobs.py:943`).
- `track_request_spend` prices a call with `PricingRegistry.calculate_request_cost`, writes one ledger row, calls `record_attempt_ai`, and adds to `devops_cli_ai_requests_total`, `devops_cli_ai_tokens_total` and `devops_cli_ai_spend_usd_total` (`src/devops_cli/ai/spend/ledger.py:975-1160`). It reads `row` from `request_labels()` (`:1130`) and refuses a `call_path` that `AI_CALL_PATHS` does not hold (`:1035-1044`).
- The alert numerator sums `devops_cli_ai_spend_usd_total{provider="gateway"}` with no `job` and no `row` selector (`k8s/devops/monitoring/prometheus-rules-values.yaml:686`).

## Goals / Non-Goals

**Goals:**

- Each Kilo stage model reply of a `step_finish` event adds its cost to the devops-cli counters that the coverage alert reads, also when the run ends as `provider` or as `timeout`.
- The ledger row and the counter samples name the Kilo path and the stage row, so an operator reads where the spend came from.
- The promtool cases of the `ai-spend` group hold the ratio of a stage series against the gateway counter.

**Non-Goals:**

- No change of the alert expression, of its thresholds, of its 1 hour `for`, or of the runbook row in `k8s/README.md`.
- No change of the `kilo` command line. Its config gains the `task` deny only.
- No read of the gateway's reply headers from the Kilo CLI. The Kilo run keeps one subprocess with captured output (`src/devops_cli/roadmap/stage/stage_engine_kilo.py:177-185`).

## Changes of the build

The build captured the output of `kilo` 7.8.40 against a local fake server that reported 1000 prompt tokens (800 cached) and 45 completion tokens (5 reasoning) (`tests/fixtures/kilo/run-json-7.8.40.jsonl`). This record replaces two decisions of the plan.

- **Cache and reasoning counts.** The event holds `input` 200, `output` 40, `reasoning` 5 and `cache.read` 800: Kilo counts the cached and the reasoning tokens apart. The plan read `input` and `output` only. In the 24 hours to 2026-12-16 the gateway read 96% of the prompt tokens of the calls with no `end_user` from the provider cache, and those calls include the Kilo runs. The reading of the plan records a small part of those prompts, so it cannot close the gap. The adapter records prompt = `input` + `cache.read` + `cache.write` and completion = `output` + `reasoning`, with the cache and reasoning counts.
- **No subagents.** In a run of `kilo` 7.8.40 where the model called the `task` tool, a fake server got 4 requests and the output held 2 `step_finish` events. The adapter sets `"permission": {"task": "deny"}`, which removes the tool; the requests and the events then match.
- **Counts of a stopped run.** A run that the deadline stops returns the counts of the events that it wrote, so its outcome does not give a cost with no calls. This replaces the last paragraph of D3.
- **Deadline only.** A SIGTERM raises `AttemptKilled` through the process runner, which keeps the output of a child only on a timeout. Such a stop records no spend; a fix needs the runner to give the partial output.
- **No top-level `tokens` fallback.** No `kilo` output holds a top-level `tokens` field; the shape came from a test fixture of this repository (#10321). The reader takes `part.tokens` only.

## Decisions

### D1: Record one spend entry for each `step_finish` event, in the adapter

`run_kilo_stage_agent` calls `track_request_spend` once for each `step_finish` event, with these arguments:

| Argument | Value |
| :--- | :--- |
| `provider` | `CONST_AI_GATEWAY_PROVIDER` (`"gateway"`) |
| `model` | the `model_id` that `_gateway_endpoint` returns (`stage_engine_kilo.py:40-53`) |
| `server` | the netloc of the `base_url` that `_gateway_endpoint` returns, or `"unknown"` when it returns none, as `factory.py:263` does |
| `prompt_tokens` | `input` + `cache.read` + `cache.write` of `part.tokens`, with `cache_read_tokens` and `cache_write_tokens` |
| `completion_tokens` | `output` + `reasoning` of `part.tokens`, with `reasoning_tokens` |
| `request_type` | `"agent_run"` |
| `stage` | `"stage"` |
| `call_path` | `AI_CALL_PATH_KILO_CLI` (`"kilo_cli"`, D2) |

`model` is the route the stage task asks for, which is the string that the adapter writes in `KILO_CONFIG_CONTENT` (`:70-73`) and passes to `--model` (`:173`). A probe of this checkout priced that route for 120 prompt and 45 completion tokens at `3.4e-05` USD with the source `builtin:hosted_group_prices` (proposal, Feasibility). `request_count` stays at its default 1, so `devops_cli_ai_requests_total` gains one count for each reply. `duration_seconds` stays at its default 0.0: the adapter reads only `type`, `tokens`, `status`/`statusCode` and `message`/`error` of an event (`:132-141`), so it knows no time of one reply.

`_step_tokens` reads `event["part"]["tokens"]` of a `step_finish` event, as "Changes of the build" gives it. This fix also makes the attempt summary counts of a finished run real, because `_parse_json_events` sums the same reader.

`_parse_json_events` returns the per-event token counts beside the totals that it returns today, for example in a frozen dataclass of the counts and a tuple of `(input, output)` pairs. A new helper `_record_gateway_spend` records one entry for each pair. `run_stage_agent` needs no change: the ledger row and the counter sample are the whole effect.

The recording runs once after `_parse_json_events(completed.stdout)` (`:191`) and before the code picks the end (`:202-232`). A run that exits nonzero therefore records the `step_finish` events that it parsed, as the Coder path records a reply that a later failure follows (`openspec/specs/roadmap-stage/phases/spec.md:311-319`).

No `except` block surrounds the call. `track_request_spend` already keeps a ledger write failure (`ledger.py:1074-1099`, `except Exception: rec = None`) and costs an unpriced route at 0 USD with the source `unknown` (`pricing.py:939`), so a spend fault does not end an attempt that published its plan.

The McCabe count of `run_kilo_stage_agent` is 8 today and of `_parse_json_events` 6 (`uv run devops scan complexity src/devops_cli/roadmap/stage/stage_engine_kilo.py --max-complexity 1 -f json`), against the cap of 10 (`CONTRIBUTING.md`, Quality limits). The helpers keep the count as it is: the new work goes into `_record_gateway_spend`, `_output_text` and the per-event tuple of `_parse_json_events`, and no new branch enters `run_kilo_stage_agent`.

### D2: Add the call path `kilo_cli` to `AI_CALL_PATHS`

`AI_CALL_PATHS` is a closed tuple of four values (`src/devops_cli/telemetry/instruments.py:146-155`), and `validate_ai_call_path` raises for a value outside it (`:158-168`). The `call_path` label exists to tell which code path sent a call (`:171-181`), and `#9133` made it mandatory for each ledger row and each counter sample (`openspec/specs/ai-spend-pricing/spec.md:719-737`).

The change adds `AI_CALL_PATH_KILO_CLI: Final[str] = "kilo_cli"` to `instruments.py`, lists it in `AI_CALL_PATHS` and in `__all__`, and names it in the description of `AI_REQUESTS_TOTAL`, which lists the four current values in parentheses. `docs/TELEMETRY.md` holds that description (`docs/TELEMETRY.md:161`) and is generated from `INSTRUMENTS` (`src/devops_cli/docs/generator.py:119`), so the pull request generates it again and `uv run devops docs check` compares it (`generator.py:2041-2047`).

### D3: A stopped run records the events of the output it wrote

Scope note: this decision is a related fix and goes beyond the acceptance criteria of #10289. It is needed because the stage deadline stops a long Kilo attempt, and a step that finished before the stop was billed by the gateway; without D3 the devops-cli counter misses that spend and the coverage ratio stays low for the runs that cost most.

`run_kilo_stage_agent` passes the time to the stage deadline as the subprocess timeout (`:157-185`) and returns `KiloRunMetrics(end=StageEnd.TIMEOUT)` when the runner raises `subprocess.TimeoutExpired` (`:186-187`). The runner waits with `child.communicate(input, timeout=timeout)` and re-raises that error after it stops the tree (`src/devops_cli/core/process.py:871-876`). The error holds the output that the child wrote before the stop: the probe of the proposal printed `output repr: b'{"type": "step_finish"}\n' <class 'bytes'>` for a text-mode child. The Kilo step that finished before the stop was billed by the gateway, so its spend belongs in the counter.

The adapter decodes that output in a helper `_output_text(output: str | bytes | None) -> str`, parses its events with `_parse_json_events`, and records their spend with the same `_record_gateway_spend` of D1. It returns `timeout` with the counts of those events (Changes of the build).

### D4: Keep the alert expression, and prove the stage series with a promtool case

The numerator of `AiSpendTelemetryCoverageLow` holds no `job` and no `row` selector (`k8s/devops/monitoring/prometheus-rules-values.yaml:686`), so a series from the stage Job `roadmap-stage` already counts. The change leaves the rule, its `for: 1h`, its 0.8 line, its 0.5 USD floor and its annotations as they are, and leaves the row `k8s/README.md:338` as it is: the row tells the reader to read the counter by the `provider` and `job` labels and the stage path that `#9034` fixed, which stays the first step of the read.

The proof is one new case in `tests/fixtures/prometheus_rules/ai_spend_tests.yaml`, beside the three coverage cases at `:185-240`. The case holds a `litellm_spend_metric_total` series of 1 USD over 6 hours and a `devops_cli_ai_spend_usd_total{job="roadmap-stage", provider="gateway"}` series of 0.9 USD over 6 hours, evaluates `AiSpendTelemetryCoverageLow` at the 3rd hour, and expects no alert. The ratio is 0.9 and the gateway increase is 1 USD, above the 0.5 USD floor. `promtool` is on PATH of this environment, so `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py::test_promtool_accepts_every_alert_rule` runs it here (`@pytest.mark.live("promtool")`, `tests/support/promtool.py:1-5`).

### D5: Price a Kilo call at the route of the stage task

The requirement "A hosted gateway call is priced at the deployment model that the gateway names" prices a hosted call at the `x-litellm-model-name` header of the gateway reply (`openspec/specs/ai-spend-pricing/spec.md:71-72`). The Coder path reads that header (`factory.py:266-282`). The Kilo adapter cannot: the `kilo` binary sends the HTTP request and devops-cli reads only its JSON event lines (`stage_engine_kilo.py:148-232`). No reply header reaches devops-cli, so the change prices a Kilo call at the route of the stage task and records no `served_model`. The delta specification `specs/ai-spend-pricing/spec.md` states that behavior in the same requirement and holds a scenario for it.

The cost is not 0 for a hosted route. The probe of the proposal priced the cluster route `openrouter/deepseek/deepseek-v4.1-flash-1214` at `3.4e-05` USD for 120 prompt and 45 completion tokens with the source `builtin:hosted_group_prices`, from the upper bound that `#1550` set for that group (`openspec/specs/ai-spend-pricing/spec.md:735-745`). In the test environment the stage task model is the local `qwen3.8:27b`, which the registry prices as `local` at 0 USD (probe: `calculate_request_cost(model="qwen3.8:27b", prompt_tokens=120, completion_tokens=45, server="unknown", provider="gateway")` printed `RequestCost(cost_usd=0.0, pricing_source='local')`). The counter sample is emitted in both cases, because every request that a model answers adds to `devops_cli_ai_spend_usd_total` (`ledger.py:1157-1159`).

## Rejected alternatives

- **Add a `job="roadmap-stage"` selector to the numerator.** The numerator has no `job` selector today (`k8s/devops/monitoring/prometheus-rules-values.yaml:686`), so the selector selects the same series and changes no ratio. The missing series of the Kilo path stays the cause.
- **Raise the 0.8 line, raise the 0.5 USD floor, or filter the stage path out of the alert.** That hides a missing devops-cli series, which is the defect that the alert exists for (`k8s/README.md:338`).
- **Copy the gateway counter into the devops-cli counter.** `litellm_spend_metric_total` comes from the gateway and carries its labels (`api_provider`, `model`, `end_user`; `tests/fixtures/prometheus_rules/ai_spend_tests.yaml:26`), and devops-cli does not run the gateway. `devops_cli_ai_spend_usd_total` comes from `emit(AI_SPEND_USD_TOTAL, cost, source)` in the process that asked for the call (`ledger.py:1159`). A copy would give the coverage alert a ratio of 1.0 in every window, so the alert could never report a missing devops-cli series.
- **Record one aggregate entry for the whole Kilo run**, as `record_run_spend` does with `request_count=len(replies)` (`src/devops_cli/roadmap/agent_run.py:815-830`). One row with the summed tokens holds the cost of no single reply, and the issue asks for one entry for each `step_finish` event.
- **Record the Kilo spend under the default call path `llm_client_chat`.** The default says that the devops-cli LLM client sent the call (`instruments.py:146-155`); the Kilo run sends it from the `kilo` binary (`stage_engine_kilo.py:163-175`), and `devops_cli_ai_spend_usd_total` would then report Kilo spend as LLM-client spend on the cost page.
- **Use `pydantic_ai` as the call path of the Kilo run.** Kilo makes no pydantic-ai call; `pydantic_ai` is the value of the factory hooks (`factory.py:282`).
- **Record nothing for a run that the deadline stops.** The `kilo` subprocess gets the remaining deadline time (`stage_engine_kilo.py:157-185`), so a stopped run is a normal end of a long stage attempt, and each `step_finish` event that it wrote before the stop cost gateway USD.
- **A new external reader of the gateway spend.** The alternatives block of 2026-12-16 records the verdict `none`: three searches found only generic metrics systems, and no tool reads one client path of gateway spend.

## Risks and Trade-offs

- The cost of a Kilo reply is priced at the asked route name, with the built-in group price (`pricing.py:128-141`), and not at the deployment that answered (D5). A gateway fallback to another deployment prices a Kilo call at the route name, and its ledger row holds no `served_model`, until a later change reads the deployment model from the Kilo CLI.
- The `model` label of a Kilo sample is the gateway route name, while `litellm_spend_metric_total` carries the gateway's own `model` label (`tests/fixtures/prometheus_rules/ai_spend_tests.yaml:26`). A panel that joins the two counters by `model` shows no match for the Kilo spend. The coverage alert sums without a `by` clause, so it does not have this limit.
- A stage run on Kilo has no subagents.
- `track_request_spend` runs in the stage agent phase, which holds the model key only (`src/devops_cli/commands/roadmap_jobs.py:922-928`). It opens the spend ledger of the process, as the Coder path in the same process already does (`stage_agent.py:104`), so the change adds no new file or credential to that phase.

## Open Questions

None that changes the specs, the approach or the tasks. Whether the Kilo CLI reports the served deployment in its events is unknown to this checkout; the read of that field, and of the cache token counts (Non-Goals), is the next step after the alert of a release that holds this change.
