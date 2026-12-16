# Tasks

## 1. Read the living specs in the superseded-citation test

Kind: behavior. Reads: `tests/invariants/test_adr_superseded_citations.py`, `openspec/specs/`, `docs/adr/`. Changes: `tests/invariants/test_adr_superseded_citations.py`.

- [x] 1.1 Write the failing tests. `test_scan_reads_the_living_specs` asserts that the scan reads `openspec/specs/decision-steps/spec.md`. `test_history_exceptions_of_a_living_spec_name_a_cited_record` asserts that each key under `openspec/specs/` names a file that exists, a record that the file cites, and a reason.
  - Verification: `$ uv run pytest -n 0 tests/invariants/test_adr_superseded_citations.py -k living_spec` ends with `1 failed, 1 passed` before task 1.2: the scan test fails and names `openspec/specs/decision-steps/spec.md`, and the exception test passes with no key.
- [x] 1.2 Add `openspec/specs` to `_SCANNED`.
  - Verification: `$ uv run pytest -n 0 tests/invariants/test_adr_superseded_citations.py -k living_spec` passes. The test `test_code_tests_and_workflows_cite_no_superseded_adr` fails until task 1.3 and the archive commit are done: the archive applies the deltas.
- [x] 1.3 Add one `_HISTORY_EXCEPTIONS` key, with a reason, for each file and record of kind 3 (24 keys for 8 files).
  - Verification: `$ uv run pytest -n 0 tests/invariants/test_adr_superseded_citations.py -k living_spec` passes. The census of the remaining citations (`PYTHONPATH=. uv run python .data/agent/scratch/scan.py`) lists only the 13 citations of kind 1 and kind 2 that the deltas and the Purpose edits move.

## 2. Cite the record in force in the Purpose lines and in the ADR guide

Kind: other. Reads: `docs/adr/`, `openspec/specs/`. Changes: `openspec/specs/decision-steps/spec.md`, `openspec/specs/decision-workflows/spec.md`, `openspec/specs/roadmap-state/store/spec.md`, `openspec/specs/research-store/spec.md`, `docs/adr/README.md`.

- [x] 2.1 Change the Purpose lines in place: `decision-steps` and `decision-workflows` cite ADR 0044, `roadmap-state/store` cites ADR 0047, and `research-store` cites ADR 0066.
  - Verification: `$ git grep -n -E "ADR 00(44|47|66)" -- openspec/specs/decision-steps/spec.md openspec/specs/decision-workflows/spec.md openspec/specs/roadmap-state/store/spec.md openspec/specs/research-store/spec.md` prints the Purpose line of each file (line 4 or 5). It also prints line 9 of `research-store`, which already cites ADR 0066.
- [x] 2.2 Name `openspec/specs/` as a scan root in `docs/adr/README.md`, in the rule that asks to move the citations of a superseded record.
  - Verification: `$ git grep -n "openspec/specs" -- docs/adr/README.md` prints the line of the rule.
- [x] 2.3 Run the check of the ADR documents and of the spec structure.
  - Verification: `$ uv run pre-commit run rumdl-check --files docs/adr/README.md && uv run pre-commit run openspec-validate --all-files`

## Workflow follow-up

- Pending an agent: after the merge, run `uv run pytest -n 0 tests/invariants/test_adr_superseded_citations.py` and `git grep -n -E 'ADR[ -]?0*(2|14|16|19|20|21)\b' -- openspec/specs/decision-steps openspec/specs/decision-workflows openspec/specs/roadmap-item-labels openspec/specs/roadmap-owner-question openspec/specs/roadmap-state openspec/specs/ci-freshness openspec/specs/roadmap-job-grades` on `main`. The test must pass, and the `git grep` must print no line. Post both results in one comment on #8974.
