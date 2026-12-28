# Tasks

## 1. The daily and repair commands end with exit 75 and count one tempfail

Kind: behavior. Reads: `src/devops_cli/commands/roadmap_brain.py`, `src/devops_cli/roadmap/brain_upkeep.py`, `src/devops_cli/roadmap/brain_audit.py`, `src/devops_cli/valkey/client.py`, `src/devops_cli/exceptions/valkey.py`, `tests/commands/test_roadmap_brain.py`. Changes: `tests/commands/test_roadmap_brain.py`, `src/devops_cli/commands/roadmap_brain.py`.

- [x] 1.1 Write the failing tests first in `tests/commands/test_roadmap_brain.py` (design D1, D4). In `test_brain_repair_valkey_refused_exits_75` (line 415), `test_brain_valkey_refused_counts_tempfail_and_keeps_the_success_gauge` (line 431) and any other test of this file that patches `open_brain_tiers`, replace the local import `from valkey.exceptions import ConnectionError as ValkeyConnectionError` with `from devops_cli.exceptions.valkey import ValkeyConnectionError`. Add `test_brain_daily_valkey_timeout_exits_75`, which patches `brain_upkeep.open_brain_tiers` with a function that raises `devops_cli.exceptions.valkey.ValkeyTimeoutError("timed out")` and asserts that `devops roadmap brain daily --all-scopes --confirm` ends with exit code `CONST_EXIT_TEMPFAIL`. Add `test_brain_repair_valkey_refused_counts_tempfail`, which patches `brain_upkeep.open_brain_tiers` with a function that raises `devops_cli.exceptions.valkey.ValkeyConnectionError("connection refused")`, runs `devops roadmap brain repair --repo acme/widgets --confirm` with the `otlp` fixture, and asserts that the exit code is `CONST_EXIT_TEMPFAIL` and that the series `BRAIN_TASK_RUNS_TOTAL` with the attributes `task=repair` and `result=tempfail` holds 1. On the base tree these tests fail: the handlers at `src/devops_cli/commands/roadmap_brain.py:79` and `:215` catch `valkey.exceptions.ValkeyError` only, so the command ends with exit 1 and the counter holds no `tempfail` point.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_brain.py` (fails before 1.2, passes after)
- [x] 1.2 Replace the import at line 12 of `src/devops_cli/commands/roadmap_brain.py`, `from valkey.exceptions import ValkeyError`, with `from devops_cli.exceptions.valkey import ValkeyError`, in the alphabetical place of the `devops_cli` imports. Keep the two handlers at lines 79 and 215, their message text, the call of `prime_brain_task_series` with `start_gauges=False`, the call of `record_task_metrics(task, "tempfail")` and the exit with `CONST_EXIT_TEMPFAIL` as they are (design D1). Change no other line of the file.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_brain.py`
  - Verification: `$ uv run ruff check src/devops_cli/commands/roadmap_brain.py`
  - Verification: `$ uv run mypy src/devops_cli/commands/roadmap_brain.py`

## 2. The five brain modules catch the project error

Kind: behavior. Reads: `src/devops_cli/roadmap/brain_audit.py`, `src/devops_cli/roadmap/brain_jobdigest.py`, `src/devops_cli/roadmap/brain_upkeep.py`, `src/devops_cli/roadmap/consolidate.py`, `src/devops_cli/roadmap/phases/brain.py`, `tests/roadmap/test_brain_jobdigest.py`, `tests/roadmap/test_brain_upkeep_helpers.py`, `tests/roadmap/test_roadmap_brain_daily.py`, `tests/roadmap/test_roadmap_consolidate.py`, `tests/roadmap/phases/test_roadmap_phase_brain.py`. Changes: those 5 test files and those 5 source files.

- [x] 2.1 Write the failing tests first (design D1, D2, D3). Replace each test import of the library class with the project class of `devops_cli.exceptions.valkey`: `tests/roadmap/test_brain_jobdigest.py:441` (`ConnectionError` of `valkey.exceptions`, used by `_Stopped.set` of `test_a_store_that_stops_gives_a_store_error`), `tests/roadmap/test_brain_upkeep_helpers.py:11` (used by `_Client(error=...)` at line 91 and by `refuse` at line 103), `tests/roadmap/test_roadmap_brain_daily.py:12` (lines 460, 463 and 652) and `tests/roadmap/test_roadmap_consolidate.py:15` (the `BrokenTier` double at line 799 and 803). Add two tests. In `tests/roadmap/test_brain_upkeep_helpers.py`, add `test_scan_keys_that_gives_no_step_raises_the_project_error`: a tier whose `scan` returns `None` makes `brain_audit.scan_keys(tier, "roadmap:v1:brain-*:*")` raise `devops_cli.exceptions.valkey.ValkeyError`. In `tests/roadmap/phases/test_roadmap_phase_brain.py`, add `test_the_store_errors_hold_the_project_error`: `devops_cli.roadmap.phases.brain._STORE_ERRORS` holds `devops_cli.exceptions.valkey.ValkeyError`, `DevOpsCLIError` and `OSError`, and does not hold `valkey.exceptions.ValkeyError`. On the base tree every changed test and both new tests fail: the handlers catch the library class, so each raised project error leaves the call, and `_STORE_ERRORS` names the library class.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_brain_jobdigest.py tests/roadmap/test_brain_upkeep_helpers.py tests/roadmap/test_roadmap_brain_daily.py tests/roadmap/test_roadmap_consolidate.py tests/roadmap/phases/test_roadmap_phase_brain.py` (fails before 2.2, passes after)
- [x] 2.2 Replace the import in each of the five modules with `from devops_cli.exceptions.valkey import ValkeyError`: `src/devops_cli/roadmap/brain_audit.py:14`, `src/devops_cli/roadmap/brain_jobdigest.py:22`, `src/devops_cli/roadmap/brain_upkeep.py:20`, `src/devops_cli/roadmap/consolidate.py:43` and `src/devops_cli/roadmap/phases/brain.py:35`. Change no handler text and no other line. The `raise ValkeyError("scan failed while reading brain keys")` at `src/devops_cli/roadmap/brain_audit.py:194` and the tuple `_STORE_ERRORS` at `src/devops_cli/roadmap/phases/brain.py:79` then name the project class (design D2, D3). Keep the docstring of `open_brain_tiers` at `src/devops_cli/roadmap/brain_upkeep.py:79`, which names the class without the module of the import.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_brain_jobdigest.py tests/roadmap/test_brain_upkeep_helpers.py tests/roadmap/test_roadmap_brain_daily.py tests/roadmap/test_roadmap_consolidate.py tests/roadmap/phases/test_roadmap_phase_brain.py`
  - Verification: `$ uv run ruff check src/devops_cli/roadmap/brain_audit.py src/devops_cli/roadmap/brain_jobdigest.py src/devops_cli/roadmap/brain_upkeep.py src/devops_cli/roadmap/consolidate.py src/devops_cli/roadmap/phases/brain.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/brain_audit.py src/devops_cli/roadmap/brain_jobdigest.py src/devops_cli/roadmap/brain_upkeep.py src/devops_cli/roadmap/consolidate.py src/devops_cli/roadmap/phases/brain.py`
  - Verification: `! git grep -n "from valkey.exceptions import ValkeyError" src/devops_cli/roadmap src/devops_cli/commands/roadmap_brain.py`

## 3. Regenerate the generated documents

Kind: documents. Reads: `docs/CLI_REFERENCE.md`. Changes: the generated documents that `devops docs generate` writes.

- [x] 3.1 Run `devops docs generate` after task 1.2 and task 2.2, and commit the documents that it writes, if any. The change names no new command, option or message text, so the command is expected to write none.
  - Verification: `$ uv run devops docs check`

## 4. Whole-tree checks of the changed code

Kind: other. Reads: none beyond the files of groups 1 and 2. Changes: none.

- [x] 4.1 Run the tests of the brain commands, the roadmap modules and the phases, and the static checks that the gate runs on the six changed source files.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_brain.py tests/roadmap/test_brain_jobdigest.py tests/roadmap/test_brain_upkeep_helpers.py tests/roadmap/test_roadmap_brain_daily.py tests/roadmap/test_roadmap_consolidate.py tests/roadmap/phases/test_roadmap_phase_brain.py tests/roadmap/test_brain_durable.py`
  - Verification: `$ uv run pre-commit run openspec-validate --all-files`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 12048-end-a-brain-run-with-exit` after every task is ticked and the checks pass, so the delta writes the three requirements into `openspec/specs/project-brain/upkeep/spec.md`.
- Pending an agent: after the release that holds the fix is live, run the cluster drill of #12047 for both stores: start one pod with the container, the labels and the environment of the WorkflowTemplate `roadmap-brain` and the variable `DEVOPS_CLI_VALKEY_URL=valkey://192.0.2.1:6379/0`, read its exit code with `kubectl -n devops get pod <pod> -o jsonpath='{.status.containerStatuses[0].state.terminated.exitCode}'`, then start a second pod in the same way with `DEVOPS_CLI_ROADMAP_STATE_URL=valkey://192.0.2.1:6379/0` and read its exit code, and post in one comment on #12047 that both pods end with exit code 75 within 61 s and that the cache-store run added 1 to `devops_cli_brain_task_runs_total{result="tempfail"}`.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
