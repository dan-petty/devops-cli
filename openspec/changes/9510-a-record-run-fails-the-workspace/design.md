# Design

## Context

See `proposal.md` - Why. The tripwire in `tests/support/workspace_tripwire.py` snapshots the
modification time and the size of each tracked file at `pytest_sessionstart` (`:204-227`), compares
them at `pytest_sessionfinish` (`:230-240`) and prints each failure at `pytest_terminal_summary`
(`:243-253`). `check_tracked_diff` (`:91-114`) reports a tracked file whose stamp changed and whose
`git diff` is not empty, or whose path is gone. One skip exists today: `update_snapshots` with a
path under the snapshot directory (`:101-102`).

The `record` mark is a property of a test, so the process that runs the test is the one that knows
it. `tests/conftest.py:794` reads the mark for the loopback guard, and `tests/conftest.py:1412`
deselects it in a default run. The default run of this repository is an xdist run: `addopts` holds
`-n logical` (`pyproject.toml:289`). `isolate_home` sets `config._tripwire_basetemp` to
`run_temp_root(config)` in each process and keeps `.worker_homes` there, which a worker shares with
the controller (`tests/support/bootstrap.py:52-57` and `:89-96`).

## Goals / Non-Goals

**Goals:**

- A record run writes the fixtures of `tests/fixtures/` and the session exits 0.
- Every other tracked change still fails the session, also in a record run.
- `docs/TESTING.md`, `k8s/README.md` and the docstring of the ACL contract test state the record
  floor of #9495.

**Non-Goals:**

- Change a recorder, the `tests/fixtures/` layout or the loopback guard.
- Change the checks of `config.yaml`, of a test-only path or of a worker home.
- Change a path under `src/`, a manifest or a workflow.

## Decisions

### Decision 1: One predicate over the `tests/fixtures/` tree

Add to `tests/support/workspace_tripwire.py`:

```python
_RECORD_FIXTURE_PARTS: tuple[str, ...] = ("tests", "fixtures")
_RECORD_RUN_MARKER = ".record_run"


def _is_record_fixture_path(rel_path: str) -> bool:
    """Whether `rel_path` sits in the fixture tree that a record run writes."""
    return Path(rel_path).parts[:2] == _RECORD_FIXTURE_PARTS
```

`check_tracked_diff` takes `record_run: bool = False` and skips the path first in its loop:

```python
for rel_path, (init_mtime, init_size) in snapshot.items():
    if record_run and _is_record_fixture_path(rel_path):
        continue
```

`evaluate_workspace_tripwire` takes the same keyword and passes it through. The skip is one
predicate over the path, so it covers a modified fixture and a removed fixture, as the snapshot skip
covers a changed snapshot and a removed one. A record run removes a fixture: `write_all` deletes
each committed transcript that the record no longer holds
(`tests/support/git_recording.py:256-257`), and `check_tracked_diff` reports a removed tracked file
with `(deleted by tests)` (`:104-106`).

The constant is a module-level table beside its one reader, as `_FORBIDDEN_PROJECT_TEST_PATHS` is
(`:117-123`). The module does not import `tests.support.paths` for the fixture directory: its
docstring gives the reason, which is that a change to those paths would reach every test (#1312,
`:5-7`).

### Decision 2: The started test marks the run in the run's temporary root

Add the hook:

```python
def pytest_runtest_setup(item: pytest.Item) -> None:
    """Mark the run of a test with the `record` mark, whose fixtures may change."""
    if item.get_closest_marker("record") is None:
        return
    basetemp = getattr(item.config, "_tripwire_basetemp", None)
    if basetemp is None:
        return
    try:
        (Path(basetemp) / _RECORD_RUN_MARKER).touch()
    except OSError:
        pass
```

and read it at the finish:

```python
def _record_run_marker(config: pytest.Config) -> bool:
    """Whether a test with the `record` mark started in this run."""
    basetemp = getattr(config, "_tripwire_basetemp", None)
    return basetemp is not None and (Path(basetemp) / _RECORD_RUN_MARKER).exists()
```

`pytest_sessionfinish` then calls
`evaluate_workspace_tripwire(snapshot, record_run=_record_run_marker(session.config))`.

The marker file is the only channel that carries the flag from an xdist worker to the controller. A
probe on pytest 9.2.0 ran a `record` test that rewrote a tracked fixture with `-n 1`: the
controller's `pytest_sessionfinish` printed `ITEMS []` for `session.items`, so the controller holds
no item at its finish, and the same hook printed `marker= True` for a file that
`pytest_runtest_setup` wrote under `config._tripwire_basetemp`. The directory is the one that
`isolate_home` already shares for `.worker_homes` (`tests/support/bootstrap.py:89-96`), and a worker
inherits the controller's (`:52-57`). The file is inside the run's temporary directory, which the
write guards allow.

`_tripwire_basetemp` is set by `isolate_home` in every process of a run, because the support package
registers the tripwire from its `pytest_configure` (`tests/support/bootstrap.py:266-271`). When it
is absent, the record skip is off, as the worker-home check is off (`get_snapshot_homes`, `:158-170`).

### Decision 3: The three document edits carry a requirement each

Issue #9510 lists seven requirements: four for the tripwire and three for the documents
(`docs/TESTING.md:260` and `:273`, `k8s/README.md:554` and the docstring of
`tests/valkey/test_roadmap_state_acl_contract.py:7-9`). The spec delta carries all seven with the
names of the issue, so the acceptance criteria of the issue and of the change stay the same. A
document requirement has no test that reads the prose (`CONTRIBUTING.md:11`), so the task of each
document edit proves it with a command: a `git grep` that matches only the new text, plus
`uv run devops docs check`.

The delta adds two scenarios that the issue does not list: a removed fixture in a record run, and a
record test under xdist. Task 1.1 holds a test for each, and the xdist scenario guards Decision 1. The
names of the four tripwire requirements are the names of the issue.

### Decision 4: Both places of `docs/TESTING.md` name the invariant test

The requirement of the issue asks the network block at `:260` and the `Exists today` line at `:273`
to name `tests/invariants/test_hermetic_floor.py::test_a_record_test_reaches_a_loopback_port_that_no_socket_of_the_run_binds`.
The span holds a colon, and `_missing_path_for_span` returns None for a span that holds a colon
after it removes a line suffix (`src/devops_cli/docs/path_collector.py:188-190`), so
`uv run devops docs check` does not read the span as a path. The named test exists at
`tests/invariants/test_hermetic_floor.py:325`.

The tripwire sentence of `:260` also gains the record exception of a fixture write, so the document
states the rule of this change (AGENTS.md rule 8).

## Rejected alternatives

- **Read `session.items` at `pytest_sessionfinish`.** A probe ran a `record` test that rewrote a
  tracked fixture with `-n 1`, and the controller printed `ITEMS []` for `session.items`. The
  controller holds no item at its finish, so the answer would be wrong in every default run of this
  repository, which is an xdist run (`pyproject.toml:289`).
- **Keep the flag on `config` in the process that ran the test.** The tripwire check runs on the
  controller (`tests/support/workspace_tripwire.py:232-235`), and a worker holds another `config`
  object. The flag of the worker would not reach it.
- **Parse the `-m` mark expression at `pytest_configure`.** `-m "not record"` and a selection by
  node id give the wrong answer, as the Proposed design of the issue says. The hook that starts the
  test reads pytest's own answer, so no text of the command line is parsed.
- **Read the collected items in `pytest_collection_modifyitems`.** That hook runs on the controller
  before the workers start, so it would answer, but it needs `trylast=True` against the
  deselection of `tests/conftest.py:1412`, and a later change of that order would silently skip
  fixture changes in a normal run. The marker has no such coupling.
- **Skip every tracked path in a record run.** A record test could then change `src/` or a
  manifest with no failure.
- **Skip a fixed list of recorded fixture files.** The four recorders write several files, and
  `write_all` removes a transcript by name (`tests/support/git_recording.py:256-257`). The list
  would drift at the next recorder, and the tree already has one owner.

## Risks / Trade-offs

- **A record session that fails at setup still marks the run.** A fixture that a later test writes
  under `tests/fixtures/` is then not reported. The operator chose the session with `-m record`, and
  a default run deselects the mark (`tests/conftest.py:1412`), so the exposure is one deliberate
  session.
- **A record test writes outside `tests/fixtures/`.** The tripwire still fails it, which is the
  wanted result. A recorder that needs another directory asks for a decision in its own change.
- **The marker stays for the run.** pytest makes a new basetemp for each run, so no later run reads
  it.
- **The xdist `pytester` test costs time.** The probe took 10.7 s for `-n 1`, and each of the two
  subprocess tests takes about 1 minute under load. Each carries `@pytest.mark.live("python")`,
  because the hermetic floor refuses a real python child without it. The test is the only proof of
  the worker path, and it stays in `tests/config/test_isolation_tripwire.py` beside the snapshot
  test of #8352.

## Migration Plan

None. The change touches the test harness and three documents, and it migrates no data and no
configuration.

## Open Questions

None.
