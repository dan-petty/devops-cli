# Tasks

## 1. Refuse a stub text whose first word is a placeholder word

Kind: behavior. Reads: `src/devops_cli/roadmap/pull_form.py`, `src/devops_cli/roadmap/refine/refine.py`, `tests/roadmap/test_roadmap_pull_form.py`, `tests/roadmap/refine/test_roadmap_refine_placeholder.py`. Changes: `tests/roadmap/test_roadmap_pull_form.py`, `tests/roadmap/refine/test_roadmap_refine_placeholder.py`, `src/devops_cli/roadmap/pull_form.py`.

- [ ] 1.1 Write the failing tests first (design D1, D2).
  In `tests/roadmap/test_roadmap_pull_form.py`, add `Placeholder reason.`, `Placeholder evidence.`, `Placeholder with different words.`, `  - PLACEHOLDER value.` and `TODO: run the script` to the parameter list of `test_a_stand_in_text_is_a_placeholder`, and add `Placeholder reason.` to the list of `test_reply_text_refuses_a_placeholder_with_its_error_type`. Add `The placeholder of the template stays in the body.`, `None of the tests pass.` and `Test results show a pass.` to the list of `test_a_real_text_is_no_placeholder`, which already holds `Draft the release notes` and `Ignore the pending items`; those two stay valid.
  In `tests/roadmap/refine/test_roadmap_refine_placeholder.py`, add two tests. The first validates `CannotBuild(reason="Placeholder reason.", evidence="Placeholder evidence.", agent_command=["echo test"])` and asserts that the error types are `[PLACEHOLDER_ERROR_TYPE]`, then validates `CannotBuild` with `reason` `The placeholder of the template stays in the body.` and a real `evidence` and asserts that it passes. The second gives the fake model the JSON `{"proposal": null, "cannot_build": {"reason": "Placeholder reason.", "evidence": "Placeholder evidence.", "agent_command": ["echo test"]}}` for the item of the `store` fixture, runs `_plan` and `apply_refine`, and asserts that `plan.failed_items` holds one failure with `placeholder` `True`, that `len(model_fake.sent)` is 2, that `store.comments_on(1)` and `store.job_writes()` are empty, and that the job record and `store.item(1)` are the item before the round. On the base these tests fail: `is_placeholder("Placeholder reason.")` is `False` (`src/devops_cli/roadmap/pull_form.py:154-158`).
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_pull_form.py tests/roadmap/refine/test_roadmap_refine_placeholder.py` (fails before 1.2, passes after)
- [ ] 1.2 In `src/devops_cli/roadmap/pull_form.py`, add the module-level table `_PLACEHOLDER_LEAD_WORDS: Final[frozenset[str]]` beside `_PLACEHOLDERS` with the 14 words of design D2 (`x`, `y`, `xx`, `xxx`, `foo`, `bar`, `tbd`, `todo`, `wip`, `fixme`, `placeholder`, `lorem`, `n/a`, `na`) and a comment that names #12038 and the rule. Delete the 15 entries `x`, `y`, `xx`, `xxx`, `foo`, `bar`, `tbd`, `todo`, `wip`, `fixme`, `placeholder`, `n/a`, `na`, `lorem ipsum` and `placeholder not final` from `_PLACEHOLDERS`, which keeps the 14 entries of design D2 (`test`, `none`, `nothing`, `summary`, `description`, `title`, `body`, `why`, `text`, `probe`, `ignore`, `pending`, `draft`, `temporary`). Add the helper `_first_word` and make `is_placeholder` refuse a text whose first word is in `_PLACEHOLDER_LEAD_WORDS`, keeping the whole-text rule of `_PLACEHOLDERS` and the lead `not yet:` (design D1). Change neither `_PLACEHOLDER_EDGES`, `_PLACEHOLDER_LEAD`, `ends_cut`, `_reply_text` nor `ReplyText`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_pull_form.py tests/roadmap/refine/test_roadmap_refine_placeholder.py`
  - Verification: `$ uv run ruff check src/devops_cli/roadmap/pull_form.py tests/roadmap/test_roadmap_pull_form.py tests/roadmap/refine/test_roadmap_refine_placeholder.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/pull_form.py`

## 2. Integration checks

Kind: other. Reads: `src/devops_cli/roadmap/pull_form.py`, `src/devops_cli/roadmap/refine/refine.py`, `src/devops_cli/roadmap/implement/implement_pull.py`, `src/devops_cli/roadmap/repair.py`, `tests/roadmap/test_roadmap_pull_form.py`, `tests/roadmap/refine/test_roadmap_refine_placeholder.py`, `tests/roadmap/implement/test_roadmap_implement_phases.py`, `tests/roadmap/test_roadmap_repair.py`. Changes: none.

- [ ] 2.1 Run the tests of the call sites of `is_placeholder` (design, Risks) and the static checks of the changed source file. The stage plan check of `src/devops_cli/roadmap/implement/implement_pull.py:219` and the repair check of `src/devops_cli/roadmap/repair.py:151` take the new rule, and each test of the stage plan and of repair passes as it is.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_pull_form.py tests/roadmap/refine/test_roadmap_refine_placeholder.py tests/roadmap/implement/test_roadmap_implement_phases.py tests/roadmap/test_roadmap_repair.py`
  - Verification: `$ uv run ruff check src/devops_cli/roadmap/pull_form.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/pull_form.py`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 12038-refuse-a-stub-text-as-the` after every task is ticked and the checks pass, so the delta writes both requirements into `openspec/specs/pull-request-form/spec.md` and `openspec/specs/roadmap-refine-cannot-build/spec.md`.
- Pending an agent: after the pull request merges, run `uv run pre-commit run openspec-validate --all-files` and `uv run pytest -n 4 tests/roadmap/test_roadmap_pull_form.py tests/roadmap/refine/test_roadmap_refine_placeholder.py`, and post in one comment on #12038 that both commands exit 0, `tests/roadmap/test_roadmap_pull_form.py` passes, and `openspec/specs/roadmap-refine-cannot-build/spec.md` holds the requirement for a `cannot_build` reply with a stub reason or evidence.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
