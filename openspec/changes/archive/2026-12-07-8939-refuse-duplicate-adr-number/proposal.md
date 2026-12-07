# Proposal: #8939

## Why
`record_problems` builds `numbers = {f"{adr.number:04d}": adr for _, adr in records}`, silently overwriting earlier records when two files share the same 4-digit ADR number. Concurrent branches taking the same number pass checks individually and create duplicate-number records after merging.

## What Changes
- Count files per 4-digit ADR number in `record_problems` (`src/devops_cli/docs/adr_records.py`) using `collections.Counter`, reporting one problem line naming every conflicting file when a number appears more than once.
- Document the unique-number and rebase rule in the `Approval` section of `docs/adr/README.md`.
- Add the duplicate-number case to `test_a_record_that_breaks_a_rule_is_a_problem` in `tests/docs/test_docs_adr_records.py` and add the requirement to `openspec/specs/adr-records/spec.md`.

## Capabilities
- `adr-records`: `record_problems` and the invariant test reject two decision records with the same number.

## Impact
- `src/devops_cli/docs/adr_records.py`
- `docs/adr/README.md`
- `tests/docs/test_docs_adr_records.py`
- `openspec/specs/adr-records/spec.md`

## Feasibility
Confirmed in `src/devops_cli/docs/adr_records.py:280-300` and `tests/invariants/test_adr_records.py`.

## Existing Tool Considered
`adr-tools` (`adr new`) increments the local directory maximum and cannot detect duplicate numbers across branches or files; extending `record_problems` with `collections.Counter` integrates directly with the existing invariant test. Cost: ~5k tokens and 30 minutes.
