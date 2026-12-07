# Tasks

## 1. The plan body accepts a breaking change

Kind: behavior. Reads: `src/devops_cli/roadmap/pull_form.py`, `tests/roadmap/test_roadmap_pull_form.py`. Changes: `src/devops_cli/roadmap/pull_form.py`, `src/devops_cli/lang/en/messages.py`, `tests/roadmap/test_roadmap_pull_form.py`.

- [x] 1.1 Write the case `test_a_plan_text_that_marks_a_breaking_change_is_accepted` in `tests/roadmap/test_roadmap_pull_form.py`: `build_plan_body` of a text that holds `BREAKING CHANGE:` returns a body that holds it, and `plan_body_problems` finds no problem. It fails on the base, which raises `ValidationError` with the text of `form_body_breaking`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_pull_form.py` fails on the base
- [x] 1.2 Delete the check `if "BREAKING CHANGE" in body:` of `plan_body_problems` and the message `form_body_breaking`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_pull_form.py tests/commands/test_pr_form_check.py` passes
- [x] 1.3 Check that no reader of the message stays: `git grep -n form_body_breaking -- src tests docs` prints nothing.
  - Verification: `$ ! git grep -n form_body_breaking -- src tests docs`

## 2. The change artifacts

Kind: other. Reads: `openspec/changes/7921-accept-where-a-repository-calls-a/`. Changes: the same folder.

- [x] 2.1 Rewrite the plan of the first design (#8329): no profile fact, no option, one deleted rule. Validate the artifacts.
  - Verification: `$ uv run devops openspec validate 7921-accept-where-a-repository-calls-a --strict`
