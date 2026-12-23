# Tasks

## 1. List with no token lookup

- [x] 1.1 Add the test of the listing, which fails on the base because `gh auth token` starts, and give the two keys to the call
  - Verification: `$ uv run pytest tests/core/test_core_repo.py -q`
- [x] 1.2 Name the exception for a local git child in the specification and in `SECURITY.md`
  - Verification: `$ uv run devops docs check`
