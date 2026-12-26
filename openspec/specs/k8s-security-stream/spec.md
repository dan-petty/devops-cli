# k8s-security-stream Specification

## Purpose

Reads the window of the Falco runtime security log that `devops k8s security-stream` and the MCP tool `k8s_security_stream` report, and the bounds that each read and each call takes.

## Requirements

### Requirement: One builder gives the argv of security-stream to the read and to the plan
`security_stream_argv(namespace, label, tail, follow, duration)` in `src/devops_cli/k8s/security_stream.py` SHALL build the argument list of `devops k8s security-stream`. `stream_security_events` and `plan_k8s_security_stream` SHALL both call it, and `plan_k8s_security_stream` SHALL take the `duration` of the window and SHALL receive it from the command.

#### Scenario: The plan and the read agree
- **WHEN** `plan_k8s_security_stream` and `stream_security_events` build the argv for the same namespace, label, tail, follow and duration values
- **THEN** both give the same argument list

### Requirement: A follow read takes its window from the log file
`security_stream_argv` with `follow` SHALL send `--since=<duration + 20>s` and an explicit `--tail=-1`, and SHALL send no `-f`. The margin SHALL equal `_READ_TIMEOUT_SECONDS`, and each value SHALL be an integer, so that `--since` takes whole seconds. A follow read SHALL be a plain read that ends when kubectl exits.

#### Scenario: The follow window argv
- **WHEN** `security_stream_argv` runs with `follow=True` and `duration=30`
- **THEN** the argv holds `--since=50s` and `--tail=-1`, holds no `-f`, and the plan for the same values gives the same argv

### Requirement: A read without follow keeps the tail lines
`security_stream_argv` without `follow` SHALL send `--tail` with the number of lines of the user, SHALL send no `--since` and SHALL send no `-f`.

#### Scenario: The tail argv without follow
- **WHEN** `security_stream_argv` runs with `follow=False` and `tail=50`
- **THEN** the argv holds `--tail` and `50`, holds no `--since`, and holds no `-f`

### Requirement: A follow read waits the window and then reads once
`stream_security_events` with `follow` SHALL wait `duration_seconds` with `devops_cli.core.clock.sleep`, and then SHALL read the window one time. It SHALL take its clock readings from `devops_cli.core.clock`.

#### Scenario: The follow wait and the one read
- **WHEN** `stream_security_events` runs with `follow=True`, `duration_seconds=10` and the `clock` fixture
- **THEN** `ClockFake.waits` is `[10]`, the process fake gets one call, and the timeout of that call is `_READ_TIMEOUT_SECONDS`

#### Scenario: The read without follow
- **WHEN** `stream_security_events` runs with `follow=False` and the `clock` fixture
- **THEN** `ClockFake.waits` is empty, the process fake gets one call, and the timeout of that call is `_READ_TIMEOUT_SECONDS`

### Requirement: The help of security-stream names the condition of each option
The help of `--duration` SHALL state that the option applies only with `--follow`, and the help of `--tail` SHALL state that it applies only without `--follow`.

#### Scenario: The help names the condition of each option
- **WHEN** the `cli` fixture runs `k8s security-stream --help`
- **THEN** the output states that `--duration` applies only with `--follow` and that `--tail` applies only without it

### Requirement: A security read that passes its bound is an error
`stream_security_events` SHALL bound each read with `_READ_TIMEOUT_SECONDS`, with and without `follow`, and SHALL raise `KubernetesLoggingError` from a `subprocess.TimeoutExpired` of the read. It SHALL return no `SecurityStreamResult` from a `TimeoutExpired`. `devops k8s security-stream` SHALL print that message and SHALL exit 1.

#### Scenario: The read timeout raises
- **WHEN** the process fake raises `subprocess.TimeoutExpired` with partial output, once with `follow` true and once with `follow` false
- **THEN** `KubernetesLoggingError` is raised and no `SecurityStreamResult` comes back

#### Scenario: The command reports the read bound
- **WHEN** the `cli` fixture runs `k8s security-stream` and the read raises `KubernetesLoggingError`
- **THEN** the exit code is 1 and the output holds the message of the error

### Requirement: The CLI bounds the duration of security-stream

The CLI bound of `--duration` of `devops k8s security-stream` SHALL be 1 to 3600. The MCP tool `k8s_security_stream` SHALL publish no `duration` (see the capability `mcp-generated-tool-options`).

#### Scenario: The CLI keeps its own bound

- **WHEN** the `cli` fixture runs `k8s security-stream --duration 31 --simulate`
- **THEN** the exit code is 0, because the CLI bound is 1 to 3600

### Requirement: A line that cannot be parsed as an alert is left out and counted
`stream_security_events` SHALL give no alert for a log line that it cannot parse as a Falco alert, and SHALL count each such line in `SecurityStreamResult.unparsed_lines`. A line that starts with `{` and is not valid JSON SHALL count as such a line. The severity filter SHALL NOT change the count, and an empty line SHALL NOT be counted. `devops k8s security-stream` SHALL show a count above zero in the table output and SHALL hold the count in the JSON output.

#### Scenario: The start line of Falco
- **WHEN** `kubectl logs` gives the line `Falco initialized with configuration file: /etc/falco/falco.yaml`, alone or after the time that Falco writes before a log line
- **THEN** the result holds no alert, its `warning_count` is 0 and its `unparsed_lines` is 1

#### Scenario: A cut JSON line
- **WHEN** `kubectl logs` gives a line that starts with `{` and is not valid JSON
- **THEN** the result holds no alert and its `unparsed_lines` is 1

#### Scenario: The output shows the count with a severity filter
- **WHEN** the `cli` fixture runs `k8s security-stream --severity critical` on a log with two start lines, once as a table and once with `--json`
- **THEN** the table output holds `Unparsed log lines left out: 2` and the JSON output holds `"unparsed_lines": 2`, with and without an alert in the log

### Requirement: A text alert parses in both time formats of Falco
`parse_text_falco_alert` SHALL read a text alert whose time is the default time of Falco and one whose time has the ISO 8601 form of the Falco setting `time_format_iso_8601`.

#### Scenario: An alert with an ISO 8601 time
- **WHEN** `parse_text_falco_alert` reads `2026-12-24T04:00:00.123456789+0000: Critical Shell in container (user=root)`
- **THEN** the alert has the time `2026-12-24T04:00:00.123456789+0000`, the priority `Critical` and the output `Shell in container (user=root)`

### Requirement: A JSON object is an alert only with rule and priority
`parse_falco_alert` SHALL return `None` for a JSON object that lacks `rule` or lacks `priority`. It SHALL read an object with no `output` as an alert, because Falco writes no `output` with the setting `json_include_output_property: false`.

#### Scenario: A JSON log line that is no alert
- **WHEN** `parse_falco_alert` reads the line `{"level":"info","msg":"config loaded"}`
- **THEN** it returns `None`

#### Scenario: A JSON object without priority
- **WHEN** `parse_falco_alert` reads a JSON object with `rule` and `output` and no `priority`
- **THEN** it returns `None`

#### Scenario: A JSON object without output
- **WHEN** `parse_falco_alert` reads a JSON object with `rule` and `priority` and no `output`
- **THEN** it returns an alert with the rule and the priority of the object and an empty output

#### Scenario: A JSON object without rule
- **WHEN** `parse_falco_alert` reads a JSON object with `priority` and `output` and no `rule`
- **THEN** it returns `None`

### Requirement: A JSON object that fails FalcoAlert validation is no alert
`parse_falco_alert` SHALL return `None` for a JSON object that holds `rule` and `priority` and has a value that `FalcoAlert` rejects.

#### Scenario: The rule is a JSON object
- **WHEN** `parse_falco_alert` reads `{"rule":{"a":1},"priority":"Warning","output":"x"}`
- **THEN** it returns `None`

#### Scenario: A required value is null
- **WHEN** `parse_falco_alert` reads a JSON object with `rule`, `priority`, `output` and `"rule": null`
- **THEN** it returns `None`

### Requirement: A JSON line that is no alert counts in unparsed_lines
`stream_security_events` SHALL count each JSON line that is no Falco alert in `SecurityStreamResult.unparsed_lines` and SHALL give no alert for it. The severity filter SHALL NOT change the count.

#### Scenario: One alert and one non-alert JSON line
- **WHEN** `_process_stream_output` reads one valid Falco JSON alert line and one JSON object with no `rule`, with no severity filter
- **THEN** it returns 1 alert and an unparsed count of 1

#### Scenario: The command shows the count of a non-alert JSON line
- **WHEN** the `cli` fixture runs `k8s security-stream` on a log of one valid Falco JSON alert line and one JSON object with no `rule`
- **THEN** the output holds the alert, holds `Unparsed log lines left out: 1`, and `--json` holds `"unparsed_lines": 1`

### Requirement: A valid JSON alert keeps its fields
`parse_falco_alert` SHALL give a `FalcoAlert` for a JSON object that holds `rule` and `priority` with values that `FalcoAlert` accepts, with the values of the object and the defaults of `FalcoAlert` for a field that the object does not hold.

#### Scenario: A JSON alert with each field
- **WHEN** `parse_falco_alert` reads a JSON alert with `time`, `rule`, `priority`, `source`, `output`, `output_fields` and `tags`
- **THEN** the alert has the same `time`, `rule`, `priority`, `source`, `output`, `output_fields` and `tags` values as the object

#### Scenario: A JSON alert with only the required fields
- **WHEN** `parse_falco_alert` reads a JSON object with only `rule` and `priority`
- **THEN** the alert has those two values, an empty output, the time `""`, the source `syscall`, no output fields and no tags
