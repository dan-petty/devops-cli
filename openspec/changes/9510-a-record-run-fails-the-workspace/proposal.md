# Proposal

## Why

Each recorder of `tests/security/test_scanner_record.py` writes a tracked fixture under
`tests/fixtures/`. The workspace tripwire then reports that file as modified and sets the session
exit status to 1, so a correct `uv run pytest -m record` run fails (#9510). The three document
defects that PR #9495 left behind describe the same `record` floor, and the owner asked for them in
the same pull request.

## What Changes

- The workspace tripwire SHALL NOT report a tracked file under `tests/fixtures/` as modified or
  deleted when the session started a test with the `record` mark. It reports every other tracked
  file as it does today. `check_tracked_diff` and `evaluate_workspace_tripwire` take the keyword
  `record_run: bool = False`, and one path predicate decides the tree.
- The `record` mark reaches the tripwire from the test that starts, not from the text of `-m`.
  `pytest_runtest_setup` writes the marker `.record_run` in the run's temporary root, which
  `tests/support/bootstrap.py:89-96` already shares with each xdist worker for `.worker_homes`, and
  `pytest_sessionfinish` reads it. A worker's flag on its own `config` cannot reach the controller,
  and the controller holds no item at its finish.
- The set that the skip covers is the tracked tree `tests/fixtures/`: 297 files, from
  `git ls-files tests/fixtures | wc -l`. Each of the four recorders writes inside it, and one of them
  also removes a file there:
  `tests/support/scanner_recording.py` (the `output_dir` and `tree_base` that its test passes),
  `tests/support/docker_engine_recording.py:424-425` (`RECORD` is
  `tests/fixtures/docker_engine/recorded_exchanges.json`, `tests/support/docker_engine_replay.py:38`),
  `tests/support/valkey_recording.py:184-217` (`RECORD` and `ACL_RECORD`, `tests/support/valkey_replay.py:29`
  and `:31`) and `tests/support/git_recording.py:42` and `:255-259` (`TRANSCRIPTS` is
  `tests/fixtures/git`). `write_all` also removes each committed transcript that the record no
  longer holds (`tests/support/git_recording.py:256-257`), so a record run deletes a tracked fixture
  as well as it rewrites one. No member of the tree is removed, restricted or allowlisted one by
  one: a record run may change the tree, and the recorders of a later change add files there without
  a second edit to the tripwire.
- Correct the three document defects of PR #9495. `docs/TESTING.md:260` and the `Exists today` line
  at `:273` state the `record` exception of the loopback rule and name its invariant test.
  `k8s/README.md:554` states at the `--init-sentinel` mention that the sentinel write needs the owner
  gate. The module docstring of `tests/valkey/test_roadmap_state_acl_contract.py:7-9` names the start
  gate of ADR 0068 in place of the release gate.
- The tripwire behaves differently, so the change carries a spec delta on the capability
  `test-workspace-tripwire`: seven ADDED requirements, four for the tripwire and one for each of
  the three document edits, as issue #9510 lists them. A document has no test (`CONTRIBUTING.md:11`), so a task with a command
  proves each document requirement.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `test-workspace-tripwire`: seven ADDED requirements. The first lets a record run skip a changed
  fixture of `tests/fixtures/`. The second keeps the failure of every other tracked file in a record
  run. The third keeps the failure of a changed fixture in a run that started no `record` test. The
  fourth keeps the session exit status at 0 when a record run changed only fixtures. The fifth, sixth
  and seventh state the three document edits.

## Impact

- Code: `tests/support/workspace_tripwire.py` only: one path predicate, two module constants, one
  new hook, one keyword on two functions, and their docstrings. No path under `src/`.
- Tests: `tests/config/test_isolation_tripwire.py`.
- Documents: `docs/TESTING.md`, `k8s/README.md`, and the module docstring of
  `tests/valkey/test_roadmap_state_acl_contract.py`.
- No dependency, manifest, workflow or service change.

## Feasibility

- The premise holds. A throwaway git repository in the agent scratch folder of the plan run (it is
  untracked and commits nothing) holds a tracked `tests/fixtures/recorded.json`, the conftest line
  `pytest_plugins = ("tests.support.bootstrap",)`, and a test with the `record` mark that rewrites
  the fixture. `uv run pytest -m record -n 1
  tests/test_probe.py` on pytest 9.2.0 printed `1 passed` with
  `TRIPWIRE FAILURE: Workspace mutated during test run` and
  `- tests/fixtures/recorded.json (modified by tests)`, and exited 1. The same run without `-n` and
  the run with `-n 2` give the same line. The failure comes from `check_tracked_diff`
  (`tests/support/workspace_tripwire.py:91-114`), not from the recorder.
- The file of the issue's reproduction is tracked: `git ls-files tests/fixtures/valkey` lists
  `recorded_acl_exchanges.json`, which `ACL_RECORD` names at `tests/support/valkey_replay.py:31`.
- A record run also deletes a tracked fixture: `write_all` of `tests/support/git_recording.py:256-257`
  removes each committed transcript that the record no longer holds, and the tripwire reports a
  removed tracked file with `(deleted by tests)` (`tests/support/workspace_tripwire.py:104-106`).
- The `record` mark already reaches the test floor: `tests/conftest.py:794` sets `_RECORD_TEST[0]`
  from `get_closest_marker("record")`, `tests/conftest.py:314` lets that test reach each loopback
  port, and `tests/conftest.py:1412` deselects the mark in a default run.
- The flag must cross from an xdist worker to the controller. `addopts` runs `-n logical`
  (`pyproject.toml:289`), so the default run of this repository is an xdist run. The probe printed
  `ITEMS []` from the controller's `pytest_sessionfinish` for
  `[(item.name, item.get_closest_marker("record") is not None) for item in session.items]`, so the
  controller holds no item at its finish. In the same run, the marker that `pytest_runtest_setup`
  wrote under `config._tripwire_basetemp` was present at the controller's finish
  (`FINISH base= /tmp/pytest-of-unknown/pytest-3 marker= True`). `isolate_home` sets that directory
  in each process (`tests/support/bootstrap.py:89-90`), and `run_temp_root` gives a worker the
  controller's directory (`:52-57`).
- The three documents are wrong on the branch. `docs/TESTING.md:260` and `:273` say the network block
  refuses each loopback connect to a port that no socket of the test binds, while
  `tests/conftest.py:314` lets a `record` test through since #9495, and
  `tests/invariants/test_hermetic_floor.py:325` holds
  `test_a_record_test_reaches_a_loopback_port_that_no_socket_of_the_run_binds`. `k8s/README.md:554`
  gives `--init-sentinel` with no owner gate, while the row `ValkeyRoadmapSentinelMissing` at
  `k8s/README.md:256` says `Write the sentinel only after the owner names the write` and
  `docs/CLUSTER.md:368` gives the same gate (the issue cites `:552` and `:254`; the tree has moved
  by 2 lines). The docstring at `tests/valkey/test_roadmap_state_acl_contract.py:7-9` says
  `release gate` and `sweep reads the sentinel ... and router writes it`, while ADR 0068 chose the
  start gate (`docs/adr/0068-releases-of-the-roadmap-service-wait-for-the-store-sentinel.md:28`),
  the start gate calls `require_sentinel` (`src/devops_cli/server/service.py:1013`), the sweep check
  calls it too (`src/devops_cli/commands/k8s/valkey_roadmap_check.py:181`), and the ACL template
  gives `router` read-write `~roadmap:v1:sentinel` and `sweep` read-only `%R~roadmap:v1:sentinel`
  (`src/devops_cli/k8s/cluster_secrets.py:100-106`).
- The change fits one pull request.

## Existing Tool Considered

The alternatives check of the issue records the verdict `none`. It considered VCR.py and
pytest-recording: both record exchanges to their own files, and neither governs the tripwire rule
that fails a run when a test changes a tracked file. So the fix stays in the project harness, on
pytest's own hooks and on the tripwire that this repository already has.

The cost of the harness change is about 8,000 tokens and 3 hours of elapsed time to write, keep and
fix it until it matches the tool, which is the estimate of the Proposed design of the issue. A tool
would cost a dependency, a cassette format and a second file layout beside `tests/fixtures/`, and
would still leave the tripwire rule to this harness.

Internal code that the change deletes: none. The skip of a snapshot file stays
(`tests/support/workspace_tripwire.py:101-102`), and the tree holds no workaround of the failure that
the change replaces: `git grep -l tripwire tests/` lists 8 files, which are the tripwire module, its
test, `tests/support/bootstrap.py`, `tests/support/config_write_guard.py`,
`tests/support/github_identity.py`, `tests/support/home_write_guard.py`,
`tests/commands/test_config_audit_keys.py` and `tests/module_durations.json`. None of them is a
recorder.
