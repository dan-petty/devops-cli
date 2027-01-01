# Tasks

## 1. Keep the dependency

Kind: code.

- [x] 1.1 Write the tests for an open and a closed issue that the body names as `#N`, and for a number that only the section of refine holds.
  Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_blocked.py`
- [x] 1.2 In `validate_proposal`, add the numbers of `body_dependencies` of the text of a person.
  Verification: `$ uv run pytest -n 4 tests/roadmap/refine`
- [x] 1.3 Move the version of the rules, and say in the comment of refine what ends the wait.
  Verification: `$ uv run pytest -n 4 tests/roadmap/refine`
- [x] 1.4 Write the rule in `docs/roadmap/refine.md` and in the spec.
  Verification: `$ openspec validate --specs --strict`

## Workflow follow-up

- Pending an agent: 7 days after the release, count the refusals of refine whose evidence is a "Dependencies" sentence, and post the count on #12353 (before: 4 of 24 in 36 hours).
