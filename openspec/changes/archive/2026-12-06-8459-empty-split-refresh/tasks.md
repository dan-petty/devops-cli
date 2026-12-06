# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for `< 2` split parts validation + retry, real `Fit` count without `or 2`, prompt rule, split refresh messages/docs, and spec
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/refine/test_roadmap_refine_proposal.py`
- [x] 1.2 Add `RefinementProposal._split_requires_two_parts` and remove `or 2` in `refine.py`
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/refine/test_roadmap_refine_proposal.py`

## 2. Documents

- [x] 2.1 Update `roadmap_refine_reply.md`, `messages.py`, `docs/roadmap/refine.md`, and `roadmap-refine/proposal` spec
  - Verification: `$ uv run devops docs check`
