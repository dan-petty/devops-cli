# Proposal: #11964

## Why

`tests/commands/test_brain_memory_push.py` can fail on a loaded host when the code has no fault. The `endpoint` fixture runs each tool command of the fake endpoint with `CliRunner().invoke` in the same process (`tests/commands/test_brain_memory_push.py:105-112`). Each call goes through `_negotiated`, which ends at `asyncio.timeout(DEFAULT_ROADMAP_BRAIN_CLIENT_TIMEOUT_SECONDS)` (`src/devops_cli/roadmap/brain_client.py:236`), a limit of 10.0 s (`src/devops_cli/config/defaults.py:1228`). Above 10 s, the push counts an outage and sends no more notes. `test_a_note_whose_entry_is_old_or_refused_is_named` also discards the counts of its first push (`tests/commands/test_brain_memory_push.py:680`), so an outage then names a missing entry with `KeyError: 'About alpha'` instead of the outage.

## What Changes

- In `tests/commands/test_brain_memory_push.py`, add `_CLIENT_TIMEOUT_SECONDS = 60.0` and an autouse fixture that monkeypatches `brain_client.DEFAULT_ROADMAP_BRAIN_CLIENT_TIMEOUT_SECONDS` to that value for each test. `monkeypatch` restores the value after the test. The production default stays 10.0 s, and the tests of the push `--max-seconds` limit stay as they are.
- In `test_a_note_whose_entry_is_old_or_refused_is_named`, assert `_counts() == {"created": 4}` for the first push before `_accepted()` reads the entries.
- In `tests/roadmap/test_brain_client.py`, make `test_a_server_that_never_answers_ends_at_the_limit_of_the_client` record whether its silent response finished after the 30 s sleep and assert that it did not. Without this check the case passes when the `asyncio.timeout` in `_negotiated` is removed: measured `1 passed in 40.55s` with the timeout wrapper removed.
- No production code, document, setting, manifest or dependency changes. The push time-limit tests at `tests/commands/test_brain_memory_push.py:923-968` keep their own fake-clock limit of 50 s.
- Fits one pull request.

The repository records the time limits of test harnesses in capabilities (`openspec/specs/test-real-sleep-budget/spec.md`, `openspec/specs/test-http-contract/spec.md`), so this change adds the capability `test-brain-memory-push`. The rules of `openspec/config.yaml` say that a test-only change sets `skip_specs: true`, but `openspec validate --strict` then prints an INFO line, which this job refuses. The change has no consumer-observable behavior change, and the spec delta holds only the test-harness requirements.

## Capabilities

### New Capabilities

- `test-brain-memory-push`: the client timeout of the memory push tests that do not check the limit, the first-push count check of the old or refused entry test, and the proof that the client timeout check still fails a test when removed.

### Modified Capabilities

None.

## Impact

- Changed: `tests/commands/test_brain_memory_push.py`, `tests/roadmap/test_brain_client.py`; added capability `openspec/specs/test-brain-memory-push/spec.md` on archive.
- Unchanged: every file under `src/devops_cli/`, `DEFAULT_ROADMAP_BRAIN_CLIENT_TIMEOUT_SECONDS` (10.0 s), `DEFAULT_ROADMAP_BRAIN_SERVER_BUDGET_SECONDS` (8.0 s), the fake endpoint, the documents.
- No new dependency, setting, manifest or network egress. Collection gives 85 test cases in `tests/commands/test_brain_memory_push.py` and 43 test cases in `tests/roadmap/test_brain_client.py`; no test case in the memory push file checks the client timeout.

## Feasibility

**Premise verdict:** holds

- `src/devops_cli/roadmap/brain_client.py:236` has `async with asyncio.timeout(DEFAULT_ROADMAP_BRAIN_CLIENT_TIMEOUT_SECONDS):` around `_ask`, and the default is `10.0` (`src/devops_cli/config/defaults.py:1228`). The `endpoint` fixture of `tests/commands/test_brain_memory_push.py:105-112` calls `CliRunner().invoke(app, ...)` in the same process, so host load adds to each call.
- Base run on this checkout: `uv run pytest -q -n 4 tests/commands/test_brain_memory_push.py -k "old_or_refused or security_word" --no-header --disable-warnings` gives `2 passed in 38.62s`.
- Probe with `threading.Event().wait(10.5)` at the start of `on_the_server` in the `endpoint` fixture (`tests/commands/test_brain_memory_push.py:105`): `uv run pytest -q -n 0 tests/commands/test_brain_memory_push.py -k "old_or_refused or security_word" --no-header --disable-warnings` gives `2 failed, 83 deselected in 34.14s`. `test_a_security_word_holds_no_note_back` fails with `{'stopped': 'The brain endpoint is unavailable (CancelledError)...', 'waiting': 1}` where it expects `{'created': 1}`. `test_a_note_whose_entry_is_old_or_refused_is_named` fails with `KeyError: 'About alpha'` at line 682.
- Probe with the same 10.5 s delay and the change applied in a temporary edit (60 s fixture and `assert _counts() == {"created": 4}`): `uv run pytest -q -n 2 tests/commands/test_brain_memory_push.py -k "old_or_refused or security_word" --no-header --disable-warnings` gives `2 passed in 96.04s`.
- Neither `DEFAULT_ROADMAP_BRAIN_CLIENT_TIMEOUT_SECONDS` nor `time_out` appears in `tests/commands/test_brain_memory_push.py` (`git grep -n -E "DEFAULT_ROADMAP_BRAIN_CLIENT_TIMEOUT_SECONDS|time_out" tests/commands/test_brain_memory_push.py` finds no match). The file has no test of the 10 s client timeout; the only limit tests in the file use the fake clock for `--max-seconds` 50 (`tests/commands/test_brain_memory_push.py:923-968`). The client timeout tests are at `tests/roadmap/test_brain_client.py:216-243`.
- The existing client limit test does not fail when the timeout check is removed: with the `asyncio.timeout` wrapper removed from `_negotiated`, `uv run pytest -q -n 0 tests/roadmap/test_brain_client.py::test_a_server_that_never_answers_ends_at_the_limit_of_the_client --no-header --disable-warnings` gives `1 passed in 40.55s`. The silent handler raises `AssertionError` after 30 s, and `_send` maps the library error to `BrainEndpointUnavailableError`. The change adds `completed` and `assert completed == []` to that case. With the timeout disabled the probe gives `1 failed in 42.73s` on `assert [True] == []`; with the timeout restored the two limit cases give `2 passed, 41 deselected in 12.24s`.

## Existing Tool Considered

The alternatives block in the issue body gives freezegun the verdict rejected by ADR 0056 (`docs/adr/0056-tests-double-edges-and-ratchet-programs.md`): its frozen monotonic clock hangs asyncio and tenacity waits. The repository uses time-machine (`tests/support/fakes/clock.py:111-126`), but it moves only the wall clock and the seam reading: `time_machine.travel(..., tick=False)` with `shift(100)` in a probe moved `time.monotonic()` by 0.0019 s and `asyncio` loop time by 0.0004 s, so it does not move the `asyncio.timeout` deadline. No open tool edits one test fixture and one assertion. Cost to build and keep: about 1,000 tokens and 10 minutes, for one fixture, one assertion and one completion flag. Internal code deleted: none; no file under `src/` changes.
