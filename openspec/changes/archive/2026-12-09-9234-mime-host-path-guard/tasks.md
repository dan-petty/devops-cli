# Tasks

## 1. Behavior

- [x] 1.1 Write a failing test for a first `mimetypes` lookup under the guard
  - Verification: `$ uv run pytest tests/invariants/test_host_path_roots.py -k mime_lookup`
- [x] 1.2 Add `/etc/mime.types` to `_ALLOWED_FILES`
  - Verification: `$ uv run pytest tests/invariants/test_host_path_roots.py tests/ai/analyze`

## 2. Documents

- [x] 2.1 Add the requirement of `test-host-path-guard` by a delta
  - Verification: `$ uv run devops openspec validate 9234-mime-host-path-guard`
