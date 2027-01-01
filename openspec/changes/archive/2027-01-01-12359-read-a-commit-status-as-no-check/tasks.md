# Tasks

## 1. Read the rollup without the hidden nodes

Kind: code.

- [x] 1.1 Write the tests for a `null` node beside a passed run, beside a failed run and alone, and for a pull request of Renovate.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_watch_row.py tests/roadmap/test_roadmap_renovate_repair.py`
- [x] 1.2 Leave out the `null` nodes in the two places that read the rollup.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_watch_row.py tests/roadmap/test_roadmap_renovate_repair.py`
- [x] 1.3 Write the rule in the specs.
  Verification: `$ openspec validate --specs --strict`

## Workflow follow-up

- Pending an agent: 24 hours after the release, count the lines "The row watch of" with "NoneType" in the log of `roadmap-sweep`, and post the count on #12359 (before: 33 in 20 hours).
