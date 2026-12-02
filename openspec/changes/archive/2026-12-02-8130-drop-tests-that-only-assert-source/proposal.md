# Proposal: #8130

## Why

Some tests only compare a constant, an enum member, a table or a registry of `src/` with a literal text or number, or check its length. A change of that content that changes no logic fails them, and each such change needs an edit of the test (#8130). The owner asked to remove them. This extends the rule of #6060, which removed the tests that assert a value of a manifest or config file.

## What Changes

- Delete 70 tests of 66 files whose every assert compares such content with a literal. Examples: the members of an enum, the names of a registry, the fields of a model, the text of a help string or a docstring, the value of a limit, and the count of the cases of an evaluation set.
- Rewrite 6 tests that hold one such assert among others: each keeps its relation assert and loses the literal one.
- Delete the test-local copies and fixtures that only the deleted tests used.
- Keep each test that runs code, and each test of a relation between two sources, such as a bound between two limits or a table that names only members of an enum.
- Keep as a gray case, for the owner: the environment allow lists of the subprocess boundary, the MCP server name, the SARIF fingerprint key, the metric catalog tests, the stored status names of a sweep and a probe, the write-mode registry of `gh`, and the token permissions of a row. A person decides on them.
- The change has no spec delta, so it sets `skip_specs: true`. It fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None.

## Impact

- Tests: 67 files of `tests/`. No file of `src/` changes, and `tests/gate/` and `tests/invariants/` stay with #7231 and #6082.

## Feasibility

- A scan of the tests listed 15 tests that assert only imported constants and 144 that call nothing of the project and assert over imported names. Each test was read before its removal; the scan is a heuristic and is not kept.
- `uv run ruff check` of the touched files passes after the removal of the unused imports.

## Existing Tool Considered

None needed: the change deletes tests and builds no tool. syrupy snapshots stay the form for an output whose whole text is the contract.
