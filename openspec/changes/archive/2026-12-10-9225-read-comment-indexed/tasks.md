# Tasks

## 1. Offer the tool when the request names it

Kind: behavior. Reads: `src/devops_cli/roadmap/alternatives.py`. Changes: `src/devops_cli/roadmap/alternatives.py`, `src/devops_cli/ai/tasks/roadmap_alternatives.md`, `tests/roadmap/test_roadmap_alternatives.py`.

- [x] 1.1 Tests for a request with comments that fit, a request with indexed comments and the tool list fail first.
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_alternatives.py -q -n 4`
- [x] 1.2 `job_comments_fit`, `comments_indexed` and the conditional tool; the prompt line leaves.
  - Verification: `$ uv run pytest tests/roadmap -q -n 4`

## 2. Documents

- [x] 2.1 The spec of the agent says when the tool is offered.
  - Verification: `$ uv run devops docs check`
