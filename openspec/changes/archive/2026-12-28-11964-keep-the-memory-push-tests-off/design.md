# Design

## Context

See `proposal.md` - Why. `_negotiated` wraps `avet_addresses` and `_ask` with `asyncio.timeout(DEFAULT_ROADMAP_BRAIN_CLIENT_TIMEOUT_SECONDS)` (`src/devops_cli/roadmap/brain_client.py:234-247`). The default is 10.0 s (`src/devops_cli/config/defaults.py:1228`), and the server budget is 8.0 s (`src/devops_cli/config/defaults.py:1214`). `tests/commands/test_brain_memory_push.py:105-112` runs the `devops` command of each tool call with `CliRunner().invoke` in the test process. Each tool call therefore takes the host load, and a call over 10 s becomes a `BrainEndpointUnavailableError` (`src/devops_cli/roadmap/brain_client.py:293-318`). The push then counts the remaining notes as `waiting` (`src/devops_cli/roadmap/brain_memory_push.py:491-511`).

`test_a_note_whose_entry_is_old_or_refused_is_named` calls `_counts()` at line 680, discards its result, and reads `_accepted()` at line 681. An outage leaves the store without entries, and line 682 raises `KeyError: 'About alpha'`.

`tests/commands/test_brain_memory_push.py:923-968` holds the three tests of the push `--max-seconds 50` limit. They use `slow` (`:897-914`), which shifts the `clock` fake of `tests/support/fakes/clock.py:110-126`; `_Push.is_over` reads `clock.monotonic` (`src/devops_cli/roadmap/brain_memory_push.py:414-417`). They do not test the brain client timeout, and the change does not touch them.

`tests/roadmap/test_brain_client.py:216-231` tests the client timeout with a `MockTransport` handler that sleeps 30 s and raises `AssertionError`. Without the timeout, the handler completes and `_send` maps the error to `BrainEndpointUnavailableError`; the case then passes (`1 passed in 40.55s`). This is the one existing test of the client limit in `tests/`, and it does not prove the limit.

## Goals / Non-Goals

**Goals:**

- Every test in `tests/commands/test_brain_memory_push.py` that does not check the brain client timeout has a 60 s client timeout for the test.
- `test_a_note_whose_entry_is_old_or_refused_is_named` fails on its first-push counts when the push ends in an outage.
- Removing the timeout check in `_negotiated` makes a test fail.
- The production timeout stays 10.0 s and the push limit tests keep their fake-clock limit.

**Non-Goals:**

- Change `src/devops_cli/roadmap/brain_client.py`, `src/devops_cli/config/defaults.py`, `src/devops_cli/roadmap/brain_memory_push.py` or the fake endpoint in a committed file.
- Change the 50 s limit of `--max-seconds` or its tests.
- Add a dependency, a pytest marker or a document.

## Decisions

### D1: Per-test fixture sets the client timeout to 60 s

In `tests/commands/test_brain_memory_push.py`, add `_CLIENT_TIMEOUT_SECONDS: Final = 60.0` beside the other module constants and an autouse fixture:

```python
@pytest.fixture(autouse=True)
def long_client_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    from devops_cli.roadmap import brain_client

    monkeypatch.setattr(
        brain_client, "DEFAULT_ROADMAP_BRAIN_CLIENT_TIMEOUT_SECONDS", _CLIENT_TIMEOUT_SECONDS
    )
```

`monkeypatch.setattr` sets the imported name in `brain_client`, which `_negotiated` reads at call time (`src/devops_cli/roadmap/brain_client.py:236`). `monkeypatch` restores 10.0 s at teardown, so no other test sees 60 s. 60 s is above the 10.5 s probe delay, gives room for a loaded host, and stays under the 600 s pytest-timeout hang bound (`pyproject.toml:309`). A call that takes longer than 60 s in-process is a fault. Existing tests patch the same constant the same way (`tests/commands/test_brain_memory_pull.py:362`, `tests/roadmap/test_brain_client.py:226`).

No test in `tests/commands/test_brain_memory_push.py` checks `DEFAULT_ROADMAP_BRAIN_CLIENT_TIMEOUT_SECONDS` or `time_out` today (`git grep -n -E "DEFAULT_ROADMAP_BRAIN_CLIENT_TIMEOUT_SECONDS|time_out" tests/commands/test_brain_memory_push.py` finds no match). A future test of the client timeout in this file sets its own value in the test body after the fixture runs, or lives in `tests/roadmap/test_brain_client.py`. The plan adds no marker for a case that does not exist.

### D2: First push asserts four created entries

Replace the bare `_counts()` call at `tests/commands/test_brain_memory_push.py:680` with `assert _counts() == {"created": 4}`. `_counts()` returns the non-zero fields of `PushResult.value()` (`src/devops_cli/roadmap/brain_memory_push.py:135-145`), so an outage shows `{"stopped": "The brain endpoint is unavailable (...)", "waiting": 4}` at the assertion. `_accepted()` and the `KeyError` line 682 then run only after the four entries exist. The probe with 10.5 s delay gave `{'stopped': ..., 'waiting': 4}` for the outage and `{"created": 4}` with the fixture.

### D3: The client timeout test records whether its silent handler completed

In `tests/roadmap/test_brain_client.py:216-231`, add `completed: list[bool] = []` before `silent`, append `True` after `await asyncio.sleep(30)` and before the `AssertionError`, and add `assert completed == []` after the `pytest.raises` block. With the `asyncio.timeout` check in `_negotiated`, the timeout cancels the handler at 0.05 s, so the append does not run. Without the check, the sleep ends, `_send` catches the library exception as `BrainEndpointUnavailableError`, `pytest.raises` passes, and the new assertion fails with `assert [True] == []`. This does not bound elapsed time from above, so it follows the no-elapsed-upper-bound rule of `docs/TESTING.md`; the failure path takes 30 s, under the 600 s hang bound. Probe values: `1 failed in 42.73s` with `asyncio.timeout(None)`, `2 passed, 41 deselected in 12.24s` with the check.

### D4: No marker, no production change, no skip_specs

A marker for timeout tests has no member in this file, and a change of the production default would alter `brain_client` behavior and `openspec/specs/project-brain/service/spec.md:342`. The `--max-seconds` tests stay as they are because they test a different limit through the clock fake; regardless of the client timeout they keep their 50 s stop. The spec delta is under `test-brain-memory-push` because test harness limits already live in capabilities (`openspec/specs/test-real-sleep-budget/spec.md`, `openspec/specs/test-http-contract/spec.md`); `skip_specs: true` would print an INFO line on `openspec validate --strict`.

## Rejected alternatives

- **Move a fake clock with freezegun.** ADR 0056 (`docs/adr/0056-tests-double-edges-and-ratchet-programs.md`) rejects freezegun because its frozen monotonic clock hangs asyncio and tenacity waits; the alternatives block of the issue body records the same verdict.
- **Move the time-machine clock that the suite already has.** `tests/support/fakes/clock.py:110-126` patches `clock_seam.monotonic` and `time.sleep` and leaves `asyncio.sleep` alone. `asyncio.timeout` reads the event loop clock (`asyncio.timeouts.Timeout`, `loop.time()`). Probe: `time_machine.travel(time.time(), tick=False)` then `shift(100)` moved `time.monotonic()` by 0.0019 s and `asyncio` loop time by 0.0004 s, so the deadline did not move. Moving it would need a patch of the loop time, outside the test fixture.
- **Raise `DEFAULT_ROADMAP_BRAIN_CLIENT_TIMEOUT_SECONDS` in production to 60 s.** It changes the limit of every workstation call (`src/devops_cli/config/defaults.py:1228`) and breaks the contract `openspec/specs/project-brain/service/spec.md:342` ("One call SHALL take at most 10 s", longer than the 8 s server budget). The issue asks for test isolation.
- **Add the first-push assertion without the longer timeout.** The 10.5 s probe still fails the other tests of the file (`test_a_security_word_holds_no_note_back` gave `{'stopped': ..., 'waiting': 1}`); the fix would only report one failure better.
- **Leave `test_a_server_that_never_answers_ends_at_the_limit_of_the_client` unchanged.** Probe with the `asyncio.timeout` in `_negotiated` removed gave `1 passed in 40.55s`, so no test would fail when the limit is gone.
- **Add a pytest marker for timeout tests now.** `git grep -n -E "DEFAULT_ROADMAP_BRAIN_CLIENT_TIMEOUT_SECONDS|time_out" tests/commands/test_brain_memory_push.py` finds no match; there is no test to mark, and a marker needs a `pyproject.toml` change.

## Risks / Trade-offs

- A hanging tool call in these tests now waits up to 60 s instead of 10 s. → The first failure stops the push and counts the rest as waiting, and the 600 s per-test hang bound (`pyproject.toml:309`) ends a stuck run. The value stays well above the 10.5 s probe.
- A future timeout test in this file could inherit the 60 s value. → Such a test sets its own value in the test body after the autouse fixture runs, or goes to `tests/roadmap/test_brain_client.py`; no timeout test exists in this file today.
- `test_a_server_that_never_answers_ends_at_the_limit_of_the_client` takes 30 s on its failure path when the check is gone. → The normal path still ends at 0.05 s, and the 30 s path is under the 600 s hang bound; it replaces a wrong pass.

## Open Questions

None.
