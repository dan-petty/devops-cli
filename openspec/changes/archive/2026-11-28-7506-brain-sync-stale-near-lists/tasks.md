# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests in `tests/roadmap/test_brain_sync.py` covering old/new tool near lists, check-time ordering, digest consistency, deduplicated neighbour writes, limit counting, and failure recovery.
  - Kind: behavior.
  - Verification: `$ uv run devops ci test tests/roadmap/test_brain_sync.py`
- [x] 1.2 Update `src/devops_cli/roadmap/brain_sync.py` to rewrite stale stored neighbours of old and current tools once per round without counting them toward `limit`.
  - Kind: behavior.
  - Verification: `$ uv run devops ci test tests/roadmap/test_brain_sync.py`

## 2. Documents

- [x] 2.1 Update `project-brain/index` capability specification delta and verify OpenSpec checks pass.
  - Kind: other.
  - Verification: `$ uv run devops openspec check`

Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
