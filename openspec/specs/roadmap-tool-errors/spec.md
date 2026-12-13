# roadmap-tool-errors Specification

## Purpose

Count roadmap agentic tool calls and errors by closed error class across every tool-using workflow, join tool error counts and top failing tools onto attempt result lines, report tool error rates and failing tools in `devops roadmap eval grades`, and alert when a tool error ratio spikes.

## Requirements

### Requirement: Tool call counter labels
The `devops_cli_roadmap_tool_calls_total` counter SHALL carry the labels `row`, `tool`, `toolset`, `outcome` and `error_class`.

#### Scenario: Counter label set
- **WHEN** A test builds the counter and reads its label names
- **THEN** The label names are `row`, `tool`, `toolset`, `outcome` and `error_class`.

### Requirement: Closed error class set
The counter SHALL use only the error classes `none`, `refused`, `exit_nonzero`, `timeout`, `output_cap`, `invalid_args`, `model_error` and `cli_usage`.

#### Scenario: Error class values
- **WHEN** A test reads the error class values that the counter accepts
- **THEN** The values are the eight closed classes and no other value.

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

A Prometheus rule `RoadmapToolErrorsRise` SHALL fire when the 24-hour error ratio of a tool in a row is at least 2 times its 7-day ratio of the day before, and the 24 hours hold at least 50 calls, at least 10 errors and a ratio of at least 0.05. It SHALL wait 1 hour before it fires.

#### Scenario: Rule fires and stays quiet

- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool cases of a 3-times rise with 60 calls, and of the same rise with 40 calls
- **THEN** the command exits 0, the rule is quiet at the 187th hour and fires at the 188th hour for the 60-call case, and it stays quiet at the 192nd hour for the 40-call case

#### Scenario: 3 refused calls in 312 calls stay quiet

- **WHEN** the promtool case holds a baseline of 0.23 % that rises to 0.96 %, with 3 refused calls in 312 calls
- **THEN** the rule stays quiet at the 192nd hour, because the 24 hours hold fewer than 10 errors and a ratio under 0.05

#### Scenario: 10 errors of 4 percent stay quiet and 14 errors of 6 percent fire

- **WHEN** the promtool case holds a baseline of 1 % that rises to 4 % with 10 errors in 240 calls, and the same rise to 6 % with 14 errors in 240 calls
- **THEN** the rule stays quiet at the 192nd hour for the first, because its 24-hour ratio is under 0.05, and fires at the 193rd hour for the second

### Requirement: Workflow emission
Each roadmap workflow that gives tools to a model SHALL emit `devops_cli_roadmap_tool_calls_total` from its tool dispatch.

#### Scenario: Refine and implement tool calls
- **WHEN** A fake refine workflow and a fake implement runner each call a tool
- **THEN** The counter increases for the row `refine` and for the row `implement`, with their tool and toolset.
