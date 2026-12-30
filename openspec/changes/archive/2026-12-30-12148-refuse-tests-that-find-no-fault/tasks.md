# Tasks

## 1. State the rule for tests and for plans

Kind: documents.

- [x] 1.1 `docs/TESTING.md` holds the question, the kinds to refuse and the kinds that stay
  - Verification: `$ uv run pre-commit run rumdl-check --all-files`
- [x] 1.2 `openspec/config.yaml` lets a removal and a change of a document have no scenario for a test
  - Verification: `$ uv run pre-commit run openspec-validate --all-files`

## 2. State the rule in the prompts

Kind: prompts.

- [x] 2.1 The writers (`roadmap_refine_reply.md`, `roadmap_stage_coder.md`) ask for no such test, and the reviewers (`roadmap_stage_verify.md`, `roadmap_review_defects.md`, `roadmap_review_confirm.md`) use the same rule
  - Verification: `$ git grep -n "only a correct change" src/devops_cli/ai/tasks`
- [x] 2.2 The snapshot that copies `roadmap_stage_coder.md` is deleted with its test
  - Verification: `$ uv run pytest -n 0 --no-cov tests/roadmap/stage/test_roadmap_stage_agent_workspace.py`
