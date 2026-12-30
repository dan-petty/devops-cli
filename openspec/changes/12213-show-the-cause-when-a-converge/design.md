# Design

## Context

`_tofu` at `src/devops_cli/tf/converge.py:884-905` runs one OpenTofu command for each step of the run and raises `TFConvergeError` on a non-zero exit code. Its detail is the last five lines of `result.stderr or result.stdout`.

OpenTofu writes one diagnostic as a block: the line `Error: <message>`, a blank line, the location lines, the source line, a blank line, and then a paragraph that explains the message. When the diagnostic belongs to a resource, the location lines hold the resource address in a line of the form `  with <address>,`. A failed run holds one such block for each failed resource, in the order of the resources.

Sample source: `tofu init -no-color && tofu apply -auto-approve -no-color -input=false` of a root with two `terraform_data` resources whose `local-exec` provisioner runs `exit 1` (OpenTofu v1.13.14), which writes the text below.

```text
Error: local-exec provisioner error

  with terraform_data.one,
  on main.tf line 2, in resource "terraform_data" "one":
   2:   provisioner "local-exec" {

Error running command 'exit 1': exit status 1. Output:

Error: local-exec provisioner error

  with terraform_data.two,
  on main.tf line 8, in resource "terraform_data" "two":
   8:   provisioner "local-exec" {

Error running command 'exit 1': exit status 1. Output:
```

Sample source: `script -qec "tofu apply -auto-approve -input=false" /dev/null` of the same root under a pseudo terminal, where OpenTofu writes color and the frame `│` of its output. The block reads `\x1b[31m│\x1b[0m \x1b[0m\x1b[1m\x1b[31mError: \x1b[0m\x1b[0m\x1b[1mlocal-exec provisioner error\x1b[0m` for the message line and `\x1b[31m│\x1b[0m \x1b[0m\x1b[0m  with terraform_data.one,` for the address line. The same run with `-no-color` writes the text above.

The repository strips whitespace at the end of a line, so the one space after `Output:` of the capture is not written in the text above, and the test that holds the sample leaves it out too.

The first test of the change uses the first sample, and a second test uses the escape sequences of the second sample.

`DevOpsCLIError.__init__` at `src/devops_cli/exceptions/base.py:57-61` calls `mask_secrets()` on the message, so the detail of a raised error is redacted with no call in `converge.py`. `mask_secrets` is `redact_text` at `src/devops_cli/security/sanitizer.py:1271-1273`.

The module has no parser of the diagnostic text. `parse_plan_counts` at `src/devops_cli/tf/converge.py:214` reads the JSON document of `tofu show -json`, whose shape is another one.

## Goals / Non-Goals

**Goals:**

- Each `Error:` message and its resource address from a failed step are in the error the command raises.
- The detail holds no ANSI escape sequence, also when the output has them, and it holds no frame character of the OpenTofu output.
- A failure with no `Error:` line keeps a bounded detail.

**Non-Goals:**

- No parser of the JSON event stream of `tofu apply -json`, and no change of the step order of the run.
- No file that saves the full output of a step.
- No change of the error text of the steps that read the plan JSON, which `parse_plan_counts` and the drift check format.

## Decisions

- **Pass `-no-color` in `_tofu`, not in the command builders of `src/devops_cli/tf/tf_plans.py`.** `build_tf_init_cmd`, `build_tf_plan_cmd` and `build_tf_apply_cmd` are shared with `devops tf plan`, `devops tf apply` and the drift check, whose output a person reads at a terminal and where color is no fault. `_tofu` owns the four steps of the converge run, so the argument goes there: the call builds `[argv[0], "-no-color", *argv[1:]]` before `run_subprocess`. OpenTofu accepts the global option in that place.
- **Strip the escape sequences first, then the frame of each line.** With color, the label is `\x1b[0m\x1b[1m\x1b[31mError: \x1b[0m` and the frame `│` comes before it, so a scan for a line that starts with `Error:` finds nothing. One regular expression of the form `\x1b\[[0-9;]*[A-Za-z]` removes the sequences, and the `│` and the space after it at the start of a line are removed next. The masking of the constructor also runs after the strip, so a token of a message that a color sequence would otherwise split is still found.
- **Extract in a pure helper, not inside `_tofu`.** A module-level function, `_diagnostic_detail(output: str) -> list[str]`, takes the output text and returns the lines of the detail. `_tofu` formats them. The helper is a pure function of a text, so a test can call it with the captured samples with no subprocess, and `_tofu` keeps its two jobs of running the step and formatting the error.
- **Take the address of the `with` line.** The `with` line is the line of the diagnostic that names the address, as the sample above shows. The address stays as OpenTofu writes it, so a module address such as `module.repository["dan-petty"].github_repository.this` keeps its key.
- **Keep the message line and the `with` line of each block.** The paragraph after the source line holds no address and can repeat the body of the provider message. A block with a `with` line gives two lines: the message and the address. A block with no `with` line, such as an error of `tofu init`, gives the message line alone.
- **Fix the subcommand read of the test double at the same time.** `Host._tofu` at `tests/tf/test_converge.py:272` reads `call.argv[1]` as the subcommand, and `Host.tofu` at line 287 matches `c.argv[:2] == ("tofu", verb)`. With `-no-color` at `argv[1]` the double answers every step with exit code 0, so each failure test stops failing and the assertions on `host.tofu(...)` and `host.verbs` see no call. One helper, `_tofu_verb(call)`, returns the first word of `call.argv[1:]` that does not start with `-`, and the double, the two filters, the `graces` mapping at line 765, the `_tofu_with_plan_file` filter at line 1610 and the `_on_apply` match at line 2033 read it. This keeps the tests independent of the position of a global option.
- **Keep the last five lines when the output holds no `Error:` line.** A step that fails before OpenTofu writes a diagnostic, such as a locked state file, still gives a detail that a person can read. This is the behavior of today, so no new rule of truncation is needed.

## Rejected alternatives

- **Read the `-json` event stream of `tofu apply`.** Rejected: the parser of the module, `parse_plan_counts` at `src/devops_cli/tf/converge.py:214`, reads the JSON document of `tofu show -json`, which holds `format_version`, `resource_changes` and `planned_values`. The `-json` stream of an apply writes one object for each hook, version and change, which is another shape, so a stream parser is new code of the size of this change, plus a change of the four steps of the run from text to a stream.
- **Adopt the tofupy wrapper.** Rejected: the alternatives check in the issue finds that tofupy holds no resource address and no documented redaction, so this change would still need the scan and the masking, and the steps of the run would move to a wrapper that the step order of `devops tf converge` does not use.
- **Pass `-no-color` in `build_tf_plan_cmd` and its two siblings.** Rejected: `devops tf plan` and `devops tf apply` print the output for a person at a terminal, where the color is no fault, and the issue names the converge command only.

## Risks / Trade-offs

- [A message that OpenTofu writes without the label `Error:`] → The detail falls back to the last five lines of the output, which holds the tail of that message, so the person still reads a cause.
- [The detail of a failure with many diagnostics grows with the count of the failed resources] → Each block gives two lines, and the logging and the `details` of `DevOpsCLIError` bound a string value; the message holds one message line and one address line for each diagnostic.
- [A change to the OpenTofu diagnostic format, such as the frame going away or the indent of the `with` line] → The scan matches the word `with ` after the leading space and not the count of the spaces, and the tests hold the captured text of OpenTofu v1.13.14 as the sample of the format.

## Open Questions

None.
