# Tasks

## 1. Give the reviewers the comments

Kind: code.

- [x] 1.1 Write the tests: the comments of persons in order, no comment of a job or of another account, the newest comment whole, no key for an issue with no comment, and the comments in the input file of the phase `agent`.
  Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_review.py tests/roadmap/steps/test_roadmap_step_review_judge.py tests/roadmap/steps/test_roadmap_review_phases.py`
- [x] 1.2 Read the comments in `read_case` and carry them through the input file to the request.
  Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_review.py tests/roadmap/steps/test_roadmap_step_review_judge.py tests/roadmap/steps/test_roadmap_review_phases.py`

## 2. Say what a comment means

Kind: docs.

- [x] 2.1 Name the key in the prompts, and say in the prompt of the reviewer of the issue that a correction counts.
  Verification: `$ grep -l "comments" src/devops_cli/ai/tasks/roadmap_review_*.md`
- [x] 2.2 Write the rule in the spec and in `docs/roadmap/jobs.md`.
  Verification: `$ openspec validate --specs --strict`

## Workflow follow-up

- Pending an agent: 14 days after the release, count the reviews whose reason or evidence names a comment of the issue, and post on #12373 how many of them were right.
