# test-http-contract Specification

## Purpose

How the contract suite of the HTTP seam (`tests/http/test_entry_contract.py`) sets the time limits of the requests that it sends to the loopback server, so that a loaded runner does not fail the suite and the one case that checks a read limit still checks it.

## Requirements

### Requirement: The contract suite gives each request a long time limit

The `_send` helper of `tests/http/test_entry_contract.py` SHALL give each request that it sends a connect, read, write and pool time limit of 30 s, for the sync and the async client, and on each request of a redirect chain. The one case that checks a read limit is the only exception.

#### Scenario: The loopback handler answers after 0.3 s

- **WHEN** `_Handler.do_GET` of `tests/http/test_entry_contract.py` waits 0.3 s after it records the request, and `uv run pytest tests/http/test_entry_contract.py -q -n 0 --snapshot-warn-unused` runs
- **THEN** the run reports 28 passed, and no case fails with `httpx2.ReadTimeout` or `httpx2.ConnectTimeout`

#### Scenario: The redirect loop meets no time limit on its 21 requests

- **WHEN** `test_a_redirect_loop_stops_at_the_redirect_limit` sends its 21 requests to the loopback server at a delay of 0.3 s for each answer
- **THEN** the case raises `httpx2.TooManyRedirects` after the 21 requests and no timeout

### Requirement: The read-limit case keeps a short read limit

`test_a_response_that_does_not_come_is_an_httpx2_read_timeout` SHALL send its request with a connect time limit of 30 s and a read time limit of 0.2 s (`_READ_TIMEOUT_SECONDS`), and no other case of the file SHALL set a read time limit of its own.

#### Scenario: The short read limit is removed from the case

- **WHEN** `read_timeout=_READ_TIMEOUT_SECONDS` is removed from the `_send` call of `test_a_response_that_does_not_come_is_an_httpx2_read_timeout`, and `uv run pytest tests/http/test_entry_contract.py::test_a_response_that_does_not_come_is_an_httpx2_read_timeout -q -n 0 --snapshot-warn-unused` runs
- **THEN** the run reports 2 failed and 2 passed, and the failures are the `real-sync` and `real-async` cases with `httpx2.RemoteProtocolError`

#### Scenario: The held answer ends the case at its read limit

- **WHEN** the case runs with the loopback handler that holds the answer of `/slow` for `_HOLD_SECONDS` (2.0 s)
- **THEN** the request raises `httpx2.ReadTimeout` after about 0.2 s, and the case passes for the sync and the async client

### Requirement: The contract suite stays fast

The file SHALL run its 28 cases in a sum of case durations under 5 s on an idle host, and no case SHALL wait on a time limit to end.

#### Scenario: The file runs on an idle host

- **WHEN** `uv run pytest tests/http/test_entry_contract.py -q -n 0 --snapshot-warn-unused --durations=0` runs on an idle host
- **THEN** the run reports 28 passed, and the sum of the per-case durations that it prints is under 5 s
