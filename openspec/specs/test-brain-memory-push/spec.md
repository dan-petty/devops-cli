# test-brain-memory-push Specification

## Purpose

How the memory push command tests (`tests/commands/test_brain_memory_push.py`) keep off the real 10 s brain client timeout when they check no time limit, how the old or refused entry test checks its first push counts, and how the client timeout test proves that the timeout check is still in force.

## Requirements

### Requirement: Non-timeout memory push tests use a longer client timeout

Every test in `tests/commands/test_brain_memory_push.py` that does not check the brain client timeout SHALL set `DEFAULT_ROADMAP_BRAIN_CLIENT_TIMEOUT_SECONDS` to 60 s for that test through a fixture, and the production default SHALL stay 10.0 s. `monkeypatch` SHALL restore the value after the test.

#### Scenario: The fake endpoint answers after 10.5 s

- **WHEN** `on_the_server` of the `endpoint` fixture in `tests/commands/test_brain_memory_push.py` waits 10.5 s before it invokes the command, and `uv run pytest -n 0 tests/commands/test_brain_memory_push.py::test_a_security_word_holds_no_note_back tests/commands/test_brain_memory_push.py::test_a_note_whose_entry_is_old_or_refused_is_named` runs
- **THEN** both cases pass, `test_a_note_whose_entry_is_old_or_refused_is_named` sees `created: 4` on its first push, and neither case fails with a client timeout outage

#### Scenario: The production limit stays 10 s

- **WHEN** `uv run pytest -n 0 tests/roadmap/test_brain_client.py -k "limit"` runs
- **THEN** the two limit cases pass, and `test_the_client_limit_is_longer_than_the_budget_of_the_server` reads `DEFAULT_ROADMAP_BRAIN_CLIENT_TIMEOUT_SECONDS` as 10.0 s while `DEFAULT_ROADMAP_BRAIN_SERVER_BUDGET_SECONDS` is 8.0 s

### Requirement: The brain client timeout check stays proven

`_negotiated` in `src/devops_cli/roadmap/brain_client.py` SHALL keep the `asyncio.timeout(DEFAULT_ROADMAP_BRAIN_CLIENT_TIMEOUT_SECONDS)` check. `test_a_server_that_never_answers_ends_at_the_limit_of_the_client` SHALL record whether its silent response completed after the 30 s sleep and SHALL assert that it did not complete.

#### Scenario: The timeout check is removed

- **WHEN** the `asyncio.timeout` in `_negotiated` is disabled and `uv run pytest -n 0 tests/roadmap/test_brain_client.py::test_a_server_that_never_answers_ends_at_the_limit_of_the_client` runs
- **THEN** the run reports 1 failed on `assert completed == []` after the silent response finishes its 30 s sleep

#### Scenario: The timeout check is present

- **WHEN** `uv run pytest -n 0 tests/roadmap/test_brain_client.py -k "limit"` runs with `_negotiated` unchanged
- **THEN** the run reports 2 passed, and no case waits for the 30 s sleep

### Requirement: First push count assertion

`test_a_note_whose_entry_is_old_or_refused_is_named` SHALL assert that its first push returned counts `{"created": 4}` before it reads accepted entries.

#### Scenario: The first push sends no note

- **WHEN** the first push of `test_a_note_whose_entry_is_old_or_refused_is_named` sends no note because the client times out
- **THEN** the case fails at `assert _counts() == {"created": 4}` with the outage counts, and it does not raise `KeyError: 'About alpha'`

#### Scenario: The first push sends four notes

- **WHEN** the first push of `test_a_note_whose_entry_is_old_or_refused_is_named` sends its four notes, with a fake endpoint delay of 10.5 s and the 60 s test client timeout
- **THEN** the assertion passes, the case reads the four accepted entries, and the case passes
