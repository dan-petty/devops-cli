# Tasks

## 1. Behavior

- [x] 1.1 Add failing tests for cross-repo URLs, qualified own/other-repo refs, and bare refs in `_wait_refs` and `plan_refine`
  - Verification: `$ uv run devops ci test tests/roadmap/refine/test_roadmap_refine_person_wait.py`
- [x] 1.2 Filter cross-repository links and resolve qualified refs by repository in `_text_issues` and callers
  - Verification: `$ uv run devops ci test tests/roadmap/refine/test_roadmap_refine_person_wait.py`

## 2. Documents

- [x] 2.1 Update `roadmap-refine/waits` OpenSpec requirement with cross-repository and own-repository reference scenarios
  - Verification: `$ uv run devops openspec check`
