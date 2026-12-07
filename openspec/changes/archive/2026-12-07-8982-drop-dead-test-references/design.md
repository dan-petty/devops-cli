# Design

## Decisions

- Use `@pytest.mark.mutation_skip` (not containing `bwrap`, `k8s`, `record`, or `openspec_contract`) so marker substring checks in `tests/conftest.py` and `tests/support/scanner_recording.py` never collide with it.
- Keep `REQUEST_PLAN_COMMANDS`, `NO_EXTERNAL_REQUEST_COMMANDS`, and `SCENARIO_NAMES` plain lists/tuples in the 3 parametrized files and wrap `pytest.param(..., marks=pytest.mark.mutation_skip)` inside `@pytest.mark.parametrize(...)` so non-parametrized tests reading those tables continue working unchanged.
- Replace `test-ratchets` with a REMOVED delta and delete `openspec/specs/test-ratchets/` after archive, and use REMOVED + ADDED deltas on `invariant-test-execution` so both requirement/scenario titles and bodies drop `four files` and `test-tree`.

## Rejected alternatives

- Only deleting the 8 dead `--deselect` lines: rejected because `--deselect` paths silently go stale again when tests move or are deleted.
- Maintaining the invariant file list in `docs/TESTING.md` manually: rejected because no check enforces it and `tests/invariants/` itself is the authoritative list.
