## ADDED Requirements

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
