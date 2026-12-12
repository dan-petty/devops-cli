# Design

## Decisions

### The shell outcome comes from the finished event

`observe_tool_calls` registers `hooks.on.event(CommandFinishedEvent)`. The listener reads `event.tool_call_id` and `event.exit_code`, and counts the call with `count()` of the module, so the counter and the attempt result line see the failure. `on_execute` keeps `args["mode"]` by `call.tool_call_id` in a mapping of the run, and counts a `shell` call only when it raises: a successful call is counted in the event listener, and a call that raises emits no event. The listener runs inside the call, after `on_execute` has called its handler and before the handler returns (a probe of a real Coder run with `exit 2` listed `wrap-in`, the event with `exit_code` 2, then `wrap-out`), so `on_execute` stores the `mode` before it calls the handler, and the listener finds it.

The success path always emits the event: `_CommandOutput.finish` of `pydantic_ai_harness/shell/_persistent.py` emits `CommandFinishedEvent` before the handles are built, so a call that exits 0, exits with a status or runs past its wait has one event. A refusal raises a `ModelRetry` from `PermissionError` before the launch (`shell/_policy.py:76-106`), so it keeps the count of the raise path. A call that raises after its event, while it builds the handles, would add a count in both paths, so the listener adds the `tool_call_id` to a set of the run and the raise path counts only a call that is not in the set.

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

### The run series come from the same hooks capability, listed after Coder

`observe_tool_calls` also registers `before_run`, `prepare_tools`, `after_tool_execute` and `after_run`, and holds the state of one run: the raw size of each call by `tool_call_id`, and the number of counted calls. `before_run` resets the state. The first `prepare_tools` of a run calls `start_run` with the names of the tool definitions that the run offers, so a tool that no run calls keeps a series and the run needs no list of tool names. `after_run` emits `calls_per_run` with the counted calls and the limit hit that `wrapped_up_by(result.new_messages())` names. `end_run` is not called: it adds `calls_total` again for each call of a trace (`tool_metrics.py:229-237`), and the call hooks already added them.

The two sizes come from two different hooks of the same capability, and the capability stays last in the list of the capabilities of the agent, as it is today (`stage/stage_agent.py:105-119`, `phases/agent.py:451-457`). pydantic-ai runs `after_tool_execute` of all capabilities inside the `wrap_tool_execute` chain (`pydantic_ai/tool_manager.py:915-927`), and it runs the after hooks in the reverse order of the list. `ToolOutputLimits` is inside `Coder` and reduces the answer in its `after_tool_execute` (`pydantic_ai_harness/tool_output_limits/_capability.py:399`). So:

- The `after_tool_execute` of a capability that is last in the list runs first, and reads the raw answer. It records `len(result)` by `tool_call_id`.
- The `on_execute` wrap of the same capability gets the answer after all after hooks, whatever the position of the capability. It reads the size that the model reads, emits `answer_chars` with it, and emits a cut with `cap="output_limits"` when that size is below the raw size of the same call.

A probe of a real Coder run with one tool that returns 70,000 characters and one hooks capability read these sizes: capability last gave `after=70000` and `wrap-out=64000`, and capability first gave `after=64000` and `wrap-out=64000`. The model read 64,000 characters in both orders (`ModelScript.tool_answers()`). So the wrap gives the size of the model in both orders, and only a capability that is last sees the raw size. A capability that moves before `Coder` makes `after` read the cut size, and the cut count falls to 0 with no error. The tasks add one test for each builder that fails when the capability does not follow `Coder`, so a change of the order is found.

A call that raises has no result: it records no raw size and adds no `answer_chars`, as a call with no answer adds none in `end_run`.

The `cap` value is `output_limits`, and the module holds it as `_CAP_OUTPUT_LIMITS`. The description of `ROADMAP_TOOL_CUTS_TOTAL` names it beside the five values of the project caps, so `docs/TELEMETRY.md` lists it.

The limit mapping covers the 7 members of `LimitName` (`pydantic_ai_harness/wrap_up_at_limits/_capability.py:39-47`): `tool_calls_limit` gives `calls`, `request_limit` gives `requests`, and `input_tokens_limit`, `output_tokens_limit`, `total_tokens_limit`, `cost_limit` and `timeout` give no count, because `usage_limits()` of `phases/agent.py:226-230` sets only the request and tool call limits and the `limit` label of the instrument has no value for the others.

Effect on the alerts after the deploy: the `shell` error ratio of each Coder row rises to the real failure rate. `RoadmapToolErrorsRise` compares the 24-hour ratio with the 7-day ratio of the day before, so it can fire for `shell` in the days after the deploy, until the 7-day window holds the new count. No change to the rule prevents that.

### The dashboard reads a row variable

`devops-ai-rag.json` gets the query variable `row` with `allValue` `.*`, `multi` true and `includeAll` true, and panels 34 and 35 read `row=~"$row"`. The JSON file holds the quote escaped, so `grep -c 'row=\"stage\"' k8s/devops/dashboards/devops-ai-rag.json` gives 2. So the two panels read the row `stage` only and the rows `implement` and `fix_checks` are absent. The variable names the values of `devops_cli_roadmap_tool_calls_total`, which holds `stage`, `implement`, `fix_checks` and the rows of refine.

### The alert matcher names four jobs

`RoadmapServiceToolUnused` holds 3 selectors with `job=~"roadmap-service|roadmap-stage"`. The implement and fix-checks Jobs report under `roadmap-implement` (`k8s/devops/cronjob-runner.yaml:81`) and `roadmap-fix-checks` (`RunnerUnit.env` in `job_launcher.py`, lines 98-99, sets the telemetry name `roadmap-<row>` for each row that is not implement, and `ServiceRow.FIX_CHECKS` is `fix-checks`). The change widens the 3 selectors to the four jobs. The group requirement of `roadmap-service-alerts` says each selector of the group has `job="roadmap-service"`, which the `roadmap-.+` matcher of `RoadmapToolErrorsRise` already contradicts, so the delta names the matcher of `RoadmapServiceToolUnused` and no longer claims one job for the group. The live requirement `The rules read the series of the stage Jobs` of `roadmap-stage/job` says each rule that reads tool calls selects `roadmap-service|roadmap-stage`, which the widened rule contradicts, so a second delta of that requirement names the 4 jobs of `RoadmapServiceToolUnused`. `git grep -n 'roadmap-service|roadmap-stage' -- openspec/specs docs k8s` finds no other live spec that names this selector. The alert tables of `docs/CLUSTER.md` and `k8s/README.md` say that the Service made the runs of the same row and toolset, so the change rewords both rows to the Service Jobs.

## Rejected alternatives

- Read the exit status from the last line of the result, as `shell_exit_status` does. Rejected: `_EXIT_CODE_LINE` (`tool_metrics.py:56`) matches only `[exit code: N]`, so the status JSON `{"pid": 42, "exit_code": 2}` of the tool `shell` gives 0 and the outcome `ok`, which is the defect. The text also holds no `mode`, so a foreground call past its wait and a background call look the same.
- Call `end_run` with a `RunTrace` for a Coder run. Rejected: `end_run` adds `calls_total` for each call of the trace (`tool_metrics.py:229-237`) beside the call hooks, so each call counts twice and `RoadmapToolErrorsRise` reads a doubled ratio.
- Record the raw size in `on_execute` and compare it in `after_tool_execute` of a capability listed before `Coder`. Rejected: `on_execute` wraps the after hooks, so it already reads the cut result, and the plan of the first version read 0 cuts. The probe above measured it.
- Read the answer size from the messages at the end of the run. Rejected: it needs a second join by `tool_call_id` for each call, and the size of the wrap is the same value without it.
- Add a panel per row for panels 34 and 35. Rejected: each row needs two panels and a case in `tests/fixtures/dashboard_queries/devops-ai-rag.yaml`, and a new Coder row needs the same work again.
- Add a second rule for the Coder jobs. Rejected: the expression, its annotations and the 9 cases of `RoadmapServiceToolUnused` in `tests/fixtures/prometheus_rules/roadmap_service_tools_tests.yaml` would be duplicated for the same signal.
- Name the new `cap` value `chars` or `harness`. Rejected: `chars` already names the cut of `CONST_ROADMAP_REFINE_TOOL_MAX_CHARS` in the same counter, and a reader could not tell a project cap from the cap of the harness. `harness` names the owner and not the cut. `output_limits` names the mechanism that cut.
- Import `PERSISTENT_TOOL_NAME` from `pydantic_ai_harness.shell._toolset`. Rejected: the package exports `SHELL_TOOL_NAMES` and no such name, and a private module of a dependency is no interface.
