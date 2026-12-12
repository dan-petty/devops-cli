# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for the share, the rotation and the reach of the second repository
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_resolve.py`
- [x] 1.2 Add `repo_share` and `rotated_targets` and use them in the resolve loop
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_resolve.py`

## 2. Documents

- [x] 2.1 Update the two specs
  - Verification: `$ uv run devops openspec validate 9456-resolve-reach-each-repo --strict`
