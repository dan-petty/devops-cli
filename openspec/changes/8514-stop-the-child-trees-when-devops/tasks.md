# Tasks

## 1. The child stop of the process seam

Kind: behavior.

- [ ] 1.1 Write the failing cases (a) and (d) of `tests/core/test_process_contract.py` over the `runner_instance` fixture. Case (a): a child through `run`, `run_async`, `spawn_sandbox` and `spawn_attached` and one through `spawn_detached`, then `stop_children(signal.SIGTERM)`, where the fake records SIGTERM for the four children and none for the detached child, and where the real sandbox and attached children end with return code -15 and the real detached child still runs. Case (d): `refuse_new_children()` and then each of the four seam methods, which raise `SubprocessError` and start nothing, and then `reset_child_stop()`, after which `run_subprocess` starts a child.
  - Verification: `$ uv run pytest -n 4 tests/core/test_process_contract.py`
- [ ] 1.2 Write the failing cases (b) and (c) of `tests/core/test_process_contract.py` for the real runner. Case (b): a worker thread runs `run_subprocess` on a real child while the test calls `stop_children(signal.SIGTERM)`, and the worker sees -15 or -9 and never 0. Case (c): a real child that ignores SIGTERM, started from `records_stop_signals` of `tests/support/hung_children.py` with `ESCAPED_GRANDCHILD`, where the child and the grandchild end after the stop grace and the log holds `term` and then `kill`. Mark each real-child case `live` as `#8401` does, and the tree walk `process_table`.
  - Verification: `$ uv run pytest -n 4 tests/core/test_process_contract.py`
- [ ] 1.3 Add to `src/devops_cli/core/process.py` the registry `_LIVE_CHILDREN`, `_CHILD_STOP_LOCK` and `_STOPPING`, the member `ProcessRunner.stop_children` and its `DefaultProcessRunner` implementation, the module functions `stop_children`, `refuse_new_children`, `reset_child_stop` and `require_child_start_allowed`, the record in `run`, `run_async`, `spawn_sandbox` and `spawn_attached` and none in `spawn_detached`, and the end check with `os.waitid(os.P_PID, pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)`. Add `DEFAULT_CHILD_STOP_GRACE_SECONDS = 6.0` to `src/devops_cli/config/defaults.py`, `ToolErrorMessages.child_start_refused` to `src/devops_cli/lang/en/errors.py`, `FakeChild`, the child record, `stop_children`, the refusal guard and the new lists of `reset()` to `tests/support/fakes/process.py`, and `reset_child_stop` to the `devops_cli.core.process` entry of `_PROCESS_STATE_RESETS` in `tests/conftest.py`.
  - Verification: `$ uv run pytest -n 4 tests/core/test_process_contract.py`
  - Verification: `$ uv run pytest -n 4 tests/core/test_process.py tests/invariants`
- [ ] 1.4 Regenerate the documentation for the new message, which adds no error code.
  - Verification: `$ uv run devops docs generate`

## 2. The SIGTERM export handler

Kind: behavior.

- [ ] 2.1 Write the failing case of `tests/telemetry/test_sigterm_export.py` on `process_fake`: call `SigtermExport(previous=signal.SIG_DFL)` directly with SIGTERM, with `signal.signal` and `signal.raise_signal` replaced by one recorder through `monkeypatch`, and assert that the fake records the stop of the live child before the recorder gets `raise_signal(SIGTERM)`, that the export reaches the `otlp` collector inside the deadline, and that a `SIG_IGN` or a callable `previous` records no stop and leaves a later `run_subprocess` call working.
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_sigterm_export.py`
- [ ] 2.2 Change `SigtermExport.__call__` in `src/devops_cli/telemetry/sigterm_export.py`: decide the stop from `self.previous` before a thread starts, call `refuse_new_children()` through the loaded `devops_cli.core.process` module when the previous handler is `SIG_DFL` or None, run the stop and the export on two daemon threads that share one deadline, and keep the branch of the previous handler as it is.
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_sigterm_export.py`

## 3. The attempt handler

Kind: behavior.

- [ ] 3.1 Write the failing case of `tests/roadmap/test_attempt_kill.py` on `process_fake`: a worker thread holds a live fake child from `spawn_sandbox`, SIGTERM arrives inside `sigterm_raises`, and the fake records SIGTERM for that child before `AttemptKilled` reaches the caller, while a `run_subprocess` call after the kill still starts a child.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_attempt_kill.py`
- [ ] 3.2 Change `_raise_killed` in `src/devops_cli/roadmap/attempt_kill.py` to set `SIG_DFL` first, then call `stop_children(signal.SIGTERM)` through the loaded `devops_cli.core.process` module, then raise, and keep `refuse_new_children()` off the attempt path.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_attempt_kill.py`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_prepare_ends.py tests/commands/test_roadmap_step_fix_checks.py`

## 4. The pydantic plugin list

Kind: behavior.

- [ ] 4.1 Write the failing case of `tests/core/test_plain_help.py`: `importlib.reload(devops_cli)` with `PYDANTIC_DISABLE_PLUGINS` set to `1`, `true`, `__all__`, `other`, `other,logfire-plugin` and to no value, and assert the value stays `1`, `true` and `__all__`, becomes `other,logfire-plugin` for `other`, stays `other,logfire-plugin` where it already names the plugin, and becomes `logfire-plugin` where it was absent.
  - Verification: `$ uv run pytest -n 4 tests/core/test_plain_help.py`
- [ ] 4.2 Fix the merge in `src/devops_cli/__init__.py` to keep `__all__`, `1` and `true` and to append `logfire-plugin` only when the value does not name it, and delete the copy of the merge in `src/devops_cli/entry.py`.
  - Verification: `$ uv run pytest -n 4 tests/core/test_plain_help.py`

## 5. Documents

Kind: documents.

- [ ] 5.1 Give the stop in the module docstrings of `src/devops_cli/telemetry/sigterm_export.py` and `src/devops_cli/roadmap/attempt_kill.py`, the reason and the bound of `DEFAULT_CHILD_STOP_GRACE_SECONDS` in its comment, one sentence on the SIGTERM stop in the process-group bullet of `ARCHITECTURE.md`, and one sentence on the child record and `stop_children` of `process_fake` in `docs/TESTING.md`.
  - Verification: `$ uv run devops docs check`

## 6. The proof of the change

Kind: other.

- [ ] 6.1 Run the proof suite of the issue and the lint of the repository.
  - Verification: `$ uv run pytest -n 4 tests/core tests/telemetry/test_sigterm_export.py tests/roadmap/test_attempt_kill.py tests/roadmap/stage/test_roadmap_stage_prepare_ends.py tests/commands/test_roadmap_step_fix_checks.py`
  - Verification: `$ uv run --no-sync ruff check . --select TID251`
  - Verification: `$ make lint`

## Workflow follow-up

- The devcontainer bootstrap (`src/devops_cli/commands/devcontainer.py:983`) moves to `spawn_detached` with the process seam issue #8510, so this change does not record it and adds no start for it.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
