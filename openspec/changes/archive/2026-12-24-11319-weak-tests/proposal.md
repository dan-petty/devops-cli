# Proposal: #11319

## Why
Five tests pass when the behavior in their name is broken (#11319). The lint rule for `pytest.raises` accepts each `as <name>`, also when the test never reads the name. No lint rule refuses `or True` in an assertion.

## What Changes
- The test of the brain task metrics seeds one orphan key. So the repair removes a key, and the assertion on `BRAIN_KEYS_REMOVED_TOTAL` stands without `or True`.
- The pipeline test compares the exit code and the output of a missing path and of an unsafe function name.
- The two Cosign dry-run tests compare the whole request plan.
- The repomap test compares the whole node of the TypeScript file.
- The test of the configuration document looks for the headings of the sections `ssh`, `telemetry` and `ai`, and for one environment variable.
- The ast-grep rule `test-pytest-raises-checks-error` refuses a bound name that the test does not read after the block and before the next `as` with the same name.
- Ruff selects `SIM222`.

The change alters tests, lint rules and documents. No command, message, manifest or service changes, so the change has no spec delta.

## Capabilities
None.

## Impact
A commit with an unread `pytest.raises` name or with `or True` fails the hooks `ast-grep-scan` or `ruff-check`. The change fits one pull request.

## Feasibility
Each mutation ran on `main` at ba8cf6c44 with the old tests, and all of them passed. With the new tests, each mutation fails its test:

| Mutation | Old test | New test |
| :--- | :--- | :--- |
| `run_pipeline_cmd` does not check the function name | 1 passed | 1 failed |
| `run_pipeline_cmd` does not check the path | 1 passed | 1 failed |
| `_polyglot_to_file_node` returns `None` | 1 passed | 1 failed |
| `count_removed_keys` does not emit `BRAIN_KEYS_REMOVED_TOTAL` | 1 passed | 1 failed |
| `plan_docker_sign` and `plan_docker_verify` return no request | 2 passed | 2 failed |
| `generate_configuration_docs` leaves out the section `ai`, `ssh` or `telemetry` (3 runs) | 1 passed in each run | 1 failed in each run |

The old brain test removed no key, so `or True` hid a missing setup: without it, the test failed on the unchanged source.

With this change on 36265bad6, a scan of `tests/` finds 1203 names that `pytest.raises` binds, and the test reads each of them. The full scans of the new ast-grep rule and of `SIM222` report no other fault. The time of `ast-grep scan` stays at 21.4 s of processor time.

## Existing Tool Considered
Ruff 0.17.8 and ast-grep, which the hooks already run. `SIM222` covers `or True`. Ruff `F841` reports a name that the function never reads, but not a name that has one read binding and one unread binding, and not a read inside the block that raises. The ast-grep rule covers these cases. The change deletes no internal code.
