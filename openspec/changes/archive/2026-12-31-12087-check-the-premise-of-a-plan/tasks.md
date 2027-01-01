# Tasks

- [x] 1. Test a plan whose failure cannot occur from the premise run to the returned item, each other answer of the premise run, and a claim that the confirm run finds false
  - Verification: `$ uv run pytest tests/roadmap/stage/test_roadmap_stage_plan_review.py`
- [x] 2. Make the premise run in the plan check, and give its claim to the confirm run
  - Verification: `$ uv run pytest tests/roadmap/stage/test_roadmap_stage_plan_review.py tests/ai/client/test_agent_names.py`
- [x] 3. Give a claim to the confirm run as the statement that it does not hold
  - Verification: `$ uv run pytest tests/roadmap/steps/test_roadmap_step_review_confirm.py`
- [x] 4. Ask the stage agent for the verdict `false` when no real run reaches the failure
  - Verification: `$ uv run pytest tests/roadmap/stage/test_roadmap_stage_plan_review.py -k cannot_occur`
- [x] 5. Describe the premise run in the documents of the stage Job and of the review
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the first 20 stage Jobs with this change, read the log lines `The check of the plan ended` and the items that a premise verdict `false` returned. Post in one comment on #12087 how many of these returns were right.
