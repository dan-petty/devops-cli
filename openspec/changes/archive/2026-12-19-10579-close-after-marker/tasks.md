# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_close_after.py`
- [x] 1.2 Add the parser, the close guard and the command
  - Verification: `$ uv run pytest tests/roadmap -k "close_after or close_quiet"`

## 2. Documents

- [x] 2.1 Update docs/roadmap/jobs.md and the generated documents
  - Verification: `$ uv run devops docs check`
