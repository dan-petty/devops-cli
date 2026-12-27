# Design

## Context

See `proposal.md` - Why. `_send` (`tests/http/test_entry_contract.py:153-173`) builds one client from `devops_cli.http.entry` (`http_client` or `async_http_client`) with `read_timeout=_READ_TIMEOUT_SECONDS` (0.2 s) and sends one request. `resolve_client_timeout` turns that into `request_timeout(read=0.2)`, whose connect limit is `DEFAULT_CONNECT_TIMEOUT_SECONDS` (1.0 s) and whose write and pool limits are the product defaults (`src/devops_cli/http/client.py:111-120,138-156`; `src/devops_cli/config/defaults.py:407,421,424`). Each test runs twice, `fake` and `real` (`tests/http/test_entry_contract.py:144-150`), so the file holds 28 cases.

`httpx2` 2.18.2 lets one request carry its own time limit: `Client.request(..., timeout=...)` builds the request with `extensions["timeout"]` set from that value instead of the client's `timeout` (`/app/.venv/lib/python3.15/site-packages/httpx2/_client.py:333-354`), and `_build_redirect_request` passes `request.extensions` to the redirect request (`_client.py:450-466`). A float or `httpx2.Timeout` is accepted.

The suite has a real-sleep floor: an audit hook charges `time.sleep` and `devops_cli.clock.sleep_async` to the test that started the thread (`tests/conftest.py:893-910`), and the autouse fixture `refuse_real_sleeps` fails a test whose charge passes `REAL_SLEEP_BUDGET_SECONDS = 0.25` (`tests/conftest.py:968-988`; `tests/support/sleep_budget.py:30`). A wait on a `threading.Event` is not charged.

## Goals / Non-Goals

**Goals:**

- Every contract request has connect, read, write and pool limits of 30 s, in the sync and the async path and on each hop of a redirect chain.
- The read-limit case keeps a read limit of 0.2 s and a long connect limit.
- The change stays inside `tests/http/test_entry_contract.py`.

**Non-Goals:**

- Change any default of `src/devops_cli/config/defaults.py`, `src/devops_cli/http/client.py` or `src/devops_cli/http/entry.py`.
- Change what the contract proves about the peers: status, headers, body, redirects, refusals, SSRF and the read timeout stay as they are.
- Change `_HOLD_SECONDS`, the `web` fake, `tests/conftest.py` or the real-sleep floor.

## Decisions

### D1: One per-request 30 s `httpx2.Timeout` in `_send`

Add `_REQUEST_TIMEOUT_SECONDS = 30.0` and build the limit in `_send`:

`httpx2.Timeout(connect=_REQUEST_TIMEOUT_SECONDS, read=..., write=_REQUEST_TIMEOUT_SECONDS, pool=_REQUEST_TIMEOUT_SECONDS)`, where `read` is `_REQUEST_TIMEOUT_SECONDS` unless the caller passes `read_timeout`. Pass it as `options.setdefault("timeout", ...)`, so a case can still override it, and build the client with no `read_timeout` of its own.

A float would set all four fields to one value, and the read-limit case needs a read of 0.2 s beside a connect of 30 s. `httpx2.Timeout` rejects a partial set with no default (`ValueError: httpx2.Timeout must either include a default, or set all four parameters explicitly.`, `/app/.venv/lib/python3.15/site-packages/httpx2/_config.py:126-127`), so the helper names all four fields; `Timeout(30.0)` also sets all four to 30 (`_config.py:112-141`). The limit is per request, so it also applies to each of the 21 requests of `test_a_redirect_loop_stops_at_the_redirect_limit` because the redirect request keeps `request.extensions` (`_client.py:459-466`). 30 s is above any connect or read that a loaded host makes to loopback: the issue measured 1.49 s and the slow-handler probe makes 21 requests of 0.3 s in about 6 s (`28 passed in 15.58s` for the file with the probe).

### D2: `_send` takes `read_timeout`, and only the read-limit case sets it

Add the keyword-only parameter `read_timeout: float | None = None` to `_send` and call `_send(kind, "GET", peer.url("/slow"), read_timeout=_READ_TIMEOUT_SECONDS)` in `test_a_response_that_does_not_come_is_an_httpx2_read_timeout` (`tests/http/test_entry_contract.py:246-256`). Its connect limit stays 30 s, and its server holds the answer for `_HOLD_SECONDS = 2.0` (`:29,42-44`), so only the 0.2 s read limit ends it. `_HOLD_SECONDS` stays below 30 s and above 0.2 s.

### D3: The slow-host probe waits on an event, not on `time.sleep`

The probe is a temporary edit to `_Handler.do_GET` that adds `threading.Event().wait(0.3)` right after `self.server.received.append(...)` (`tests/http/test_entry_contract.py:41`). With `time.sleep(0.3)` the run reports `8 failed, 20 passed, 10 errors`, and the 10 errors are the floor (`real sleep of 0.30 s exceeded 0.25 s budget`). With `threading.Event().wait(0.3)` the base reports `8 failed, 20 passed`, each failure `httpx2.ReadTimeout`, and the change reports `28 passed`. The probe edit is reverted and never committed.

### D4: The limits are requirements of a new capability `test-http-contract`

The repository keeps requirements for test-harness behavior: `openspec/specs/test-real-sleep-budget/spec.md` holds the requirements of the real-sleep floor of `tests/conftest.py`, and its delta came from a change that edited only tests (`openspec/changes/archive/2026-12-08-9079-the-real-sleep-floor-charges-the/specs/test-real-sleep-budget/spec.md`). No capability holds the limits of `tests/http/test_entry_contract.py` (`git grep -n test_entry_contract openspec/specs` finds no match), so the change adds the capability `test-http-contract` with one Purpose and three ADDED requirements, one for each acceptance criterion of the issue. Each scenario names a command that runs offline: the file, the one case, or the file with the slow-handler probe of D3. The product seam `devops_cli.http.entry` keeps its own behavior; no requirement of it changes.

## Rejected alternatives

- **Keep the 0.2 s read limit on every request and only raise the connect limit.** The read limit is the failing limit: with a 0.3 s wait in `_Handler.do_GET` the base fails 8 cases with `httpx2.ReadTimeout`, not `ConnectTimeout` (`8 failed, 20 passed`).
- **Raise `DEFAULT_CONNECT_TIMEOUT_SECONDS` or `DEFAULT_HTTP_TIMEOUT_SECONDS` in product code.** That changes every production HTTP call (`src/devops_cli/config/defaults.py:407,424`); the issue asks for no product change, and the 1.0 s connect limit is the product's own bound, not a fault to remove.
- **Mark the file `@pytest.mark.real_sleep` so the 0.3 s `time.sleep` probe passes.** The stress probe would then pass on purpose for a sleep the floor is meant to catch (`tests/conftest.py:970-972`), and the file needs no real sleep. `threading.Event().wait` measures the same delay without that mark (`tests/support/sleep_budget.py:30`).
- **Give the client both `timeout=` and `read_timeout=` in `_send`.** `resolve_client_timeout` returns an `httpx2.Timeout` at once and reads `read_timeout` only when no such value is given (`src/devops_cli/http/client.py:152-156`), so the read-limit case would need a second code path. One per-request limit with one optional read value covers both cases.
- **Set `skip_specs: true` and hold the three acceptance criteria only in the tasks.** The harness requirements of this repository live in capabilities: `openspec/specs/test-real-sleep-budget/spec.md` holds the floor that the change of `openspec/changes/archive/2026-12-08-9079-the-real-sleep-floor-charges-the/` added with no product change. A `skip_specs` marker also makes `openspec validate --strict` print an INFO line, and the plan must validate without one.
- **Set no request limit and rely on the product read default of 3600 s.** The connect limit of the client would still be 1.0 s (`src/devops_cli/config/defaults.py:407`), which is the limit of the failed CI run (`httpx2.ConnectTimeout` after 1.49 s), so the fix must set connect as well.

## Risks / Trade-offs

- A real fault in the client that the read-limit case catches would now take 0.2 s as before; a fault in the other cases that only shows as a hang would take up to 30 s, under the suite's `timeout = 600` (`pyproject.toml:309`). The run itself stays fast because no case waits.
- 30 s is a number no loopback request reaches on a loaded host, and it is below the 600 s hang bound. A host that takes more than 30 s to connect to loopback has a fault that the case should report.

## Open Questions

None.
