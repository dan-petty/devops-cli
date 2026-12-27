# Tasks

## 1. Give each contract request a long time limit

Kind: other (test-only edit). Reads: `tests/http/test_entry_contract.py`, `src/devops_cli/http/entry.py`, `src/devops_cli/http/client.py`, `src/devops_cli/config/defaults.py`. Changes: `tests/http/test_entry_contract.py`.

- [x] 1.1 In `tests/http/test_entry_contract.py`, add `_REQUEST_TIMEOUT_SECONDS = 30.0` beside `_READ_TIMEOUT_SECONDS`. In `_send`, replace `client_options: dict[str, Any] = {"read_timeout": _READ_TIMEOUT_SECONDS}` with `client_options: dict[str, Any] = {}`, add the keyword-only parameter `read_timeout: float | None = None` beside `level`, and set the per-request limit with `options.setdefault("timeout", httpx2.Timeout(connect=_REQUEST_TIMEOUT_SECONDS, read=_REQUEST_TIMEOUT_SECONDS if read_timeout is None else read_timeout, write=_REQUEST_TIMEOUT_SECONDS, pool=_REQUEST_TIMEOUT_SECONDS))`. Keep the `max_redirects` handoff to the client as it is. Change no product file and no other test file. Leave `_HOLD_SECONDS` at 2.0.
  - Verification: `$ uv run pytest tests/http/test_entry_contract.py -q -n 0 --snapshot-warn-unused` (28 passed)
- [x] 1.2 In `test_a_response_that_does_not_come_is_an_httpx2_read_timeout`, pass the short read limit on the one call: `_send(kind, "GET", peer.url("/slow"), read_timeout=_READ_TIMEOUT_SECONDS)`. No other call sets `read_timeout`. Its connect limit stays `_REQUEST_TIMEOUT_SECONDS`.
  - Verification: `$ uv run pytest tests/http/test_entry_contract.py::test_a_response_that_does_not_come_is_an_httpx2_read_timeout -q -n 0 --snapshot-warn-unused` (4 passed)
  - Verification: `$ git grep -n "read_timeout=" tests/http/test_entry_contract.py` (two matches: the parameter in `_send` and the one call in the read-timeout case)
- [x] 1.3 Check the module docstring of the file (`:1-8`). It says that every case finishes well under 1 s, which stays true; add one sentence only if the text would otherwise be wrong (each request carries a 30 s limit, and only the read-limit case carries the 0.2 s read limit). Do not edit a document.

## 2. Prove the time limits

Kind: other (two temporary edits to `tests/http/test_entry_contract.py`, each reverted). Reads: `tests/conftest.py:888-988`, `tests/support/sleep_budget.py:30`. Changes: `tests/http/test_entry_contract.py` (reverted).

- [x] 2.1 Slow-handler probe. Add the line `threading.Event().wait(0.3)` in `_Handler.do_GET` directly after `self.server.received.append(...)` (`:41`), so the server answers and records after a 0.3 s delay. Do not use `time.sleep`: the audit hook charges it and `refuse_real_sleeps` fails every real-side case (`real sleep of 0.30 s exceeded 0.25 s budget`, `tests/conftest.py:983-988`). Run the file and expect 28 passed (the base fails 8 of 28 with `httpx2.ReadTimeout`). Revert the probe line and commit nothing of it.
  - Verification: `$ uv run pytest tests/http/test_entry_contract.py -q -n 0 --snapshot-warn-unused` (28 passed with the probe line present; repeat after the revert)
  - Verification: `$ ! git grep -n "threading.Event().wait(0.3)" tests/http/test_entry_contract.py`
- [x] 2.2 Read-limit probe. Temporarily remove `read_timeout=_READ_TIMEOUT_SECONDS` from the call in `test_a_response_that_does_not_come_is_an_httpx2_read_timeout`. Run that case and expect 2 failed, 2 passed: `real-sync` and `real-async` fail with `httpx2.RemoteProtocolError` because the held server closes with no answer after 2 s. Revert the edit.
  - Verification: `$ uv run pytest tests/http/test_entry_contract.py::test_a_response_that_does_not_come_is_an_httpx2_read_timeout -q -n 0 --snapshot-warn-unused` (4 passed after the revert)
- [x] 2.3 Timing check. Run the file with `--durations=0` and add the durations of the cases. The sum must stay under 5 s; the plan host gave 2.49 s before the change. The total line of pytest holds about 4 s of collection of the repository conftest and is not the measure of the cases.
  - Verification: `$ uv run pytest tests/http/test_entry_contract.py -q -n 0 --snapshot-warn-unused --durations=0` (28 passed, sum of durations under 5 s)

## 3. Run the checks of the repository

Kind: other. Reads: `.pre-commit-config.yaml`. Changes: none.

- [x] 3.1 Lint the changed file. `mypy` covers `src` only (`.pre-commit-config.yaml:342-348`), so it has no part here.
  - Verification: `$ uv run ruff check tests/http/test_entry_contract.py && uv run ruff format --check tests/http/test_entry_contract.py`
- [x] 3.2 Validate this change folder. The command prints one `valid` line and no INFO line.
  - Verification: `$ uv run devops openspec validate 11963-keep-the-http-contract-tests-off --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 11963-keep-the-http-contract-tests-off` after every task is ticked and the checks pass. The archive writes `openspec/specs/test-http-contract/spec.md`.
- Pending an agent: on `main` after the merge, run `uv run pytest tests/http/test_entry_contract.py -q -n 0 --snapshot-warn-unused --durations=0` and post in one comment on #11963 the pass count (28) and the sum of the per-case durations. It should stay under 5 s.
