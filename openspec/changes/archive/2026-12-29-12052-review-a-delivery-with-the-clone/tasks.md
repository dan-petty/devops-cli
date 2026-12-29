# Tasks

## 1. The reviewer of defects of a delivery reads the clone

Kind: behavior.

- [x] 1.1 Write the failing tests in `tests/roadmap/steps/test_roadmap_step_review_confirm.py`: the read tools and the judged head, two runs with one request, the joined reply, a discard with no place, a failed run, and a clone without the head.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_review_confirm.py`
- [x] 1.2 Add `delivery_replies` and the prompt `roadmap_review_delivery.md`, and call it in the phase `agent`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps tests/ai/client/test_agent_names.py`

## 2. The confirm run decides the statements of a delivery

Kind: behavior.

- [x] 2.1 Write the failing tests: the statements of both reviewers, false and small statements, and no statement.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_review_confirm.py`
- [x] 2.2 Share the confirm run between the plan and the delivery, and add the prompt `roadmap_review_confirm_delivery.md`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_review_confirm.py tests/roadmap/test_roadmap_limit_classes.py`

## 3. Documents

Kind: documents.

- [x] 3.1 Update `docs/roadmap/jobs.md`, `docs/ROADMAP_WORKFLOW.md` and the setting descriptions, and regenerate the documents.
  - Verification: `$ uv run devops docs generate`
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release, read the first 10 reviews of deliveries. Post one comment on #12052 with the count of the places, the time and the cost of each review.
- Pending an agent: 7 days after the release, compare the rounds and the later repairs of the Service pull requests with the numbers of the proposal. Post one comment on #12053.
