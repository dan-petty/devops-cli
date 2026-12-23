# Tasks

## 1. Tests

- [x] 1.1 Record the scenarios `pinned_corpus` and `unfetched_commits`
  - Verification: `$ uv run pytest tests/core/test_git_contract.py tests/core/test_git_recording.py`
- [x] 1.2 Give the answers with `git_fake` and remove the module mark
  - Verification: `$ uv run pytest tests/roadmap/test_brain_service.py tests/roadmap/test_roadmap_inbox_command.py tests/roadmap/test_roadmap_draft_readiness.py tests/commands/test_review_scope.py tests/commands/test_review_pr_post.py tests/ai/review tests/ai/benchmark tests/ai/rag/test_gateway_reranker.py`
- [x] 1.3 Keep the mark only on the test that checks the real git
  - Verification: `$ uv run pytest tests/commands/test_devcontainer.py tests/invariants/test_hermetic_floor.py`

## 2. Documents

- [x] 2.1 Name the fixture `outside_git` in `docs/TESTING.md`
  - Verification: `$ uv run devops docs check`
