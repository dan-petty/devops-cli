# Tasks

## 1. The handler defers while `main.py` counts

Kind: behavior. Reads: `src/devops_cli/telemetry/sigterm_export.py`, `src/devops_cli/main.py`, `tests/telemetry/test_sigterm_export.py`. Changes: the same three files.

- [ ] 1.1 Write the four failing cases in `tests/telemetry/test_sigterm_export.py`:
  - `test_a_sigterm_after_claim_still_counts_the_command_once` wraps `sigterm_export.claim_command_exit` to call the real function and then `SigtermExport(previous=signal.SIG_DFL)(signal.SIGTERM, None)`, runs `cli("stub", "succeed")` through the `failing_stub_commands` fixture, and uses the `signal_recorder` fixture. It replaces `signal.raise_signal` with a function that copies `otlp.received(OtlpSignal.METRICS)` and then calls `signal_recorder.raise_signal`. It asserts one `devops_cli_command_total` point with `{"command": "stub", "status": "ok"}`, one `devops_cli_command_duration_seconds` observation for `stub`, the span `cli.stub` with `cli.status` set to `terminated`, and both points in the stop copy.
  - `test_a_sigterm_between_emits_still_counts_the_command_once` wraps `devops_cli.telemetry.instruments.emit` to send the handler after the real `COMMAND_TOTAL` emit returns, runs the same command, and copies the payloads at the stop in the same way. It asserts one total point, one duration observation, and both points in the stop copy.
  - `test_a_sigterm_before_claim_counts_the_terminated_command_once` runs `cli("stub", "terminate")` through the `stub_commands` fixture and asserts one total point with `status="terminated"`, one duration observation, and `command_exit_recorded()` false.
  - `test_a_later_sigterm_adds_no_second_count` wraps `sigterm_export.clear_command_in_flight` to call `run_deferred_sigterm()` and then send `SigtermExport(previous=signal.SIG_DFL)(signal.SIGTERM, None)` before the real clear. It runs `cli("stub", "succeed")` and asserts one total point, one duration observation, no second point, and the normal stop path (`signal.signal` then `signal.raise_signal`).
  - The first two cases fail on `origin/main`: the stop copy holds no total point, or one total point and no duration observation. The third documents the unchanged before-claim count, and the fourth imports the new `run_deferred_sigterm()`.
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_sigterm_export.py -k "sigterm_after_claim or sigterm_between_emits or sigterm_before_claim or later_sigterm"`
- [ ] 1.2 In `src/devops_cli/telemetry/sigterm_export.py`, add `_DEFER_SIGTERM` and `_PENDING_SIGTERM` beside the command flags. Make `claim_command_exit()` set `_DEFER_SIGTERM = True` before the read and the write of the claim, with no call or loop between them. Make `SigtermExport.__call__` store `(self, signum, frame)` in `_PENDING_SIGTERM` and return when `stop and _DEFER_SIGTERM`. Add `run_deferred_sigterm()`, which sets `_DEFER_SIGTERM = False`, clears and runs the pending handler, and add it to `__all__`. Reset the flag and the pending slot in `record_command_in_flight()`, `clear_command_in_flight()` and `uninstall_sigterm_export()`. Update the module docstring to describe the deferral and remove the sentence that says the command is left with no count. In `src/devops_cli/main.py`, make `_record_command_exit` import `run_deferred_sigterm` and call it in a `finally` block after the two `emit` calls, also when `claim_command_exit()` returns false or an `emit` raises.
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_sigterm_export.py`
- [ ] 1.3 Run the whole file five times in a row, so a race in the deferral shows.
  - Verification: `$ for i in 1 2 3 4 5; do uv run pytest tests/telemetry/test_sigterm_export.py || break; done`

## 2. Checks

Kind: other. Reads: `openspec/changes/9487-count-a-command-when-sigterm-follows/specs/command-telemetry/spec.md`, `openspec/specs/command-telemetry/spec.md`. Changes: none.

- [ ] 2.1 Check the delta and the main requirement against the implemented behavior, then validate the change strictly.
  - Verification: `$ openspec validate 9487-count-a-command-when-sigterm-follows --strict`
- [ ] 2.2 Check the documents against the tree.
  - Verification: `$ uv run devops docs check`
- [ ] 2.3 Run the repository lint target.
  - Verification: `$ make lint`

## Workflow follow-up

- Archive the change after every task is ticked: `uv run devops openspec archive 9487-count-a-command-when-sigterm-follows`.
- Pending an agent: run `uv run pytest -n 4 tests/telemetry/test_sigterm_export.py -k "sigterm_after_claim or sigterm_between_emits or sigterm_before_claim or later_sigterm"` on the merged `main` and post in one comment on #9487 that the command passes.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
