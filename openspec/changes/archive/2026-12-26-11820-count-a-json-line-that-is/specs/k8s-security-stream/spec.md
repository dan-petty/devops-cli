# Spec Delta

## ADDED Requirements

### Requirement: A JSON object is an alert only with rule, priority and output
`parse_falco_alert` SHALL return `None` for a JSON object that lacks `rule`, lacks `priority` or lacks `output`.

#### Scenario: A JSON log line that is no alert
- **WHEN** `parse_falco_alert` reads the line `{"level":"info","msg":"config loaded"}`
- **THEN** it returns `None`

#### Scenario: A JSON object without priority
- **WHEN** `parse_falco_alert` reads a JSON object with `rule` and `output` and no `priority`
- **THEN** it returns `None`

#### Scenario: A JSON object without output
- **WHEN** `parse_falco_alert` reads a JSON object with `rule` and `priority` and no `output`
- **THEN** it returns `None`

#### Scenario: A JSON object without rule
- **WHEN** `parse_falco_alert` reads a JSON object with `priority` and `output` and no `rule`
- **THEN** it returns `None`

### Requirement: A JSON object that fails FalcoAlert validation is no alert
`parse_falco_alert` SHALL return `None` for a JSON object that holds `rule`, `priority` and `output` and has a value that `FalcoAlert` rejects.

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
`parse_falco_alert` SHALL give a `FalcoAlert` for a JSON object that holds `rule`, `priority` and `output` with values that `FalcoAlert` accepts, with the values of the object and the defaults of `FalcoAlert` for a field that the object does not hold.

#### Scenario: A JSON alert with each field
- **WHEN** `parse_falco_alert` reads a JSON alert with `time`, `rule`, `priority`, `source`, `output`, `output_fields` and `tags`
- **THEN** the alert has the same `time`, `rule`, `priority`, `source`, `output`, `output_fields` and `tags` values as the object

#### Scenario: A JSON alert with only the three required fields
- **WHEN** `parse_falco_alert` reads a JSON object with only `rule`, `priority` and `output`
- **THEN** the alert has those three values, the time `""`, the source `syscall`, no output fields and no tags
