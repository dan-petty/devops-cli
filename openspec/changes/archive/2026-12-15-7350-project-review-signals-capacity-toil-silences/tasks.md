# Tasks

## 1. Behavior

- [x] 1.1 Add golden signals, capacity, toil, and pending-person catalog facts and readers
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest -n 4 tests/roadmap/project_review/test_review_catalog.py tests/roadmap/project_review/test_review_readers.py`
- [x] 1.2 Implement golden-signal, capacity, toil, and Alertmanager silence matching in SRE review
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest -n 4 tests/roadmap/project_review/ tests/roadmap/test_roadmap_incident.py`

## 2. Documents

- [x] 2.1 Update SRE guidelines and generated configuration docs
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops docs check`
