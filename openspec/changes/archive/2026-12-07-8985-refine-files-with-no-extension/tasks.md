# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for extensionless paths in `text_paths`, `cited_paths`, `_is_valid_source`, `_block_paths`, and `_collect_cited_files`.
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/roadmap/refine/test_roadmap_refine_person_wait.py tests/roadmap/refine/test_roadmap_refine_cited_paths.py -q`
- [x] 1.2 Allow extensionless paths in `_WHOLE_PATH_RE` / `_CITED_PATH_RE` and require `blob` in `_read_git_file`.
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/roadmap/refine/ tests/roadmap/stage/test_roadmap_stage_probe.py tests/roadmap/test_roadmap_consolidate_shortlist.py -q`

## 2. Documents

- [x] 2.1 Document extensionless file watching in `docs/roadmap/refine.md` and pass `make lint`.
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops docs check`
