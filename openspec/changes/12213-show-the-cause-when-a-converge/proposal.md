# Proposal

## Why

`devops tf converge` loses the cause when a step of OpenTofu fails. `_tofu` in `src/devops_cli/tf/converge.py:898` keeps only the last five lines of the output of OpenTofu, and OpenTofu writes the `Error:` line with the provider message first, then the resource address, the file and the source line. The five lines a failure keeps therefore hold the location and no message. The issue #12213 reports this defect with the output of the `apply` step of a root that GitHub refused.

## What Changes

- `_tofu` in `src/devops_cli/tf/converge.py` runs OpenTofu with `-no-color`, so the output of a step holds no ANSI color sequence.
- A failure of a step keeps each `Error:` diagnostic of OpenTofu, with its message and the resource address of its `with` line, in place of the last five lines of the output. When the output holds no `Error:` line, the detail stays the last five lines of the output.
- The detail of the failure goes through the masking of `DevOpsCLIError`, which calls `mask_secrets()`, and the ANSI escape sequences are removed before that call, so a message that a color sequence wraps is found and still redacted.
- Each step a converge run starts passes `-no-color` to OpenTofu. The test double `Host` of `tests/tf/test_converge.py` and the assertions that read the `tofu` argument list read the subcommand after the global options, so the tests do not depend on the position of the option.

The error text of a failed converge step is observable to a person and to an agent, and the `tf-github-agent-guard` capability describes the converge command, so the change carries a spec delta.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `tf-github-agent-guard`: new requirements state that each OpenTofu step of the converge command runs with `-no-color`, that a failed step keeps each `Error:` message with its resource address, that the detail holds no ANSI escape sequence, that the detail is redacted, and that a failure with no `Error:` line keeps the last five lines of the output.

## Impact

`src/devops_cli/tf/converge.py` and the tests under `tests/tf/test_converge.py`. No dependency, no new module, no new command and no option.

The change fits one pull request.

## Feasibility

The premise was confirmed against the checkout and against OpenTofu v1.13.14:

- `src/devops_cli/tf/converge.py:897-904` builds the detail of a failed step as `(result.stderr or result.stdout or "").strip().splitlines()[-5:]` and joins it with ` | `. No file holds the full output of the step: `run_subprocess` is called with `capture_output=True` at `src/devops_cli/tf/converge.py:889-896` and the result goes out of scope with the error.
- A run of OpenTofu v1.13.14 on a root with two `terraform_data` resources whose `local-exec` provisioner runs `exit 1` writes this output (captured with `tofu init -no-color && tofu apply -auto-approve -no-color -input=false`): each of the two diagnostics starts with `Error: local-exec provisioner error`, then three lines that hold `  with terraform_data.one,` and the source line. The detail of the current code, the last five lines of that output, is `  with terraform_data.two,`, the source line of that resource, a blank line and `Error running command 'exit 1': exit status 1. Output:`. It holds neither `Error:` message.
- The same run under a pseudo terminal (`script -qec "tofu apply -auto-approve -input=false" /dev/null`) wraps the `Error: ` label in the escape sequences `\x1b[31m` and `\x1b[0m`, and adds `\x1b[32m` around the plan symbols. `-no-color` removes them.
- `DevOpsCLIError.__init__` at `src/devops_cli/exceptions/base.py:57-61` already calls `mask_secrets()` on the message it is given, and `mask_secrets` is `redact_text` at `src/devops_cli/security/sanitizer.py:1271-1273`, which masks a URL userinfo and the secret patterns of the project.
- `src/devops_cli/tf/converge.py` imports no OpenTofu output parser. The one parser of the module, `parse_plan_counts` at `src/devops_cli/tf/converge.py:214`, reads the JSON document of `tofu show -json`, not the diagnostic text of a run.

**Premise verdict:** holds

## Existing Tool Considered

The alternatives check of 2026-12-30 in the issue body gives the verdict `partly` for tofupy (MIT, last activity 2025-12-05, not maintained). The check finds that tofupy parses the `-json` stream of an apply into error summaries and details, and that it holds no resource address and no documented redaction, and that it is a full OpenTofu wrapper.

This change adopts no tool. It adds about 20 lines to `_tofu` under `src/devops_cli/tf/converge.py`: a regular expression that removes the ANSI escape sequences, a scan of the output for each `Error:` block with its `with` line, and the `-no-color` argument. The written cost of building instead of adopting a wrapper is under 5,000 tokens for the regex, the block scan and two tests, and under 30 minutes of work. A wrapper would add a dependency to a command that already drives the OpenTofu binary through `run_subprocess`, would replace the step order of the converge command, and would still need the address and the redaction that it lacks.

The internal code that the change deletes is the slice of the last five lines at `src/devops_cli/tf/converge.py:898`. No other code is deleted.
