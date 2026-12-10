# Proposal

## Why

The pre-commit hook `adr-path-history` failed with exit code 124 on a busy host, because the import of its module loaded the doc generator and the whole CLI (1,013 modules). Issue #9306 states the same cause and the same acceptance lines as #9305. One change fixes both: see `9305-adr-hook-import`.

## What Changes

The change of #9305 covers it: `devops_cli.docs` gives its generator names on first use, and the hook imports the path collector and the ADR reader only after it finds a deleted path. #9306 adds the acceptance line that a test proves the import loads no generator. That test is `test_importing_the_hook_module_loads_no_generator_or_cli` in `tests/docs/test_docs_adr_path_history.py`.

## Capabilities

### Modified Capabilities

- `adr-records`: see the archived change `9305-adr-hook-import`, which holds the requirement.

## Impact

None beyond the change of #9305.

## Feasibility

Confirmed with the tests of #9305, which fail on main.

## Existing Tool Considered

PEP 562 `__getattr__` and function-level imports, as in #9305.
