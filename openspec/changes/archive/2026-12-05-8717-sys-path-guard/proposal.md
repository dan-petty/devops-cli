# Proposal: #8717

## Why

A test that leaves `sys.path` changed affects each later test on its xdist worker. #8710 found two such leaks. A test that made a `pytest.Config` left the checkout's `src` on `sys.path`, and `lizard` puts the folder of `sys.argv[0]` on `sys.path` when it loads. The suite reported neither leak. The first leak showed only as a failure of another test, `tests/docs/test_docs.py::test_doc_generator_knowledge_base_index`, in the Service image shard of #8700.

## What Changes

- A new support plugin, `tests/support/sys_path_guard.py`, keeps `sys.path` before the setup of each test. After the teardown of the test, it compares the path. If the path changed, it restores the path and fails the test at teardown with the added and removed entries.
- `tests/invariants/test_hermetic_floor.py` runs the guard in a `pytester` session.
- `docs/TESTING.md` names the guard in the list of the hermetic floor.

## Capabilities

- New: `test-sys-path-guard`.

## Impact

A test that changes `sys.path` and does not restore it fails at its teardown, and the failure names the test and the entries. The next test on the worker gets the path of the run. A test that changes the path with `monkeypatch.syspath_prepend` passes, because `monkeypatch` restores the path before the guard compares it.

## Feasibility

- The root conftest loads `tests.support.bootstrap`, and bootstrap registers each submodule of `tests.support` as a plugin. The guard needs no conftest edit.
- pytest runs the fixture finalizers, and with them the undo of `monkeypatch`, inside `pytest_runtest_teardown`. A hook wrapper that compares after its `yield` sees the path after all finalizers.
- #8716 removed the two known leaks. A full local run, `uv run pytest -q tests`, with the guard on `main` after #8716 reported no test.

## Existing Tool Considered

pytest supplies the hook API and `monkeypatch.syspath_prepend`, which restores a change that a test makes through it, but no check for a change that a test makes without it. `pytest-forked` and `pytest-isolate` run a test in a separate process, which hides a leak and does not report it, and they cost a process for each test. No maintained plugin reports a changed `sys.path`. The guard is 45 lines: about 20,000 tokens and 1 hour to build.
