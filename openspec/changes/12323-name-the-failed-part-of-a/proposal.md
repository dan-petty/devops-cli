# Proposal

## Why

The tests in `tests/commands/test_brain_endpoint_visibility.py` compare the records of a brain search with an expected list, but `_search` (`tests/commands/test_brain_endpoint_visibility.py:146-153`) reads only `records` from the JSON answer (`:140-144`). When a tier of the search fails or stops at its limit, the command exits 0 with fewer records and names the failed tier in `unavailable` (`src/devops_cli/roadmap/brain_service.py:934-945`), and the server logs the cause only at DEBUG (`src/devops_cli/roadmap/brain_service.py:855`). The test then fails as `assert [] == [...]` without the failed part or its cause (#12323).

## What Changes

- In `tests/commands/test_brain_endpoint_visibility.py`, make `_search` read the search answer once and assert that its `tier` is not `unavailable` and that `unavailable` is empty. The `AssertionError` message names the tier and each unavailable part.
- Add an autouse fixture to the same test file that calls `caplog.set_level(logging.DEBUG, logger="devops_cli.roadmap")`, so the DEBUG lines of the roadmap package, including `The entries tier of the project brain failed: <error>` (`src/devops_cli/roadmap/brain_service.py:855`), appear in the captured log section of a failed test report.
- Set `skip_specs: true` in `.openspec.yaml`: this is a test-only edit with no observable behavior change for a consumer, so it carries no spec delta.
- No test is added. A test of `_search`, of the log capture level or of the captured log text would test a helper that only tests use, which `docs/TESTING.md` ("Which change gets a test") excludes. The command that shows the result is `uv run pytest -n 4 tests/commands/test_brain_endpoint_visibility.py`. A repeatable manual fault check makes `brain_durable.search_entries` raise `BrainStoreError` in the focused test and confirms that the failure report names `entries` and the error text.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None. No requirement changes; `skip_specs: true` records this.

## Impact

Only `tests/commands/test_brain_endpoint_visibility.py` and the change's `.openspec.yaml`. No product code, command, option, message, manifest or dependency changes.

## Feasibility

The premise holds in this checkout at `5f8ab8b16`. `_search` drops `tier` and `unavailable` (`tests/commands/test_brain_endpoint_visibility.py:146-153`); the JSON answer holds both (`src/devops_cli/roadmap/brain_service.py:207-224`); `search_brain` fills `unavailable` from each tier's answered flag (`src/devops_cli/roadmap/brain_service.py:934-943`); and `_entries_records` catches `BrainStoreError` and logs the error at DEBUG under `devops_cli.roadmap.brain_service` (`src/devops_cli/roadmap/brain_service.py:844-856`). A probe with an autouse fixture calling `caplog.set_level(logging.DEBUG, logger="devops_cli.roadmap")` printed `Captured log call` with `DEBUG devops_cli.roadmap.brain_service ... boom-text` on a failed test. The current module passes: `uv run pytest -q -p no:logfire -p no:pytest_logfire -p no:randomly -o addopts="" tests/commands/test_brain_endpoint_visibility.py` reported `57 passed in 36.88s`. The merged change #12321 (closed) raised the fixture server budget from 8 s to 30 s; that limit is not the fault this issue addresses. The failure of 2026-12-31 in #12316 (closed as completed) is issue data and is not re-measured here; this test diagnostics change needs no live read.

**Premise verdict:** holds

## Existing Tool Considered

The issue alternatives check records the verdict `in-use` for pytest `caplog` (`https://deps.dev/pypi/pytest`, MIT). The repository already uses `caplog` in its command tests, for example `tests/commands/test_brain_endpoint_writes.py:333-355`. This change uses `caplog` at DEBUG for the failed-test report and adds the `_search` assertions for the gap that the alternatives check lists. No new tool or product code is built, and no internal code is deleted. The written cost is one autouse fixture and one assertion in `_search`, about 15 minutes to build and keep.
