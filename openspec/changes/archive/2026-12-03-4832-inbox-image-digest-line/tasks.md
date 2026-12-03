# Tasks

## 1. Behavior

- [x] 1.1 Write the tests of the digest lines, of the failed read, of the order and the render, of the command and of the dry run
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_inbox_digest.py tests/roadmap/test_roadmap_inbox_command.py tests/argo/test_argo_client.py`
- [x] 1.2 Add the class `digest`, `read_digest_lines`, `read_application` and the read in the command
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_inbox_digest.py tests/roadmap/test_roadmap_inbox.py tests/roadmap/test_roadmap_inbox_gauges.py tests/roadmap/test_roadmap_inbox_requests.py`

## 2. Documents

- [x] 2.1 Update the inbox guide and the table of planned changes
  - Verification: `$ uv run devops ci --check --only docs`
