# Proposal

## Why

The Coder rows `stage`, `implement` and `fix_checks` record each failed `shell` command as `ok` (#9200). `shell_exit_status` (`src/devops_cli/roadmap/tool_metrics.py:76-88`) reads only the trailers of `run_command`, and the persistent `shell` tool of pydantic-ai-harness ends its result with the status JSON `{"pid": N, "exit_code": X}`, so `RoadmapToolErrorsRise` cannot see these failures and the result line of an attempt undercounts them. The same rows send no answer size, no cut and no calls per run, so panel 35 of `devops-ai-rag.json` is blank since 2026-12-03 and `RoadmapServiceToolUnused` cannot fire for the toolset `coder`.

## What Changes

- `observe_tool_calls` takes the outcome of a `shell` call from the typed `CommandFinishedEvent` of pydantic-ai-harness, joined to the call by `tool_call_id`. It keeps the `mode` argument of each call by `tool_call_id` in `on_execute`. An `exit_code` other than 0 gives `exit_nonzero`. An `exit_code` of `None` on a foreground call gives `timeout`. An `exit_code` of `None` on a background call gives `ok`. `on_execute` counts only a `shell` call that raises. `shell_exit_status` stays, for `run_command` only.
- A Coder run sends the run series that only refine sends today: 0 for each tool that the run offers, `answer_chars` with the size that the model reads after the `ToolOutputLimits` cut, one cut with the new `cap` value `output_limits` for each answer that `ToolOutputLimits` reduced, one `calls_per_run` with the calls of the run, and the limit hit of `WrapUpAtLimits`. The hooks capability stays after `Coder` in `stage/stage_agent.py` and `phases/agent.py`, so its `after_tool_execute` reads the raw answer and its `on_execute` wrap reads the answer that the model reads, and two tests keep that order. `end_run` is not called, so no call counts twice.
- `k8s/devops/dashboards/devops-ai-rag.json` gains a `row` template variable, and panels 34 and 35 filter `row=~"$row"` in place of `row="stage"`.
- `RoadmapServiceToolUnused` matches the jobs `roadmap-implement` and `roadmap-fix-checks` as well as `roadmap-service` and `roadmap-stage`.
- The module docstring of `tool_metrics.py` names the event and the run series, the description of `devops_cli_roadmap_tool_cuts_total` names `output_limits`, and `docs/TELEMETRY.md` is regenerated.
- The alert tables of `docs/CLUSTER.md` and `k8s/README.md` name the runs of the Service Jobs of the same row and toolset, because the runs of `RoadmapServiceToolUnused` now include the implement and fix-checks Jobs.

The change carries 4 spec deltas: a consumer reads another `outcome` and `error_class` of a `shell` call from `devops_cli_roadmap_tool_calls_total` and from the attempt result line, reads new series of the Coder rows, sees another panel filter in the dashboard and another job matcher in the alert rule.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-tool-errors`: a Coder `shell` call takes its outcome from `CommandFinishedEvent`, and a Coder run sends the run series.
- `ai-rag-dashboard`: panels 34 and 35 filter by the new `row` variable.
- `roadmap-service-alerts`: `RoadmapServiceToolUnused` matches the implement and fix-checks Jobs, and the group requirement names the matcher of each alert.
- `roadmap-stage/job`: the requirement `The rules read the series of the stage Jobs` names the wider matcher of `RoadmapServiceToolUnused`.

## Impact

`src/devops_cli/roadmap/tool_metrics.py`, `src/devops_cli/telemetry/instruments.py`, `docs/TELEMETRY.md`, `docs/CLUSTER.md`, `k8s/README.md`, `k8s/devops/dashboards/devops-ai-rag.json`, `k8s/devops/monitoring/prometheus-rules-values.yaml`, `openspec/specs/roadmap-stage/job/spec.md` (by the delta), `tests/roadmap/test_roadmap_tool_error_classes.py`, `tests/roadmap/stage/test_roadmap_stage_agent.py`, `tests/roadmap/phases/test_roadmap_phase_agent.py`, `tests/fixtures/dashboard_queries/devops-ai-rag.yaml` and `tests/fixtures/prometheus_rules/roadmap_service_tools_tests.yaml`. No new dependency: `pydantic-ai-harness` 0.80.0 of `uv.lock` holds the event, the hook and the output limit. The change fits one pull request.

## Feasibility

The premise holds against the installed library and a probe of a real Coder run.

- `uv run python -c "import importlib.metadata as m; print(m.version('pydantic-ai-harness'))"` prints `0.80.0`. The issue names 0.79.0; the API is the same.
- `CommandFinishedEvent` (`pydantic_ai_harness/shell/_events.py:35-50`) carries `pid`, `output_path`, `status_path`, `exit_code` and `truncated`. `RunContext.emit` stamps `tool_call_id` on a `CapabilityEvent`, so the event joins to the call.
- A probe of `Agent(model, capabilities=[LocalWorkspace(tmp), Coder(...)])` with `hooks.on.event(CommandFinishedEvent)` gave `exit_code` 2 for `shell` with `exit 2`, `0` for `shell` with `true`, and `None` for `shell` with `sleep 5, timeout=1` (foreground) and for `shell` with `sleep 3, mode="background"`. The `tool_call_id` of the event equals the one of the `ToolCallPart`, and `args["mode"]` is `foreground` or `background` in `on_execute`.
- The text parse fails as the issue says: a `shell` result that ends with `{"pid": 42, "exit_code": 2}` gives `(ok, none)` from `shell_exit_status`, because `_EXIT_CODE_LINE` (`tool_metrics.py:56`) matches only `[exit code: N]`.
- `Coder` reduces an answer over `MAX_OUTPUT_CHARS` = 64,000 characters (`pydantic_ai_harness/coder/_capability.py:127`, `:390`). A probe of one hooks capability read these sizes for a tool of 70,000 characters: listed last, 70,000 in `after_tool_execute` and 64,000 in the `on_execute` wrap; listed first, 64,000 in both. The wrap runs around all after hooks, so it reads the size that the model reads in both orders, and only a capability that is last reads the raw size.
- Limit of the premise: each tool of a stock Coder run bounds its own answer under that band. `Shell` keeps 50,000 characters (`max_output_chars`), and `read_file` reads 50,000 characters (`max_read_chars`), so a stock Coder run never reaches the cut. The cut count is 0 in production today, and the test adds one tool whose answer is 70,000 characters to reach the band. The answer size and the calls per run still arrive for every call.
- The census of the sets that the change names, from the plan run: `git grep -n "observe_tool_calls(" -- src/` lists 2 call sites (`stage/stage_agent.py:87`, `phases/agent.py:455`) for the rows `stage`, `implement` (`implement/implement_phases.py:158`) and `fix_checks` (`steps/fix_checks_phases.py:140`); `SHELL_TOOL_NAMES` holds 5 names; `LimitName` holds 7 names; `grep -c 'row=\"stage\"' k8s/devops/dashboards/devops-ai-rag.json` gives 2; `RoadmapServiceToolUnused` holds 3 selectors with the job matcher.
- The error figures of the issue come from the Prometheus of the cluster and are not re-measured here.

## Existing Tool Considered

`pydantic-ai-harness` (MIT, https://deps.dev/pypi/pydantic-ai-harness, last activity 2026-12-09, maintained, `uv.lock` at 0.80.0) covers the need. Its typed `CommandFinishedEvent` and `Hooks.on.event` give the exit status and the tool call with no text parse, and its `ToolOutputLimits` inside `Coder` cuts the answer and holds the size that the model reads. It sends no Prometheus series of this project, so the change adds only the `answer_chars`, `cap` and `calls_per_run` emission and the dashboard and alert wiring.

Internal code that the change deletes: the branch of `_result_outcome` (`tool_metrics.py:91-103`) that reads the exit status of the persistent `shell` tool from its text, and the use of `_TIMED_OUT_LINE` for that tool. `shell_exit_status` stays for `run_command`, and `start_command`, `check_command` and `stop_command` keep the outcome of their text.
