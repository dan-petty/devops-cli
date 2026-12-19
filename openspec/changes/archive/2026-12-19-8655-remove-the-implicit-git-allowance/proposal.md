# Proposal: #8655

## Why
The process guard of the test suite let each test start a real git. No check showed which tests start git, and no check stopped a new one. ADR 0056 defers the removal of this allowance to this item.

## What Changes
- `_is_allowed_process` in `tests/conftest.py` no longer allows `git`. A real git start needs `@pytest.mark.live("git")`.
- A `pytest_runtest_setup` hook reads the edge marks before pytest sets up the fixtures of a test, so a session-scoped fixture can start git in a marked test.
- Each test file that started real git carries a module-level `pytestmark` with `live("git")`.
- `docs/TESTING.md` names the new rule and no longer lists #7533.

## Capabilities
- `test-git-live-mark` (new).

## Impact
Test suite only. A new test that starts real git with no mark fails.

## Feasibility
The full suite run with the allowance removed gave failures in 177 test files. Each file passes after the mark.

## Existing Tool Considered
pytest markers and the hook `pytest_runtest_setup`. No new tool.
