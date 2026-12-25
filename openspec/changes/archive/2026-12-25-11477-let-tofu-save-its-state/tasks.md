# Tasks

## 1. The interrupt grace of the seam

Kind: behavior.

- [x] 1.1 Add the tests of one interrupt at a Ctrl+C and at a limit, of a second Ctrl+C, of a child that does not end, of a child on the terminal, of the stop of the process and of a child whose output nobody reads to `tests/core/test_process.py`. They fail before the change.
  - Verification: `$ uv run pytest -n 4 -q tests/core/test_process.py -k "grace or interrupt or block_its_output"`
- [x] 1.2 Add `interrupt_grace` to `run_subprocess`, to the stop of one child and to `stop_children`, and add it to `ProcessFake`.
  - Verification: `$ uv run pytest -n 4 -q tests/core/test_process.py tests/core/test_process_contract.py tests/telemetry/test_sigterm_export.py tests/roadmap/test_attempt_kill.py`

## 2. The commands that write the state

Kind: behavior.

- [x] 2.1 Add the tests of `tf_interrupt_grace`, of each command that writes the state, of the apply of `converge`, of the output after a stop and of the MCP call. They fail before the change.
  - Verification: `$ uv run pytest -n 4 -q tests/tf tests/commands/test_tf.py tests/ai/mcp/test_dispatcher_cancellation.py`
- [x] 2.2 Pass the grace from `_run_tofu`, from `converge` and from the dispatcher, and show the output after a stop.
  - Verification: `$ uv run pytest -n 4 -q tests/tf tests/commands/test_tf.py tests/commands/test_tf_dry_run.py tests/ai/mcp/test_dispatcher_cancellation.py`
- [x] 2.3 Write the option and the limits of the MCP call in `ARCHITECTURE.md`.
  - Verification: `$ grep -c interrupt_grace ARCHITECTURE.md`
