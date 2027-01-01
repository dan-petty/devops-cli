# Proposal

## Why

Issue #12344: `test_a_private_session_reads_its_repository_and_the_owner_scope` failed 3 times on 2026-12-31 with an empty list, two times on `main`. Each failure on `main` filed a P0 incident.

The cause is in the in-memory Valkey of the tests. fakeredis 2.42.1 makes a database at its first use (`_Databases.__missing__` in `fakeredis/_core/_server.py`) and takes no lock. Two threads that connect to a new server at the same moment can each get their own database 0. Then one thread does not see what the other writes, and no command fails.

The app of the brain endpoint starts such a thread: the state loop of the brain gauges (`_state_loop_lifespan` in `src/devops_cli/ai/mcp/remote.py`). When it connects at the moment when the test writes its entries, the search reads the other database and gives no entry with the tier `shared`. In CI, each failure was in the first test of the file. The probable reason is the import of its modules, which delays the thread in the first test only.

## What Changes

- `valkey_client_on` in `tests/support/fakes/valkey.py` makes database 0 of the server before it gives the client.
- Remove the call of `reset_entries_cache` from the fixture `seed`. #12341 added it for another cause, which was not proved. `tests/conftest.py` already clears that cache between tests.
- Change no product code. A real Valkey server has each database from its start.
- Set `skip_specs: true` in `.openspec.yaml`, because the edit changes a test helper only.
- Add no test. A test of a helper that only tests use finds no fault of the product. The trial below shows the effect.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None.

## Impact

- `tests/support/fakes/valkey.py`: `valkey_client_on`.
- `tests/commands/test_brain_endpoint_visibility.py`: the fixture `seed`.

## Feasibility

**Premise verdict:** holds

A temporary pytest plugin waits 50 ms in `_Databases.__missing__`, so the two connections overlap. With the plugin and without the change, 9 of the 57 tests of the file fail. The test of the issue, started alone, fails with the same report as in CI: `assert [] == [...]`, with the answer `{"records": [], "tier": "shared"}`. The plugin shows two calls for database 0 of one server: one of `MainThread` and one of the thread `asyncio_0`. With the plugin and the change, all 57 tests pass.

## Existing Tool Considered

fakeredis is the tool. Its newest version (2.42.1) and its main branch have the same code, so no update helps now.
