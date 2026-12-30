# Tasks

## 1. State the rule for tests and for plans

Kind: documents.

- [x] 1.1 `docs/TESTING.md` holds the question, the kinds to refuse and the kinds that stay
  - Verification: `$ uv run pre-commit run rumdl-check --all-files`
- [x] 1.2 `openspec/config.yaml` lets a removal and a change of a document have no scenario for a test
  - Verification: `$ uv run pre-commit run openspec-validate --all-files`

## 2. State the rule in the prompts

Kind: prompts.

- [x] 2.1 The writers (`roadmap_refine_reply.md`, `roadmap_stage_coder.md`) ask for no such test, the five prompts of the reviewers use the same rule, and `roadmap_implement.md` lets the agent delete such a test
  - Verification: a replay of the review on archived plans. The pull request holds the result.
- [x] 2.2 The snapshot that copies `roadmap_stage_coder.md` is deleted with its test, and a new test checks the verdict lines and the sample line of the prompt
  - Verification: `$ uv run pytest -n 0 --no-cov tests/roadmap/stage/test_roadmap_stage_agent_workspace.py tests/roadmap/stage/test_roadmap_stage_plan_checks.py`

## Workflow follow-up

- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
