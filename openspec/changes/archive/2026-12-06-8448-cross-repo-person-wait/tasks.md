# Tasks

## 1. Behavior

- [x] 1.1 Write failing unit tests in `tests/roadmap/refine/test_roadmap_refine_person_wait.py` for cross-repo wait refs in `service.repos`, non-`service.repos` isolation, bare link `#<n>` exclusion, and shared 5-issue limit
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/refine/test_roadmap_refine_person_wait.py`
- [x] 1.2 Update `_text_issues`, `_wait_refs`, `_ref_paths`, `_named_cause_ended`, `_recorded_reads`, and selection helpers in `src/devops_cli/roadmap/refine/refine.py`
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/refine/test_roadmap_refine_person_wait.py`

## 2. Documents & Checks

- [x] 2.1 Update `docs/roadmap/refine.md` wait-exit and `Dependencies` paragraphs
  - Verification: `$ uv run devops docs check`
- [x] 2.2 Run tests, archive OpenSpec change, validate specs, and pass `make lint`
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/refine/ && uv run devops openspec archive 8448-cross-repo-person-wait && uv run devops openspec validate --all --strict && make lint`
