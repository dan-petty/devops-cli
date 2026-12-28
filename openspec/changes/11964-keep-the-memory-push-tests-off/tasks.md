# Tasks

## 1. Keep the memory push tests off the real client timeout

Kind: other (test-only edit). Reads: `tests/commands/test_brain_memory_push.py`, `src/devops_cli/roadmap/brain_client.py:236`, `src/devops_cli/config/defaults.py:1228`, `tests/roadmap/test_brain_client.py:216-243`. Changes: `tests/commands/test_brain_memory_push.py`, `tests/roadmap/test_brain_client.py`.

- [ ] 1.1 In `tests/commands/test_brain_memory_push.py`, add `_CLIENT_TIMEOUT_SECONDS: Final = 60.0` beside the other module constants and add the autouse `long_client_timeout(monkeypatch: pytest.MonkeyPatch) -> None` fixture that imports `devops_cli.roadmap.brain_client` and calls `monkeypatch.setattr(brain_client, "DEFAULT_ROADMAP_BRAIN_CLIENT_TIMEOUT_SECONDS", _CLIENT_TIMEOUT_SECONDS)`. Do not change `src/devops_cli/config/defaults.py` or `src/devops_cli/roadmap/brain_client.py`. Add no pytest marker.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_brain_memory_push.py` (85 passed)
  - Verification: `$ git grep -n "_CLIENT_TIMEOUT_SECONDS" tests/commands/test_brain_memory_push.py` (two matches: the constant and the fixture)
- [ ] 1.2 In `test_a_note_whose_entry_is_old_or_refused_is_named`, replace the bare call `_counts()` at line 680 with `assert _counts() == {"created": 4}` before `entries = _accepted()`.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_brain_memory_push.py::test_a_note_whose_entry_is_old_or_refused_is_named` (1 passed)
- [ ] 1.3 In `tests/roadmap/test_brain_client.py::test_a_server_that_never_answers_ends_at_the_limit_of_the_client`, add `completed: list[bool] = []`, append `True` after `await asyncio.sleep(30)` and before the `AssertionError`, and add `assert completed == []` after the `pytest.raises` block. Keep the 0.05 s patch and the 30 s sleep.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_client.py -k "limit"` (2 passed, 41 deselected)

## 2. Prove the delay and the limit probes

Kind: other (three temporary edits to test and source files, each reverted). Reads: `tests/commands/test_brain_memory_push.py:105-112,897-968`, `src/devops_cli/roadmap/brain_client.py:236`, `src/devops_cli/roadmap/brain_memory_push.py:414-417`, `tests/roadmap/test_brain_client.py:216-243`. Changes: none in the final tree.

- [ ] 2.1 Slow-endpoint probe. Add `threading.Event().wait(10.5)` at the start of `on_the_server` in the `endpoint` fixture of `tests/commands/test_brain_memory_push.py` (line 105). Do not use `time.sleep`, which the real-sleep floor charges (`tests/conftest.py`). On the base without the change the two cases fail (`2 failed, 83 deselected in 34.14s`: an outage with `waiting: 1` and `KeyError: 'About alpha'`); with the change they pass (`2 passed in 96.04s`). Revert the line and commit nothing of it.
  - Verification: `$ uv run pytest -n 2 tests/commands/test_brain_memory_push.py::test_a_security_word_holds_no_note_back tests/commands/test_brain_memory_push.py::test_a_note_whose_entry_is_old_or_refused_is_named` (2 passed with the probe; repeat after the revert)
  - Verification: `$ ! git grep -n "threading.Event().wait(10.5)" tests/commands/test_brain_memory_push.py`
- [ ] 2.2 Client-timeout probe. Temporarily disable the timeout check in `_negotiated` of `src/devops_cli/roadmap/brain_client.py:236` (replace `asyncio.timeout(DEFAULT_ROADMAP_BRAIN_CLIENT_TIMEOUT_SECONDS)` with `asyncio.timeout(None)` and keep the block). Run the client limit case and expect 1 failed on `assert completed == []` after the 30 s sleep (measured `1 failed in 42.73s`). Revert the edit; the two limit cases pass (measured `2 passed, 41 deselected in 12.24s`).
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_client.py::test_a_server_that_never_answers_ends_at_the_limit_of_the_client` (1 failed with the probe; 1 passed after the revert)
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_client.py -k "limit"` (2 passed)
- [ ] 2.3 Push-limit probe. Temporarily change `_Push.is_over` in `src/devops_cli/roadmap/brain_memory_push.py:417` to `return False`, run the two tests of the `--max-seconds` limit, and expect 2 failed. Revert the edit and expect 2 passed. This shows the 60 s client-timeout fixture did not weaken the tests of the push limit.
  - Verification: `$ uv run pytest -n 2 tests/commands/test_brain_memory_push.py -k "push_with_a_limit or limit_that_the_list"` (2 failed with the probe; 2 passed after the revert)

## 3. Run the checks of the repository

Kind: other. Reads: `.pre-commit-config.yaml`. Changes: none.

- [ ] 3.1 Lint the two changed test files. `mypy` covers `src` only (`.pre-commit-config.yaml:342-348`), so it has no part here.
  - Verification: `$ uv run ruff check tests/commands/test_brain_memory_push.py tests/roadmap/test_brain_client.py && uv run ruff format --check tests/commands/test_brain_memory_push.py tests/roadmap/test_brain_client.py`
- [ ] 3.2 Validate this change folder. The command prints one `valid` line and no INFO line.
  - Verification: `$ uv run devops openspec validate 11964-keep-the-memory-push-tests-off --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 11964-keep-the-memory-push-tests-off` after every task is ticked and the checks pass. The archive writes `openspec/specs/test-brain-memory-push/spec.md`.
- Pending an agent: on `main` after the merge, run `uv run pytest -n 4 tests/commands/test_brain_memory_push.py tests/roadmap/test_brain_client.py -q` and post in one comment on #11964 the pass counts of the two files (85 and 43) and any failure.
