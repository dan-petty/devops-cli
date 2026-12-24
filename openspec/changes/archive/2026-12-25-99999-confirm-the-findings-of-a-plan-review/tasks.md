# Tasks

## 1. The search and the confirm run

- [x] 1.1 Add the tests of the search, the confirm run and their failures, which fail on the base, and the test that a pull request with code gets no other call
  - Verification: `$ uv run pytest tests/roadmap/steps/test_roadmap_step_review_confirm.py -q`
- [x] 1.2 Add the prompts `roadmap_review_search.md` and `roadmap_review_confirm.md`, the module `review_confirm.py` and its call in `agent_phase`, and make `stopped_error` of the refine judge public
  - Verification: `$ uv run pytest tests/roadmap/steps/test_roadmap_step_review_confirm.py tests/roadmap/refine/test_roadmap_refine_judge_limits.py -q`
- [x] 1.3 Give each new limit constant its class
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_limit_classes.py -q`

## 2. Documents

- [x] 2.1 Describe the two runs, their budget and their cost in the documents and in the settings, and generate the reference again
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: run the confirm prompt of `src/devops_cli/ai/tasks/roadmap_review_confirm.md` again on the 157 judged statements of the trial. Post the count of the kept statements for each group (blocking, small, false) in one comment on the item.
- Pending an agent: 7 days after the release, read the reviews of the plan pull requests of these 7 days. Count the plans that a review stopped and the plans that passed, and judge a sample of 10 against the source. Post the counts in one comment on the item.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
