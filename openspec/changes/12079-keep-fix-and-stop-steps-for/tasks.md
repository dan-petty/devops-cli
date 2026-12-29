# Tasks

## 1. Keep the fix and stop steps of a head with open defects

Kind: behavior. Reads: `src/devops_cli/roadmap/steps/watch.py`, `src/devops_cli/roadmap/steps/review_state.py`, `src/devops_cli/github/review_records.py`, `tests/roadmap/steps/test_roadmap_due_steps.py`. Changes: `tests/roadmap/steps/test_roadmap_due_steps.py`, `src/devops_cli/roadmap/steps/watch.py`.

- [ ] 1.1 Write the failing tests in `tests/roadmap/steps/test_roadmap_due_steps.py` beside `test_the_gate_of_the_reviews_decides_the_step_of_a_green_head` (lines 808-837). Import `ReviewRecord` from `devops_cli.github.review_records`. Add a parametrized test for a green bot draft with `draft=True`, `is_bot=True`, `labels=("verdict/mergeable",)`, `head_sha="a" * 40`, `checks=_passing_checks()`, and a `ReviewRecordsSummary(pull_request=101, repo="owner/repo", head=head, records=(ReviewRecord(head=head, verdict=ReviewVerdict.DEFECTS, lens=Persona.CHALLENGER),))`. Assert `ReviewNext.FIX` gives `(DueStep.FIX_CHECKS,)`, `ReviewNext.STOP` gives `(DueStep.STOP,)`, and `ReviewNext.READY` gives no `DueStep.READY` (design D2).
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_due_steps.py` (fails before 1.2, passes after)
- [ ] 1.2 In `_ready_steps` of `src/devops_cli/roadmap/steps/watch.py:503-513`, remove the unconditional `open_defect_lenses` return at `:506-507` and apply the check only in the `state.review is None` and `state.review is ReviewNext.READY` branches, as in design D1. Keep the `_owner_holds` guard and the `_REVIEW_STEPS` branch unchanged (design D1).
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_due_steps.py`
  - Verification: `$ uv run ruff check src/devops_cli/roadmap/steps/watch.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/steps/watch.py`

## 2. Integration checks

Kind: other. Reads: `openspec/changes/12079-keep-fix-and-stop-steps-for/proposal.md`, `openspec/specs/roadmap-watch-row/spec.md`. Changes: none.

- [ ] 2.1 Prove that the change folder and the spec delta are valid, and that the changed test module and source file pass the lint gate.
  - Verification: `$ uv run devops openspec validate 12079-keep-fix-and-stop-steps-for --strict`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_due_steps.py`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 12079-keep-fix-and-stop-steps-for` after every task is ticked and the checks pass, so the delta updates the requirement in `openspec/specs/roadmap-watch-row/spec.md`.
- Pending an agent: after the merge, run `uv run pytest -n 4 tests/roadmap/steps/test_roadmap_due_steps.py` on the merged commit and post one comment on #12079 with the pass count and that the FIX and STOP cases with a current-head `defects` record pass. The command must exit 0.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
