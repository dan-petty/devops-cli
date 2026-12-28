# Design

## Context

See `proposal.md` - Why. The client of `src/devops_cli/valkey/client.py` already changes each `valkey-py` failure into the `devops_cli.exceptions.valkey` family: `_valkey_failures` (`src/devops_cli/valkey/client.py:90`) raises `ValkeyConnectionError` at line 115 for a refused connection, `ValkeyTimeoutError` at line 109 for a timeout, `ValkeyAuthenticationError` at line 105 and `ValkeyCommandError` at line 119 for each other library error. `ValkeyConnectionError`, `ValkeyTimeoutError`, `ValkeyAuthenticationError` and `ValkeyCommandError` all derive from `devops_cli.exceptions.valkey.ValkeyError` (`src/devops_cli/exceptions/valkey.py:10`, `:34`, `:69`, `:40`, `:46`). Six modules in the roadmap tree import `valkey.exceptions.ValkeyError` instead of that class.

The tier over the client is `ValkeyCacheTier` (`src/devops_cli/valkey/cache.py:104`). Its `_send` (`src/devops_cli/valkey/cache.py:218`) catches the project class and returns None or False, so a reader tier never raises. Its attribute `client` is the `ValkeyClient` itself, and `assert_tier_reachable` (`src/devops_cli/roadmap/brain_audit.py:171`) sends `PING` on that client, which raises the project class.

## Goals / Non-Goals

**Goals:**

- Each handler of the six modules catches the class that its guarded call raises.
- A cache store that is down ends `brain daily` and `brain repair` with exit 75 and one `tempfail` count.
- A test that makes a guarded call fail raises the class that `ValkeyClient` raises, so the test fails if a handler goes back to the library class.

**Non-Goals:**

- No change to the exit code 75 of the `roadmap.state` store, which already works, and no change of the WorkflowTemplate retry clause.
- No second catch of `valkey.exceptions.ValkeyError` beside the project class.
- No change to `src/devops_cli/commands/k8s/valkey_roadmap_check.py`, which sends its own `valkey-py` command and imports `NoPermissionError` of the library at line 167 for that call.

## Decisions

- **D1. The handlers catch `devops_cli.exceptions.valkey.ValkeyError`, and the library class goes out of the six modules.** One base class covers the four kinds of error that `_valkey_failures` raises, so a handler needs no second clause. Every guarded call of the six modules reaches `valkey-py` through `ValkeyClient`: `assert_tier_reachable` sends `PING` on `tier.client` (`src/devops_cli/roadmap/brain_audit.py:182`), `brain_jobdigest.py:74` and `:96` call `set` and `get` of the client that `store_client` returns (`src/devops_cli/roadmap/brain_store.py:486`), and `brain_store.py:64` already imports the project class for the same client.
- **D2. In `brain_audit.py` the import also changes the class of the error that `scan_keys` raises** (`src/devops_cli/roadmap/brain_audit.py:194`). That error is for the handlers of `brain_upkeep.py` (for example line 310), which catch `ValkeyError`; the six modules therefore share one class.
- **D3. In `phases/brain.py` the tuple `_STORE_ERRORS` (`src/devops_cli/roadmap/phases/brain.py:79`) keeps `DevOpsCLIError` and swaps the library class for the project class.** The project class already enters that tuple through `DevOpsCLIError`, so the visible behavior of the two `except _STORE_ERRORS` sites (lines 172 and 407) does not change; the change removes the dead library member so that no module of the tree names it.
- **D4. The tests raise the project class rather than dial a closed port.** A test replaces `open_brain_tiers` with a function that raises `ValkeyConnectionError` or `ValkeyTimeoutError` of `devops_cli.exceptions.valkey`. Such a test opens no socket and fails when a handler catches the library class again, which is the failure of the base tree.

## Rejected alternatives

- **Catch `valkey.exceptions.ValkeyError` as well as the project class in each handler.** Rejected: no guarded call of the six modules bypasses the client. The only catches of the library class in the product code are inside `_valkey_failures` (`src/devops_cli/valkey/client.py:104`, `:108`, `:114`, `:118`) and the `WatchError` catch at `:403`, which converts each library error into the project family. A handler that also names the library class would hide a future call that bypasses `ValkeyClient` and the egress check of `_VettedConnection._connect` (`src/devops_cli/valkey/client.py:58`).
- **Open a real `ValkeyClient` to a closed loopback port in the command tests** (acceptance criterion 3 allows it). Rejected: `_VettedConnection._connect` opens a socket (`src/devops_cli/valkey/client.py:58`), the fake store of the tests states that it opens no socket (`tests/support/fakes/valkey.py:6`), and `openspec/config.yaml` holds the tests to doubled process edges with no network. The class that the client raises is the fact under test, not the dial.
- **Test only that the import lines name the project class.** Rejected: the issue says that it did not check which handlers can still get a library error. A test that reads an import line passes for a handler whose call raises another class, so each of the five modules gets a test of the call path, listed in the scenarios of the third added requirement.

## Risks / Trade-offs

- [A handler loses a catch of a library error raised by a call that bypasses the client] -> The census in `proposal.md` and the rejected alternative above show that no such call exists in the six modules; the project class is the only class that `ValkeyClient` raises.
- [The tests that raised the library class now raise the project class and would pass against the base tree] -> They do not: on the base tree the handlers catch the library class only, so a test that raises `devops_cli.exceptions.valkey.ValkeyConnectionError` fails with an uncaught error or exits 1 instead of 75.

## Open Questions

- The live proof of exit 75 for both stores is the drill of #12047 after the release. It needs a pod in the cluster and a store that a person or the cluster makes unreachable, so the change names it as a `Pending an agent:` check of the tasks and not as a task of the pull request.
