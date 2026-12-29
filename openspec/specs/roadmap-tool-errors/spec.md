# roadmap-tool-errors Specification

## Purpose

Count roadmap agentic tool calls and errors by closed error class across every tool-using workflow, join tool error counts and top failing tools onto attempt result lines, report tool error rates and failing tools in `devops roadmap eval grades`, and alert when a tool error ratio spikes.

## Requirements

### Requirement: Tool call counter labels
The `devops_cli_roadmap_tool_calls_total` counter SHALL carry the labels `row`, `tool`, `toolset`, `outcome` and `error_class`. A call of the persistent `shell` tool SHALL also carry the label `command_class`, with the value that `command_class()` gives, after `redact_text` and the base name of a path, as `Shell command class` states. A call of another tool SHALL carry no `command_class` label. No argument and no output text SHALL be a label value.

#### Scenario: Counter label set
- **WHEN** A test builds the counter and reads its label names
- **THEN** The label names are `row`, `tool`, `toolset`, `outcome` and `error_class`.

#### Scenario: A failed pytest shell call
- **WHEN** `uv run pytest -n 4 tests/roadmap/test_roadmap_tool_error_classes.py -k command_class` runs a `shell` call of `pytest -q tests/secret_path` that exits with code 1
- **THEN** the counter holds one sample of value 1 with the labels `row="implement"`, `tool="shell"`, `outcome="error"`, `error_class="exit_nonzero"` and `command_class="pytest"`, and no label holds `secret_path`

#### Scenario: Another tool carries no command class
- **WHEN** the same test runs a call of a tool other than `shell`
- **THEN** the samples of that tool hold the labels `row`, `tool`, `toolset`, `outcome` and `error_class` and no `command_class`

### Requirement: Closed error class set
The counter SHALL use only the error classes `none`, `refused`, `exit_nonzero`, `timeout`, `output_cap`, `invalid_args`, `model_error`, `cli_usage`, `index_unavailable`, `fetch_failed` and `fetch_limit`.

#### Scenario: Error class values
- **WHEN** A test reads the error class values that the counter accepts
- **THEN** The values are the eleven closed classes and no other value.

### Requirement: Refused shell class
A refused shell call in the implement runner SHALL add one to `devops_cli_roadmap_tool_calls_total` with `outcome="refused"` and `error_class="refused"`.

#### Scenario: Refused shell call
- **WHEN** A fake runner refuses a shell call
- **THEN** The counter increases by one for the tool and row with `outcome="refused"` and `error_class="refused"`.

### Requirement: Invalid argument class
A tool argument validation error SHALL add one to `devops_cli_roadmap_tool_calls_total` with `outcome="error"` and `error_class="invalid_args"`.

#### Scenario: Argument validation error
- **WHEN** A fake planner tool receives invalid arguments
- **THEN** The counter increases for `error_class="invalid_args"`.

### Requirement: Nonzero exit class
The implement runner SHALL count an exit status that is not 0 as `outcome="error"` and `error_class="exit_nonzero"`.

#### Scenario: Nonzero exit
- **WHEN** a fake `run_command` call exits with status 2
- **THEN** the counter increases for `error_class="exit_nonzero"`

### Requirement: Usage error class
A `devops` usage error in a tool call SHALL add one to `devops_cli_roadmap_tool_calls_total` with `outcome="error"` and `error_class="cli_usage"`.

#### Scenario: Usage error
- **WHEN** A fake tool call returns a `devops` usage error
- **THEN** The counter increases for `error_class="cli_usage"`.

### Requirement: Attempt tool error fields
The result line of an attempt SHALL hold `tool_calls`, `tool_errors` and `tool_error_top`, where `tool_error_top` is the tool with the most errors or `none`.

#### Scenario: Top failing tool
- **WHEN** An attempt makes 4 tool calls, including 3 refused `shell` calls
- **THEN** Its result line holds `tool_calls=4`, `tool_errors=3` and `tool_error_top=shell`.

### Requirement: Grade report tool errors
The `devops roadmap eval grades` report SHALL show for each workflow the tool error rate for each tool and version next to the grade, and for a workflow under 80 the top 3 failing tools with their error classes.

#### Scenario: Workflow under 80
- **WHEN** A test runs `devops roadmap eval grades` on a fixture workflow with a grade under 80 and three failing tools
- **THEN** The output shows the tool error rate for each tool and version, the top 3 failing tools with their error classes, and the failure classes of the attempts that had them.

### Requirement: Tool error alert

A Prometheus rule `RoadmapToolErrorsRise` SHALL fire when the 24-hour error ratio of a tool in a row is at least 2 times its 7-day ratio of the day before, and the 24 hours hold at least 50 calls, at least 10 errors and a ratio of at least 0.05. It SHALL wait 1 hour before it fires. It SHALL leave out of the error count the series with `error_class="exit_nonzero"` and `command_class="pytest"`.

#### Scenario: Rule fires and stays quiet

- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool cases of a 3-times rise with 60 calls, and of the same rise with 40 calls
- **THEN** the command exits 0, the rule is quiet at the 187th hour and fires at the 188th hour for the 60-call case, and it stays quiet at the 192nd hour for the 40-call case

#### Scenario: 3 refused calls in 312 calls stay quiet

- **WHEN** the promtool case holds a baseline of 0.23 % that rises to 0.96 %, with 3 refused calls in 312 calls
- **THEN** the rule stays quiet at the 192nd hour, because the 24 hours hold fewer than 10 errors and a ratio under 0.05

#### Scenario: 10 errors of 4 percent stay quiet and 14 errors of 6 percent fire

- **WHEN** the promtool case holds a baseline of 1 % that rises to 4 % with 10 errors in 240 calls, and the same rise to 6 % with 14 errors in 240 calls
- **THEN** the rule stays quiet at the 192nd hour for the first, because its 24-hour ratio is under 0.05, and fires at the 193rd hour for the second

#### Scenario: A rise of pytest exit_nonzero errors stays quiet

- **WHEN** the promtool case `A rise of pytest exit_nonzero errors stays quiet` holds a baseline of 1.96 % that rises to 5.88 %, with 90 `exit_nonzero` errors of `command_class="pytest"` in 1530 calls of `shell` in the row `implement`
- **THEN** the rule stays quiet at the 192nd hour and at the 193rd hour, because the error count and the 7-day baseline leave those errors out

#### Scenario: A pytest timeout, a make exit_nonzero and an error of another tool still fire

- **WHEN** the promtool cases hold the same rise with 90 `timeout` errors of `command_class="pytest"`, with 90 `exit_nonzero` errors of `command_class="make"`, and with 90 `exit_nonzero` errors of the tool `read_file`, which carries no `command_class` label
- **THEN** the rule fires at the 193rd hour for each of the three

### Requirement: Workflow emission
Each roadmap workflow that gives tools to a model SHALL emit `devops_cli_roadmap_tool_calls_total` from its tool dispatch.

#### Scenario: Refine and implement tool calls
- **WHEN** A fake refine workflow and a fake implement runner each call a tool
- **THEN** The counter increases for the row `refine` and for the row `implement`, with their tool and toolset.

### Requirement: A Coder shell call takes its outcome from the finished event
The tool metrics SHALL take the outcome of a call of the persistent `shell` tool from its `CommandFinishedEvent` of pydantic-ai-harness, joined to the call by `tool_call_id`, and SHALL NOT read it from the text of the result. An `exit_code` other than 0 SHALL give `outcome="error"` and `error_class="exit_nonzero"`. An `exit_code` of `None` SHALL give `timeout` on a foreground call and `ok` on a background call. An `exit_code` of 0 SHALL give `ok`, also when the answer holds no text.

#### Scenario: A shell command exits with status 2
- **WHEN** `uv run pytest tests/roadmap/test_roadmap_tool_error_classes.py -k 'shell and exit'` runs a Coder run whose `shell` call runs `exit 2`
- **THEN** the values of the samples of the tool `shell` for the row add up to 1, and the one sample of value 1 holds `outcome="error"` and `error_class="exit_nonzero"`, so no call counts as `ok`

#### Scenario: A foreground shell command runs past its wait
- **WHEN** `uv run pytest tests/roadmap/test_roadmap_tool_error_classes.py -k 'shell and exit'` runs a Coder run whose `shell` call runs `sleep 5` with `timeout=1` in the foreground
- **THEN** the values of the samples of the tool `shell` for the row add up to 1, and the one sample of value 1 holds `outcome="error"` and `error_class="timeout"`

#### Scenario: A background shell command returns before it ends
- **WHEN** `uv run pytest tests/roadmap/test_roadmap_tool_error_classes.py -k 'shell and exit'` runs a Coder run whose `shell` call runs `sleep 3` with `mode="background"`
- **THEN** the values of the samples of the tool `shell` for the row add up to 1, and the one sample of value 1 holds `outcome="ok"` and `error_class="none"`

### Requirement: The text parse of an exit status stays for run_command
The metrics SHALL read the exit status of a `run_command` result from its `[exit code: N]` and timeout trailers, and SHALL keep the outcome of the text of `start_command`, `check_command` and `stop_command`. A shell call that raises SHALL keep the outcome and the error class of its exception.

#### Scenario: A run_command result ends with an exit trailer
- **WHEN** `uv run pytest tests/roadmap/test_roadmap_tool_error_classes.py` runs a `run_command` call whose result ends with `[exit code: 2]`
- **THEN** the counter holds one sample of that call with `outcome="error"` and `error_class="exit_nonzero"`

#### Scenario: A refused shell call raises
- **WHEN** `uv run pytest tests/roadmap/test_roadmap_tool_error_classes.py` runs a `run_command` call that raises a refusal
- **THEN** the counter holds one sample of that call with `outcome="refused"` and `error_class="refused"`

### Requirement: A Coder run sends the zeros and the answer sizes of its tools
A run of a roadmap row that gives tools to a Coder model SHALL add 0 to `devops_cli_roadmap_tool_calls_total` for each tool that it offers, before it calls one. It SHALL add `devops_cli_roadmap_tool_answer_chars` with the size that the model reads, which is the size after the cut of `ToolOutputLimits`, and SHALL add 1 to `devops_cli_roadmap_tool_cuts_total` with `cap="output_limits"` for each answer that `ToolOutputLimits` reduced. Each call SHALL add exactly one count to the counter.

#### Scenario: A Coder run with one cut answer
- **WHEN** `uv run pytest tests/roadmap/test_roadmap_tool_error_classes.py -k 'coder and run_accounting'` runs a Coder run with one `shell` call and one call whose answer is longer than the band of `ToolOutputLimits`
- **THEN** the counter holds one sample of value 0 for each offered tool that no call used and one sample of value 1 with `outcome="ok"` and `error_class="none"` for each tool that one call used (the 0 of the run and the call share one label set, so they fold into one sample of value 1), the answer-size histogram holds one sample of each call at the size that the model read, and the cut counter holds one sample with `cap="output_limits"`

### Requirement: A Coder run sends its calls per run and its limit hit
At the end of a run that gave a reply, a Coder run SHALL add one `devops_cli_roadmap_tool_calls_per_run` with the number of its calls, and one `devops_cli_roadmap_tool_limit_hits_total` with `calls` for `tool_calls_limit` and `requests` for `request_limit`. It SHALL add no hit for the token, cost and timeout limits, which no roadmap job sets.

#### Scenario: One sample of calls per run and its limit
- **WHEN** `uv run pytest tests/roadmap/test_roadmap_tool_error_classes.py -k 'coder and run_accounting'` runs a Coder run of two calls that `WrapUpAtLimits` does not wrap up
- **THEN** the calls-per-run histogram holds one sample of value 2, and the limit-hit counter holds no sample of that run

### Requirement: The cut counter names the harness cut
The description of `devops_cli_roadmap_tool_cuts_total` SHALL name `output_limits` beside the five cap values of the project, and `docs/TELEMETRY.md` SHALL list it with its kind and its unit.

#### Scenario: The description and the document name the harness cut
- **WHEN** `uv run devops docs check` runs
- **THEN** it exits 0, and the row of `devops_cli_roadmap_tool_cuts_total` in `docs/TELEMETRY.md` names `output_limits`

### Requirement: Shell command class
Each `shell` tool call SHALL record a command class: the name of the first simple command that is not `cd`, or the command after `uv run`, when the name is in the fixed list `SHELL_COMMAND_CLASSES`, else `other`. A command that holds only `cd` SHALL give `cd`. The class SHALL be the span attribute `shell.command_class` and the label `command_class` of `devops_cli_roadmap_shell_calls_total`, with the labels `row`, `toolset` and `error_class`. No argument or output text SHALL be recorded.

#### Scenario: A known command
- **WHEN** a shell call runs `pytest -x tests/secret_path` and exits with 1
- **THEN** the counter has one count with `command_class` `pytest` and `error_class` `exit_nonzero`, and no label or attribute holds `secret_path`

#### Scenario: An unknown command
- **WHEN** a shell call runs a command that is not in the list
- **THEN** the class is `other`

#### Scenario: cd then pytest
- **WHEN** a test calls `command_class("cd /work/repo && pytest -q tests/x.py")`
- **THEN** the result is `pytest`

#### Scenario: cd then git status after a semicolon
- **WHEN** a test calls `command_class("cd /work/repo; git status")`
- **THEN** the result is `git`

#### Scenario: uv run pytest
- **WHEN** a test calls `command_class("cd /work/repo && uv run pytest -q")` and `command_class("uv run pytest -q")`
- **THEN** both results are `pytest`

#### Scenario: uv run with an option after run
- **WHEN** a test calls `command_class("uv run --no-sync pytest -q")`
- **THEN** the result is `uv`

#### Scenario: Standalone cd and uv
- **WHEN** a test calls `command_class("cd /work/repo")` and `command_class("uv sync")`
- **THEN** the results are `cd` and `uv`

#### Scenario: A path command keeps no argument
- **WHEN** a test calls `command_class("cd /work/repo && ./tool tests/secret_path")`
- **THEN** the result is `other` and the result holds no `secret_path`

### Requirement: Research tools need a store
A run SHALL offer `research_lookup` and `research_grep` only when the research store exists. An answer of an unavailable research index SHALL have the error class `index_unavailable`.

#### Scenario: No store
- **WHEN** `_try_build_store()` gives no store
- **THEN** `research_ask` gives no tool set, and the run offers no research tool

### Requirement: A missing path is an empty answer
The refine tools `list_files` and `read_file` SHALL answer with the outcome `empty`, not `error`, for a path that the commit does not hold.

#### Scenario: A directory that the commit lacks
- **WHEN** `list_files` reads a directory that the commit does not hold
- **THEN** the answer has the outcome `empty` and the error class `none`

### Requirement: Handled classes are no errors of the rule
The rule `RoadmapToolErrorsRise` SHALL leave out the series with `error_class` `index_unavailable`, `fetch_failed` or `fetch_limit`, which are handled outcomes of normal work.

#### Scenario: A rise of handled fetch and index errors stays quiet
- **WHEN** the promtool case `A rise of handled fetch and index errors stays quiet` holds a rise of these classes
- **THEN** the rule does not fire

### Requirement: Exit 1 of a search or compare command is empty
By exception to the exit code rule of a `shell` call, an `exit_code` of 1 SHALL give `outcome="empty"` and `error_class="none"` when the call holds at least one simple command other than `cd`, and each of them, after `uv run`, has the class `grep`, `rg`, `test` or `diff`. A command list with another command SHALL keep `error` for exit code 1. An `exit_code` of 2 or more SHALL stay `error`.

#### Scenario: A search or compare command exits with status 1
- **WHEN** `uv run pytest tests/roadmap/test_roadmap_tool_error_classes.py -k exit_of_1` runs a `shell` call of `grep`, `rg`, `test` or `diff` with exit code 1
- **THEN** the sample of value 1 holds `outcome="empty"` and `error_class="none"`, and with exit code 2 it holds `outcome="error"` and `error_class="exit_nonzero"`

#### Scenario: A later command fails with status 1 after a search command
- **WHEN** `uv run pytest tests/roadmap/test_roadmap_tool_error_classes.py -k exit_of_1` runs a `shell` call of `cd /work/repo && test -f x && pytest -q` with exit code 1
- **THEN** the sample of value 1 holds `outcome="error"` and `error_class="exit_nonzero"`

### Requirement: A command that does not start in time is a failed call
The agents of the implement, fix-checks and stage jobs SHALL give a `TimeoutError` of a file or shell tool of `Coder` to the model as a failed call, and the run SHALL continue. The text of the call SHALL say that the call has no result, that a command can have run in part, and that the model must read the state of the checkout. The call SHALL count toward the limits of the run, and with `error_class="timeout"` unless its finished event counted it. Each other tool error SHALL keep its behavior.

#### Scenario: One command does not start
- **WHEN** the host does not start the command of one `shell` or `grep` call in the grace period of the workspace
- **THEN** the model reads a failed call, the run ends with its next reply, and the report counts 1 call with the class `timeout`

#### Scenario: No command starts
- **WHEN** no command starts, the model calls `shell` each time, and `roadmap.implement.max_requests` is 3
- **THEN** the run ends with the class `limit_reached` and the limit `max_requests`

### Requirement: Command class on a parse error
When the Bash parser finds an error in the command of a `shell` tool call, the command class SHALL be the first word of the command, after `redact_text` and the strip of any leading `NAME=value` word, when it is in the fixed list `SHELL_COMMAND_CLASSES`, else `other`.

#### Scenario: Malformed command falls back to the first word
- **WHEN** a test calls `command_class('uv run pytest -q "unterminated')`
- **THEN** the result is `uv` and the call raises no exception
