# Tasks

## 1. Pass no color to each OpenTofu step of the converge run (behavior)

- [ ] Read the subcommand of a `tofu` call in `tests/tf/test_converge.py` after the global options, before any step of the run gets `-no-color`: add the module-level helper `def _tofu_verb(call: ProcessCall) -> str` that returns the first word of `call.argv[1:]` that does not start with `-`, and use it in `Host._tofu` (`tests/tf/test_converge.py:272`), in `Host.tofu` (`tests/tf/test_converge.py:287`), in `Host.verbs` (`tests/tf/test_converge.py:295`), in `graces` of `test_only_the_apply_gets_time_to_save_the_state_after_an_interrupt` (`tests/tf/test_converge.py:765`) and in `_tofu_with_plan_file` (`tests/tf/test_converge.py:1610`). Change the match of `_on_apply` (`tests/tf/test_converge.py:2033`) to `("tofu", "-no-color", "apply")`, and the assertion of `test_an_agent_runs_every_step_in_order` at `tests/tf/test_converge.py:747` to `assert apply.argv == ("tofu", "-no-color", "apply", out)`. Add `tofu_error: str | None = None` to `Host` and let `Host._tofu` answer `ProcessAnswer(returncode=1, stderr=self.tofu_error)` when `self.tofu_error` is set.
  Verification: `$ uv run pytest -n 4 tests/tf/test_converge.py`
- [ ] Add the test `test_each_converge_step_runs_tofu_with_no_color` that runs the command with the `run` fixture and asserts that each recorded `tofu` argument list of the `init`, `plan`, `show` and `apply` steps holds `-no-color` at `argv[1]`, before the subcommand of the step.
  Verification: `$ uv run pytest -n 4 tests/tf/test_converge.py -k no_color`
- [ ] In `_tofu` of `src/devops_cli/tf/converge.py`, give `run_subprocess` the argument list `[argv[0], "-no-color", *argv[1:]]` in place of `argv`, and update the docstring to say that the step runs with no color.
  Verification: `$ uv run pytest -n 4 tests/tf/test_converge.py`

## 2. Keep each OpenTofu error message and its address in a failed step (behavior)

- [ ] Add the module constant `TOFU_TWO_ERRORS` to `tests/tf/test_converge.py` with the captured output of OpenTofu v1.13.14 that `design.md` gives: two `Error: local-exec provisioner error` diagnostics, one with `  with terraform_data.one,` and one with `  with terraform_data.two,`. Add the test `test_a_failed_converge_step_keeps_both_error_messages_and_addresses` that sets `host.tofu_failure = "apply"` and `host.tofu_error = TOFU_TWO_ERRORS`, runs the command with the `run` fixture, and asserts that the message of the raised `TFConvergeError` holds `local-exec provisioner error`, `terraform_data.one` and `terraform_data.two`.
  Verification: `$ uv run pytest -n 4 tests/tf/test_converge.py -k both_error_messages`
- [ ] In `src/devops_cli/tf/converge.py`, add the module-level function `_diagnostic_detail(output: str) -> list[str]` and call it from `_tofu` in place of the slice of the last five lines, so a block that starts at an `Error:` line gives its message line and the `with` line of the address of that block, and the message line alone when the block has no `with` line. Join the lines of the result with ` | ` in the `detail` of `ERRORS.tf.converge_step_failed.format` as the code does now.
  Verification: `$ uv run pytest -n 4 tests/tf/test_converge.py`

## 3. Remove the escape sequences and the frame of the detail (behavior)

- [ ] Add the test `test_a_failed_converge_step_holds_no_ansi_escape_sequence` to `tests/tf/test_converge.py`, which sets `host.tofu_error` to the colored capture of `design.md` (`\x1b[31m│\x1b[0m \x1b[0m\x1b[1m\x1b[31mError: \x1b[0m\x1b[0m\x1b[1mlocal-exec provisioner error\x1b[0m` and the address line with its escape sequences), runs the command, and asserts that the message of the raised `TFConvergeError` holds `local-exec provisioner error`, `terraform_data.one` and no `\x1b` character.
  Verification: `$ uv run pytest -n 4 tests/tf/test_converge.py -k escape`
- [ ] In `_diagnostic_detail` of `src/devops_cli/tf/converge.py`, remove the ANSI escape sequences with one regular expression of the form `\x1b\[[0-9;]*[A-Za-z]` and remove the `│` frame character and the space after it at the start of each line before the scan for the `Error:` and `with` lines. Run the removal before the masking of `DevOpsCLIError` reads the text, which needs no call in `converge.py`.
  Verification: `$ uv run pytest -n 4 tests/tf/test_converge.py`

## 4. Keep the masking of the detail (behavior)

- [ ] Add the test `test_a_failed_converge_step_redacts_its_detail` to `tests/tf/test_converge.py`, which sets `host.tofu_error` to an output with an `Error:` line that holds a synthetic GitHub token and another `Error:` line that holds a URL with a user and a password, runs the command, and asserts that the message of the raised `TFConvergeError` holds the masked forms `<masked-github-token>` and `<masked-user>:<masked-password>`, and no part of the token value, of the user or of the password.
  Verification: `$ uv run pytest -n 4 tests/tf/test_converge.py -k redacts_its_detail`
- [ ] Confirm that the raised error keeps the masking with no call in `converge.py`: `DevOpsCLIError.__init__` at `src/devops_cli/exceptions/base.py:57-61` calls `mask_secrets()` on the message. Add a call of `mask_secrets` in `_diagnostic_detail` only when the test above reports a part of a value; with the masking of the constructor the test passes as it is.
  Verification: `$ uv run pytest -n 4 tests/tf/test_converge.py -k redacts_its_detail`

## 5. Keep the last five lines when the output holds no Error line (behavior)

- [ ] Add the test `test_a_failed_converge_step_with_no_error_line_keeps_the_last_five_lines` to `tests/tf/test_converge.py`, which sets `host.tofu_error` to eight lines of text with no `Error:` line, runs the command, and asserts that the message of the raised `TFConvergeError` holds the last five of those lines and no earlier line.
  Verification: `$ uv run pytest -n 4 tests/tf/test_converge.py -k last_five`
- [ ] In `_diagnostic_detail` of `src/devops_cli/tf/converge.py`, return the last five lines of the stripped output when the output holds no `Error:` line.
  Verification: `$ uv run pytest -n 4 tests/tf/test_converge.py`

## 6. Prove the whole file (checks)

- [ ] Run the static checks over the changed files:
  Verification: `$ uv run ruff check src/devops_cli/tf/converge.py tests/tf/test_converge.py`
- [ ] Run the type check over the changed files:
  Verification: `$ uv run mypy src/devops_cli/tf/converge.py tests/tf/test_converge.py`

## Workflow follow-up

- Pending an agent: after the merge, run `uv run pytest -n 4 tests/tf/test_converge.py` and post one comment on #12213 with the result; the file passes when the fix holds.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
