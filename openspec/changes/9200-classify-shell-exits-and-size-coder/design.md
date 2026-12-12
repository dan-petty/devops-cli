# Design

## Decisions

### The shell outcome comes from the finished event

`observe_tool_calls` registers `hooks.on.event(CommandFinishedEvent)`. The listener reads `event.tool_call_id` and `event.exit_code`, and counts the call with `count()` of the module, so the counter and the attempt result line see the failure. `on_execute` keeps `args["mode"]` by `call.tool_call_id` in a mapping of the run, and counts a `shell` call only when it raises: a successful call is counted in the event listener, and a call that raises emits no event. The listener runs after `on_execute` returns, which is why the count belongs there.

The outcome of the tool `shell` is a closed set of four cases:

| `exit_code` | `mode` | outcome | error class |
| :--- | :--- | :--- | :--- |
| 0 | foreground or background | `ok` | `none` |
| other than 0 | foreground or background | `error` | `exit_nonzero` |
| `None` | foreground | `error` | `timeout` |
| `None` | background | `ok` | `none` |

A `shell` call that exits 0 adds `ok` even when the answer holds no text, because `CommandFinishedEvent` holds no text. So the tool `shell` no longer adds `empty`. `_result_outcome` keeps its `is_shell` branch for `run_command` only, and the other shell tools keep the outcome of their text: `start_command`, `check_command` and `stop_command` report a start or a status and hold no exit trailer.

`PERSISTENT_TOOL_NAME` of `pydantic_ai_harness.shell._toolset:42` is not exported by the package, so the module names the tool with its own constant `_SHELL_TOOL = "shell"` and the mode with `_BACKGROUND_MODE = "background"`, beside the trailers that it reads.

The module docstring names the event and the run series, because it describes only `start_run` and `end_run` today and says nothing of the Coder rows.

### The run series come from the same hooks capability, listed before Coder

`observe_tool_calls` also registers `before_run`, `prepare_tools`, `after_tool_execute` and `after_run`, and holds the state of one run: the `mode` and the raw size of each call by `tool_call_id`, and the number of counted calls. `before_run` resets the state. The first `prepare_tools` of a run calls `start_run` with the names of the tool definitions that the run offers, so a tool that no run calls keeps a series and the run needs no list of tool names. `after_tool_execute` emits `answer_chars` with the size of the result, and a cut with `cap="output_limits"` when the result is shorter than the raw size that `on_execute` recorded. `after_run` emits `calls_per_run` with the counted calls and the limit hit that `wrapped_up_by(result.new_messages())` names. `end_run` is not called: it adds `calls_total` again for each call of a trace (`tool_metrics.py:229-237`), and the call hooks already added them.

`after_tool_execute` must run after the `after_tool_execute` of `ToolOutputLimits`, which is inside `Coder` (`pydantic_ai_harness/coder/_capability.py:390`). An after hook runs in the reverse order of the capability list, so the call sites list the hooks capability before `Coder`: `stage/stage_agent.py:105-119` and `phases/agent.py:451-457`. A probe of a Coder run with one tool of 70,000 characters read 70,000 characters in the after hook when the capability was last, and 64,000 when it was first, which is the size that the model read.

The `cap` value is `output_limits`, and the module holds it as `_CAP_OUTPUT_LIMITS`. The description of `ROADMAP_TOOL_CUTS_TOTAL` names it beside the five values of the project caps, so `docs/TELEMETRY.md` lists it.

The limit mapping covers the 7 members of `LimitName` (`pydantic_ai_harness/wrap_up_at_limits/_capability.py:39-47`): `tool_calls_limit` gives `calls`, `request_limit` gives `requests`, and `input_tokens_limit`, `output_tokens_limit`, `total_tokens_limit`, `cost_limit` and `timeout` give no count, because `usage_limits()` of `phases/agent.py:226-230` sets only the request and tool call limits and the `limit` label of the instrument has no value for the others.

Effect on the alerts after the deploy: the `shell` error ratio of each Coder row rises to the real failure rate. `RoadmapToolErrorsRise` compares the 24-hour ratio with the 7-day ratio of the day before, so it can fire for `shell` in the days after the deploy, until the 7-day window holds the new count. No change to the rule prevents that.

### The dashboard reads a row variable

`devops-ai-rag.json` gets the query variable `row` with `allValue` `.*`, `multi` true and `includeAll` true, and panels 34 and 35 read `row=~"$row"`. `grep -c 'row="stage"' k8s/devops/dashboards/devops-ai-rag.json` gives 2, so the two panels read the row `stage` only and the rows `implement` and `fix_checks` are absent. The variable names the values of `devops_cli_roadmap_tool_calls_total`, which holds `stage`, `implement`, `fix_checks` and the rows of refine.

### The alert matcher names four jobs

`RoadmapServiceToolUnused` holds 3 selectors with `job=~"roadmap-service|roadmap-stage"`. The implement and fix-checks Jobs report under `roadmap-implement` (`k8s/devops/cronjob-runner.yaml:81`) and `roadmap-fix-checks` (`job_launcher.py:88-89` gives `roadmap-<row>` for each row that is not implement, and `ServiceRow.FIX_CHECKS` is `fix-checks`). The change widens the 3 selectors to the four jobs. The group requirement of `roadmap-service-alerts` says each selector of the group has `job="roadmap-service"`, which the `roadmap-.+` matcher of `RoadmapToolErrorsRise` already contradicts, so the delta names the matcher of `RoadmapServiceToolUnused` and no longer claims one job for the group.

## Rejected alternatives

- Read the exit status from the last line of the result, as `shell_exit_status` does. Rejected: `_EXIT_CODE_LINE` (`tool_metrics.py:56`) matches only `[exit code: N]`, so the status JSON `{"pid": 42, "exit_code": 2}` of the tool `shell` gives 0 and the outcome `ok`, which is the defect. The text also holds no `mode`, so a foreground call past its wait and a background call look the same.
- Call `end_run` with a `RunTrace` for a Coder run. Rejected: `end_run` adds `calls_total` for each call of the trace (`tool_metrics.py:229-237`) beside the call hooks, so each call counts twice and `RoadmapToolErrorsRise` reads a doubled ratio.
- List the hooks capability last, as it is today, and read the answer size from the messages at the end of the run. Rejected: the after hook then reads the raw result, which the probe measured at 70,000 characters against the 64,000 that the model read, and a size from the messages needs a second join by `tool_call_id` for each call.
- Add a panel per row for panels 34 and 35. Rejected: each row needs two panels and a case in `tests/fixtures/dashboard_queries/devops-ai-rag.yaml`, and a new Coder row needs the same work again.
- Add a second rule for the Coder jobs. Rejected: the expression, its annotations and the 9 cases of `RoadmapServiceToolUnused` in `tests/fixtures/prometheus_rules/roadmap_service_tools_tests.yaml` would be duplicated for the same signal.
- Name the new `cap` value `chars` or `harness`. Rejected: `chars` already names the cut of `CONST_ROADMAP_REFINE_TOOL_MAX_CHARS` in the same counter, and a reader could not tell a project cap from the cap of the harness. `harness` names the owner and not the cut. `output_limits` names the mechanism that cut.
- Import `PERSISTENT_TOOL_NAME` from `pydantic_ai_harness.shell._toolset`. Rejected: the package exports `SHELL_TOOL_NAMES` and no such name, and a private module of a dependency is no interface.
