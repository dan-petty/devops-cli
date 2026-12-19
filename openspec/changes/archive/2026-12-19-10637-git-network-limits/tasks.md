# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests for the limits, the retries and the class `network`
  - Verification: `$ uv run pytest tests/git/test_git_network.py tests/roadmap/test_roadmap_network_failure.py`
- [x] 1.2 Add `run_git_network`, `GitNetworkError` and the class `network`, and use them in the clone fetch and the read of the remote heads
  - Verification: `$ uv run pytest tests/git tests/roadmap/test_roadmap_failure.py tests/roadmap/test_roadmap_explain.py`

## 2. Documents

- [x] 2.1 Update the class table and the error catalog
  - Verification: `$ uv run devops docs check`
