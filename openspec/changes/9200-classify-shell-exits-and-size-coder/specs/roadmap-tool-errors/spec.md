## ADDED Requirements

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
