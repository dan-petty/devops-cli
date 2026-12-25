# Proposal: #11383

## Why

`devops k8s security-stream` reports a log line that it cannot read as an alert. `parse_text_falco_alert` returned an alert with the priority `Warning` and the rule "Raw Syscall Alert" for each line that does not match its pattern, so the start lines of Falco raised the count of warnings and passed a `--severity warning` filter (#11383). The reader could not tell an alert from a log line of Falco itself.

## What Changes

- `parse_falco_alert` and `parse_text_falco_alert` return `None` for a line that is no alert.
- A line that starts with `{` is a JSON alert or no alert. The text pattern never reads it.
- The text pattern also reads the time that Falco writes with its setting `time_format_iso_8601`. Such an alert was a "Raw Syscall Alert" before, and it would now be left out.
- `SecurityStreamResult` has the field `unparsed_lines`: the count of the lines that are no alert, before the severity filter. The JSON output and the file of `--output` hold it, and the table output prints it when it is above zero.

The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `k8s-security-stream`: two requirements are added, one for the lines that are no alert and one for the time formats of a text alert.

## Impact

- Code: `src/devops_cli/k8s/security_stream.py` and the model `SecurityStreamResult` of `src/devops_cli/models/k8s.py`.
- Tests: `tests/k8s/test_k8s_security_stream.py`.
- The MCP tool `k8s_security_stream` runs the same command, so its answer holds the count too.
- Generated documents: no option and no help text changes.

## Feasibility

The premise holds. On `origin/main` at `e3fa57555`, `parse_falco_alert("Falco initialized with configuration file: /etc/falco/falco.yaml")` gives an alert with the priority `Warning`.

The Falco source (branch `master`, read on 2026-12-25) gives the forms of the lines:

- `userspace/engine/formats.cpp` starts a text alert with `%evt.time` or, with `time_format_iso_8601`, with `%evt.time.iso8601`, then `: ` and the priority. `sinsp_utils::ts_to_iso_8601` of `falcosecurity/libs` writes that time as `%FT%T`, nine digits of nanoseconds and `%z`, for example `2026-12-24T04:00:00.123456789+0000`.
- `userspace/engine/logger.cpp` starts a log line of Falco with `%a %b %d %H:%M:%S %Y` or, with `time_format_iso_8601`, with `%FT%T%z`. Neither form has a fraction of a second, so neither matches the pattern of an alert.

## Existing Tool Considered

The alternatives check of 2026-12-24 in the issue body records the verdict `none`: no open tool parses the Falco text output and counts the lines that it leaves out. Falco itself can write JSON (`json_output`), which the command reads already, but the command does not own the Falco settings of a cluster. The change corrects the parser that exists, at about 30,000 tokens and 1 hour. It deletes the fallback alert "Raw Syscall Alert".
