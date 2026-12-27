# Proposal: #11963

## Why

`tests/http/test_entry_contract.py` fails on a loaded runner with no fault in the product code. The real side of the contract talks to a loopback server while the `real` branch builds its client with a read limit of 0.2 s (`_READ_TIMEOUT_SECONDS`, `tests/http/test_entry_contract.py:28,162`) and the default connect limit of 1.0 s (`DEFAULT_CONNECT_TIMEOUT_SECONDS`, `src/devops_cli/config/defaults.py:407`). Only `test_a_response_that_does_not_come_is_an_httpx2_read_timeout` checks a limit; the other 12 real-side cases meet the same 0.2 s read limit on each request. The redirect-loop case is the most exposed: it opens 21 requests (`DEFAULT_HTTP_MAX_REDIRECTS` + 1). CI run 52174098194, shard 4 of 6, failed `test_a_redirect_loop_stops_at_the_redirect_limit[real-async]` with `httpx2.ConnectTimeout` after 1.49 s on a pull request that does not touch the HTTP client.

## What Changes

- In `tests/http/test_entry_contract.py`, `_send` gives each request its own time limit of 30 s for connect, read, write and pool (`_REQUEST_TIMEOUT_SECONDS`), for the sync and the async client. The client is built with no read limit of its own.
- `_send` takes an optional keyword-only `read_timeout`, which only `test_a_response_that_does_not_come_is_an_httpx2_read_timeout` sets, to `_READ_TIMEOUT_SECONDS` (0.2 s), while its connect limit stays 30 s. Its server holds the answer, so host load cannot make it fail.
- The probe of the slow host uses a wait that the real-sleep floor does not charge (`threading.Event().wait(0.3)` in `_Handler.do_GET`), because `time.sleep(0.3)` fails every real-side case on the suite's own floor (`tests/conftest.py:902-908,983-988`).
- No product code changes: `src/devops_cli/http/` and `src/devops_cli/config/defaults.py` stay as they are. No document change; `docs/TESTING.md` does not name this file's limits.
- Fits one pull request.

The change carries a spec delta for the behavior of the test harness, as the suites of the harness already have one: `openspec/specs/test-real-sleep-budget/spec.md` describes the real-sleep floor of `tests/conftest.py` and came from a change that edited only tests (`openspec/changes/archive/2026-12-08-9079-the-real-sleep-floor-charges-the/`). The three requirements of `test-http-contract` are the three acceptance criteria of the issue. No requirement in `openspec/specs/` describes these limits today (`git grep -n test_entry_contract openspec/specs` finds no match), so the capability is new.

## Capabilities

### New Capabilities

- `test-http-contract`: the time limits that the contract suite of the HTTP seam gives its requests, the read limit that one case keeps, and the time that the file takes.

### Modified Capabilities

None.

## Impact

- Changed: `tests/http/test_entry_contract.py`; added capability `openspec/specs/test-http-contract/spec.md` on archive.
- Unchanged: `src/devops_cli/http/entry.py`, `src/devops_cli/http/client.py`, `src/devops_cli/config/defaults.py`, `tests/support/fakes/http.py`, `tests/conftest.py`, the documents.
- No new dependency, setting, manifest or network egress. 28 tests pass before and after.

## Feasibility

**Premise verdict:** holds

- The constants are as the issue states: `_READ_TIMEOUT_SECONDS = 0.2` (`tests/http/test_entry_contract.py:28`) is passed as the client's `read_timeout` in `_send` (`:162`), and `resolve_client_timeout` turns no `timeout` argument into `request_timeout(read=0.2)`, whose connect limit is `DEFAULT_CONNECT_TIMEOUT_SECONDS = 1.0` (`src/devops_cli/config/defaults.py:407`; `src/devops_cli/http/client.py:111-120,138-156`). Only `test_a_response_that_does_not_come_is_an_httpx2_read_timeout` (`tests/http/test_entry_contract.py:246`) checks a limit.
- Base run in this checkout (Python 3.15 virtual environment from `uv sync`): `uv run pytest tests/http/test_entry_contract.py -q -n 0 --snapshot-warn-unused` gives `28 passed`; the sum of the per-test durations is 2.49 s. The file does not import into another test (`git grep -n from tests.http.test_entry_contract` finds no match).
- A per-request time limit needs no product change: `httpx2` 2.18.2 `Client.request(..., timeout=...)` (`_client.py:333-354`) sets `extensions["timeout"]` from the per-request value and replaces the client's own timeout, and `_build_redirect_request` copies `request.extensions` into the redirect request (`_client.py:459-466`), so all 21 requests of the redirect loop carry it.
- Slow-handler probe with the base code: a 0.3 s `threading.Event().wait(0.3)` after the request record in `_Handler.do_GET` gives `8 failed, 20 passed`, each failure `httpx2.ReadTimeout` on the four real-side cases (`status_headers_and_body_round_trip`, `a_json_request...`, `a_redirect_is_followed_to_its_target`, `a_redirect_loop_stops_at_the_redirect_limit`, sync and async). That is the eight of the issue's evidence. The same probe with the change described above applied in a scratch edit gives `28 passed`.
- The issue's other number, "10 of the 28 tests fail each time", comes from a `time.sleep(0.3)` delay: measured as `8 failed, 20 passed, 10 errors`, where the 10 errors are the real-sleep floor (`real sleep of 0.30 s exceeded 0.25 s budget`, `tests/conftest.py:983-988`, budget `tests/support/sleep_budget.py:30`). The probe of this plan therefore waits with `threading.Event().wait`, which the audit hook at `tests/conftest.py:902-908` does not charge (`time.sleep` and `devops_cli.clock.sleep_async` only).
- Removing `read_timeout=_READ_TIMEOUT_SECONDS` from the read-timeout case, with the change applied, fails that case on the real side with `httpx2.RemoteProtocolError: Server disconnected without sending a response.` (`2 failed, 2 passed`), so the case still proves the read limit.

## Existing Tool Considered

The alternatives check in the issue body records verdict `none` and tool `none found`, and this plan found no open tool that changes constants or request options of an existing test helper. This change edits one test helper. Cost: about 5,000 tokens to build and keep, about 15 minutes elapsed. Internal code deleted: none; `_READ_TIMEOUT_SECONDS` stays for the one case that checks it.
