# Tasks

## 1. Pass no color to each OpenTofu step of the converge run (behavior)

- [x] Add `tofu_error: str | None = None` to `Host` in `tests/tf/test_converge.py` and let `Host._tofu` answer `ProcessAnswer(returncode=1, stderr=self.tofu_error)` when `self.tofu_error` is set. Change the assertion of `test_an_agent_runs_every_step_in_order` to `assert apply.argv == ("tofu", "apply", "-no-color", out)`. `-no-color` comes directly after the subcommand, so the subcommand stays at `argv[1]` and the test double needs no helper.
  Verification: `$ uv run pytest -n 4 tests/tf/test_converge.py`
- [x] Add the test `test_each_converge_step_runs_tofu_with_no_color` that runs the command with the `run` fixture and asserts that each recorded `tofu` argument list of the `init`, `plan`, `show` and `apply` steps holds `-no-color` at `argv[2]`, directly after the subcommand of the step.
  Verification: `$ uv run pytest -n 4 tests/tf/test_converge.py -k no_color`
- [x] In `_tofu` of `src/devops_cli/tf/converge.py`, give `run_subprocess` the argument list `[argv[0], argv[1], "-no-color", *argv[2:]]` in place of `argv`, and update the docstring to say that the step runs with no color.
  Verification: `$ uv run pytest -n 4 tests/tf/test_converge.py`

## 2. Keep each OpenTofu error diagnostic in a failed step (behavior)

- [x] Add the module constant `TOFU_TWO_ERRORS` to `tests/tf/test_converge.py` with the captured output of OpenTofu v1.13.14 that `design.md` gives: two `Error: local-exec provisioner error` diagnostics, one with `  with terraform_data.one,` and one with `  with terraform_data.two,`. Add the test `test_a_failed_converge_step_keeps_both_error_messages_and_addresses` that sets `host.tofu_failure = "apply"` and `host.tofu_error = TOFU_TWO_ERRORS`, runs the command with the `run` fixture, and asserts that the message of the raised `TFConvergeError` holds `local-exec provisioner error`, `terraform_data.one` and `terraform_data.two`. Add the test `test_a_failed_converge_step_keeps_the_explanation_of_an_error` with the `Error: Invalid function argument` output that `design.md` gives, and assert that `no file exists at` is in the message.
  Verification: `$ uv run pytest -n 4 tests/tf/test_converge.py -k both_error_messages`
- [x] In `src/devops_cli/tf/converge.py`, add the module-level function `_diagnostic_detail(output: str) -> list[str]` and call it from `_tofu` in place of the slice of the last five lines. It returns each line that is not blank, from the first `Error:` line to the end of the output. Join the lines of the result with ` | ` in the `detail` of `ERRORS.tf.converge_step_failed.format` as the code does now.
  Verification: `$ uv run pytest -n 4 tests/tf/test_converge.py`

## 3. Remove the escape sequences and the frame of the detail (behavior)

- [x] Add the test `test_a_failed_converge_step_holds_no_ansi_escape_sequence` to `tests/tf/test_converge.py`, which sets `host.tofu_error` to the colored capture of `design.md` (`\x1b[31m│\x1b[0m \x1b[0m\x1b[1m\x1b[31mError: \x1b[0m\x1b[0m\x1b[1mlocal-exec provisioner error\x1b[0m` and the address line with its escape sequences), runs the command, and asserts that the message of the raised `TFConvergeError` holds `local-exec provisioner error`, `terraform_data.one` and no `\x1b` character.
  Verification: `$ uv run pytest -n 4 tests/tf/test_converge.py -k escape`
- [x] In `_diagnostic_detail` of `src/devops_cli/tf/converge.py`, remove the ANSI escape sequences with one regular expression of the form `\x1b\[[0-9;]*[A-Za-z]` and remove the `│` frame character and the space after it at the start of each line before the scan for the `Error:` lines. Run the removal before the masking of `DevOpsCLIError` reads the text, which needs no call in `converge.py`.
  Verification: `$ uv run pytest -n 4 tests/tf/test_converge.py`

## 4. Keep the masking of the detail (behavior)

- [x] Add the test `test_a_failed_converge_step_redacts_its_detail` to `tests/tf/test_converge.py`, which sets `host.tofu_error` to an output with an `Error:` line that holds a synthetic GitHub token and another `Error:` line that holds a URL with a user and a password, runs the command, and asserts that the message of the raised `TFConvergeError` holds the masked forms `<masked-github-token>` and `<masked-user>:<masked-password>`, and no part of the token value, of the user or of the password.
  Verification: `$ uv run pytest -n 4 tests/tf/test_converge.py -k redacts_its_detail`
- [x] Confirm that the raised error keeps the masking with no call in `converge.py`: `DevOpsCLIError.__init__` at `src/devops_cli/exceptions/base.py:57-61` calls `mask_secrets()` on the message. Add a call of `mask_secrets` in `_diagnostic_detail` only when the test above reports a part of a value; with the masking of the constructor the test passes as it is.
  Verification: `$ uv run pytest -n 4 tests/tf/test_converge.py -k redacts_its_detail`

## 5. Keep the last five lines when the output holds no Error line (behavior)

- [x] Add the test `test_a_failed_converge_step_with_no_error_line_keeps_the_last_five_lines` to `tests/tf/test_converge.py`, which sets `host.tofu_error` to eight lines of text with no `Error:` line, runs the command, and asserts that the message of the raised `TFConvergeError` holds the last five of those lines and no earlier line.
  Verification: `$ uv run pytest -n 4 tests/tf/test_converge.py -k last_five`
- [x] In `_diagnostic_detail` of `src/devops_cli/tf/converge.py`, return the last five lines of the stripped output when the output holds no `Error:` line.
  Verification: `$ uv run pytest -n 4 tests/tf/test_converge.py`

## 6. Prove the whole file (checks)

- [x] Run the static checks over the changed files:
  Verification: `$ uv run ruff check src/devops_cli/tf/converge.py tests/tf/test_converge.py`
- [x] Run the type check over the changed files:
  Verification: `$ uv run mypy src/devops_cli/tf/converge.py tests/tf/test_converge.py`

## Workflow follow-up

- Pending an agent: after the merge, run `uv run pytest -n 4 tests/tf/test_converge.py` and post one comment on #12213 with the result; the file passes when the fix holds.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
