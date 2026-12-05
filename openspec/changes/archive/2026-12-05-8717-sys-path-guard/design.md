# Design

## Decisions

- The guard wraps `pytest_runtest_setup` and `pytest_runtest_teardown` with `wrapper=True`. It keeps the path in the stash of the item before the setup, so a change that a fixture makes in its setup and does not take off in its teardown also fails.
- The guard compares after the `yield` of the teardown wrapper. At that point each fixture finalizer of the test has run, so a `monkeypatch` change, also from an autouse fixture, is restored.
- The guard restores the path before it fails the test. One leak gives one failure, and the next test runs with the path of the run.
- When a fixture teardown fails, pytest raises its error from the `yield` of the wrapper. The guard then restores the path, adds the change to that error as a note and raises the error again. So a broken teardown cannot keep a leak for the rest of the worker.
- The failure is a teardown error with `pytrace=False`. The message names the test and the added and removed entries, or a change of the order. It tells the author to change `sys.path` through `monkeypatch`, which restores it.
- The guard compares the path of each test with the path before its setup, and it does not know the scope of a fixture. A fixture with a scope wider than `function` that changes `sys.path` fails the first test that sets it up and the last test that tears it down. A full run on `main` found no such fixture. To know the scope, the guard must read the setup stack of the session, which is not a public pytest API.
- The tests of the guard go into `tests/invariants/test_hermetic_floor.py`. The guard is part of the hermetic floor, and `docs/TESTING.md` puts a new invariant test into the file of its subject.

## Rejected alternatives

- An autouse fixture with a finalizer: pytest does not run it after every other finalizer of the test, so it can compare before `monkeypatch` restores the path.
- A comparison in `pytest_runtest_call`: it runs before the teardown, so it misses a change that a fixture makes and keeps.
- A comparison in `pytest_runtest_logfinish`: it runs after the report, so it cannot fail the test that leaked.
- A comparison of sets of entries: it misses an entry that a test adds again. In a checkout, `pythonpath` of `pyproject.toml` already puts `src` on `sys.path`, so a second `src` is the known form of the #8710 leak. The guard counts each entry, and it reports a moved entry as a change of the order.
