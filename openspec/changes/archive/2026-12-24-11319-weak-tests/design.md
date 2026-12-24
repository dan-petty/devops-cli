# Design

## Decisions
- The ast-grep rule looks at the nodes after the `with` statement and after each block around it, up to the function. A recursive utility rule, `read-before-binding`, goes from sibling to sibling. It stops at the first read of the name or at the next `as` with the same name. The rule tests in `.ast-grep/rule-tests/test-pytest-raises-checks-error-test.yml` show each case.
- A read inside the block is no read. The error ends the block, so the line never runs.
- The rule also applies to a call with `match=`. A name that no line reads has no use there.

## Rejected alternatives
- **A `stopBy` rule with the pattern `$NAME` in place of the recursive rule.** `stopBy` does not use the name that the rule captured, so it stopped at each `as` with any name. The scan then reported 22 bindings that their tests read, such as `tests/docker/test_engine_endpoint.py:341`.
- **Ruff `F841` alone.** It reports no error for a function that binds `raised` two times and reads it one time.
- **A new ast-grep rule for `or True`.** `SIM222` reports `assert value or True`, and also `or "text"`.
- **A test that reads `select` of `pyproject.toml`.** No test asserts a value of a configuration file (`docs/TESTING.md`, "Which change gets a test"). The command in the tasks proves the rule.
