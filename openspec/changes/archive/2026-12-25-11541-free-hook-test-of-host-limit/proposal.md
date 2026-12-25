# Free the commitizen hook tests of the host limit

## Why

The tests of the pre-push hook `commitizen-branch` run its real entry, which gives `cz check` 6 seconds (#11541). On a busy host `cz` does not end in that time. The hook then prints its line about the limit, and a test that looks for the result of `cz` fails.

## What Changes

- `run_commitizen_branch_hook` puts a stub `timeout` first on `PATH`. The stub removes the limit and runs its command.
- The test of the limit asks the helper for the stub that ends at once with 124. The helper `stub_timeout` goes away.

No product code and no hook changes: the hook keeps its limit of 6 seconds. The change alters no behavior that a consumer observes, so it sets `skip_specs: true` and has no spec delta. It fits one pull request.

## Capabilities

None.

## Impact

`tests/support/commitizen_branch_hook.py` and `tests/git/test_commitizen_branch_hook.py`.

## Feasibility

**The failure on demand:** with a `uv` on `PATH` that starts 7 seconds late, 8 of the 9 tests fail on the base with the line of the limit. With the change, the 9 tests pass with the same `uv`.

## Existing Tool Considered

The stub is a shell script of 3 lines, in place of a stub of 2 lines that the helper already had. No tool applies.
