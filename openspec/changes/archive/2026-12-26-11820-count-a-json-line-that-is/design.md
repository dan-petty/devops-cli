# Design

## Context

See proposal.md - Why. One function reads a JSON line: `_parse_json_falco_alert` (`src/devops_cli/k8s/security_stream.py:61-71`), and one caller calls it: `parse_falco_alert` (`:97-100`), which turns a `ValueError` or a `RecursionError` into `None`. `FalcoAlert` (`src/devops_cli/models/k8s.py:564-577`) gives `rule`, `priority` and `output` default values.

## Goals / Non-Goals

**Goals:**
- A JSON object gives a `FalcoAlert` with the same field values as today only when it holds `rule` and `priority` with values that `FalcoAlert` accepts.
- Any other JSON object gives `None`, so the stream counts the line in `unparsed_lines`.

**Non-Goals:**
- No change to `parse_text_falco_alert` (`:74-86`), to the severity filter, to the words of the command output or to `FalcoAlert` itself.
- No check that a value is not an empty string.

## Decisions

### Check the three keys before `FalcoAlert` runs

`_parse_json_falco_alert` returns `None` when `data` holds no `rule` or no `priority`. The issue also names `output`, but Falco leaves it out with the setting `json_include_output_property: false`. An alert of such an installation would then be hidden, so an object with no `output` stays an alert. The function then builds `FalcoAlert` from the values of the object.

`FalcoAlert` gives all three fields a default (`src/devops_cli/models/k8s.py:568-573`), so the model accepts an object that holds none of them. The Feasibility probe of the proposal shows that answer: `rule='Custom Security Rule' priority='Warning'`. Only an explicit key check tells a Falco alert from another JSON object.

### Pass the values to `FalcoAlert` without `str(...)`

`time`, `rule`, `priority`, `source` and `output` go to the model as the decoded JSON values. `output_fields` and `tags` already pass as they come (`:69-70`) and keep that form.

Pydantic 2.14.4 refuses a value of another type: `FalcoAlert(rule={"a": 1}, ...)` raises `ValidationError`, and `ValidationError` is a `ValueError` (probe of the proposal Feasibility), so `except ValueError, RecursionError` of `parse_falco_alert` (`:99`) turns it into `None`. The current `str(...)` turns the object into the string `"{'a': 1}"` and keeps the false alert, as the probe shows.

### Rejected alternatives

- **Make the three fields of `FalcoAlert` required and drop the key check.** `FalcoAlert` is also a result model and is built with defaults by `parse_text_falco_alert` (`src/devops_cli/k8s/security_stream.py:82-85`) and by `generate_simulated_alerts` (`:106-156`), and `tests/k8s/test_k8s_security_stream.py:37-47` asserts the defaults of the model. A required field changes all of them, for a check that only the JSON reader needs.
- **Check the types of the fields by hand in `_parse_json_falco_alert`.** `FalcoAlert` already declares the types (`src/devops_cli/models/k8s.py:567-577`) and raises `ValidationError`, which is a `ValueError` (probe of the proposal Feasibility) that `parse_falco_alert` catches today (`:99`). A second type check copies the model and can drift from it.
- **Use another library to read Falco JSON.** The alternatives check in the issue body found no maintained Python library for Falco JSON alert objects, and the issue states that the change needs no new library.

### Keep the value of an empty string as an alert

A JSON object with `"rule": ""` and `"priority": ""` holds the two keys and passes `FalcoAlert`, so it gives an alert. The check is for the presence of the keys only; Falco writes a non-empty value for each of them with `json_output: true`.

## Risks / Trade-offs

- A log line whose `tags` holds a value that is not a string now fails `FalcoAlert` and counts as an unparsed line. Falco writes `tags` as an array of strings, so only a malformed line reaches this.
- A line that holds the three keys with wrong types was an alert before and is now an unparsed line. That is the wanted behavior of the issue.

No open question.
