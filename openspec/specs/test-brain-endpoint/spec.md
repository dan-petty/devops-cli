# test-brain-endpoint Specification

## Purpose

How the fake brain endpoint fixture keeps tests that run endpoint commands in the test process off the real 10 s brain client timeout, while a test of that timeout keeps its own limit and the production default stays 10 s.

## Requirements

### Requirement: Fake endpoint tests use a longer client timeout

Every test that requests the `brain_endpoint` fixture SHALL set `DEFAULT_ROADMAP_BRAIN_CLIENT_TIMEOUT_SECONDS` to 60 s for that test through the fixture, and the production default SHALL stay 10.0 s. `monkeypatch` SHALL restore the value after the test.

#### Scenario: The fake endpoint answers after 10.5 s

- **WHEN** `run` in the `endpoint` fixture of `tests/commands/test_brain_endpoint_visibility.py` waits 10.5 s before it invokes the server command, and `uv run pytest -n 0 tests/commands/test_brain_endpoint_visibility.py::test_a_private_session_reads_its_repository_and_the_owner_scope` runs with the shared fixture change
- **THEN** the case passes and returns the four entries instead of the empty local fallback

#### Scenario: The production limit stays 10 s

- **WHEN** `uv run pytest -n 0 tests/roadmap/test_brain_client.py -k "limit"` runs
- **THEN** the two limit cases pass, the client timeout case uses its own 0.05 s value, and `test_the_client_limit_is_longer_than_the_budget_of_the_server` reads a 10.0 s client limit above the 8.0 s server budget

### Requirement: A client timeout test keeps its own limit

A test that checks the brain client timeout SHALL set its own value of `DEFAULT_ROADMAP_BRAIN_CLIENT_TIMEOUT_SECONDS` in the test body, after the `brain_endpoint` fixture runs.

#### Scenario: The client timeout test keeps 0.05 s

- **WHEN** `uv run pytest -n 0 tests/roadmap/test_brain_client.py::test_a_server_that_never_answers_ends_at_the_limit_of_the_client` runs
- **THEN** the case passes, the silent handler completes no response, and the shared fixture does not extend its 0.05 s limit
