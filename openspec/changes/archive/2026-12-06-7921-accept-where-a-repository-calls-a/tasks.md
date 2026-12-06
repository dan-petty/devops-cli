# Tasks

## 1. The plan body check accepts a breaking change

Kind: behavior. Reads: `src/devops_cli/roadmap/pull_form.py`, `src/devops_cli/lang/en/messages.py`, `tests/roadmap/test_roadmap_pull_form.py`. Changes: `src/devops_cli/roadmap/pull_form.py`, `src/devops_cli/lang/en/messages.py`, `tests/roadmap/test_roadmap_pull_form.py`.

- [x] 1.1 Write two cases in `tests/roadmap/test_roadmap_pull_form.py`: `plan_body_problems` of a valid plan body for issue 7921 that holds `BREAKING CHANGE` returns no problem, and `build_plan_body` of a valid `why` that holds the text returns a body that holds it. Both fail on the base, where the rule names `form_body_breaking`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_pull_form.py` fails on the base
- [x] 1.2 Delete the rule `if "BREAKING CHANGE" in body:` and its `problems.append` at `src/devops_cli/roadmap/pull_form.py:232-233`, and delete the message `form_body_breaking` at `src/devops_cli/lang/en/messages.py:1921-1923`. No test proves the rule, so no test goes with it.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_pull_form.py` passes
- [x] 1.3 Prove that no path of `src/`, `tests/` or `.devops/` names the deleted rule or the rejected profile fact.
  - Verification: `$ ! git grep -n -e form_body_breaking -e refuse_breaking -- src tests .devops`

## 2. The generated documents stay current

Kind: other. Reads: `docs/ERRORS.md`, `docs/CLI_REFERENCE.md`. Changes: the generated documents, when the deleted message names one.

- [x] 2.1 Run `uv run devops docs generate` in the tree of the change, and commit each document that it changes.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r f49dad217ebfa96f679816e5d88ddf51db5ff3c6..HEAD).
- #8301: the mark `!` of a pull request title, which commitizen checks (#8045).
