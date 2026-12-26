# Proposal

## Why

`parse_falco_alert` reads every JSON object of the Falco log as an alert (#11820). An object with no `rule`, `priority` or `output` receives the defaults of `_parse_json_falco_alert`, so `devops k8s security-stream` shows a `Warning` with the rule `Custom Security Rule` for a line that Falco raised no alert for, and `unparsed_lines` does not count that line.

## What Changes

- `parse_falco_alert` returns `None` for a JSON object that lacks `rule` or `priority`, and for a JSON object that `FalcoAlert` rejects.
- The values of the object go to `FalcoAlert` as they come, with no `str(...)` coercion, so a value of another type is no alert.
- The stream counts such a JSON line in `unparsed_lines` and gives no alert for it.
- The observable behavior of `devops k8s security-stream` changes: a JSON line that is no alert is left out of the alerts, and the output shows it in `Unparsed log lines left out` and in `unparsed_lines`. The change therefore has a spec delta.
- No change to text alert parsing, to the words of the command output, to any option or to a generated document. The help and the option table stay the same.
- Fits one pull request.

## Capabilities

**New Capabilities**: none.

**Modified Capabilities**:
- `k8s-security-stream`: four ADDED requirements: a JSON object needs `rule` and `priority`; a JSON object that fails `FalcoAlert` validation is no alert; a JSON line that is no alert counts in `unparsed_lines`; a valid JSON alert keeps its fields.

## Impact

- Code: `src/devops_cli/k8s/security_stream.py`.
- Tests: `tests/k8s/test_k8s_security_stream.py`.
- No new library, option, message, setting, manifest or dependency. `parse_falco_alert` is the only reader of a JSON line of the security stream.
- Fits one pull request.

## Feasibility

**Premise verdict:** holds

Command output of `uv run python` on devops-cli 0.439.1, Python 3.15.3, pydantic 2.14.4, in this checkout:

```
time='' rule='Custom Security Rule' priority='Warning' source='syscall' output='' output_fields={} tags=[]
```

for `parse_falco_alert('{"level":"info","msg":"config loaded"}')`, and

```
time='' rule="{'a': 1}" priority='Warning' source='syscall' output='x' output_fields={} tags=[]
```

for `parse_falco_alert('{"rule":{"a":1},"priority":"Warning","output":"x"}')`.

`_parse_json_falco_alert` (`src/devops_cli/k8s/security_stream.py:61-71`) gives the defaults `Custom Security Rule`, `Warning`, `""` and `syscall`, and coerces each field with `str(...)`. `FalcoAlert` (`src/devops_cli/models/k8s.py:564-577`) declares `rule`, `priority` and `output` with defaults, so the model alone accepts an object without them. `_process_stream_output` (`src/devops_cli/k8s/security_stream.py:202-205`) counts only the lines whose `parse_falco_alert` answer is `None`, so the object is no unparsed line. Falco writes `rule` and `priority` in each JSON alert when its setting `json_output` is true (https://falco.org/docs/concepts/outputs/channels/). It leaves `output` out with `json_include_output_property: false` (https://github.com/falcosecurity/falco/blob/master/falco.yaml).

## Existing Tool Considered

The Pydantic model `FalcoAlert` of the module, which the change reuses, as the issue states. The alternatives check in the issue body found no maintained Python library that validates Falco JSON alert objects. The change adds no library, builds no parser and deletes no internal code; it edits `_parse_json_falco_alert` and keeps `FalcoAlert` as the validator.
