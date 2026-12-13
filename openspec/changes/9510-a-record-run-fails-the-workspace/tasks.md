# Tasks

## 1. Skip a changed fixture in a record run

Kind: behavior. Reads: `tests/support/workspace_tripwire.py`,
`tests/support/bootstrap.py`, `tests/config/test_isolation_tripwire.py`. Changes:
`tests/support/workspace_tripwire.py`, `tests/config/test_isolation_tripwire.py`.

- [ ] 1.1 Add the failing tests to `tests/config/test_isolation_tripwire.py`, in the style of
  `test_check_tracked_diff_detects_mutations` and of the `pytester` helpers `_init_git_pytester` and
  `_run_pytester_syrupy`:
  - `test_check_tracked_diff_skips_a_fixture_of_a_record_run`: write `tests/fixtures/recorded.json`
    under `tmp_path` (create the parent folder), snapshot it, rewrite it, and assert that
    `check_tracked_diff(tmp_path, snapshot, record_run=True)` is `[]`.
  - `test_check_tracked_diff_skips_a_removed_fixture_of_a_record_run`: the same, with `unlink()` in
    place of the rewrite, and the same assertion.
  - `test_check_tracked_diff_reports_a_source_file_of_a_record_run`: snapshot `source_mod.py`,
    rewrite it, and assert that the list is `["source_mod.py (modified by tests)"]`.
  - `test_check_tracked_diff_reports_a_fixture_of_a_normal_run`: the first case with
    `record_run=False`, and the list `["tests/fixtures/recorded.json (modified by tests)"]`.
  - `test_session_finish_passes_a_record_run_that_changed_only_a_fixture`: write the file
    `.record_run` in a folder under `tmp_path`, and build a `SimpleNamespace` config with
    `_tripwire_basetemp` at that folder and a `_tripwire_snapshot` of `repo_root` at a repository
    whose `tests/fixtures/recorded.json` is rewritten, `config_state` at `None` and
    `tracked_snapshot` at the stamp of the file before the rewrite. Call `pytest_sessionfinish` on a
    session `SimpleNamespace(exitstatus=0, config=config)` with the `# type: ignore[arg-type]` of
    `test_terminal_summary_reporting`, and assert that `getattr(config, "_tripwire_failures", [])`
    is `[]` and that `session.exitstatus` is 0.
  - `test_a_record_test_that_writes_a_tracked_fixture_passes_the_tripwire`: add the helper
    `_run_pytester_record` beside `_run_pytester_syrupy` with the same options but without
    `-p no:xdist`, and call it through `pytester.runpytest_subprocess`, because only a real worker
    process carries the mark across to the controller. Register the mark with
    `pytester.makeini`, write a test with the `record` mark that rewrites a committed
    `tests/fixtures/recorded.json`, and start the run with `-m record` and `-n 1`. Assert that the
    run exits 0 and that its output holds no `TRIPWIRE FAILURE` line. Mark the test
    `@pytest.mark.live("python")`, as `test_tripwire_fails_when_test_writes_under_const_config_dir`
    is marked, because `runpytest_subprocess` starts a real python child and the hermetic floor
    refuses that child without the mark.
  - `test_a_normal_test_that_writes_a_tracked_fixture_fails_the_tripwire`: the same run without the
    `record` mark and without `-m record`, and assert that it exits
    `pytest.ExitCode.TESTS_FAILED` with `tests/fixtures/recorded.json (modified by tests)` in its
    output. Mark this test `@pytest.mark.live("python")` too, for the same reason. Each of the two
    subprocess tests takes about 1 minute under load.
  - Verification: `$ uv run pytest -n 4 tests/config/test_isolation_tripwire.py`
- [ ] 1.2 Implement the two decisions of `design.md` in `tests/support/workspace_tripwire.py`. Add
  `_RECORD_FIXTURE_PARTS`, `_RECORD_RUN_MARKER` and `_is_record_fixture_path`, take
  `record_run: bool = False` in `check_tracked_diff` and in `evaluate_workspace_tripwire`, and skip
  a fixture path first in the loop of `check_tracked_diff`. Add `pytest_runtest_setup`, which writes
  the marker under `config._tripwire_basetemp` for an item with the `record` mark, and
  `_record_run_marker`, which `pytest_sessionfinish` reads into the keyword. Extend the module
  docstring and the docstrings of the two functions with the record rule.
  - Verification: `$ uv run pytest -n 4 tests/config/test_isolation_tripwire.py && uv run ruff check tests/support/workspace_tripwire.py tests/config/test_isolation_tripwire.py`

## 2. Correct the three record-floor documents

Kind: documents. Reads: `tests/conftest.py`, `tests/invariants/test_hermetic_floor.py`,
`docs/CLUSTER.md`, `docs/adr/0068-releases-of-the-roadmap-service-wait-for-the-store-sentinel.md`,
`src/devops_cli/k8s/cluster_secrets.py`. Changes: `docs/TESTING.md`, `k8s/README.md`,
`tests/valkey/test_roadmap_state_acl_contract.py`.

- [ ] 2.1 In the network block of `docs/TESTING.md:260`, after `a port no socket in the test process
  binds`, add the record clause: a test with the `record` mark, which a default run deselects,
  reaches each loopback port, because it records a live server that a person starts for it; a host
  that is not loopback stays refused. Add the same clause to the `Exists today` line at `:273`. Both
  texts name `tests/invariants/test_hermetic_floor.py::test_a_record_test_reaches_a_loopback_port_that_no_socket_of_the_run_binds`.
  In the tripwire sentence of `:260`, add that the tripwire allows a tracked file under
  `tests/fixtures/` to change in a record run.
  - Verification: `$ git grep -c "test_a_record_test_reaches_a_loopback_port_that_no_socket_of_the_run_binds" docs/TESTING.md && uv run devops docs check && vale docs/TESTING.md`
- [ ] 2.2 In `k8s/README.md:554`, in the sentence that starts `To verify the shared store live, run`,
  change `(or --init-sentinel on a new store)` to name the owner gate: on a new store the command
  writes the sentinel only after the owner names the write, as the row `ValkeyRoadmapSentinelMissing`
  above and the `valkey-roadmap` section of `docs/CLUSTER.md` state. Keep the command name
  `devops k8s valkey-roadmap-check` and the option `--init-sentinel` unchanged, so the flag check of
  `devops docs check` still resolves them, and keep any link to `docs/CLUSTER.md` free of a
  fragment, because `A missing sentinel` is a list item and not a heading.
  - Verification: `$ sed -n 554p k8s/README.md | grep -c "only after the owner names the write" && uv run devops docs check && uv run pre-commit run rumdl-check --hook-stage manual --files k8s/README.md`
- [ ] 2.3 In the module docstring of `tests/valkey/test_roadmap_state_acl_contract.py:7-9`, replace
  `the release gate of the Service (ADR 0068): sweep reads the sentinel under its read selector, and
  router writes it` with `router writes and reads the sentinel, which the start gate of the Service
  reads (ADR 0068), and sweep reads it as a stage or runner Job does at require_sentinel`. Keep the
  sentence about the refusals that `devops k8s valkey-roadmap-check` reads, and keep the hash
  sentence unchanged.
  - Verification: `$ ! git grep -n "release gate" tests/valkey/test_roadmap_state_acl_contract.py && git grep -c "router writes and reads the sentinel" tests/valkey/test_roadmap_state_acl_contract.py && uv run pytest -n 4 tests/valkey/test_roadmap_state_acl_contract.py`

## Workflow follow-up

- Archive the change as the last commit of the pull request, with
  `uv run devops openspec archive 9510-a-record-run-fails-the-workspace`.
- Pending an agent: run `uv run pytest -n 4 tests/config/test_isolation_tripwire.py` on the merged
  default branch and post the pass count, or the failing test id and its assertion, in one comment
  on #9510.
