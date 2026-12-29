# Tasks

## 1. One reply names each defect of the two runs

Kind: behavior.

- [x] 1.1 Write the failing tests in `tests/roadmap/steps/test_roadmap_step_review_confirm.py`: the joined reply, a finding with no place, a mergeable run that adds nothing, and a discard with no place.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_review_confirm.py`
- [x] 1.2 Join the replies of the two runs in `_joined` of `src/devops_cli/roadmap/steps/review_confirm.py`, and ask for each defect in the prompt `roadmap_review_delivery.md`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_review_confirm.py`

## Workflow follow-up

- Pending an agent: 7 days after the release, compare the rounds and the later repairs of the Service pull requests with the numbers of the proposal. Post one comment on #12053.
