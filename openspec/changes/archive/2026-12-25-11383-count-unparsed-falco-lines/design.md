# Design

## Decisions

### Leave the line out and count it

`_process_stream_output` returns the alerts that meet the severity filter and the count of the lines that are no alert. The count is necessary: with no count, a change of the Falco output format looks like a quiet cluster. The severity filter does not change the count, and an empty line is not counted.

`render_security_alerts` prints `Unparsed log lines left out: <count>` after the alerts, also when no alert is left. It prints nothing for a count of zero, because the line then tells nothing. The JSON output always holds the count.

### Read the ISO 8601 time of a text alert

Falco has the stable setting `time_format_iso_8601`, which adds a date and an offset to the time of an alert. The pattern did not match that time, and the fallback showed the alert as a "Raw Syscall Alert". Without the fallback the command would leave a real alert out, so the pattern takes an offset after the fraction of a second. A log line of Falco itself has no fraction, so it does not match.

### A line that starts with `{` is JSON or no alert

`parse_falco_alert` gives such a line to `json.loads` only. A cut JSON line thus counts as unparsed, and no text pattern can read a part of it as an alert.

## Rejected alternatives

- **Leave the line out with no count.** A new Falco output format would then give "No security anomaly events detected." for a cluster with alerts. The text of `render_security_alerts` for an empty result is the same in both cases.
- **Keep the line as an alert with the priority `Debug`.** `tally_severity_counts` would count each start line as a notice, so `total_alerts` stays wrong.
- **Leave the time pattern as it is.** `2026-12-24T04:00:00.123456789+0000: Critical ...` does not match `[^:]+:\d+:\d+(?:\.\d+)?:`, so the command would drop each text alert of a Falco with `time_format_iso_8601: true`.
