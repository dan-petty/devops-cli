# Tasks

## Criteria

- A test: a fresh interpreter with `install_sigterm_export()` runs a child that ignores SIGTERM, gets SIGTERM, and ends; the child does not run after the interpreter ended.
- A test: in the same run, the private `TMPDIR` folder of the child does not exist after the interpreter ended.

## 1. The SIGTERM handler runs the stop itself

Kind: behavior.

- [x] 1.1 Add the failing fresh-interpreter tests to `tests/core/test_process_contract.py`: `test_a_child_that_ignores_sigterm_does_not_outlive_the_interpreter`, with one and with two SIGTERMs, and `test_a_sigterm_while_the_main_thread_changes_the_child_registry_still_stops_the_children`, parametrized over `_LIVE_CHILDREN` and `_PRIVATE_TMPDIRS` (the `SigtermExport` scenario of #9818). Add the in-process tests to `tests/telemetry/test_sigterm_export.py`: `test_the_handler_stops_the_children_on_the_main_thread_before_it_raises`, `test_a_fault_of_the_handler_still_ends_the_process_and_a_later_sigterm_stops_again` and `test_the_flush_of_the_export_ends_before_the_handler_stops_waiting_for_it`. Add the program of the first test to `tests/support/sigterm_children.py`. Give `test_sigterm_of_a_devops_process_removes_the_private_tmpdir_of_its_child` the standard-input handshake.
  - Verification: `$ uv run pytest -n 4 -q tests/telemetry/test_sigterm_export.py tests/core/test_process_contract.py`
- [x] 1.2 In `src/devops_cli/telemetry/sigterm_export.py`, add `_STOP_RUNNING`, run the stop in the handler between the start and the join of the export, and delete the thread `devops-child-stop` and the import of `DEFAULT_CHILD_STOP_GRACE_SECONDS`. Put the export start in the `try` block of the stop, and give the flush a deadline `_EXPORT_MARGIN_SECONDS` before the end of the join. Rewrite the module docstring and the docstring of `_stop_seam_children`.
  - Verification: `$ uv run pytest -n 4 -q tests/telemetry tests/core/test_process.py tests/core/test_process_contract.py tests/roadmap/test_attempt_kill.py tests/ai/mcp/test_mcp_http.py`

## 2. The documents say that a SIGTERM removes the folders

Kind: other.

- [x] 2.1 Delete the SIGTERM case of #9816 from the docstring of `CONST_CHILD_TMPDIR_PREFIX` in `src/devops_cli/config/constants.py`. In section 3 of `ARCHITECTURE.md`, say in "Private TMPDIR" that a SIGTERM ends the process only after the SIGKILL of each survivor and the removal of the folders, and say in "Process groups" that the SIGTERM stop runs in the handler.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
