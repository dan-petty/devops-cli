# Spec Delta

## MODIFIED Requirements

### Requirement: Tool call counter labels
The `devops_cli_roadmap_tool_calls_total` counter SHALL carry the labels `row`, `tool`, `toolset`, `outcome` and `error_class`. A call of the persistent `shell` tool SHALL also carry the label `command_class`, with the value that `command_class()` gives: the first word of the command, after `redact_text`, when it is in the fixed list of `SHELL_COMMAND_CLASSES`, else `other`. A call of another tool SHALL carry no `command_class` label. No argument and no output text SHALL be a label value.

#### Scenario: Counter label set
- **WHEN** A test builds the counter and reads its label names
- **THEN** The label names are `row`, `tool`, `toolset`, `outcome` and `error_class`.

#### Scenario: A failed pytest shell call
- **WHEN** `uv run pytest -n 4 tests/roadmap/test_roadmap_tool_error_classes.py -k command_class` runs a `shell` call of `pytest -q tests/secret_path` that exits with code 1
- **THEN** the counter holds one sample of value 1 with the labels `row="implement"`, `tool="shell"`, `outcome="error"`, `error_class="exit_nonzero"` and `command_class="pytest"`, and no label holds `secret_path`

#### Scenario: Another tool carries no command class
- **WHEN** the same test runs a call of a tool other than `shell`
- **THEN** the samples of that tool hold the labels `row`, `tool`, `toolset`, `outcome` and `error_class` and no `command_class`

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
